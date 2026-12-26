"""동점 또는 미지원 문제에는 유형을 임의로 확정하지 않는다."""


def proposal(scores):
    top = max(scores.values(), default=0)
    ids = sorted(k for k, score in scores.items() if score == top and score > 0)
    return {"candidate_types": ids, "status": "review" if len(ids) == 1 else "unresolved",
            "publishable": False}
