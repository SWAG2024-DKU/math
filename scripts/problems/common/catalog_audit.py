"""STEP 0. 입력을 수정하지 않는 선형대수 카탈로그 진단. 표준 라이브러리 전용."""
# 처음 읽을 때는 맨 아래 main() → audit() → inventory() 순으로 따라가세요.
# 예를 들어 행렬식 한 문제를 읽으면, 생성 당시 설계도와 지금의 설계도를 비교합니다.
# 여기서는 두 설계도의 차이를 찾습니다. 행렬식을 다시 계산하는 일은 독립 검증기가 맡습니다.
import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

# 이 파일의 상위 폴더는 common → problems → scripts → 프로젝트 루트입니다.
# parents의 번호는 0부터 시작하므로 루트는 [3]입니다.
ROOT = Path(__file__).resolve().parents[3]
LA = "linear_algebra"
PREVIEW = "data/problem_previews/linear_algebra/linear-algebra-620.json"


# utf-8-sig는 일부 Windows 편집기가 파일 앞에 붙이는 표시(BOM)도 처리합니다.
def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


# 해시는 내용을 비교하기 위한 고정 길이 문자열입니다.
# 키 순서와 들여쓰기가 달라도 같은 값이 되도록 JSON 모양을 먼저 통일합니다.
# 행렬처럼 순서가 중요한 배열은 그대로 둡니다.
def digest(obj):
    encoded = json.dumps(obj, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


# 보고서에 한글을 그대로 표시하고 두 칸씩 들여써 사람이 읽기 쉽게 저장합니다.
def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True)
                    + "\n", encoding="utf-8")


# 같은 ID에 여러 버전이 있을 수 있어 두 값을 한 쌍으로 찾습니다.
# 예를 들어 prefix가 template이면 template_id와 template_version을 읽습니다.
def key(item, prefix):
    return (item[prefix + "_id"], item[prefix + "_version"])


# 목록을 (ID, 버전)으로 바로 찾을 수 있는 사전으로 바꿉니다.
# 같은 키를 두 번 등록하면 하나가 사라지므로 그 전에 오류를 냅니다.
def index(items, prefix):
    result = {}
    for item in items:
        k = key(item, prefix)
        if k in result:
            raise ValueError(f"duplicate {prefix} {k}")
        result[k] = item
    return result


# 양쪽에 있는 모든 필드 이름을 모아 추가·삭제·내용 변경을 찾습니다.
# parameters 안의 n만 달라져도 결과에는 최상위 이름인 parameters가 한 번 들어갑니다.
def changed(left, right):
    return sorted(k for k in left.keys() | right.keys()
                  if k not in left or k not in right or digest(left[k]) != digest(right[k]))


def inventory(root, out, errors, warnings):
    """두 전역 Manifest의 교체 후보를 별도 경로에 만든다."""
    # 1단계. Manifest는 저장 파일과 수량을 정리한 목록입니다.
    # 기존 목록에 등재된 과목을 기준으로 각 과목의 실제 규칙 수를 다시 셉니다.
    rules_dir = root / "data/generation_rules"
    old_rules = read(rules_dir / "manifest.json")
    subjects = {}
    totals = Counter()
    for name in sorted(old_rules["subjects"]):
        catalog = read(rules_dir / (name + ".json"))
        rules = catalog["rules"]
        # 파일 머리의 과목명·개수와 본문이 맞는지 먼저 확인합니다.
        if catalog["subject_id"] != name or catalog["rule_count"] != len(rules):
            errors.append(f"{name} rule header mismatch")
        mapping = index(rules, "rule")
        if name == LA:
            la_rules = mapping
        # Counter는 같은 상태가 몇 번 나오는지 셉니다. totals에는 모든 과목을 합칩니다.
        states = Counter(r["status"] for r in rules)
        totals.update(states)
        subjects[name] = dict(rule_count=len(rules), status_counts=dict(states),
                              executable_count=sum(r["executable"] is True for r in rules),
                              manual_review_required_count=sum(
                                  r["manual_review_required"] is True for r in rules))
    if LA not in subjects:
        raise ValueError("linear_algebra missing in rule manifest")
    # 이미 기록된 다른 항목은 보존하고, 다시 계산한 집계 항목만 바꾼 사본입니다.
    new_rules = dict(old_rules, subjects=subjects, status_counts=dict(totals),
                     total_subject_problem_pairs=sum(totals.values()))
    if old_rules != new_rules:
        warnings.append("global rule manifest mismatch")
    write(out / "generation_rules_manifest.json", new_rules)

    # 2단계. 과목/단원/파일.json 구조에서 템플릿을 찾습니다.
    # 목록 파일 자체를 문제 설계도 한 개로 세지 않도록 manifest 파일은 건너뜁니다.
    directory = root / "data/problem_templates"
    old = read(directory / "manifest.json")
    names, selected, states = [], [], Counter()
    for file in sorted(directory.glob("*/*/*.json")):
        if file.name.startswith("manifest"):
            continue
        t = read(file)
        if t.get("object_type") != "problem_template":
            raise ValueError(f"unexpected template file {file.name}")
        rel = file.relative_to(directory)
        # 기존 목록은 Windows 경로를 사용합니다. chr(92)는 역슬래시 문자입니다.
        names.append(str(rel).replace("/", chr(92)))
        states[t["status"]] += 1
        if rel.parts[0] == LA:
            selected.append(t)
    counts = dict(states, saved=len(names))
    if old["counts"] != counts or sorted(old["generated_files"]) != sorted(names):
        warnings.append("global template manifest mismatch")
    write(out / "problem_templates_manifest.json", dict(old, counts=counts, generated_files=names))
    # 전체 목록의 차이는 경고로 둡니다. 이번 검사 대상인 선형대수의 개별 목록 오류는 별도로 기록합니다.
    local = read(directory / "manifest_linear_algebra.json")
    expected = sorted(n for n in names if n.startswith(LA + chr(92)))
    if (sorted(n.replace("/", chr(92)) for n in local["generated_files"]) != expected
            or local["counts"]["saved"] != len(selected)
            or local["counts"].get("ready", 0) != sum(t["status"] == "ready" for t in selected)):
        errors.append("linear_algebra template manifest mismatch")
    return la_rules, index(selected, "template"), counts, subjects


