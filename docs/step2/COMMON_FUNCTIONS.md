# 공통 함수 61개 사용 설명서

공통 경로는 `scripts.problems.linear_algebra.common`이다. 각 모듈 이름을 붙여 필요한 함수만 가져온다. Python 0번 인덱스를 사용하며 화면에 보여줄 때 1을 더한다. 수치 행렬은 SymPy Matrix, 벡터 묶음은 열 단위로 처리한다. 숫자로 확정된 입력이 기본이며 자유 기호가 들어간 행렬은 지원하지 않는다. 정확한 분수는 문자열 또는 Rational로 전달한다.

연산에 실패하면 예외를 숨기지 말고 입력, 단계 번호, 실패 이유를 확인한다. 공통 모듈은 DB를 사용하지 않는다. 기저 목록이 비어도 오류가 아닐 수 있다. 행렬·벡터 함수들은 원본을 변경하지 않는다. trace_utils의 기록 함수만 전달받은 steps에 추가한다.

예시에서는 `import sympy as sp`를 사용한다. step은 `dict(number=5, action="copy", before={"x":1}, after={"x":1}, refs=[])`이다. 예시 판정식은 모두 True가 기준이다.

## expression_utils.py

`from scripts.problems.linear_algebra.common.expression_utils import to_exact_number`

### `to_exact_number(value)`

유한한 수를 복원한다. 소수 입력은 십진 유리수로 간주한다.

예시 판정식  `to_exact_number("2/3") == sp.Rational(2,3)`

### `simplify_expression(value)`

이미 만든 SymPy 식이나 행렬의 원소를 간소화한다.

예시 판정식  `simplify_expression("sqrt(8)") == 2*sp.sqrt(2)`

### `to_latex(value)`

수식 본문만 반환한다. Markdown 구분자는 출력 담당자가 붙인다.

예시 판정식  `to_latex("1/2").endswith("frac{1}{2}")`

### `matrix_to_latex(matrix)`

행렬의 행과 열을 보존하여 LaTeX로 변환한다.

예시 판정식  `matrix_to_latex([[1,2]]).find("matrix") >= 0`

### `vector_to_latex(vector)`

벡터를 세로로 표시한다.

예시 판정식  `vector_to_latex([1,2]).find("matrix") >= 0`

### `format_fraction(value)`

정수 또는 부호를 분자에 둔 기약분수 문자열을 만든다.

예시 판정식  `format_fraction("4/6") == "2/3"`

## linear_system_utils.py

`from scripts.problems.linear_algebra.common.linear_system_utils import split_augmented_matrix`

### `split_augmented_matrix(augmented)`

마지막 열을 우변으로 분리한다.

예시 판정식  `split_augmented_matrix([[1,2]]) == (sp.Matrix([1]),sp.Matrix([2]))`

### `check_consistency(A, b)`

상수항 열에 피벗이 없는지 확인한다.

예시 판정식  `check_consistency([[0]],[1]) == False`

### `classify_solution(A, b)`

unique, infinite, none 중 하나를 반환한다.

예시 판정식  `classify_solution([[1,1]],[2]) == "infinite"`

### `solve_linear_system(A, b)`

해의 종류·특수해·동차 기저·자유 열을 반환한다. 모순이면 특수해는 None이다.

예시 판정식  `solve_linear_system([[2]],[1])["particular"] == sp.Matrix([sp.Rational(1,2)])`

### `find_particular_solution(A, b)`

자유변수를 모두 0으로 둔 특수해를 반환한다.

예시 판정식  `find_particular_solution([[0]],[1]) is None`

### `find_homogeneous_basis(A)`

계수행렬의 영공간 기저를 구한다.

예시 판정식  `find_homogeneous_basis([[1,2]]) == [sp.Matrix([-2,1])]`

### `build_parametric_solution(A, b)`

특수해에 각 기저의 매개변수 배를 더한다. 모순이면 None이다.

예시 판정식  `build_parametric_solution([[1,1]],[2]) == sp.Matrix([2-sp.Symbol("tau0"),sp.Symbol("tau0")])`

## matrix_utils.py

`from scripts.problems.linear_algebra.common.matrix_utils import to_matrix`

### `to_matrix(value)`

수치 행렬 사본을 만든다. 1차원 목록은 열벡터로 읽는다.

예시 판정식  `to_matrix([[1,"1/2"]]) == sp.Matrix([[1,sp.Rational(1,2)]])`

### `get_matrix_shape(matrix)`

행 수와 열 수를 순서대로 반환한다.

예시 판정식  `get_matrix_shape([[1,2]]) == (1,2)`

### `is_square_matrix(matrix)`

정사각행렬인지 판정한다.

예시 판정식  `is_square_matrix([[1]]) is True`

### `is_zero_matrix(matrix)`

모든 성분이 0인지 확인한다.

예시 판정식  `is_zero_matrix([[0,0]])`

### `is_symmetric_matrix(matrix)`

켤레를 취하지 않는 전치 대칭성을 판정한다.

