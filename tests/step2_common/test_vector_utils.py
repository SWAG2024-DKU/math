import unittest
import sympy as sp
from scripts.problems.linear_algebra.common.vector_utils import (
    to_column_vector,
    is_zero_vector,
    is_linearly_independent,
    get_column_space_basis,
    get_row_space_basis,
    get_null_space_basis,
    get_left_null_space_basis,
    is_in_span,
    get_basis_dimension
)


class TestCommon(unittest.TestCase):
    def test_to_column_vector(self):
        """행벡터와 열벡터를 모두 열벡터로 통일한다."""
        self.assertTrue(to_column_vector([[1,2]]) == sp.Matrix([1,2]))

    def test_is_zero_vector(self):
        """모든 좌표가 0인지 확인한다."""
        self.assertTrue(is_zero_vector([0,0]))

    def test_is_linearly_independent(self):
        """주어진 열들이 일차독립인지 확인한다."""
        self.assertTrue(is_linearly_independent([[1,2],[2,4]]) == False)

    def test_get_column_space_basis(self):
        """피벗 번호에 대응하는 원래 열을 선택한다."""
        self.assertTrue(get_column_space_basis([[1,2],[3,6]]) == [sp.Matrix([1,3])])

    def test_get_row_space_basis(self):
        """행공간 기저의 각 행을 열벡터로 바꿔 반환한다."""
        self.assertTrue(get_row_space_basis([[1,2],[3,6]]) == [sp.Matrix([1,2])])

    def test_get_null_space_basis(self):
        """Ax=0의 해공간 기저를 반환한다. 자명해뿐이면 빈 목록이다."""
        self.assertTrue(get_null_space_basis([[2,1]]) == [sp.Matrix([sp.Rational(-1,2),1])])

    def test_get_left_null_space_basis(self):
        """전치행렬의 영공간을 구한다. 복소 직교여공간은 A.H를 사용한다."""
        self.assertTrue(get_left_null_space_basis([[1],[3]]) == [sp.Matrix([-3,1])])

    def test_is_in_span(self):
        """열을 추가해도 계수가 같으면 기존 열로 표현할 수 있다."""
        self.assertTrue(is_in_span([[1],[2]],[2,4]))

    def test_get_basis_dimension(self):
        """종속인 열이 있어도 생성공간의 실제 차원을 돌려준다."""
        self.assertTrue(get_basis_dimension([[1,2],[0,0]]) == 1)

