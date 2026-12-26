"""KB의 적용 조건 중 실제 입력으로 판단할 수 있는 조건만 자동 검사한다."""
from scripts.problems.common.constraint_evaluator import supports_lu_without_pivoting
from scripts.problems.common.independent_instance_validator import parse, matrix


def check_conditions(context, parameters, kind):
    # 예를 들어 행렬곱 AB는 A의 열 수와 B의 행 수가 같아야 한다.
    def m(key):
        return matrix(parse(parameters[key]))

    checks = {
        "requires_row_swap": lambda: not supports_lu_without_pivoting(m("A")),
        "rank_nullity_satisfied": lambda: m("A").rank() + len(m("A").nullspace()) == m("A").cols,
        "is_linear_system": lambda: m("A").rows == m("b").rows,
        "is_consistent": lambda: m("A").rank() == m("A").row_join(m("b")).rank(),
        "has_n_linearly_independent_eigenvectors": lambda: m("A").is_diagonalizable(),
        "is_positive_semi_definite": lambda: (m("A").H * m("A")).is_positive_semidefinite,
        "is_square_matrix": lambda: m("A").is_square,
        "determinant_non_zero": lambda: m("A").det() != 0,
        "diagonal_blocks_square": lambda: m("B").is_square and m("C").is_square,
        "is_real_symmetric": lambda: m("A").is_symmetric() and all(x.is_real for x in m("A")),
        "is_symmetric_matrix": lambda: m("A").is_symmetric(),
        "matrix_inner_dimensions_equal": lambda: m("A").cols == m("B").rows,
        "columns_linearly_independent": lambda: m("A").rank() == m("A").cols,
        "input_vectors_linearly_independent": lambda: m("V").rank() == m("V").cols,
        "basis_matrices_invertible": lambda: m("B").det() != 0 and m("C").det() != 0,
        "is_mean_centered": lambda: all(sum(col) == 0 for col in m("A").columnspace()),
        "vector_dimensions_equal": lambda: m("u").shape == m("v").shape,
        "has_no_zero_row_in_rref": lambda: m("A").rank() == m("A").rows,
    }
    # 전치 공식 자체에는 정사각 조건이 필요 없다. 조건의 적용 대상도 함께 본다.
    result = {"passed": [], "failed": [], "review": []}
    for condition in context["conditions"]:
        rule = condition["rule"]
        prop = rule["property"]
        if (prop not in checks or rule["operator"] != "equals"
                or not isinstance(rule.get("value"), bool)
                # 판별 문제에서는 특이행렬도 유효하다. 역행렬 계산 조건을 강제하지 않는다.
                or (prop == "is_consistent" and kind != "parametric_solution_extraction")
                or (prop == "has_no_zero_row_in_rref" and kind != "inverse_calculation")
                or (prop == "is_square_matrix" and kind == "transpose_algebra")):
            result["review"].append(prop)
            continue
        try:
            actual = checks[prop]()
            if actual is None:
                result["review"].append(prop)
                continue
            ok = bool(actual) == rule["value"]
        except (KeyError, ValueError, TypeError, IndexError):
            ok = False
        result["passed" if ok else "failed"].append(prop)
    return result
