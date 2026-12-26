"""자동으로 찾을 수 있는 문장 문제와 사람의 검토가 필요한 사항을 구분한다."""


def inspect_text(p):
    text = p["statement"].strip()
    errors, review = [], []
    if not text or any(x in text for x in ("{{", "{%", "Undefined", "Matrix([])")):
        errors.append("UNRENDERED_TEXT")
    if p["answer_type"] in {"single_choice", "multiple_choice"} and not p.get("choices"):
        review.append("CHOICES_MISSING")
    if p["problem_type"] == "free_variable_identification" and not any(
            token in text for token in ("0부터", "1부터", "0-based", "1-based")):
        review.append("INDEX_ORIGIN")
    if p["problem_type"] == "rref_calculation":
        # 현재 연결된 모순 판정 공식만으로 행 소거 과정을 설명하기는 어렵다.
        review.append("CHECK_RREF_FORMULA")
    return errors, review


def presentation_hint(p):
    """원본 검증 문장은 보존한다. 추후 화면에서 보완할 내용을 검수자에게 제안한다."""
    k = p["problem_type"]
    if k == "free_variable_identification":
        return {"instruction": "열 번호는 왼쪽부터 0, 1, 2, … 순서로 셉니다."}
    if k == "consistency_check":
        return {"choices": ["해 존재", "해 없음"], "select": 1}
    if k == "invertibility_determination":
        return {"choices": ["가역", "비가역"], "select": 1}
    return {}