예시 판정식  `is_symmetric_matrix([[1,2],[2,1]])`

### `validate_dimensions(left, right, operation='multiply')`

multiply, add, subtract, augment 중 하나의 연산이 가능한지 확인한다.

예시 판정식  `validate_dimensions([[1,2]],[[1],[2]])`

### `augment_matrix(left, right)`

행 수가 같은 두 행렬을 가로로 연결한다.

예시 판정식  `augment_matrix([[2]], [3]) == sp.Matrix([[2,3]])`

### `extract_column(matrix, col)`

열 하나를 열벡터로 추출한다.

예시 판정식  `extract_column([[1,2]],1) == sp.Matrix([2])`

### `extract_row(matrix, row)`

행 하나를 행벡터로 추출한다.

예시 판정식  `extract_row([[1],[2]],1) == sp.Matrix([2])`

## orthogonal_utils.py

`from scripts.problems.linear_algebra.common.orthogonal_utils import complex_inner_product`

### `complex_inner_product(u, v)`

uᴴv를 계산한다.

예시 판정식  `complex_inner_product(["I"],[1]) == -sp.I`

### `inner_product(u, v)`

실수 벡터의 표준 내적을 계산한다.

예시 판정식  `inner_product([1,2],[2,3]) == 8`

### `vector_norm(vector)`

유클리드 노름을 정확한 근호 형태로 계산한다.

예시 판정식  `vector_norm([3,4]) == 5`

### `normalize_vector(vector)`

영벡터 정규화를 거부한다.

예시 판정식  `normalize_vector([0,2]) == sp.Matrix([0,1])`

### `is_orthogonal(u, v)`

두 벡터의 내적이 0인지 확인한다.

예시 판정식  `is_orthogonal([1,1],[1,-1])`

### `is_orthonormal(matrix)`

열벡터들의 그람 행렬이 단위행렬인지 확인한다.

예시 판정식  `is_orthonormal(sp.eye(2))`

### `project_vector(vector, onto)`

vector를 0이 아닌 벡터 onto 방향으로 정사영한다.

예시 판정식  `project_vector([2,3],[1,0]) == sp.Matrix([2,0])`

### `gram_schmidt(matrix, normalize=True)`

독립인 열을 순서대로 직교화한 행렬을 반환한다. 종속 열은 거부한다.

예시 판정식  `gram_schmidt([[1,1],[0,1]]) == sp.eye(2)`

## row_operations.py

`from scripts.problems.linear_algebra.common.row_operations import select_pivot`

### `select_pivot(matrix, row, col)`

현재 행부터 아래로 탐색한다. 피벗이 없으면 row는 None이다.

예시 판정식  `select_pivot([[0],[2]],0,0)["swap"]`

### `swap_rows(matrix, first, second)`

서로 다른 두 행을 교환한 사본을 반환한다.

예시 판정식  `swap_rows([[1],[2]],0,1) == sp.Matrix([2,1])`

### `scale_row(matrix, row, factor)`

지정한 한 행에 0이 아닌 수를 곱한다.

예시 판정식  `scale_row([[1,2]],0,"1/2") == sp.Matrix([[sp.Rational(1,2),1]])`

### `add_scaled_row(matrix, target, source, factor)`

target 행에 source 행의 factor배를 더한다.

예시 판정식  `add_scaled_row([[1],[2]],1,0,-2) == sp.Matrix([1,0])`

### `apply_row_operation(matrix, operation)`

row_swap, row_scale, row_add를 수행하고 한 단계와 행렬식 배율을 반환한다.

예시 판정식  `apply_row_operation([[1],[2]],dict(action="row_swap",target=1,source=0))["det_factor"] == -1`

### `eliminate_with_trace(matrix, reduced=False)`

REF에서는 피벗을 유지한다. RREF에서는 피벗을 1로 만들고 위아래를 모두 소거한다.

예시 판정식  `eliminate_with_trace([[0,2],[1,3]],True)["matrix"] == sp.eye(2)`

### `get_pivot_columns(matrix)`

계수행렬에서 피벗 열 번호 목록을 구한다.

예시 판정식  `get_pivot_columns([[0,2,3]]) == [1]`

### `get_free_columns(matrix)`

상수항을 제외한 계수행렬을 받아 자유 열 번호를 구한다.

예시 판정식  `get_free_columns([[0,2,3]]) == [0,2]`

### `calculate_rank(matrix)`

피벗 개수로 계수를 구한다.

예시 판정식  `calculate_rank([[1,2],[2,4]]) == 1`

## spectral_utils.py

`from scripts.problems.linear_algebra.common.spectral_utils import characteristic_polynomial`

### `characteristic_polynomial(matrix)`

det(λI−A) 규약의 SymPy 다항식 표현을 반환한다.

예시 판정식  `characteristic_polynomial([[2]]) == sp.Symbol("lambda")-2`

### `get_eigenvalues(matrix)`

고유값을 키로, 대수적 중복도를 값으로 갖는 사전을 구한다.

