import unittest
import sympy as sp
from scripts.problems.linear_algebra.common.row_operations import (
    select_pivot,
    swap_rows,
    scale_row,
    add_scaled_row,
    apply_row_operation,
    eliminate_with_trace,
    get_pivot_columns,
    get_free_columns,
    calculate_rank
)


class TestCommon(unittest.TestCase):
    def test_select_pivot(self):
        """현재 행부터 아래로 탐색한다. 피벗이 없으면 row는 None이다."""
        self.assertTrue(select_pivot([[0],[2]],0,0)["swap"])

    def test_swap_rows(self):
        """서로 다른 두 행을 교환한 사본을 반환한다."""
        self.assertTrue(swap_rows([[1],[2]],0,1) == sp.Matrix([2,1]))

    def test_scale_row(self):
        """지정한 한 행에 0이 아닌 수를 곱한다."""
        self.assertTrue(scale_row([[1,2]],0,"1/2") == sp.Matrix([[sp.Rational(1,2),1]]))

    def test_add_scaled_row(self):
        """target 행에 source 행의 factor배를 더한다."""
        self.assertTrue(add_scaled_row([[1],[2]],1,0,-2) == sp.Matrix([1,0]))

    def test_apply_row_operation(self):
        """row_swap, row_scale, row_add를 수행하고 한 단계와 행렬식 배율을 반환한다."""
        self.assertTrue(apply_row_operation([[1],[2]],dict(action="row_swap",target=1,source=0))["det_factor"] == -1)

    def test_eliminate_with_trace(self):
        """REF에서는 피벗을 유지한다. RREF에서는 피벗을 1로 만들고 위아래를 모두 소거한다."""
        self.assertTrue(eliminate_with_trace([[0,2],[1,3]],True)["matrix"] == sp.eye(2))

    def test_get_pivot_columns(self):
        """계수행렬에서 피벗 열 번호 목록을 구한다."""
        self.assertTrue(get_pivot_columns([[0,2,3]]) == [1])

    def test_get_free_columns(self):
        """상수항을 제외한 계수행렬을 받아 자유 열 번호를 구한다."""
        self.assertTrue(get_free_columns([[0,2,3]]) == [0,2])

    def test_calculate_rank(self):
        """피벗 개수로 계수를 구한다."""
        self.assertTrue(calculate_rank([[1,2],[2,4]]) == 1)

