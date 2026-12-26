"""독립 개발 전용 데이터. 운영 모듈에서는 이 파일을 import하지 않는다."""
from copy import deepcopy
from unittest.mock import Mock

from app.schemas.generated_explanation import REQUIRED, make_verdict
from scripts.problems.common.catalog_audit import read
from scripts.problems.linear_algebra.explanation_input import match_evidence, resolve_context
from .samples import FIX


def review_case(status="passed"):
    """행렬곱 한 건을 이용해 Part 6과 7의 호출 경계를 시험한다. 판정은 테스트용 가정이다."""
    if status not in ("passed","failed","unsupported"):
        raise ValueError("BAD_SAMPLE_STATUS")
    batch = read(FIX / "review_case.json")
    problem = batch["problems"][0]
    evidence = match_evidence(problem,batch)
    context = resolve_context(problem,evidence,batch)
    draft = read(FIX / "matrix_example.json")["draft"]
    if evidence["payload_hash"] != draft["source"]["payload_hash"]:
        raise ValueError("FIXTURE_MISMATCH")
    # 최종 정답은 유지한 채 중간 결과만 변조하여 단계 검사를 시험한다.
    if status=="failed":
        draft["steps"][0]["after"]["C"][0][0] += 1
    if status=="unsupported":
        draft["steps"][0]["action"] = "unknown_test_operation"
    checks = [dict(name=name, status="passed", code="OK", step_number=None)
              for name in sorted(REQUIRED)]
    for check in checks:
        if check["name"]=="steps" and status!="passed":
            check.update(status=status,code="WRONG_RESULT" if status=="failed" else "UNKNOWN_ACTION",
                         step_number=1)
    verdict = make_verdict(draft,checks,"fixture-only")
    return dict(problem=problem, batch=batch, evidence=evidence, context=context,
                draft=draft, verdict=verdict)


def team_doubles(status="passed"):
    """Part 7 단위 테스트에서 주입할 함수 세 개와 사례를 반환한다."""
    case = review_case(status)
    result = {k:case["draft"][k] for k in ("steps","final_answer")}
    return case, dict(
        solver=Mock(return_value=deepcopy(result)),
        source_check=Mock(return_value=dict(name="source",status="passed",code="OK",step_number=None)),
        validator=Mock(side_effect=lambda problem,draft,context,evidence:
                       make_verdict(draft,case["verdict"]["checks"],"fixture-only")))
