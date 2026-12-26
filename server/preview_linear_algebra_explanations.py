"""Render and verify three worked solutions from a saved linear algebra Preview."""

import argparse
import json
from math import prod
from pathlib import Path

from sympy import Matrix, Rational, eye, factor, latex, simplify, sqrt, zeros


def exact_matrix(rows):
    # Convert serialized integers and fractions without introducing floats.
    return Matrix([[Rational(str(value)) for value in row] for row in rows])


def display(*expressions):
    return "$$\n" + "\n".join(expressions) + "\n$$"


def eliminate(matrix, *, reduced):
    """Record why each elementary row operation works and show its result."""
    result = matrix.copy()
    solution = []
    swaps = 0
    pivot_row = 0

    for col in range(result.cols):
        if pivot_row == result.rows:
            break
        source = next((row for row in range(pivot_row, result.rows) if result[row, col]), None)
        if source is None:
            solution.append(f"{col + 1}열은 아직 피벗을 정하지 않은 행에서 모두 0이므로 다음 열로 넘어간다.")
            continue

        solution.append(f"#### {col + 1}열의 피벗")
        pivot_label = f"R_{{{pivot_row + 1}}}"
        if source != pivot_row:
            result.row_swap(source, pivot_row)
            swaps += 1
            solution.extend([
                f"{pivot_row + 1}행의 피벗 후보가 0이므로 같은 열에 0이 아닌 값이 있는 {source + 1}행과 교환한다.",
                display(rf"{pivot_label}\leftrightarrow R_{{{source + 1}}}\quad\Longrightarrow\quad {latex(result)}"),
            ])

        pivot = result[pivot_row, col]
        solution.append(f"{pivot_row + 1}행의 값을 피벗으로 잡는다. 현재 피벗은 ${latex(pivot)}$이다.")
        if reduced and pivot != 1:
            scale = 1 / pivot
            result.row_op(pivot_row, lambda entry, _: scale * entry)
            solution.extend([
                f"피벗을 1로 만들기 위해 {pivot_row + 1}행 전체에 피벗의 역수 ${latex(scale)}$를 곱한다.",
                display(rf"{pivot_label}\leftarrow ({latex(scale)}){pivot_label}\quad\Longrightarrow\quad {latex(result)}"),
            ])

        target_rows = range(result.rows) if reduced else range(pivot_row + 1, result.rows)
        for row in target_rows:
            if row == pivot_row or not result[row, col]:
                continue
            entry = result[row, col]
            pivot = result[pivot_row, col]
            multiple = -entry / pivot
            result.row_op(row, lambda entry, index: entry + multiple * result[pivot_row, index])
            row_label = f"R_{{{row + 1}}}"
            operation = rf"{row_label}\leftarrow {row_label}+({latex(multiple)}){pivot_label}"
            solution.extend([
                f"{row + 1}행 {col + 1}열의 값 ${latex(entry)}$을 0으로 만들기 위해 "
                f"피벗 행을 ${latex(multiple)}$배 해서 더한다. "
                rf"이 계수는 $-({latex(entry)})/({latex(pivot)})$이며, "
                rf"해당 칸은 $({latex(entry)})+({latex(multiple)})\cdot({latex(pivot)})=0$이 된다.",
                display(rf"{operation}\quad\Longrightarrow\quad {latex(result)}"),
            ])

        pivot_row += 1

    return result, solution, swaps


def explain_determinant(matrix, expected):
    triangular, solution, swaps = eliminate(matrix, reduced=False)
    diagonal = list(triangular.diagonal())
    triangular_det = prod(diagonal)
    answer = (-1) ** swaps * triangular_det
    if answer != matrix.det() or answer != Rational(str(expected)):
        raise ValueError("행렬식 계산값이 검산값 또는 저장 정답과 일치하지 않습니다.")

    factors = r" \cdot ".join(f"({latex(value)})" for value in diagonal)
    return [
        "대각선 아래의 원소를 0으로 만들어 위삼각행렬 $T$를 구한다. "
        "한 행에 다른 행의 배수를 더하면 행렬식이 그대로이고, 두 행을 교환하면 행렬식의 부호가 바뀐다. "
        "여기서는 피벗의 크기를 그대로 두고 아래쪽 원소만 소거한다.",
        *solution,
        "#### 대각 원소를 곱하고 부호 확인하기",
        f"위삼각행렬의 행렬식은 대각 원소의 곱이다. 행을 {swaps}번 교환했으므로 "
        rf"$\det(T)=(-1)^{{{swaps}}}\det(A)$이고, 원래 행렬식은 다음과 같다.",
        display(rf"\det(T) = {factors} = {latex(triangular_det)}"),
        display(rf"\det(A) = (-1)^{{{swaps}}}\det(T) = {latex(answer)}"),
        "**검증 통과.** SymPy의 행렬식과 저장 정답이 모두 일치한다.",
    ]


