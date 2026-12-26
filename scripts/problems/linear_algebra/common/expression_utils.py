"""입력 문자열은 STEP 1 제한 파서로만 읽고 표현식은 계산과 출력 시 분리한다."""
import sympy as sp
from scripts.problems.common.independent_instance_validator import parse


def to_exact_number(value):
    """유한한 수를 복원한다. 소수 입력은 십진 유리수로 간주한다."""
    if isinstance(value, sp.Float):
        value = str(value)
    if isinstance(value, str) and (len(value)>256 or any(t in value for t in ("**","[","{","Matrix"))):
        raise ValueError("BAD_SCALAR")
    x = value if isinstance(value, sp.Expr) else parse(value)
    if not isinstance(x, sp.Expr) or x.is_number is not True or x.is_finite is not True:
        raise ValueError("FINITE_NUMBER_REQUIRED")
    return x


def simplify_expression(value):
    """이미 만든 SymPy 식이나 행렬의 원소를 간소화한다."""
    if isinstance(value, sp.MatrixBase):
        return value.applyfunc(sp.simplify)
    return sp.simplify(value if isinstance(value, sp.Expr) else to_exact_number(value))


def to_latex(value):
    """수식 본문만 반환한다. Markdown 구분자는 출력 담당자가 붙인다."""
    return sp.latex(value if isinstance(value, (sp.Basic, sp.MatrixBase)) else to_exact_number(value))


def matrix_to_latex(matrix):
    """행렬의 행과 열을 보존하여 LaTeX로 변환한다."""
    from .matrix_utils import to_matrix
    return to_latex(to_matrix(matrix))


def vector_to_latex(vector):
    """벡터를 세로로 표시한다."""
    from .vector_utils import to_column_vector
    return to_latex(to_column_vector(vector))


def format_fraction(value):
    """정수 또는 부호를 분자에 둔 기약분수 문자열을 만든다."""
    q = to_exact_number(value)
    if not isinstance(q, sp.Rational):
        raise ValueError("RATIONAL_REQUIRED")
    return str(q)
