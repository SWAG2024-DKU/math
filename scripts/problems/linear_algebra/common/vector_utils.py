"""벡터 묶음은 열을 기준으로 해석한다. 기저는 열벡터의 목록으로 반환한다."""
from .matrix_utils import to_matrix, is_zero_matrix, augment_matrix
from .row_operations import calculate_rank


def to_column_vector(vector):
    """행벡터와 열벡터를 모두 열벡터로 통일한다."""
    v = to_matrix(vector)
    if min(v.shape)!=1:
        raise ValueError("VECTOR_REQUIRED")
    return v if v.cols==1 else v.T


def is_zero_vector(vector):
    """모든 좌표가 0인지 확인한다."""
    return is_zero_matrix(to_column_vector(vector))


def is_linearly_independent(matrix):
    """주어진 열들이 일차독립인지 확인한다."""
    m = to_matrix(matrix)
    return calculate_rank(m)==m.cols


def get_column_space_basis(matrix):
    """피벗 번호에 대응하는 원래 열을 선택한다."""
    return to_matrix(matrix).columnspace()


def get_row_space_basis(matrix):
    """행공간 기저의 각 행을 열벡터로 바꿔 반환한다."""
    return to_matrix(matrix).T.columnspace()


def get_null_space_basis(matrix):
    """Ax=0의 해공간 기저를 반환한다. 자명해뿐이면 빈 목록이다."""
    return to_matrix(matrix).nullspace()


def get_left_null_space_basis(matrix):
    """전치행렬의 영공간을 구한다. 복소 직교여공간은 A.H를 사용한다."""
    return to_matrix(matrix).T.nullspace()


def is_in_span(matrix, vector):
    """열을 추가해도 계수가 같으면 기존 열로 표현할 수 있다."""
    return calculate_rank(matrix)==calculate_rank(augment_matrix(matrix,to_column_vector(vector)))


def get_basis_dimension(matrix):
    """종속인 열이 있어도 생성공간의 실제 차원을 돌려준다."""
    return calculate_rank(matrix)