def explain_rref(matrix, expected):
    answer, solution, _ = eliminate(matrix, reduced=True)
    reference, pivots = matrix.rref()
    if answer != reference or answer != exact_matrix(expected):
        raise ValueError("기약행사다리꼴이 검산값 또는 저장 정답과 일치하지 않습니다.")

    pivot_columns = ", ".join(str(col + 1) for col in pivots)
    form_check = (
        f"피벗 열은 {pivot_columns}열이다. 영행을 제외하면 각 행의 첫 0이 아닌 값은 1이고, "
        "아래 행으로 갈수록 피벗이 오른쪽에 있다. 각 피벗 열의 다른 원소는 모두 0이며 영행은 맨 아래에 놓인다."
        if pivots else "모든 행이 영행이므로 그대로 기약행사다리꼴이다."
    )
    return [
        "왼쪽 열부터 피벗을 찾는다. 각 피벗을 1로 만든 뒤 같은 열의 위아래를 모두 소거한다. "
        "행 연산은 해당 행의 모든 열에 적용하므로, 피벗이 없는 열의 값도 함께 바뀐다.",
        *solution,
        "#### 기약행사다리꼴 확인하기",
        form_check,
        display(rf"\operatorname{{rref}}(A) = {latex(answer)}"),
        "**검증 통과.** SymPy의 RREF 결과와 저장 정답이 모두 일치한다.",
    ]


def verified_spectrum(matrix, left, sigma, right):
    """Validate a full SVD and return its ordered singular values."""
    rows, cols = matrix.shape
    if left.shape != (rows, rows) or sigma.shape != matrix.shape or right.shape != (cols, cols):
        raise ValueError("완전 SVD의 행렬 크기가 맞지 않습니다.")

    singular_values = [sigma[i, i] for i in range(min(rows, cols))]
    if (sigma != Matrix.diag(*singular_values, rows=rows, cols=cols)
            or any(value.is_nonnegative is not True for value in singular_values)
            or singular_values != sorted(singular_values, reverse=True)):
        raise ValueError("특잇값은 음이 아닌 실수여야 하며 대각선에 내림차순으로 놓여야 합니다.")

    residuals = (
        left.H * left - eye(rows),
        right.H * right - eye(cols),
        left * sigma * right.H - matrix,
    )
    if any(residual.applyfunc(simplify).is_zero_matrix is not True for residual in residuals):
        raise ValueError("직교성 또는 원래 행렬의 복원 조건을 만족하지 않습니다.")
    return singular_values


