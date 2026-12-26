"""프로젝트 루트에서 python -m scripts.problems.linear_algebra.step1을 실행한다."""
import argparse
import json
from collections import Counter
from pathlib import Path
from app.kb.concept_retriever import load_concepts
from app.problems.pattern_registry import registry
from scripts.problems.common.catalog_audit import ROOT, PREVIEW, audit, read, write, digest
from scripts.problems.common.independent_instance_validator import validate_step1
from scripts.problems.common.problem_instance_generator import step1_samples
from scripts.problems.common.quality.duplicate_checker import Seen
from scripts.problems.common.quality.quality_checker import assess
from scripts.problems.common.quality.diversity_checker import summarize


def inspect_one(p, context, seen):
    # 독립 검증 실패 시 그 문항은 다음 품질 검사나 중복 목록에 넣지 않는다.
    v = validate_step1(p)
    row = dict(problem_type=p["problem_type"], seed=p["seed"], validation=v,
               knowledge_hash=digest(context), errors=[], review=[])
    if v["result"] != "passed":
        row["errors"].append(v["error_code"])
        return row
    row.update(assess(p, context))
    if not row["errors"] and not seen.add(p):
        row["errors"].append("DUPLICATE")
    return row


def run(out, count=0, seed=1001, limit=2000, concepts=None, bank=()):
    # 이전 성공 보고서와 실행 중인 보고서를 구분한다.
    out.mkdir(parents=True, exist_ok=True)
    write(out / "summary.json", {"status": "INCOMPLETE"})
    before = out / "baseline"
    before.mkdir(exist_ok=True)
    baseline = audit(ROOT, before)
    if baseline["errors"]:
        raise ValueError(f"STEP 0 오류를 먼저 확인하세요. {before}")
    reg = registry(ROOT, load_concepts(ROOT) if concepts is None else concepts)
    write(out / "patterns.json", [v[1].model_dump() for v in reg.values()])
    write(out / "knowledge.json", {k: v[2] for k, v in reg.items()})
    seen = Seen()
    source = read(ROOT / PREVIEW)["problems"]
    trace = read(before / "lineage.json")
    old = []
    for p, origin in zip(source, trace, strict=True):
        # 기본 템플릿과 과거 확장 후보를 혼합하지 않는다. 당시 참조도 따로 대조한다.
        k = p["problem_type"]
        t, pattern, context = reg[k]
        tax = p["template_snapshot"]["taxonomy"]
        if tax["concept_ids"] != pattern.concept_ids or tax["formula_ids"] != pattern.formula_ids:
            raise ValueError(f"기본 KB 참조와 다른 과거 문항 {k}")
        row = inspect_one(p, context, seen)
        row["source_row"] = origin["row"]
        row["version_review"] = origin["changed_fields"]
        if origin["candidate_rule_diff"]:
            row["review"].append("RULE_VERSION_REVIEW")
        old.append(row)
    write(out / "existing_checks.json", old)
    # 실제 서비스 DB의 문장도 선택적으로 제외한다. 기존 Preview가 이미 DB에 있어도 검사 가능하다.
    from scripts.problems.common.quality.duplicate_checker import normalize
    # 차단한 원본도 신규 후보에서 재사용하지 않는다.
    seen.text.update(normalize(p["statement"]) for p in source)
    seen.text.update(normalize(s) for s in bank)
    blocked = [r for r in old if r["errors"]]
    write(out / "blocked.json", blocked)
    replacement_pool = {}
    for row in blocked:
        replacement_pool.setdefault(row["problem_type"], [])
    totals, review, failures = {}, Counter(), []
    with (out / "new_previews.jsonl").open("w", encoding="utf8") as stream:
        for k, (template, pattern, context) in sorted(reg.items()):
            saved, skipped = [], Counter()
            minimum = template.quality_rules.minimum_distinct_parameter_sets
            if count:
                for actual, p, error in step1_samples(template, context, seed, limit):
                    if error:
                        skipped[error] += 1
                        continue
                    check = inspect_one(p, context, seen)
                    if check["errors"]:
                        skipped[check["errors"][0]] += 1
                        if "DUPLICATE" not in check["errors"]:
                            failures.append(check)
                            break
                        continue
                    review.update(check["review"])
                    saved.append(p)
                    if k in replacement_pool:
                        replacement_pool[k].append(p)
                    record = dict(problem=p, pattern_id=pattern.pattern_id,
                                  pattern_hash=digest(pattern.model_dump()), checks=check)
                    stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
                    if len(saved) == count:
                        break
                print(k, len(saved), "/", count, flush=True)
            totals[k] = dict(existing=summarize([p for p in source if p["problem_type"] == k], minimum),
                             new=summarize(saved, minimum), skipped=dict(skipped))
    # 기존 문제의 수학 검증과 개념 적용을 분리한다. KB 조건에 어긋난 문항은 격리한다.
    # 문제가 손상되었거나 독립 검증이 실패한 경우에는 자동으로 대체하지 않는다.
    errors = sum(r["errors"] != ["KB_CONDITION_FAILED"] for r in blocked) + len(failures)
    replacements, derived = [], list(source)
    for check in blocked:
        kind = check["problem_type"]
        if check["errors"] != ["KB_CONDITION_FAILED"] or not replacement_pool[kind]:
            continue
        pos = check["source_row"] - 1
        candidate = replacement_pool[kind].pop(0)
        replacements.append(dict(source_row=pos+1, old_hash=digest(source[pos]),
                                 new_hash=digest(candidate), new_seed=candidate["seed"],
                                 problem_type=kind, reason=check["conditions"]["failed"]))
        derived[pos] = candidate
    write(out / "replacements.json", replacements)
    batch = out / "review_candidates.json"
    if batch.exists():
        batch.unlink()
    if count and len(blocked) == len(replacements) and not failures and not errors:
        write(batch, dict(status="review_only", publishable=False, problems=derived))
    short = [k for k, x in totals.items() if x["new"]["count"] < count]
    missing = sorted({c for _, _, ctx in reg.values() for c in ctx["missing_prerequisites"]})
    # 기술 검사 결과와 공개 여부는 별개다. 생성 결과는 모두 비공개 Preview다.
    if short and batch.exists():
        batch.unlink()
    result = dict(blocked_existing=len(blocked), proposed_replacements=len(replacements),
                  candidate_batch=batch.exists(),
                  status="ERROR" if errors or short else "REVIEW", publishable=False,
                  existing=len(old), independent_passed=sum(
                      r["validation"]["result"] == "passed" for r in old),
                  existing_reviews=dict(Counter(c for r in old for c in r["review"])),
                  baseline_warnings=baseline["warnings"], missing_prerequisites=missing,
                  new_count=sum(x["new"]["count"] for x in totals.values()),
                  diversity_passed_types=sum(x["new"]["sufficient"] for x in totals.values()),
                  new_reviews=dict(review), short_types=short, errors=errors, by_type=totals,
                  start_seed=seed, requested_per_type=count, max_seeds=limit)
    write(out / "failures.json", failures)
    write(out / "summary.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=0, help="유형당 신규 문항 수. 0이면 기존 자료만 점검")
    parser.add_argument("--seed", type=int, default=1001)
    parser.add_argument("--limit", type=int, default=2000)
    parser.add_argument("--db", action="store_true", help="등록된 KB와 선형대수 문제 문장도 읽기")
    args = parser.parse_args()
    if args.count < 0 or args.limit < max(args.count, 1):
        parser.error("count는 0 이상, limit은 양수이며 count 이상이어야 합니다.")
    concepts, bank = None, []
    if args.db:
        from server.api.database import connect_database
        from app.kb.repository import read_step1_concepts
        with connect_database() as db:
            db.execute("SET TRANSACTION READ ONLY")
            concepts = read_step1_concepts(db)
            bank = [x[0] for x in db.execute(
                "SELECT r.statement FROM problem_bank.problem_revisions r "
                "JOIN problem_bank.problems p ON p.id=r.problem_id WHERE p.subject=%s",
                ("linear_algebra",))]
    folder = ROOT / "reports/step1" / ("generate" if args.count else "audit")
    result = run(folder, args.count, args.seed, args.limit, concepts, bank)
    print(result["status"], folder / "summary.json")
    return int(result["status"] == "ERROR")


if __name__ == "__main__":
    raise SystemExit(main())
