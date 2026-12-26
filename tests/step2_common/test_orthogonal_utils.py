import unittest
import sympy as sp
from scripts.problems.linear_algebra.common.orthogonal_utils import (
    complex_inner_product,
    inner_product,
    vector_norm,
    normalize_vector,
    is_orthogonal,
    is_orthonormal,
    project_vector,
    gram_schmidt
)


class TestCommon(unittest.TestCase):
    def test_complex_inner_product(self):
        """uᴴv를 계산한다."""
        self.assertTrue(complex_inner_product(["I"],[1]) == -sp.I)

    def test_inner_product(self):
        """실수 벡터의 표준 내적을 계산한다."""
        self.assertTrue(inner_product([1,2],[2,3]) == 8)

    def test_vector_norm(self):
        """유클리드 노름을 정확한 근호 형태로 계산한다."""
        self.assertTrue(vector_norm([3,4]) == 5)

    def test_normalize_vector(self):
        """영벡터 정규화를 거부한다."""
        self.assertTrue(normalize_vector([0,2]) == sp.Matrix([0,1]))

    def test_is_orthogonal(self):
        """두 벡터의 내적이 0인지 확인한다."""
        self.assertTrue(is_orthogonal([1,1],[1,-1]))

    def test_is_orthonormal(self):
        """열벡터들의 그람 행렬이 단위행렬인지 확인한다."""
        self.assertTrue(is_orthonormal(sp.eye(2)))

    def test_project_vector(self):
        """vector를 0이 아닌 벡터 onto 방향으로 정사영한다."""
        self.assertTrue(project_vector([2,3],[1,0]) == sp.Matrix([2,0]))

    def test_gram_schmidt(self):
        """독립인 열을 순서대로 직교화한 행렬을 반환한다. 종속 열은 거부한다."""
        self.assertTrue(gram_schmidt([[1,1],[0,1]]) == sp.eye(2))

