import unittest
import sympy as sp
from scripts.problems.linear_algebra.common.linear_system_utils import (
    split_augmented_matrix,
    check_consistency,
    classify_solution,
    solve_linear_system,
    find_particular_solution,
    find_homogeneous_basis,
    build_parametric_solution
)


class TestCommon(unittest.TestCase):
    def test_split_augmented_matrix(self):
        """마지막 열을 우변으로 분리한다."""
        self.assertTrue(split_augmented_matrix([[1,2]]) == (sp.Matrix([1]),sp.Matrix([2])))

    def test_check_consistency(self):
        """상수항 열에 피벗이 없는지 확인한다."""
        self.assertTrue(check_consistency([[0]],[1]) == False)

    def test_classify_solution(self):
        """unique, infinite, none 중 하나를 반환한다."""
        self.assertTrue(classify_solution([[1,1]],[2]) == "infinite")

    def test_solve_linear_system(self):
        """해의 종류·특수해·동차 기저·자유 열을 반환한다. 모순이면 특수해는 None이다."""
        self.assertTrue(solve_linear_system([[2]],[1])["particular"] == sp.Matrix([sp.Rational(1,2)]))

    def test_find_particular_solution(self):
        """자유변수를 모두 0으로 둔 특수해를 반환한다."""
        self.assertTrue(find_particular_solution([[0]],[1]) is None)

    def test_find_homogeneous_basis(self):
        """계수행렬의 영공간 기저를 구한다."""
        self.assertTrue(find_homogeneous_basis([[1,2]]) == [sp.Matrix([-2,1])])

    def test_build_parametric_solution(self):
        """특수해에 각 기저의 매개변수 배를 더한다. 모순이면 None이다."""
        self.assertTrue(build_parametric_solution([[1,1]],[2]) == sp.Matrix([2-sp.Symbol("tau0"),sp.Symbol("tau0")]))

