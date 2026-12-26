"""복소 내적은 STEP 1과 동일하게 첫 인수에 켤레를 취한다."""
import sympy as sp
from .matrix_utils import to_matrix, is_zero_matrix
from .vector_utils import to_column_vector


def complex_inner_product(u,v):
    """uᴴv를 계산한다."""
    a,b = to_column_vector(u),to_column_vector(v)
    if a.rows!=b.rows:
        raise ValueError("VECTOR_DIMENSIONS")
    return sp.simplify((a.H*b)[0])


def inner_product(u,v):
    """실수 벡터의 표준 내적을 계산한다."""
    a,b = to_column_vector(u),to_column_vector(v)
    if any(x.is_real is not True for x in [*a,*b]):
        raise ValueError("USE_COMPLEX_INNER_PRODUCT")
    return complex_inner_product(a,b)


def vector_norm(vector):
    """유클리드 노름을 정확한 근호 형태로 계산한다."""
    return sp.sqrt(complex_inner_product(vector,vector))


def normalize_vector(vector):
    """영벡터 정규화를 거부한다."""
    n = vector_norm(vector)
    if n==0:
        raise ValueError("ZERO_VECTOR")
    return (to_column_vector(vector)/n).applyfunc(sp.simplify)


def is_orthogonal(u,v):
    """두 벡터의 내적이 0인지 확인한다."""
    return complex_inner_product(u,v)==0


def is_orthonormal(matrix):
    """열벡터들의 그람 행렬이 단위행렬인지 확인한다."""
    m = to_matrix(matrix)
    return is_zero_matrix(m.H*m-sp.eye(m.cols))


def project_vector(vector, onto):
    """vector를 0이 아닌 벡터 onto 방향으로 정사영한다."""
    v = to_column_vector(onto)
    q = complex_inner_product(v,v)
    if q==0:
        raise ValueError("ZERO_DIRECTION")
    return (v*complex_inner_product(v,vector)/q).applyfunc(sp.simplify)


def gram_schmidt(matrix, normalize=True):
    """독립인 열을 순서대로 직교화한 행렬을 반환한다. 종속 열은 거부한다."""
    m = to_matrix(matrix)
    basis = []
    for col in range(m.cols):
        v = m.col(col)
        for q in basis:
            v = (v-project_vector(v,q)).applyfunc(sp.simplify)
        if is_zero_matrix(v):
            raise ValueError("DEPENDENT_COLUMNS")
        basis.append(normalize_vector(v) if normalize else v)
    return sp.Matrix.hstack(*basis)
