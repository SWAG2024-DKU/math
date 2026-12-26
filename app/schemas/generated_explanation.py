"""STEP 2 공통 규격. 수학적 판정은 Part 6, 화면 출력은 Part 7이 담당한다."""
import math
import re
import sympy as sp
from scripts.problems.common.catalog_audit import digest

VERSION = "0.1"
REQUIRED = frozenset({"source", "steps", "formulas", "answer"})
STATES = {"passed", "failed", "unsupported"}


def require(condition, code):
    """팀에서 예외 메시지를 그대로 오류 코드로 사용할 수 있게 한다."""
    if not condition:
        raise ValueError(code)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def as_data(value):
    """입력을 복사하면서 SymPy 값을 저장 가능한 정확한 표현으로 바꾼다."""
    if isinstance(value, sp.MatrixBase):
        return as_data(value.tolist())
    if isinstance(value, dict):
        require(all(text(k) for k in value), "BAD_KEY")
        return {k: as_data(v) for k, v in value.items()}
    if isinstance(value, (tuple, list, sp.Tuple)):
        return [as_data(v) for v in value]
    if value is sp.true or value is sp.false:
        return bool(value)
    if isinstance(value, sp.Integer):
        return int(value)
    if isinstance(value, sp.Basic):
        require(not value.has(sp.nan, sp.zoo, sp.oo, -sp.oo), "NONFINITE")
        return str(value)
    if value is None or type(value) in (bool, int, str):
        return value
    require(type(value) is float and math.isfinite(value), "NOT_JSON_VALUE")
    return value


def make_step(number: int, action: str, before: dict, after: dict, refs: list) -> dict:
    """연산 한 건을 기록한다. 연속 번호는 초안을 조립할 때 검사한다."""
    require(type(number) is int and number >= 1 and text(action), "BAD_STEP")
    require(all(isinstance(x, dict) and x for x in (before, after)), "EMPTY_STATE")
    require(isinstance(refs, list), "BAD_REFS")
    for ref in refs:
        require(isinstance(ref, dict) and set(ref) == {"concept_id", "formula_id"}
                and all(map(text, ref.values())), "BAD_REF")
    return as_data(dict(number=number, action=action, before=before, after=after, refs=refs))


def make_draft(source: dict, steps: list, final_answer: object) -> dict:
    """정답 원문이 섞이지 않도록 출처 필드를 제한한다. 0과 False는 유효하다."""
    fields = {"payload_hash", "problem_type", "answer_type", "generator_version"}
    require(isinstance(source, dict) and set(source) == fields and all(map(text, source.values()))
            and re.fullmatch("[0-9a-f]{64}", source["payload_hash"]), "BAD_SOURCE")
    require(isinstance(steps, list) and steps, "EMPTY_STEPS")
    checked = []
    for i, item in enumerate(steps, 1):
        require(isinstance(item, dict) and set(item) == {"number","action","before","after","refs"},
                "BAD_STEP")
        require(item["number"] == i, "STEP_GAP")
        checked.append(make_step(**item))
    answer = as_data(final_answer)
    require(answer is not None and (not isinstance(answer, str) or text(answer)), "MISSING_ANSWER")
    return dict(schema_version=VERSION, source=as_data(source), steps=checked,
                final_answer=answer, publishable=False)


def make_verdict(draft: dict, checks: list, version: str) -> dict:
    """검사 결과를 집계한다. 실제 검사를 실행하거나 공개를 승인하지 않는다."""
    require(isinstance(draft, dict) and draft.get("publishable") is False
            and draft.get("schema_version") == VERSION and text(version), "BAD_DRAFT")
    rebuilt = make_draft(draft.get("source"), draft.get("steps"), draft.get("final_answer"))
    require(digest(rebuilt) == digest(draft), "BAD_DRAFT")
    require(isinstance(checks, list), "BAD_CHECKS")
    names, states = set(), set()
    for check in checks:
        require(isinstance(check, dict) and set(check) == {"name","status","code","step_number"}
                and text(check["name"]) and text(check["code"])
                and text(check["status"]) and check["status"] in STATES, "BAD_CHECK")
        i = check["step_number"]
        require(i is None or type(i) is int and 1 <= i <= len(draft["steps"]), "BAD_STEP_NUMBER")
        names.add(check["name"])
        states.add(check["status"])
    status = "unsupported"
    if "failed" in states:
        status = "failed"
    elif REQUIRED <= names and states == {"passed"}:
        status = "passed"
    return dict(draft_hash=digest(draft), validator_version=version, status=status, checks=as_data(checks))


def require_passed(draft, verdict):
    """변경된 초안, 누락된 검사 또는 통과 상태만 고친 결과를 거부한다."""
    require(isinstance(verdict, dict), "BAD_VERDICT")
    current = make_verdict(draft, verdict.get("checks"), verdict.get("validator_version"))
    require(current["status"] == "passed" and current == verdict, "UNVERIFIED_DRAFT")
