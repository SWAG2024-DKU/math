"""기존 규칙 중 후보를 추천한다. 새 규칙이나 문제를 자동으로 승인하지 않는다."""
import argparse
import re
from pathlib import Path
from app.kb.concept_retriever import load_concepts
from app.problems.pattern_registry import registry
from app.problems.problem_type_extractor import pattern_terms
from scripts.problems.common.catalog_audit import ROOT, digest, write
from .source_loader import load
from .problem_normalizer import normalize
from .query_builder import query
from .pattern_validator import proposal

ALIASES = {"rref_calculation": ["rref", "기약행사다리꼴"],
           "svd_calculation": ["svd", "특이값 분해", "특잇값 분해"],
           "determinant_by_ero": ["기본행연산", "행 연산으로", "기본 행 연산"],
           "determinant_cofactor_expansion": ["여인수 전개"]}


def suggest(item, reg, search=None):
    text = normalize(item["statement"])
    q = query(text)
    concepts = set(search(q)) if search and q else set()
    scores = {}
    for k, (_, pattern, kb) in reg.items():
        terms = pattern_terms(pattern, kb)
        # 지나치게 짧은 기호는 관련 없는 문장에도 자주 나와서 점수에서 제외한다.
        score = sum(3 for t in terms if len(t) >= 3 and normalize(t) in text)
        score += 2 * bool(concepts.intersection(pattern.concept_ids))
        score += 5 * any(a in text for a in ALIASES.get(k, []))
        words = set(re.findall("[가-힣a-z]{3,}", normalize(pattern.statement)))
        words -= {"구하시오", "계산하시오", "다음", "행렬의", "판정하시오"}
        scores[k] = score + sum(w in text for w in words)
    return dict(id=item["id"], source=item["source"], rights=item["rights"],
                statement_hash=digest(item["statement"]), query=q, **proposal(scores))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--vector", action="store_true")
    args = parser.parse_args()
    search = None
    if args.vector:
        from app.kb.vector_search import VectorSearcher, related_concept_ids
        engine = VectorSearcher()
        search = lambda q: related_concept_ids(engine, q)
    reg = registry(ROOT, load_concepts(ROOT))
    result = [suggest(item, reg, search) for item in load(args.source)]
    out = ROOT / "reports/step1/pattern_candidates.json"
    out.parent.mkdir(exist_ok=True, parents=True)
    write(out, result)
    print(len(result), out)


if __name__ == "__main__":
    main()
