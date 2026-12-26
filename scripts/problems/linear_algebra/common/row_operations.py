"""기본행연산 및 정확한 소거 이력. det_factor는 변환 후 행렬식에 곱해진 누적 배율이다."""
import sympy as sp
from .matrix_utils import to_matrix, _index
from .expression_utils import to_exact_number
from .trace_utils import record_row_operation


def select_pivot(matrix, row, col):
    """현재 행부터 아래로 탐색한다. 피벗이 없으면 row는 None이다."""
    m = to_matrix(matrix)
    row, col = _index(row,m.rows), _index(col,m.cols)
    found = next((i for i in range(row,m.rows) if sp.simplify(m[i,col])!=0), None)
    return dict(row=found,col=col,swap=found is not None and found!=row)


def swap_rows(matrix, first, second):
    """서로 다른 두 행을 교환한 사본을 반환한다."""
    m = to_matrix(matrix)
    a,b = _index(first,m.rows),_index(second,m.rows)
    if a==b:
        raise ValueError("SAME_ROW")
    m.row_swap(a,b)
    return m


def scale_row(matrix, row, factor):
    """지정한 한 행에 0이 아닌 수를 곱한다."""
    m = to_matrix(matrix)
    i,q = _index(row,m.rows),to_exact_number(factor)
    if sp.simplify(q)==0:
        raise ValueError("ZERO_SCALE")
    m[i,:] = (q*m[i,:]).applyfunc(sp.simplify)
    return m


def add_scaled_row(matrix, target, source, factor):
    """target 행에 source 행의 factor배를 더한다."""
    m = to_matrix(matrix)
    a,b = _index(target,m.rows),_index(source,m.rows)
    if a==b:
        raise ValueError("SAME_ROW")
    m[a,:] = (m[a,:]+to_exact_number(factor)*m[b,:]).applyfunc(sp.simplify)
    return m


def apply_row_operation(matrix, operation):
    """row_swap, row_scale, row_add를 수행하고 한 단계와 행렬식 배율을 반환한다."""
    m = to_matrix(matrix)
    action,t = operation["action"],operation["target"]
    if action=="row_swap":
        result,factor = swap_rows(m,t,operation["source"]),sp.S.NegativeOne
    elif action=="row_scale":
        factor = to_exact_number(operation["factor"])
        result = scale_row(m,t,factor)
    elif action=="row_add":
        result = add_scaled_row(m,t,operation["source"],operation["factor"])
        factor = sp.S.One
    else:
        raise ValueError("UNKNOWN_OPERATION")
    step = record_row_operation([],operation,m,result)
    return dict(matrix=result,step=step,det_factor=factor)


def eliminate_with_trace(matrix, reduced=False):
    """REF에서는 피벗을 유지한다. RREF에서는 피벗을 1로 만들고 위아래를 모두 소거한다."""
    m,steps,pivots,det = to_matrix(matrix),[],[],sp.S.One

    def apply(**op):
        nonlocal m,det
        item = apply_row_operation(m,op)
        m = item["matrix"]
        steps.append(dict(item["step"],number=len(steps)+1))
        det *= item["det_factor"]

    for col in range(m.cols):
        row = len(pivots)
        if row == m.rows:
            break
        pivot = select_pivot(m,row,col)
        if pivot["row"] is None:
            continue
        if pivot["swap"]:
            apply(action="row_swap",target=row,source=pivot["row"])
        if reduced and m[row,col]!=1:
            apply(action="row_scale",target=row,factor=1/m[row,col])
        for i in range(0 if reduced else row+1,m.rows):
            if i!=row and m[i,col]!=0:
                apply(action="row_add",target=i,source=row,factor=-m[i,col]/m[row,col])
        pivots.append(col)
    return dict(matrix=m,steps=steps,pivots=pivots,det_factor=sp.simplify(det))


def get_pivot_columns(matrix):
    """계수행렬에서 피벗 열 번호 목록을 구한다."""
    return list(to_matrix(matrix).rref()[1])


def get_free_columns(matrix):
    """상수항을 제외한 계수행렬을 받아 자유 열 번호를 구한다."""
    m = to_matrix(matrix)
    return sorted(set(range(m.cols))-set(get_pivot_columns(m)))


def calculate_rank(matrix):
    """피벗 개수로 계수를 구한다."""
    return len(get_pivot_columns(matrix))
