import unittest
import sympy as sp
from scripts.problems.linear_algebra.common.matrix_utils import (
    to_matrix,
    get_matrix_shape,
    is_square_matrix,
    is_zero_matrix,
    is_symmetric_matrix,
    validate_dimensions,
    augment_matrix,
    extract_column,
    extract_row
)


class TestCommon(unittest.TestCase):
    def test_to_matrix(self):
        """수치 행렬 사본을 만든다. 1차원 목록은 열벡터로 읽는다."""
        self.assertTrue(to_matrix([[1,"1/2"]]) == sp.Matrix([[1,sp.Rational(1,2)]]))

    def test_get_matrix_shape(self):
        """행 수와 열 수를 순서대로 반환한다."""
        self.assertTrue(get_matrix_shape([[1,2]]) == (1,2))

    def test_is_square_matrix(self):
        """정사각행렬인지 판정한다."""
        self.assertTrue(is_square_matrix([[1]]) is True)

    def test_is_zero_matrix(self):
        """모든 성분이 0인지 확인한다."""
        self.assertTrue(is_zero_matrix([[0,0]]))

    def test_is_symmetric_matrix(self):
        """켤레를 취하지 않는 전치 대칭성을 판정한다."""
        self.assertTrue(is_symmetric_matrix([[1,2],[2,1]]))

    def test_validate_dimensions(self):
        """multiply, add, subtract, augment 중 하나의 연산이 가능한지 확인한다."""
        self.assertTrue(validate_dimensions([[1,2]],[[1],[2]]))

    def test_augment_matrix(self):
        """행 수가 같은 두 행렬을 가로로 연결한다."""
        self.assertTrue(augment_matrix([[2]], [3]) == sp.Matrix([[2,3]]))

    def test_extract_column(self):
        """열 하나를 열벡터로 추출한다."""
        self.assertTrue(extract_column([[1,2]],1) == sp.Matrix([2]))

    def test_extract_row(self):
        """행 하나를 행벡터로 추출한다."""
        self.assertTrue(extract_row([[1],[2]],1) == sp.Matrix([2]))

