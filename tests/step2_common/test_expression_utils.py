import unittest
import sympy as sp
from scripts.problems.linear_algebra.common.expression_utils import (
    to_exact_number,
    simplify_expression,
    to_latex,
    matrix_to_latex,
    vector_to_latex,
    format_fraction
)


class TestCommon(unittest.TestCase):
    def test_to_exact_number(self):
        """유한한 수를 복원한다. 소수 입력은 십진 유리수로 간주한다."""
        self.assertTrue(to_exact_number("2/3") == sp.Rational(2,3))

    def test_simplify_expression(self):
        """이미 만든 SymPy 식이나 행렬의 원소를 간소화한다."""
        self.assertTrue(simplify_expression("sqrt(8)") == 2*sp.sqrt(2))

    def test_to_latex(self):
        """수식 본문만 반환한다. Markdown 구분자는 출력 담당자가 붙인다."""
        self.assertTrue(to_latex("1/2").endswith("frac{1}{2}"))

    def test_matrix_to_latex(self):
        """행렬의 행과 열을 보존하여 LaTeX로 변환한다."""
        self.assertTrue(matrix_to_latex([[1,2]]).find("matrix") >= 0)

    def test_vector_to_latex(self):
        """벡터를 세로로 표시한다."""
        self.assertTrue(vector_to_latex([1,2]).find("matrix") >= 0)

    def test_format_fraction(self):
        """정수 또는 부호를 분자에 둔 기약분수 문자열을 만든다."""
        self.assertTrue(format_fraction("4/6") == "2/3")