def candidates(root):
    """내용이 같은 후보를 모두 보존한다. 실제 실행 출처로 단정하지 않는다."""
    # 한 템플릿이 여러 실험 폴더에 있을 수 있어 해시마다 후보를 목록으로 모읍니다.
    matches = defaultdict(list)
    for folder in sorted((root / "reports/part1_runs").glob("*/candidates/*")):
        # 후보 폴더에 규칙 파일이 없으면 연결할 수 없으므로 다음 폴더를 확인합니다.
        catalog = folder / "rules/linear_algebra.json"
        if not catalog.exists():
            continue
        rules = index(read(catalog)["rules"], "rule")
        for file in sorted((folder / "templates" / LA).glob("*/*.json")):
            if file.name.startswith("manifest"):
                continue
            t = read(file)
            # 후보 템플릿의 generation_rule_id와 버전으로 같은 실험 폴더의 규칙을 찾습니다.
            rule = rules.get(key(t, "generation_rule"))
            if rule is not None:
                matches[digest(t)].append(dict(folder=folder.relative_to(root).as_posix(),
                                               rule_hash=digest(rule)))
    return matches


def audit(root, out):
    # errors에는 연결이 깨진 경우를, warnings에는 사람이 검토할 차이를 모읍니다.
    errors, warnings = [], []
    rules, templates, counts, subjects = inventory(root, out, errors, warnings)
    matches = candidates(root)
    current, rows = [], []
    rule_diff_rows = 0
    # 먼저 현재 설계도 62개를 점검합니다. tid는 (템플릿 ID, 버전), t는 템플릿 전체입니다.
    for tid, t in sorted(templates.items()):
        r = rules.get(key(t, "generation_rule"))
        kind = t["classification"]["problem_type"]
        # 규칙이 존재하고 유형과 과목이 맞으며 실제로 실행 가능한지 확인합니다.
        if (not r or r["problem_type"] != kind or t["taxonomy"]["subject_id"] != LA
                or not t["executable"] or not r["executable"] or t["status"] != "ready"):
            errors.append(f"template and rule mismatch {tid}")
        current.append(dict(template_id=tid[0], template_version=tid[1], problem_type=kind,
                            template_hash=digest(t), rule_hash=digest(r) if r else None,
                            rule_id=t["generation_rule_id"], rule_version=t["generation_rule_version"]))
    write(out / "catalog.json", current)
    # 이제 과거에 만든 개별 문제를 읽습니다. 설계도 한 개로 여러 문제를 만들 수 있습니다.
    data = read(root / PREVIEW)
    freq, differences, statements = Counter(), Counter(), Counter()
    # 보고서의 row는 사람이 세는 방식대로 1부터 시작합니다. row 1은 problems[0]입니다.
    for number, p in enumerate(data["problems"], 1):
        # Snapshot은 이 문제를 생성할 때 함께 저장한 템플릿 사본입니다.
        snapshot = p["template_snapshot"]
        tid = key(p, "template")
        kind = p["problem_type"]
        freq[kind] += 1
        # 줄바꿈과 연속 공백을 한 칸으로 바꿔 문장이 같은 문제를 셉니다.
        # 표현이 다른 두 식이 수학적으로 같은지는 여기서 판별하지 않습니다.
        statements[" ".join(p["statement"].split())] += 1
        # 사본과 문제의 식별자·유형이 맞고 아직 비공개이며 정답이 들어 있는지 검사합니다.
        # 정답이 0 또는 False인 경우도 있으므로 누락은 None으로만 판단합니다.
        if (p["subject_id"] != LA or tid not in templates or key(snapshot, "template") != tid
                or key(p, "generation_rule") != key(snapshot, "generation_rule")
                or key(p, "generation_rule") not in rules
                or snapshot["classification"]["problem_type"] != kind
                or snapshot["answer_spec"]["answer_type"] != p["answer_type"]
                or p["publishable"] is not False or p["expected_answer"] is None):
            errors.append(f"row {number} identity or preview policy mismatch")
        # 과거 사본과 현재 설계도 사이에서 달라진 항목을 필드별로 한 번씩 셉니다.
        diff = changed(snapshot, templates.get(tid, {}))
        differences.update(diff)
        h = digest(snapshot)
        # 현재 파일과 다르다면 보관된 후보 중 같은 내용이 있어야 출처를 더 추적할 수 있습니다.
        if diff and not matches.get(h):
            errors.append(f"row {number} unknown snapshot")
        active_rule = rules.get(key(p, "generation_rule"))
        active_hash = digest(active_rule) if active_rule else None
        # 같은 템플릿의 후보가 여러 개이면 그 후보들의 규칙 해시를 모두 비교합니다.
        # 후보가 없으면 규칙 차이를 단정하지 않고 위의 unknown snapshot 처리로 구분합니다.
        candidate_hashes = {m["rule_hash"] for m in matches.get(h, [])}
        rule_diff = bool(candidate_hashes and active_hash not in candidate_hashes)
        rule_diff_rows += int(rule_diff)
        # lineage.json 한 줄에 해당하는 기록입니다. 실제 정답 대신 원본 전체의 해시를 남깁니다.
        rows.append(dict(current_rule_hash=active_hash, candidate_rule_diff=rule_diff,
                         row=number, template_id=tid[0], template_version=tid[1],
                         problem_type=kind, seed=p["seed"], payload_hash=digest(p),
                         rule_id=p["generation_rule_id"], rule_version=p["generation_rule_version"],
                         snapshot_hash=h, current_template_hash=digest(templates.get(tid)),
                         changed_fields=diff, matching_candidates=matches.get(h, [])))
    # 이 숫자는 이번 PJ.zip의 기준입니다. 62유형 × 10문항 = 620문항입니다.
    # 다른 크기의 새 배치를 점검할 때는 테스트와 기준을 함께 검토하세요.
    if len(rules) != 62 or len(templates) != 62 or len(freq) != 62 or set(freq.values()) != {10}:
        errors.append("expected 62 rules, 62 templates and 10 previews per type")
    if set(freq) != {r["problem_type"] for r in rules.values()}:
        errors.append("unexpected preview types")
    # 입력 JSON이 스스로 기록한 집계도 실제로 센 값과 일치해야 합니다.
    if data.get("verified") != len(rows) or data.get("per_type") != dict(freq):
        errors.append("preview header mismatch")
    if len(statements) != len(rows):
        errors.append("duplicate normalized statements")
    if rule_diff_rows:
        warnings.append("candidate rule content differs from current rule under same ID and version")
    if differences:
        warnings.append("same template version has different snapshot contents")
    write(out / "lineage.json", rows)
    # 오류가 하나라도 있으면 ERROR, 경고만 있으면 REVIEW, 둘 다 없으면 OK입니다.
    result = dict(status="ERROR" if errors else "REVIEW" if warnings else "OK",
                  errors=errors, warnings=warnings, templates=len(templates), rules=len(rules),
                  candidate_rule_diff_rows=rule_diff_rows,
                  preview_count=len(rows), preview_file=PREVIEW, previews_per_type=dict(freq),
                  unique_statements=len(statements), changed_fields=dict(differences),
                  matched_candidate_rows=sum(bool(r["matching_candidates"]) for r in rows),
                  global_templates=counts, global_rules=subjects,
                  parameter_review_types=sorted({r["problem_type"] for r in rows
                                                 if "parameters" in r["changed_fields"]}))
    write(out / "summary.json", result)
    return result


# 터미널에서 실행하는 진입점입니다. 보고서는 reports/step0 안에만 기록합니다.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="검토 경고도 종료 코드 2로 처리")
    args = parser.parse_args()
    out = ROOT / "reports/step0"
    try:
        out.mkdir(parents=True, exist_ok=True)
        # 실행 중 멈춰도 이전의 성공 결과를 새 결과로 오해하지 않도록 먼저 표시합니다.
        write(out / "summary.json", {"status": "INCOMPLETE"})
        result = audit(ROOT, out)
    except (OSError, KeyError, ValueError, TypeError, AttributeError) as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 1
    print(result["status"], out / "summary.json")
    for message in result["errors"] + result["warnings"]:
        print("-", message)
    if result["errors"]:
        return 1
    # 일반 실행에서는 경고만 있으면 0입니다. --strict를 붙이면 경고도 2로 알립니다.
    return 2 if args.strict and result["warnings"] else 0


# 다른 파일에서 함수를 가져올 때는 실행하지 않습니다. 직접 실행하면 종료 코드를 전달합니다.
if __name__ == "__main__":
    raise SystemExit(main())
