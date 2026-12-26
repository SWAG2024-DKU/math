"""수치 정사각행렬 전용이다. 중복도와 고유공간을 구분한다."""
import sympy as sp
from .matrix_utils import to_matrix
from .expression_utils import to_exact_number


def _square(matrix):
    m = to_matrix(matrix)
    if not m.is_square:
        raise ValueError("SQUARE_REQUIRED")
    return m


def characteristic_polynomial(matrix):
    """det(λI−A) 규약의 SymPy 다항식 표현을 반환한다."""
    return _square(matrix).charpoly("lambda").as_expr()


def get_eigenvalues(matrix):
    """고유값을 키로, 대수적 중복도를 값으로 갖는 사전을 구한다."""
    return _square(matrix).eigenvals()


def get_eigenspace(matrix, eigenvalue):
    """고유공간의 기저 목록을 구한다. 고유값이 아니면 빈 목록이다."""
    m = _square(matrix)
    return (m-to_exact_number(eigenvalue)*sp.eye(m.rows)).nullspace()


def get_algebraic_multiplicity(matrix, eigenvalue):
    """특성다항식의 근의 중복도를 구한다."""
    x = to_exact_number(eigenvalue)
    return sum(n for y,n in get_eigenvalues(matrix).items() if sp.simplify(x-y)==0)


def get_geometric_multiplicity(matrix, eigenvalue):
    """대응하는 고유공간의 차원을 반환한다."""
    return len(get_eigenspace(matrix,eigenvalue))


def sort_eigenpairs(pairs, descending=False):
    """(실수 고유값, 대응 자료) 쌍을 값 순서로 안정 정렬한다."""
    def key(pair):
        x = to_exact_number(pair[0])
        if x.is_real is not True:
            raise ValueError("REAL_ORDER_REQUIRED")
        return x
    return sorted(pairs,key=key,reverse=descending)
