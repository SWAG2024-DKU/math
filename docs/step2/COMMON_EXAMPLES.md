# 공통 계산 및 독립 개발 예시

공통 패키지의 Python 코드는 Part 1에서 관리한다. 각 예시는 프로젝트 루트에서 실행한다. 계산을 호출한 뒤 어떤 규칙을 적용했고 어떤 중간 결과가 나왔는지 해설에 남긴다. 정답에 바로 대입하는 해설은 피한다.

## 1. REF와 행렬식 보정

```python
from scripts.problems.linear_algebra.common.row_operations import eliminate_with_trace
out = eliminate_with_trace([[0, 2], [1, 3]])
assert out["pivots"] == [0, 1]
assert out["det_factor"] == -1
assert out["matrix"].det() / out["det_factor"] == -2
assert out["steps"][0]["action"] == "row_swap"
```

변환 후 행렬식 = 변환 전 행렬식 × det_factor다. 교환은 −1, 배수 연산은 해당 배수, 행 덧셈은 1이다. 비정사각행렬에서도 연산 배율을 기록하며 행렬식 계산은 정사각행렬에서만 한다. 이미 소거가 끝난 입력은 steps가 빈 목록이다. 해설을 작성할 때는 변화가 필요 없는 이유를 별도 단계로 남긴다.

## 2. 자유변수와 특수해

```python
from scripts.problems.linear_algebra.common.linear_system_utils import solve_linear_system
s = solve_linear_system([[1, 2], [2, 4]], [3, 6])
assert s["kind"] == "infinite"
assert s["free_columns"] == [1]
assert s["particular"].tolist() == [[3], [0]]
assert s["basis"][0].tolist() == [[-2], [1]]
```

해는 (3, 0) + t(−2, 1)이다. 우변을 [3, 7]로 바꾸면 none, particular=None이다. 우변이 하나인 문제만 받으며, 자유변수는 계수행렬 기준으로 읽는다.

## 3. 기저, 직교화, 고유공간

```python
from scripts.problems.linear_algebra.common.vector_utils import get_column_space_basis
from scripts.problems.linear_algebra.common.orthogonal_utils import gram_schmidt, is_orthonormal
from scripts.problems.linear_algebra.common.spectral_utils import get_eigenspace
assert get_column_space_basis([[1,2],[1,2]])[0].tolist() == [[1],[1]]
assert is_orthonormal(gram_schmidt([[1,1],[1,0]]))
assert len(get_eigenspace([[1,1],[0,1]],1)) == 1
```

복소 내적은 uᴴv를 쓴다. 종속 열은 DEPENDENT_COLUMNS로 거부한다. 직교화 함수가 제공하는 값은 계산용이다. 단계별 설명에는 각 투영과 잔차를 기록한다. 고유값 정렬은 실수에만 적용하며 동률의 기존 순서를 유지한다.

## 4. 풀이 단계와 데이터 변환

```python
from scripts.problems.linear_algebra.common.trace_utils import merge_steps
from scripts.problems.linear_algebra.common.row_operations import apply_row_operation
from app.schemas.generated_explanation import as_data
op = dict(action="row_add", target=1, source=0, factor=-2)
one = apply_row_operation([[1,2],[2,5]], op)
steps = merge_steps([one["step"]])
assert steps[0]["after"]["matrix"] == [[1,2],[0,1]]
assert as_data(one["matrix"]) == steps[0]["after"]["matrix"]
```

row_swap은 target과 source, row_scale은 target과 factor, row_add는 세 값이 모두 필요하다. refs는 concept_id와 formula_id만 가진 사전 목록이다. 실제 KB에 없는 참조는 만들지 않는다. 공통 행 연산은 refs를 비워 반환하므로 담당자가 근거를 확인해 연결한다.

## 5. 테스트에서만 사용할 입력

아래 코드는 tests/test_step2_part번호.py에서 사용한다. unittest discover -s tests로 실행하면 step2_specs를 불러올 수 있다.

```python
from step2_specs.samples import solver_sample
from step2_specs.team_samples import review_case, team_doubles
inputs, knowledge = solver_sample("matrix_multiplication")
assert "expected_answer" not in inputs
assert review_case("failed")["draft"]["steps"][0]["after"]["C"][0][0] == 4
case, ports = team_doubles("unsupported")
assert case["verdict"]["status"] == "unsupported"
```

모의 검증기는 미리 지정한 판정 경로만 시험하며 실제 정답을 판별하지 않는다. review_case.json은 한 문항과 검증 근거만 담은 테스트 자료다. 전체 배치 대신 load_batch에 넘길 수 없다. 실제 서비스와 배치 검증에서는 테스트 모듈을 호출하지 않는다.
