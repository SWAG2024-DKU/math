import unittest
import sympy as sp
from scripts.problems.linear_algebra.common.spectral_utils import (
    characteristic_polynomial,
    get_eigenvalues,
    get_eigenspace,
    get_algebraic_multiplicity,
    get_geometric_multiplicity,
    sort_eigenpairs
)


class TestCommon(unittest.TestCase):
    def test_characteristic_polynomial(self):
        """det(λI−A) 규약의 SymPy 다항식 표현을 반환한다."""
        self.assertTrue(characteristic_polynomial([[2]]) == sp.Symbol("lambda")-2)

    def test_get_eigenvalues(self):
        """고유값을 키로, 대수적 중복도를 값으로 갖는 사전을 구한다."""
        self.assertTrue(get_eigenvalues([[1,1],[0,1]]) == {1:2})

    def test_get_eigenspace(self):
        """고유공간의 기저 목록을 구한다. 고유값이 아니면 빈 목록이다."""
        self.assertTrue(get_eigenspace([[1,1],[0,1]],1) == [sp.Matrix([1,0])])

    def test_get_algebraic_multiplicity(self):
        """특성다항식의 근의 중복도를 구한다."""
        self.assertTrue(get_algebraic_multiplicity([[1,1],[0,1]],1) == 2)

    def test_get_geometric_multiplicity(self):
        """대응하는 고유공간의 차원을 반환한다."""
        self.assertTrue(get_geometric_multiplicity([[1,1],[0,1]],1) == 1)

    def test_sort_eigenpairs(self):
        """(실수 고유값, 대응 자료) 쌍을 값 순서로 안정 정렬한다."""
        self.assertTrue(sort_eigenpairs([(1,"a"),(3,"b")],True)[0] == (3,"b"))

