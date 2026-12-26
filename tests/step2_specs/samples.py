"""Part 2~5 개발용. 정답 파일을 열지 않고 실제 입력 자료형을 복원한다."""
from pathlib import Path
from scripts.problems.common.catalog_audit import read
from scripts.problems.linear_algebra.explanation_input import decode_parameters

FIX = Path(__file__).parent / "fixtures/contract_v01"


def solver_sample(kind):
    """유형별 대표 1건을 반환한다. 원본 검증 이력을 대체하지 않는다."""
    row = read(FIX / "solver_inputs.json")[kind]
    spec = read(FIX / "input_specs.json")[kind]
    return decode_parameters(dict(parameters=row["inputs"], template_snapshot=spec)), row["knowledge"]
