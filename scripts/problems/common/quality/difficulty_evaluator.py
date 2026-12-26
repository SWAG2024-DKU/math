"""초기 추정치로만 사용한다. 실제 정답률을 반영하는 보정은 이후 단계다."""


def estimate(p, cost):
    d = p["template_snapshot"]["classification"]["difficulty"]
    # 기존 기초 난이도에서 분수·근호나 큰 입력이 있으면 범위 안에서 한 단계 높인다.
    extra = int(cost["fractions"] >= 3 or cost["radicals"] >= 2 or cost["input_cells"] >= 20)
    return min(d["max"], max(d["min"], d["base"] + extra))