def explain_svd(matrix, expected):
    gram = matrix.H * matrix
    eigenspaces = sorted(gram.eigenvects(), key=lambda space: space[0], reverse=True)
    right_basis = []
    left_basis = []
    sigma = zeros(*matrix.shape)
    derivation = []

    # Orthogonalize within each eigenspace in case an eigenvalue is repeated.
    for eigenvalue, _, basis in eigenspaces:
        for vector in Matrix.orthogonalize(*basis, normalize=True):
            index = len(right_basis)
            right_basis.append(vector)
            label = index + 1
            shifted = gram - eigenvalue * eye(gram.rows)
            derivation.append(f"고윳값 ${latex(eigenvalue)}$을 대입한다. 다음 연립방정식을 만족하는 단위벡터를 선택한다.")
            derivation.append(display(
                rf"(A^\mathsf{{T}}A-({latex(eigenvalue)})I)v_{{{label}}}"
                rf"={latex(shifted)}v_{{{label}}}=0,\quad v_{{{label}}}={latex(vector)}"
            ))
            if eigenvalue != 0:
                singular = sqrt(eigenvalue)
                image = (matrix * vector).applyfunc(simplify)
                left_vector = (image / singular).applyfunc(simplify)
                sigma[index, index] = singular
                left_basis.append(left_vector)
                derivation.append(display(rf"\sigma_{{{label}}}=\sqrt{{{latex(eigenvalue)}}}={latex(singular)}"))
                derivation.append(display(
                    rf"Av_{{{label}}}={latex(matrix)}{latex(vector)}={latex(image)},\quad "
                    rf"u_{{{label}}}=\frac{{1}}{{{latex(singular)}}}{latex(image)}={latex(left_vector)}"
                ))

    # Add an orthonormal basis of ker(Aᴴ) to make U square for a full SVD.
    complement = Matrix.orthogonalize(*matrix.H.nullspace(), normalize=True)
    if complement:
        derivation.append("특잇값이 0인 경우에는 특잇값으로 나눌 수 없다. "
                          "완전 SVD에 필요한 나머지 왼쪽 특이벡터는 Aᵀ의 영공간에서 정규직교 기저를 구해 채운다.")
        left_basis.extend(complement)
    left = Matrix.hstack(*left_basis)
    right = Matrix.hstack(*right_basis)

    stored = tuple(exact_matrix(rows) for rows in expected)
    if verified_spectrum(matrix, left, sigma, right) != verified_spectrum(matrix, *stored):
        raise ValueError("계산한 특잇값이 저장 정답과 일치하지 않습니다.")

    return [
        "#### 1. 특잇값을 구한다",
        "이 문제의 행렬은 실수이므로 켤레전치 Aᴴ는 전치 Aᵀ와 같다. "
        "AᵀA의 고윳값이 특잇값의 제곱이므로 먼저 AᵀA를 계산한다.",
        display(rf"A^\mathsf{{T}} A = {latex(matrix.T)}{latex(matrix)} = {latex(gram)}"),
        "특성방정식의 근을 구한 뒤, 제곱근을 큰 순서대로 배치한다.",
        display(rf"\det(\lambda I-A^\mathsf{{T}}A)={latex(factor(gram.charpoly().as_expr()))}=0"),
        "#### 2. 오른쪽과 왼쪽 특이벡터를 구한다",
        "오른쪽 특이벡터는 AᵀA의 단위 고유벡터다. 양의 특잇값에 대응하는 왼쪽 특이벡터는 "
        "그 벡터에 A를 곱해 $Av_i$를 구하고 $\\sigma_i$로 나누면 얻을 수 있다.",
        *derivation,
        "#### 3. 분해를 조립하고 검산한다",
        "구한 순서대로 왼쪽 특이벡터는 $U$의 열에, 오른쪽 특이벡터는 $V$의 열에 넣는다. "
        "특잇값은 $\\Sigma$의 대각에 넣는다.",
        display(rf"U={latex(left)},\quad \Sigma={latex(sigma)},\quad V={latex(right)}"),
        "두 행렬의 열이 서로 직교하는 단위벡터인지 먼저 확인한다. "
        "$U^\\mathsf{T}U$와 $V^\\mathsf{T}V$가 각각 단위행렬이어야 한다.",
        display(rf"U^\mathsf{{T}}U={latex(left.T * left)},\quad V^\mathsf{{T}}V={latex(right.T * right)}"),
        "마지막으로 $U\\Sigma$를 계산하고 $V^\\mathsf{T}$를 곱해 원래 행렬이 나오는지 확인한다.",
        display(rf"U\Sigma V^\mathsf{{T}}={latex(left * sigma)}{latex(right.T)}={latex(matrix)}=A"),
        "**검증 통과.** 계산한 분해와 저장된 분해 모두 직교성과 복원 조건을 만족하며 특잇값도 일치한다.",
    ]


EXPLAINERS = {
    "determinant_by_ero": ("행렬식", explain_determinant),
    "rref_calculation": ("기약행사다리꼴 (RREF)", explain_rref),
    "svd_calculation": ("특이값 분해 (SVD)", explain_svd),
}


def render_explanation(problem):
    title, explain = EXPLAINERS[problem["problem_type"]]
    matrix = exact_matrix(problem["parameters"]["A"])
    return "\n\n".join([
        f"## {title}",
        f"`{problem['problem_type']}` · seed `{problem['seed']}`",
        problem["statement"].splitlines()[0].split(" A = Matrix(", 1)[0],
        display(rf"A = {latex(matrix)}"),
        *explain(matrix, problem["expected_answer"]),
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preview", type=Path, help="Path to the saved Preview JSON")
    args = parser.parse_args()
    problems = json.loads(args.preview.read_text(encoding="utf-8-sig"))["problems"]

    sections = ["# 선형대수 해설 미리보기"]
    for problem_type in EXPLAINERS:
        problem = next((item for item in problems if item["problem_type"] == problem_type), None)
        if problem is None:
            parser.error(f"{problem_type} 유형의 문제가 없습니다.")
        sections.append(render_explanation(problem))
    print("\n\n".join(sections))


if __name__ == "__main__":
    main()
