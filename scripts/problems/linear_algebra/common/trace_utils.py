"""단계 번호와 JSON 변환은 Part 1의 make_step에 위임한다."""
from app.schemas.generated_explanation import make_step


def append_step(steps, action, before, after, refs=()):
    """목록 끝에 새 단계를 추가하고 그 단계 사본을 반환한다."""
    step = make_step(len(steps)+1, action, before, after, list(refs))
    steps.append(step)
    return step


def record_matrix_operation(steps, action, inputs, outputs, refs=()):
    """행렬 계산 전후의 이름 있는 값들을 기록한다."""
    return append_step(steps, action, inputs, outputs, refs)


def record_row_operation(steps, operation, before, after, refs=()):
    """행 연산을 재현할 수 있도록 인덱스와 배수를 함께 저장한다."""
    return append_step(steps, operation["action"], {"matrix":before,"op":operation},
                       {"matrix":after}, refs)


def record_formula_application(steps, inputs, outputs, refs):
    """공식 사용 단계는 최소 한 쌍의 실제 KB 참조를 요구한다."""
    if not refs:
        raise ValueError("MISSING_FORMULA")
    return append_step(steps,"formula",inputs,outputs,refs)


def record_substitution(steps, expression, values, result, refs=()):
    """대입 전 식과 변수별 값을 보존한다."""
    return append_step(steps,"substitute",{"expression":expression,"values":values},
                       {"result":result},refs)


def renumber_steps(steps):
    """부분 풀이를 합칠 때 입력을 바꾸지 않고 연속 번호를 부여한다."""
    return [make_step(i,x["action"],x["before"],x["after"],x["refs"])
            for i,x in enumerate(steps,1)]


def merge_steps(*groups):
    """여러 풀이 목록을 인자 순서대로 병합한 새 목록을 반환한다."""
    return renumber_steps(step for group in groups for step in group)