예시 판정식  `get_eigenvalues([[1,1],[0,1]]) == {1:2}`

### `get_eigenspace(matrix, eigenvalue)`

고유공간의 기저 목록을 구한다. 고유값이 아니면 빈 목록이다.

예시 판정식  `get_eigenspace([[1,1],[0,1]],1) == [sp.Matrix([1,0])]`

### `get_algebraic_multiplicity(matrix, eigenvalue)`

특성다항식의 근의 중복도를 구한다.

예시 판정식  `get_algebraic_multiplicity([[1,1],[0,1]],1) == 2`

### `get_geometric_multiplicity(matrix, eigenvalue)`

대응하는 고유공간의 차원을 반환한다.

예시 판정식  `get_geometric_multiplicity([[1,1],[0,1]],1) == 1`

### `sort_eigenpairs(pairs, descending=False)`

(실수 고유값, 대응 자료) 쌍을 값 순서로 안정 정렬한다.

예시 판정식  `sort_eigenpairs([(1,"a"),(3,"b")],True)[0] == (3,"b")`

## trace_utils.py

`from scripts.problems.linear_algebra.common.trace_utils import append_step`

### `append_step(steps, action, before, after, refs=())`

목록 끝에 새 단계를 추가하고 그 단계 사본을 반환한다.

예시 판정식  `append_step([], "copy", {"x":1},{"x":1})["number"] == 1`

### `record_matrix_operation(steps, action, inputs, outputs, refs=())`

행렬 계산 전후의 이름 있는 값들을 기록한다.

예시 판정식  `record_matrix_operation([], "add", {"A":sp.eye(1)},{"C":sp.eye(1)})["after"]["C"] == [[1]]`

### `record_row_operation(steps, operation, before, after, refs=())`

행 연산을 재현할 수 있도록 인덱스와 배수를 함께 저장한다.

예시 판정식  `record_row_operation([],dict(action="row_swap",target=0,source=1),[[1],[2]],[[2],[1]])["before"]["op"]["source"] == 1`

### `record_formula_application(steps, inputs, outputs, refs)`

공식 사용 단계는 최소 한 쌍의 실제 KB 참조를 요구한다.

예시 판정식  `record_formula_application([],{"x":2},{"y":4},[{"concept_id":"demo","formula_id":"square"}])["action"] == "formula"`

### `record_substitution(steps, expression, values, result, refs=())`

대입 전 식과 변수별 값을 보존한다.

예시 판정식  `record_substitution([],sp.Symbol("x"),{"x":2},2)["after"]["result"] == 2`

### `renumber_steps(steps)`

부분 풀이를 합칠 때 입력을 바꾸지 않고 연속 번호를 부여한다.

예시 판정식  `renumber_steps([step])[0]["number"] == 1`

### `merge_steps(*groups)`

여러 풀이 목록을 인자 순서대로 병합한 새 목록을 반환한다.

예시 판정식  `merge_steps([step],[step])[1]["number"] == 2`

## vector_utils.py

`from scripts.problems.linear_algebra.common.vector_utils import to_column_vector`

### `to_column_vector(vector)`

행벡터와 열벡터를 모두 열벡터로 통일한다.

예시 판정식  `to_column_vector([[1,2]]) == sp.Matrix([1,2])`

### `is_zero_vector(vector)`

모든 좌표가 0인지 확인한다.

예시 판정식  `is_zero_vector([0,0])`

### `is_linearly_independent(matrix)`

주어진 열들이 일차독립인지 확인한다.

예시 판정식  `is_linearly_independent([[1,2],[2,4]]) == False`

### `get_column_space_basis(matrix)`

피벗 번호에 대응하는 원래 열을 선택한다.

예시 판정식  `get_column_space_basis([[1,2],[3,6]]) == [sp.Matrix([1,3])]`

### `get_row_space_basis(matrix)`

행공간 기저의 각 행을 열벡터로 바꿔 반환한다.

예시 판정식  `get_row_space_basis([[1,2],[3,6]]) == [sp.Matrix([1,2])]`

### `get_null_space_basis(matrix)`

Ax=0의 해공간 기저를 반환한다. 자명해뿐이면 빈 목록이다.

예시 판정식  `get_null_space_basis([[2,1]]) == [sp.Matrix([sp.Rational(-1,2),1])]`

### `get_left_null_space_basis(matrix)`

전치행렬의 영공간을 구한다. 복소 직교여공간은 A.H를 사용한다.

예시 판정식  `get_left_null_space_basis([[1],[3]]) == [sp.Matrix([-3,1])]`

### `is_in_span(matrix, vector)`

열을 추가해도 계수가 같으면 기존 열로 표현할 수 있다.

예시 판정식  `is_in_span([[1],[2]],[2,4])`

### `get_basis_dimension(matrix)`

종속인 열이 있어도 생성공간의 실제 차원을 돌려준다.

예시 판정식  `get_basis_dimension([[1,2],[0,0]]) == 1`

