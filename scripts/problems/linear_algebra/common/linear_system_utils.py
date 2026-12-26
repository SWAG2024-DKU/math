"""단일 우변을 가진 Ax=b를 정확하게 분류하고 해의 구성 요소를 제공한다."""
import sympy as sp
from .matrix_utils import to_matrix, augment_matrix
from .vector_utils import to_column_vector, get_null_space_basis


def split_augmented_matrix(augmented):
    """마지막 열을 우변으로 분리한다."""
    m = to_matrix(augmented)
    if m.cols<2:
        raise ValueError("NO_COEFFICIENTS")
    return m[:,:-1],m[:,-1]


def check_consistency(A,b):
    """상수항 열에 피벗이 없는지 확인한다."""
    return classify_solution(A,b)!="none"


def classify_solution(A,b):
    """unique, infinite, none 중 하나를 반환한다."""
    m = to_matrix(A)
    pivots = augment_matrix(m,to_column_vector(b)).rref()[1]
    if m.cols in pivots:
        return "none"
    return "unique" if len(pivots)==m.cols else "infinite"


def solve_linear_system(A,b):
    """해의 종류·특수해·동차 기저·자유 열을 반환한다. 모순이면 특수해는 None이다."""
    m = to_matrix(A)
    red,pivots = augment_matrix(m,to_column_vector(b)).rref()
    free = sorted(set(range(m.cols))-set(pivots))
    if m.cols in pivots:
        return dict(kind="none",particular=None,basis=[],free_columns=free)
    x = sp.zeros(m.cols,1)
    for i,col in enumerate(pivots):
        x[col] = red[i,-1]
    return dict(kind="infinite" if free else "unique", particular=x,
                basis=find_homogeneous_basis(m),free_columns=free)


def find_particular_solution(A,b):
    """자유변수를 모두 0으로 둔 특수해를 반환한다."""
    return solve_linear_system(A,b)["particular"]


def find_homogeneous_basis(A):
    """계수행렬의 영공간 기저를 구한다."""
    return get_null_space_basis(A)


def build_parametric_solution(A,b):
    """특수해에 각 기저의 매개변수 배를 더한다. 모순이면 None이다."""
    result = solve_linear_system(A,b)
    x = result["particular"]
    for i,v in enumerate(result["basis"]):
        x = x + sp.Symbol(f"tau{i}")*v
    return x
