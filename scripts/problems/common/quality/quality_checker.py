"""형식, 복잡도, 난이도, KB 적용 조건을 한 문항 단위로 기록한다."""
from .ambiguity_checker import inspect_text, presentation_hint
from .complexity_evaluator import measure
from .difficulty_evaluator import estimate
from ..knowledge_validator import check_conditions


def assess(p, knowledge):
    errors, review = inspect_text(p)
    cost = measure(p)
    conditions = check_conditions(knowledge, p["parameters"], p["problem_type"])
    if conditions["failed"]:
        errors.append("KB_CONDITION_FAILED")
    if conditions["review"]:
        review.append("KB_CONTEXT_REVIEW")
    if knowledge["missing_prerequisites"]:
        review.append("PREREQUISITE_MISSING")
    if cost["answer_chars"] > 500:
        review.append("LONG_ANSWER")
    return dict(errors=errors, review=review, conditions=conditions,
                presentation_hint=presentation_hint(p),
                cost=cost, difficulty=estimate(p, cost))
