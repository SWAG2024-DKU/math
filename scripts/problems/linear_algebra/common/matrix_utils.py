"""행과 열 번호는 0부터 시작한다. 원본을 변경하지 않는다."""
import sympy as sp
from .expression_utils import to_exact_number


def to_matrix(value):
    """수치 행렬 사본을 만든다. 1차원 목록은 열벡터로 읽는다."""
    if isinstance(value, sp.MatrixBase):
        if not value.rows or not value.cols:
            raise ValueError("EMPTY_MATRIX")
        return sp.Matrix(value.rows, value.cols, [to_exact_number(x) for x in value])
    if not isinstance(value, (tuple, list)) or not value:
        raise ValueError("EMPTY_MATRIX")
    rows = value if isinstance(value[0], (tuple,list)) else [[x] for x in value]
    if not all(isinstance(r,(tuple,list)) and r and len(r)==len(rows[0]) for r in rows):
        raise ValueError("RAGGED_MATRIX")
    return sp.Matrix([[to_exact_number(x) for x in row] for row in rows])


def get_matrix_shape(matrix):
    """행 수와 열 수를 순서대로 반환한다."""
    return to_matrix(matrix).shape


def is_square_matrix(matrix):
    """정사각행렬인지 판정한다."""
    return to_matrix(matrix).is_square


def is_zero_matrix(matrix):
    """모든 성분이 0인지 확인한다."""
    return all(sp.simplify(x)==0 for x in to_matrix(matrix))


def is_symmetric_matrix(matrix):
    """켤레를 취하지 않는 전치 대칭성을 판정한다."""
    m = to_matrix(matrix)
    return m.is_square and m.is_symmetric()


def validate_dimensions(left, right, operation="multiply"):
    """multiply, add, subtract, augment 중 하나의 연산이 가능한지 확인한다."""
    a,b = to_matrix(left),to_matrix(right)
    valid = {"multiply":a.cols==b.rows, "add":a.shape==b.shape,
             "subtract":a.shape==b.shape, "augment":a.rows==b.rows}
    if not valid.get(operation):
        raise ValueError("BAD_DIMENSIONS_OR_OPERATION")
    return True


def augment_matrix(left, right):
    """행 수가 같은 두 행렬을 가로로 연결한다."""
    validate_dimensions(left, right, "augment")
    return to_matrix(left).row_join(to_matrix(right))


def _index(index, size):
    if not isinstance(index, (int,sp.Integer)) or isinstance(index,bool) or not 0 <= index < size:
        raise ValueError("BAD_INDEX")
    return int(index)


def extract_column(matrix, col):
    """열 하나를 열벡터로 추출한다."""
    m = to_matrix(matrix)
    return m.col(_index(col,m.cols))


def extract_row(matrix, row):
    """행 하나를 행벡터로 추출한다."""
    m = to_matrix(matrix)
    return m.row(_index(row,m.rows))
