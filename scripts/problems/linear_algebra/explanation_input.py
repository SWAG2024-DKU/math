"""STEP 1 검토본을 읽기 전용으로 연결한다. DB와 생성기에는 쓰지 않는다."""
import json
from copy import deepcopy
from pathlib import Path
from app.schemas.generated_explanation import require
from scripts.problems.common.catalog_audit import digest, read
from scripts.problems.common.independent_instance_validator import parse, parameter_checks


def _index(rows, key):
    """동일한 키를 마지막 값으로 덮어써 검증 누락을 숨기지 않는다."""
    table = {}
    for row in rows:
        value = key(row)
        require(value not in table, "DUPLICATE_EVIDENCE")
        table[value] = row
    return table


def _hash(check):
    return check["validation"]["payload_hash"]


def load_batch(folder: str) -> dict:
    """검토본의 행 번호와 당시 보고서를 대조한다. 신규 1240건은 출처 확인용이다."""
    root = Path(folder)
    summary = read(root / "summary.json")
    require(summary.get("status") == "REVIEW" and summary.get("candidate_batch") is True
            and summary.get("publishable") is False and summary.get("errors") == 0, "BAD_RUN")
    review = read(root / "review_candidates.json")
    require(review.get("status") == "review_only" and review.get("publishable") is False,
            "NOT_REVIEW_ONLY")
    problems = review["problems"]
    require(isinstance(problems, list) and problems and len(problems) == summary["existing"], "BAD_COUNT")
    batch = dict(summary=summary, problems=problems, knowledge=read(root / "knowledge.json"))
    batch["patterns"] = _index(read(root / "patterns.json"), lambda p: p["problem_type"])
    old = batch["existing_checks"] = _index(read(root / "existing_checks.json"), _hash)
    blocked = batch["blocked"] = _index(read(root / "blocked.json"), _hash)
    changes = batch["replacements"] = _index(read(root / "replacements.json"), lambda c: c["new_hash"])
    require(len(blocked) == summary["blocked_existing"] == len(changes) == summary["proposed_replacements"]
            and {c["old_hash"] for c in changes.values()} == set(blocked), "BAD_REPLACEMENTS")
    require(all(old.get(h) == record for h, record in blocked.items()), "BLOCK_HISTORY")
    require(len(old) == len(problems) and not old.keys() & changes.keys(), "BAD_HISTORY")
    rows = batch["_rows"] = _index(enumerate(problems, 1), lambda pair: digest(pair[1]))
    require(set(rows) == (set(old) - set(blocked)) | set(changes), "CANDIDATE_MISMATCH")
    # 대체 후보만 메모리에 남긴다. 후보 해시와 검증 해시를 각각 대조한다.
    previews = batch["new_previews"] = {}
    count = 0
    with (root / "new_previews.jsonl").open(encoding="utf-8-sig") as stream:
        for line in stream:
            record = json.loads(line)
            count += 1
            h = _hash(record["checks"])
            actual = digest(record["problem"])
            require(h == actual, "NEW_HASH_MISMATCH")
            if h in changes:
                require(h not in previews, "DUPLICATE_REPLACEMENT")
                previews[h] = record
    require(count == summary["new_count"] and previews.keys() == changes.keys(), "MISSING_PREVIEW")
    for problem in problems:
        match_evidence(problem, batch)
    return batch


def match_evidence(problem: dict, batch: dict) -> dict:
    """출처가 확정된 검토 문항만 반환한다. source_row는 1부터 시작한다."""
    h = digest(problem)
    require(h not in batch["blocked"], "BLOCKED")
    require(h in batch["_rows"] and problem.get("publishable") is False, "UNKNOWN_PROBLEM")
    row = batch["_rows"][h][0]
    kind = problem["problem_type"]
    change = batch["replacements"].get(h)
    if change:
        prev = batch["blocked"][change["old_hash"]]
        record = batch["new_previews"][h]
        require(change["new_hash"] == h == digest(record["problem"])
                and change["new_seed"] == problem["seed"]
                and change["source_row"] == row == prev["source_row"]
                and change["problem_type"] == kind == prev["problem_type"]
                and record["pattern_hash"] == digest(batch["patterns"][kind]), "BAD_REPLACEMENT")
        check = record["checks"]
    else:
        check = batch["existing_checks"][h]
        require(check["source_row"] == row, "WRONG_ROW")
    require(_hash(check) == h and check["validation"]["result"] == "passed"
            and check["errors"] == [] and check["conditions"]["failed"] == []
            and check["problem_type"] == kind and check["seed"] == problem["seed"], "BAD_CHECK")
    require(check["knowledge_hash"] == digest(batch["knowledge"][kind]), "KB_CHANGED")
    return dict(payload_hash=h, origin="replacement" if change else "existing", source_row=row,
                warnings=list(check["review"]), version_review=list(check.get("version_review", [])))


def resolve_context(problem: dict, evidence: dict, batch: dict) -> dict:
    """검토 시점의 KB만 전달한다. 공식의 소유 개념과 ID를 함께 보존한다."""
    require(match_evidence(problem, batch) == evidence, "EVIDENCE_CHANGED")
    k = problem["problem_type"]
    tax = problem["template_snapshot"]["taxonomy"]
    pattern, kb = batch["patterns"][k], batch["knowledge"][k]
    require(pattern["problem_type"] == k and pattern["answer_type"] == problem["answer_type"]
            and all(tax[key] == pattern[key] for key in ("concept_ids", "formula_ids")), "PATTERN_CHANGED")
    formulas = []
    for entry in kb["formulas"]:
        f = entry["formula"]
        require(entry["owner"] in tax["concept_ids"] and f["formula_id"] in tax["formula_ids"],
                "BAD_FORMULA")
        # 모순 판정 공식은 RREF 소거법을 설명하는 공식이 아니다.
        if k == "rref_calculation" and f["formula_id"] == "inconsistent_condition":
            continue
        formulas.append(dict(concept_id=entry["owner"], formula_id=f["formula_id"], latex=f.get("latex")))
    return deepcopy(dict(conditions=kb["conditions"], formulas=formulas,
                         missing_prerequisites=kb["missing_prerequisites"]))


def decode_parameters(problem: dict) -> dict:
    """제한 파서로 수치·행렬만 복원한다. 원본 정답과 검사 기록은 읽지 않는다."""
    raw = problem["template_snapshot"]
    params = problem["parameters"]
    require(isinstance(params, dict) and set(params) == set(raw["parameters"])
            and not {"expected_answer", "validation_trace"} & params.keys(), "PARAMETER_KEYS")

    def bounded(v, depth=0):
        if isinstance(v, list):
            require(depth < 2 and 0 < len(v) <= 128, "BAD_DIMENSION")
            if any(isinstance(x, list) for x in v):
                require(all(isinstance(x, list) and len(x) == len(v[0]) for x in v), "RAGGED")
            for x in v:
                bounded(x, depth+1)
        elif isinstance(v, str):
            require(len(v) <= 256 and not any(t in v for t in ("[", "{", "**", "Matrix")), "BAD_SCALAR")
        else:
            require(type(v) in (float, int), "BAD_SCALAR")

    for value in params.values():
        bounded(value)
    values = {name: parse(value) for name, value in params.items()}
    # STEP 1의 원소 범위·크기·행렬 조건을 그대로 재사용한다. values만 변경된다.
    parameter_checks(raw, values)
    return values
