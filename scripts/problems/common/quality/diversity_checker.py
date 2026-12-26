"""유형별로 서로 다른 입력과 문장 수를 센다. seed 개수만 세면 중복을 놓친다."""
from scripts.problems.common.catalog_audit import digest
from .duplicate_checker import normalize


def summarize(items, target):
    params = len({digest(p["parameters"]) for p in items})
    texts = len({normalize(p["statement"]) for p in items})
    # 숫자가 달라도 모든 정답이 참인 판정 문제만 쌓일 수 있으므로 별도로 표시한다.
    kinds = {digest(p["expected_answer"]) for p in items}
    bias = bool(items and items[0]["answer_type"] in {"boolean", "single_choice", "multiple_choice"}
                and len(kinds) == 1)
    return dict(answer_variants=len(kinds), review_answer_balance=bias, count=len(items), parameter_sets=params, statements=texts,
                minimum=target, sufficient=min(params, texts) >= target)
