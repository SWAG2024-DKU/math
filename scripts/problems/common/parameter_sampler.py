"""오프라인 문제 생성용 공통·선형대수 파라미터 샘플러.

저장 위치: scripts/problems/common/parameter_sampler.py
- 정수·유리수·실수, 벡터, 일반/정사각/대칭/대각행렬을 생성한다.
- 공통 Random(seed)으로 의존관계·파생값 선택까지 재현한다.
- 생성값과 파생값의 선언 타입·범위·step·choices·exclude를 검증한다.
- allowed_families는 생성 가능한 행렬 형태의 선택 목록이다.
- matrix/vector의 min/max, choices, exclude, step은 원소에 적용한다.
  대각행렬의 구조적 0도 원소 조건을 만족해야 한다.
- rational: step이 있으면 min 기준 격자에서, 없으면 denominator(기본 10)의
  정수배 격자에서 균등 선택한다. 모든 유리수에 대한 균등분포를 뜻하지 않는다.
  denominator는 ParameterSpec의 추가 필드로 지정할 수 있다.
- real: step이 없으면 연속 균등 난수(float), 있으면 min 기준 격자에서 선택한다.
- 파생식의 정수 나눗셈은 정확한 SymPy 유리수이다. float 입력은 근삿값이다.
- 가역성/rank 등 Rule의 수학적 Constraint는 별도 Evaluator에서 검사한다.
  실패 시 여기서 재샘플링하지 않고 ParameterSamplingError를 발생시킨다.
- 다른 과목의 지원 타입과 설정 예시는 파일 아래 NEW_TYPE_SAMPLERS를 참고한다.
"""

from __future__ import annotations

from collections.abc import Mapping
from random import Random
from typing import Any

from fractions import Fraction
from functools import lru_cache
from itertools import permutations, product
from numbers import Integral
import math

import sympy as sp
from sympy import Matrix

from app.schemas.generation_rule import ParameterSpec, RangeSpec, ShapeSpec

import ast


class ParameterSamplingError(RuntimeError):
    """파라미터를 생성할 수 없을 때 사용하는 예외."""


_MATRIX_GENERATORS = frozenset({
    "regression_design_matrix",
    "orthogonal_integer_norm_columns",
    "small_integer_spectrum_symmetric",
    "elementary_matrix",
    "small_svd_matrix",
    "rank_one_pseudoinverse_matrix",
    "centered_pca_matrix",
    "defective_jordan_matrix",
})
_VECTOR_GENERATORS = frozenset({"small_gaussian_vector", "complex_real_inner_partner"})


def _random_index(n: int, *, rng: Random) -> int:
    if isinstance(n, bool) or not isinstance(n, (Integral, sp.Integer)):
        raise ParameterSamplingError(
            f"random_index의 n은 정수여야 합니다: {n!r}"
        )

    if n < 1:
        raise ParameterSamplingError(
            "random_index의 n은 1 이상이어야 합니다."
        )

    return rng.randrange(int(n))


def _random_distinct_index(
    n: int,
    target_row: int,
    *,
    rng: Random,
) -> int:
    if isinstance(n, bool) or not isinstance(n, (Integral, sp.Integer)):
        raise ParameterSamplingError(
            f"random_distinct_index의 n은 정수여야 합니다: {n!r}"
        )

    if n < 2:
        raise ParameterSamplingError(
            "서로 다른 두 행을 선택하려면 n은 2 이상이어야 합니다."
        )

    if (
        isinstance(target_row, bool)
        or not isinstance(target_row, (Integral, sp.Integer))
        or not 0 <= target_row < n
    ):
        raise ParameterSamplingError(
            f"target_row가 범위를 벗어났습니다: {target_row!r}"
        )

    candidates = [
        index
        for index in range(int(n))
        if index != target_row
    ]

    return rng.choice(candidates)


DERIVED_FUNCTION_REGISTRY = {
    "random_index": _random_index,
    "random_distinct_index": _random_distinct_index,
}


def _evaluate_safe_expression(
    expression: str,
    context: Mapping[str, Any],
    rng: Random,
    *,
    allow_registry: bool,
) -> Any:
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ParameterSamplingError(
            f"파생식 문법이 올바르지 않습니다: {expression}"
        ) from exc

    def evaluate(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return evaluate(node.body)

        if isinstance(node, ast.Name):
            if node.id in context:
                return context[node.id]

            raise ParameterSamplingError(
                f"파생식에서 사용할 수 없는 이름입니다: {node.id}"
            )

        if isinstance(node, ast.Constant):
            return sp.Integer(node.value) if type(node.value) is int else node.value

        if isinstance(node, ast.List):
            return [
                evaluate(element)
                for element in node.elts
            ]

        if isinstance(node, ast.Tuple):
            return tuple(
                evaluate(element)
                for element in node.elts
            )

        if isinstance(node, ast.UnaryOp):
            value = evaluate(node.operand)

            if isinstance(node.op, ast.USub):
                return -value

            if isinstance(node.op, ast.UAdd):
                return +value

            raise ParameterSamplingError(
                "지원하지 않는 단항 연산입니다."
            )

        if isinstance(node, ast.BinOp):
            left = evaluate(node.left)
            right = evaluate(node.right)

            if isinstance(node.op, ast.Add):
                return left + right

            if isinstance(node.op, ast.Sub):
                return left - right

            if isinstance(node.op, ast.Mult):
                return left * right

            if isinstance(node.op, ast.Div):
                if right == 0:
                    raise ParameterSamplingError("파생식에서 0으로 나눌 수 없습니다.")
                if isinstance(left, (Integral, sp.Integer)) and isinstance(right, (Integral, sp.Integer)):
                    return sp.Rational(int(left), int(right))
                return left / right

            if isinstance(node.op, ast.Pow):
                return left ** right

            raise ParameterSamplingError(
                "지원하지 않는 이항 연산입니다."
            )

        if isinstance(node, ast.Attribute):
            value = evaluate(node.value)

            if node.attr in {"rows", "cols"}:
                if not hasattr(value, node.attr):
                    raise ParameterSamplingError(
                        f"'{node.attr}' 속성을 사용할 수 없습니다."
                    )

                return getattr(value, node.attr)

            raise ParameterSamplingError(
                f"허용되지 않은 속성 접근입니다: {node.attr}"
            )

        if isinstance(node, ast.Call):
            args = [
                evaluate(arg)
                for arg in node.args
            ]

            if node.keywords:
                raise ParameterSamplingError(
                    "파생식의 keyword argument는 지원하지 않습니다."
                )

            # list(...)
            if isinstance(node.func, ast.Name):
                function_name = node.func.id

                if function_name == "list":
                    if len(args) != 1:
                        raise ParameterSamplingError(
                            "list()는 인자 하나만 허용합니다."
                        )

                    return list(args[0])

                if function_name in SYMBOLIC_DERIVED_FUNCTIONS:
                    return SYMBOLIC_DERIVED_FUNCTIONS[function_name](*args)

                if (
                    allow_registry
                    and function_name in DERIVED_FUNCTION_REGISTRY
                ):
                    function = DERIVED_FUNCTION_REGISTRY[
                        function_name
                    ]

                    return function(
                        *args,
                        rng=rng,
                    )

                raise ParameterSamplingError(
                    f"허용되지 않은 파생 함수입니다: "
                    f"{function_name}"
                )

            # A.eigenvals(), result.keys()
            if isinstance(node.func, ast.Attribute):
                target = evaluate(node.func.value)
                method_name = node.func.attr

                if method_name == "eigenvals":
                    if args:
                        raise ParameterSamplingError(
                            "eigenvals() 인자는 지원하지 않습니다."
                        )

                    if not hasattr(target, "eigenvals"):
                        raise ParameterSamplingError(
                            "eigenvals()를 사용할 수 없는 객체입니다."
                        )

                    return target.eigenvals()

                if method_name == "keys":
                    if args:
                        raise ParameterSamplingError(
                            "keys() 인자는 지원하지 않습니다."
                        )

                    if not isinstance(target, Mapping):
                        raise ParameterSamplingError(
                            "keys()는 Mapping 객체에만 사용할 수 있습니다."
                        )

                    return target.keys()

                raise ParameterSamplingError(
                    f"허용되지 않은 메서드입니다: "
                    f"{method_name}"
                )

        if isinstance(node, ast.Subscript):
            target = evaluate(node.value)
            index = evaluate(node.slice)

            try:
                return target[index]
            except (IndexError, KeyError, TypeError) as exc:
                raise ParameterSamplingError(
                    "파생식의 인덱스 접근에 실패했습니다."
                ) from exc

        raise ParameterSamplingError(
            "지원하지 않는 파생식 구문입니다: "
            f"{type(node).__name__}"
        )

    return evaluate(tree)


def sample_parameters(
    parameter_specs: Mapping[str, ParameterSpec],
    *,
    seed: int,
) -> dict[str, Any]:
    """GenerationRule의 파라미터를 의존 순서에 맞게 한 번 생성한다."""

    rng = Random(seed)
    generated: dict[str, Any] = {}
    for name in resolve_parameter_order(parameter_specs):
        spec = parameter_specs[name]
        try:
            if spec.derived is not None or spec.type == "derived":
                generated[name] = evaluate_derived_parameter(name, spec, generated, rng)
            else:
                generated[name] = sample_parameter(name, spec, generated, rng)
        except ParameterSamplingError as exc:
            failure = ParameterSamplingError(f"{name} (seed={seed}): {exc}")
            failure.parameters = dict(generated)
            failure.parameter_name = name
            raise failure from exc
    return generated


def resolve_parameter_order(
    parameter_specs: Mapping[str, ParameterSpec],
) -> list[str]:
    """의존관계를 위상 정렬하여 파라미터 생성 순서를 반환한다.

    검사 항목:
    - 선언되지 않은 파라미터 의존
    - 자기 자신에 대한 의존
    - 순환 의존관계

    반환 순서는 가능한 한 parameter_specs의 기존 선언 순서를 유지한다.
    """

    parameter_names = list(parameter_specs.keys())
    known_names = set(parameter_names)

    # parameter -> 그 parameter가 의존하는 parameter 집합
    dependencies: dict[str, set[str]] = {}

    for name, spec in parameter_specs.items():
        deps = set(spec.depends_on)

        # derived 파라미터의 의존관계도 함께 반영한다.
        if spec.derived is not None:
            deps.update(spec.derived.depends_on)

        if spec.shape is not None:
            shape_values = (
                spec.shape.rows,
                spec.shape.cols,
                spec.shape.dimension,
                spec.shape.length,
                spec.shape.size,
            )

            for value in shape_values:
                if not isinstance(value, str):
                    continue

                referenced_name = value.split(".", 1)[0]

                # A.cols = A.rows 같은 자기 내부 참조는
                # parameter dependency가 아니다.
                if referenced_name != name:
                    deps.add(referenced_name)

        # 선언되지 않은 dependency 검사
        unknown = deps - known_names
        if unknown:
            unknown_text = ", ".join(sorted(unknown))
            raise ParameterSamplingError(
                f"파라미터 '{name}'이 선언되지 않은 파라미터에 의존합니다: "
                f"{unknown_text}"
            )

        # 자기 자신을 dependency로 지정한 경우
        if name in deps:
            raise ParameterSamplingError(
                f"파라미터 '{name}'이 자기 자신에 의존합니다."
            )

        dependencies[name] = deps

    result: list[str] = []
    resolved: set[str] = set()

    while len(result) < len(parameter_names):
        progressed = False

        # 기존 JSON의 선언 순서를 최대한 보존한다.
        for name in parameter_names:
            if name in resolved:
                continue

            if dependencies[name].issubset(resolved):
                result.append(name)
                resolved.add(name)
                progressed = True

        # 한 바퀴 돌았는데 아무 것도 해결되지 않았다면 cycle이다.
        if not progressed:
            unresolved = [
                name
                for name in parameter_names
                if name not in resolved
            ]

            details = ", ".join(
                f"{name} -> {sorted(dependencies[name] - resolved)}"
                for name in unresolved
            )

            raise ParameterSamplingError(
                "파라미터 의존관계에 순환이 있거나 해결할 수 없는 "
                f"의존관계가 있습니다: {details}"
            )

    return result


def sample_parameter(
    name: str,
    spec: ParameterSpec,
    generated: Mapping[str, Any],
    rng: Random,
) -> Any:
    """파라미터 타입에 맞는 생성 함수를 선택한다."""

    if spec.derived is not None or spec.type == "derived":
        raise ParameterSamplingError(
            f"파생 파라미터 '{name}'은 "
            "evaluate_derived_parameter()로 생성해야 합니다."
        )

    if spec.type in NEW_TYPE_SAMPLERS:
        return NEW_TYPE_SAMPLERS[spec.type](spec, generated, rng)

    if spec.generator is not None and spec.generator not in (
        _MATRIX_GENERATORS if spec.type == "matrix" else _VECTOR_GENERATORS if spec.type == "vector" else ()
    ):
        raise ParameterSamplingError(
            f"파라미터 '{name}'의 generator "
            f"'{spec.generator}'는 아직 구현되지 않았습니다."
        )
    if spec.generator is not None and spec.type not in {"matrix", "vector"}:
        raise ParameterSamplingError(
            f"{spec.generator}에는 행렬 또는 벡터 타입이 필요합니다."
        )

    if spec.type in {
        "integer",
        "real",
        "rational",
        "choice",
    }:
        return sample_scalar(spec, rng)

    if spec.type == "vector":
        shape = resolve_shape(
            name,
            spec.shape,
            spec,
            generated,
            rng,
        )

        if spec.generator == "complex_real_inner_partner":
            if shape.get("dimension") != 2 or "u" not in generated:
                raise ParameterSamplingError("complex_real_inner_partner에는 길이 2인 u가 필요합니다.")
            u = Matrix(generated["u"])
            if u.shape != (2, 1):
                raise ParameterSamplingError("u는 길이 2인 열벡터여야 합니다.")
            if u.is_zero_matrix:
                raise ParameterSamplingError("복소 내적의 기준 벡터 u는 0이 아니어야 합니다.")
            element = _element_spec(spec)
            if _sampling_option(element, "rational_policy", "legacy") == "reduced_mixture":
                return _complex_real_partner(u, element, rng)
            orthogonal = Matrix([-sp.conjugate(u[1]), sp.conjugate(u[0])])
            return rng.choice((-1, 1)) * u + orthogonal
        return sample_vector(
            spec,
            shape,
            rng,
        )

    if spec.type == "matrix":
        shape = resolve_shape(
            name,
            spec.shape,
            spec,
            generated,
            rng,
        )

        matrix = sample_matrix(
            spec,
            shape,
            rng,
        )
        if spec.generator == "regression_design_matrix":
            if matrix.cols < 2:
                raise ParameterSamplingError("회귀 설계행렬에는 절편 열과 설명변수 열이 필요합니다.")
            _validate_scalar(1, _element_spec(spec))
            for row in range(matrix.rows):
                matrix[row, 0] = 1
        return matrix

    raise ParameterSamplingError(
        f"파라미터 '{name}'의 타입 "
        f"'{spec.type}'은 아직 지원하지 않습니다."
    )


def resolve_shape(
    name: str,
    shape: ShapeSpec | None,
    spec: ParameterSpec,
    generated: Mapping[str, Any],
    rng: Random,
) -> dict[str, int]:
    """행렬 또는 벡터의 실제 크기를 결정한다.

    지원:
    - 고정 크기
    - RangeSpec 범위
    - 다른 파라미터의 크기 참조: A.rows, A.cols, u.dimension
    - 직접 값 참조: n
    - 같은 파라미터 내부 참조: A.cols = A.rows
    - 기존 rows_min/rows_max 등의 legacy 필드
    """

    resolved: dict[str, int] = {}

    def validate_dimension(field_name: str, value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, (Integral, sp.Integer)):
            raise ParameterSamplingError(
                f"파라미터 '{name}'의 {field_name} 크기는 정수여야 합니다: "
                f"{value!r}"
            )

        if value < 1:
            raise ParameterSamplingError(
                f"파라미터 '{name}'의 {field_name} 크기는 1 이상이어야 합니다: "
                f"{value}"
            )

        return int(value)

    def get_object_dimension(
        reference_name: str,
        value: Any,
        attribute: str,
    ) -> int:
        if attribute == "rows":
            if not hasattr(value, "rows"):
                raise ParameterSamplingError(
                    f"'{reference_name}'에는 rows 속성이 없습니다."
                )
            return validate_dimension(attribute, value.rows)

        if attribute == "cols":
            if not hasattr(value, "cols"):
                raise ParameterSamplingError(
                    f"'{reference_name}'에는 cols 속성이 없습니다."
                )
            return validate_dimension(attribute, value.cols)

        if attribute in {"dimension", "length"}:
            # SymPy 열벡터
            if hasattr(value, "rows") and hasattr(value, "cols"):
                if value.cols == 1:
                    return validate_dimension(attribute, value.rows)

                if value.rows == 1:
                    return validate_dimension(attribute, value.cols)

                raise ParameterSamplingError(
                    f"'{reference_name}'은 벡터가 아니므로 "
                    f"{attribute}을 참조할 수 없습니다."
                )

            try:
                return validate_dimension(attribute, len(value))
            except TypeError as exc:
                raise ParameterSamplingError(
                    f"'{reference_name}'의 {attribute}을 결정할 수 없습니다."
                ) from exc

        if attribute == "size":
            try:
                return validate_dimension(attribute, len(value))
            except TypeError as exc:
                raise ParameterSamplingError(
                    f"'{reference_name}'의 size를 결정할 수 없습니다."
                ) from exc

        raise ParameterSamplingError(
            f"지원하지 않는 크기 속성입니다: {attribute}"
        )

    def resolve_value(field_name: str, value: Any) -> int:
        # 1. 고정 크기
        if isinstance(value, (Integral, sp.Integer)):
            return validate_dimension(field_name, value)

        # 2. 범위
        if isinstance(value, RangeSpec):
            sampled = rng.randint(value.min, value.max)
            return validate_dimension(field_name, sampled)

        # 3. 참조
        if isinstance(value, str):
            # n 같은 직접 파라미터 참조
            if "." not in value:
                if value not in generated:
                    raise ParameterSamplingError(
                        f"파라미터 '{name}'의 {field_name}에서 "
                        f"아직 생성되지 않은 값 '{value}'을 참조합니다."
                    )

                return validate_dimension(
                    field_name,
                    generated[value],
                )

            reference_name, attribute = value.split(".", 1)

            # A.cols = A.rows 같은 자기 내부 shape 참조
            if reference_name == name:
                if attribute not in resolved:
                    raise ParameterSamplingError(
                        f"파라미터 '{name}'의 {field_name}에서 "
                        f"아직 결정되지 않은 자기 크기 "
                        f"'{value}'을 참조합니다."
                    )

                return validate_dimension(
                    field_name,
                    resolved[attribute],
                )

            # B.rows = A.cols 같은 다른 파라미터 참조
            if reference_name not in generated:
                raise ParameterSamplingError(
                    f"파라미터 '{name}'의 {field_name}에서 "
                    f"아직 생성되지 않은 파라미터 "
                    f"'{reference_name}'을 참조합니다."
                )

            return get_object_dimension(
                reference_name,
                generated[reference_name],
                attribute,
            )

        raise ParameterSamplingError(
            f"파라미터 '{name}'의 {field_name}에 "
            f"지원하지 않는 shape 값이 있습니다: {value!r}"
        )

    # 신규 shape 구조
    if shape is not None:
        pending = {key: getattr(shape, key) for key in
                   ("rows", "cols", "dimension", "length", "size")
                   if getattr(shape, key) is not None}
        while pending:
            progressed = False
            for field_name, value in list(pending.items()):
                if isinstance(value, str) and value.startswith(name + "."):
                    attribute = value.split(".", 1)[1]
                    if attribute not in resolved:
                        if attribute not in pending:
                            raise ParameterSamplingError(f"미선언 자기 크기 참조: {value}")
                        continue
                resolved[field_name] = resolve_value(field_name, value)
                del pending[field_name]
                progressed = True
            if not progressed:
                raise ParameterSamplingError(f"자기 크기 참조가 순환합니다: {name}")
        return resolved

    # legacy matrix shape
    if spec.type == "matrix":
        if spec.rows_min is not None or spec.rows_max is not None:
            minimum = spec.rows_min or spec.rows_max
            maximum = spec.rows_max or spec.rows_min

            resolved["rows"] = rng.randint(minimum, maximum)

        if spec.cols_min is not None or spec.cols_max is not None:
            minimum = spec.cols_min or spec.cols_max
            maximum = spec.cols_max or spec.cols_min

            resolved["cols"] = rng.randint(minimum, maximum)

    # legacy vector shape
    elif spec.type == "vector":
        if (
            spec.dimension_min is not None
            or spec.dimension_max is not None
        ):
            minimum = spec.dimension_min or spec.dimension_max
            maximum = spec.dimension_max or spec.dimension_min

            resolved["dimension"] = rng.randint(
                minimum,
                maximum,
            )

    # legacy size
    if spec.size_min is not None or spec.size_max is not None:
        minimum = spec.size_min or spec.size_max
        maximum = spec.size_max or spec.size_min

        resolved["size"] = rng.randint(minimum, maximum)

    if not resolved:
        raise ParameterSamplingError(
            f"파라미터 '{name}'에 크기 규칙이 없습니다."
        )

    for field_name, value in resolved.items():
        validate_dimension(field_name, value)

    return resolved


def _integer(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (Integral, sp.Integer)):
        raise ParameterSamplingError(f"{label}은 정수여야 합니다: {value!r}")
    return int(value)


def _number(value: Any) -> sp.Expr:
    """문자열 파싱 없이 유한한 실수만 정규화한다."""
    if isinstance(value, bool):
        raise ParameterSamplingError("Boolean은 숫자 파라미터로 사용할 수 없습니다.")
    if isinstance(value, (Integral, sp.Integer)):
        result = sp.Integer(int(value))
    elif isinstance(value, Fraction):
        result = sp.Rational(value.numerator, value.denominator)
    elif isinstance(value, float):
        if not math.isfinite(value):
            raise ParameterSamplingError("유한한 숫자가 필요합니다.")
        result = sp.Rational(str(value))
    elif isinstance(value, sp.Expr):
        result = value
    else:
        raise ParameterSamplingError(f"숫자가 아닌 값입니다: {value!r}")
    if result.is_number is not True or result.is_real is not True or result.is_finite is not True:
        raise ParameterSamplingError(f"확정된 유한 실수가 필요합니다: {value!r}")
    return result


def _equal(left: Any, right: Any) -> bool:
    try:
        return sp.simplify(_number(left) - _number(right)) == 0
    except ParameterSamplingError:
        return left == right


def _normalize_scalar(value: Any, kind: str) -> Any:
    if kind == "integer":
        return _integer(value, "integer 값")
    if kind in {"rational", "real"}:
        number = _number(value)
        if kind == "rational":
            if number.is_Rational is not True:
                raise ParameterSamplingError(f"유리수가 아닌 값입니다: {value!r}")
            return number
        return value
    if kind in {"choice", "derived"}:
        return value
    raise ParameterSamplingError(f"지원하지 않는 scalar 타입입니다: {kind}")


def _validate_scalar(value: Any, spec: ParameterSpec, *, check_choices: bool = True,
                     check_exclude: bool = True) -> Any:
    if spec.type == "rational" and _sampling_option(spec, "rational_policy", "legacy") == "reduced_mixture":
        value = _exact_rational(value)
        pools, weights = _rational_pools(spec)
        if not any(weight and value in pool for pool, weight in zip(pools, weights)):
            raise ParameterSamplingError(f"파생값 {value!r}이 분수 정책 조건을 벗어났습니다.")
        return value
    value = _normalize_scalar(value, spec.type)
    if spec.min is not None or spec.max is not None or spec.step is not None:
        number = _number(value)
        lower = _number(spec.min) if spec.min is not None else None
        upper = _number(spec.max) if spec.max is not None else None
        if lower is not None and upper is not None and lower > upper:
            raise ParameterSamplingError("min이 max보다 큽니다.")
        if lower is not None and number < lower:
            raise ParameterSamplingError(f"생성값 {value!r}이 min보다 작습니다.")
        if upper is not None and number > upper:
            raise ParameterSamplingError(f"생성값 {value!r}이 max보다 큽니다.")
        if spec.step is not None:
            step = _number(spec.step)
            if step <= 0 or lower is None:
                raise ParameterSamplingError("step은 양수이며 기준 min이 필요합니다.")
            if sp.simplify((number - lower) / step).is_integer is not True:
                raise ParameterSamplingError(f"생성값 {value!r}이 step 격자에 없습니다.")
    if check_exclude and any(_equal(value, excluded) for excluded in spec.exclude):
        raise ParameterSamplingError(f"제외값이 생성되었습니다: {value!r}")
    if check_choices and spec.choices and not any(_equal(value, choice) for choice in spec.choices):
        raise ParameterSamplingError(f"생성값이 choices에 없습니다: {value!r}")
    return value


_MIXTURE_FIELDS = ("numerator_min", "numerator_max", "denominator_min",
                   "denominator_max", "integer_weight", "fraction_weight")

def _exact_rational(value: Any) -> sp.Rational:
    """Parse signed numerator/denominator without evaluating expressions."""
    if isinstance(value, str):
        parts = value.strip().split("/")
        try:
            if len(parts) == 2:
                numerator, denominator = (int(part.strip()) for part in parts)
                if denominator == 0:
                    raise ParameterSamplingError("유리수의 분모는 0일 수 없습니다.")
                value = Fraction(numerator, denominator)
            else:
                value = Fraction(value)
        except (ValueError, ZeroDivisionError) as exc:
            raise ParameterSamplingError(f"잘못된 유리수: {value!r}") from exc
    return _normalize_scalar(value, "rational")

def _weighted_choice(items, weights, rng: Random):
    total = sum(weights)
    if total <= 0:
        raise ParameterSamplingError("조건을 동시에 만족하는 양의 가중치 후보가 없습니다.")
    ticket = rng.randrange(total)
    for item, weight in zip(items, weights):
        ticket -= weight
        if ticket < 0:
            return item
    raise AssertionError("가중치 선택에 실패했습니다.")

def _complex_real_partner(u: Matrix, element: ParameterSpec, rng: Random) -> Matrix:
    """Condition the component distribution on Im(u.H*v)=0 and v != 0.

    Join two component candidate tables by opposite imaginary contributions.
    All coefficients stay in the configured pool. No Cartesian N**4 scan or
    rejection budget is needed. Relative integer/fraction weights are retained
    before conditioning, so final class frequencies may change with u.
    """
    pools, class_weights = _rational_pools(element)
    values = []
    probabilities = []
    for pool, weight in zip(pools, class_weights):
        if pool and weight:
            values.extend(Fraction(int(v.p), int(v.q)) for v in pool)
            probabilities.extend([Fraction(weight) / len(pool)] * len(pool))
    if not values:
        raise ParameterSamplingError("복소 내적용 원소 후보가 없습니다.")
    denominator = math.lcm(*(weight.denominator for weight in probabilities))
    masses = [int(weight * denominator) for weight in probabilities]
    components = []
    for z in u:
        real, imaginary = z.as_real_imag()
        if not (real.is_Rational and imaginary.is_Rational):
            raise ParameterSamplingError("복소 내적 기준 벡터에 정확한 유리수 계수가 필요합니다.")
        components.append((Fraction(real), Fraction(imaginary)))

    right_groups = {}
    a, b = components[1]
    for c, wc in zip(values, masses):
        for d, wd in zip(values, masses):
            contribution = a * d - b * c
            right_groups.setdefault(contribution, []).append(((c, d), wc * wd))
    totals = {key: sum(weight for pair, weight in group) for key, group in right_groups.items()}
    zero_weight = sum(weight for pair, weight in right_groups.get(Fraction(0), [])
                      if pair == (0, 0))
    left_candidates, left_weights = [], []
    a, b = components[0]
    for c, wc in zip(values, masses):
        for d, wd in zip(values, masses):
            target = -(a * d - b * c)
            available = totals.get(target, 0) - (zero_weight if (c, d) == (0, 0) else 0)
            if available > 0:
                left_candidates.append((c, d, target))
                left_weights.append(wc * wd * available)
    if not left_candidates:
        raise ParameterSamplingError("허용 성분 범위와 실수 켤레 내적 조건을 동시에 만족하는 비영 벡터가 없습니다.")
    c, d, target = _weighted_choice(left_candidates, left_weights, rng)
    right = [(pair, weight) for pair, weight in right_groups[target]
             if (c, d) != (0, 0) or pair != (0, 0)]
    e, f = _weighted_choice([pair for pair, weight in right],
                            [weight for pair, weight in right], rng)
    return Matrix([sp.Rational(c) + sp.I * sp.Rational(d),
                   sp.Rational(e) + sp.I * sp.Rational(f)])

def _sampling_option(spec: ParameterSpec, name: str, default: Any) -> Any:
    """Treat omitted/None options alike, preserving explicit zero values."""
    value = getattr(spec, name, None)
    return default if value is None else value


def _rational_pools(spec: ParameterSpec):
    """Choose a class by weight, then uniformly among distinct reduced values.

    Bounds apply to the canonical signed numerator and positive denominator
    (including denominator 1 for integers). Empty classes have no weight.
    """
    if spec.type != "rational" or spec.distribution not in (None, "uniform"):
        raise ParameterSamplingError("분수 후보에는 rational 타입과 uniform 분포가 필요합니다.")
    p0, p1, q0, q1 = (
        _integer(_sampling_option(spec, key, default), key)
        for key, default in zip(_MIXTURE_FIELDS[:4], (-9, 9, 1, 9))
    )
    if p0 > p1 or not 1 <= q0 <= q1:
        raise ParameterSamplingError("분자 범위 또는 양의 분모 범위가 올바르지 않습니다.")
    weights = [_number(_sampling_option(spec, key, 1)) for key in _MIXTURE_FIELDS[4:]]
    if any(w < 0 or not w.is_Rational for w in weights) or not any(weights):
        raise ParameterSamplingError("혼합 가중치는 음이 아닌 유리수이며 합이 양수여야 합니다.")
    lower = _number(spec.min) if spec.min is not None else None
    upper = _number(spec.max) if spec.max is not None else None
    step = _number(spec.step) if spec.step is not None else None
    if lower is not None and upper is not None and lower > upper:
        raise ParameterSamplingError("min이 max보다 큽니다.")
    if step is not None and (step <= 0 or lower is None):
        raise ParameterSamplingError("step은 양수이며 기준 min이 필요합니다.")

    excluded = {_exact_rational(value) for value in spec.exclude}
    if spec.choices:
        candidates = sorted({_exact_rational(value) for value in spec.choices})
    else:
        candidates = (sp.Rational(p, q) for q in range(q0, q1 + 1)
                      for p in range(p0, p1 + 1) if math.gcd(p, q) == 1)
    pools = ([], [])
    for value in candidates:
        if not (p0 <= value.p <= p1 and q0 <= value.q <= q1):
            continue
        if value in excluded or (lower is not None and value < lower) or (
            upper is not None and value > upper
        ):
            continue
        if step is None or ((value - lower) / step).is_integer is True:
            pools[int(value.q != 1)].append(value)

    return pools, weights

def _mixed_rational(spec: ParameterSpec, rng: Random) -> sp.Rational:
    pools, weights = _rational_pools(spec)
    iw, fw = (weight if pool else 0 for weight, pool in zip(weights, pools))
    if not (iw or fw):
        raise ParameterSamplingError("양의 가중치를 가진 유리수 후보가 없습니다.")
    # Integer arithmetic also works for very large or very small exact weights.
    integer_share = sp.Rational(iw, iw + fw)
    pick_integer = rng.randrange(int(integer_share.q)) < integer_share.p
    return rng.choice(pools[0 if pick_integer else 1])


def _grid_sample(start: sp.Expr, step: sp.Expr, count: int,
                 exclude: list[Any], rng: Random) -> sp.Expr:
    """큰 후보 리스트 없이 제외된 격자 인덱스를 건너뛴다."""
    blocked = set()
    for value in exclude:
        try:
            index = sp.simplify((_number(value) - start) / step)
        except ParameterSamplingError:
            continue
        if index.is_integer is True and 0 <= index < count:
            blocked.add(int(index))
    available = count - len(blocked)
    if available <= 0:
        raise ParameterSamplingError("조건을 만족하는 생성 후보가 없습니다.")
    index = rng.randrange(available)
    for forbidden in sorted(blocked):
        if forbidden <= index:
            index += 1
    return start + index * step


def sample_scalar(spec: ParameterSpec, rng: Random) -> Any:
    """타입과 모든 제약을 만족하는 scalar를 생성한다.

    choices의 잘못된 타입/범위는 설정 오류로 처리한다. exclude만 후보에서 제거한다.
    유리수는 고정 분모 격자(기본 10) 또는 명시적 step 격자를 사용한다.
    """
    if spec.distribution not in (None, "uniform"):
        raise ParameterSamplingError(f"지원하지 않는 distribution: {spec.distribution}")
    if spec.type not in {"integer", "real", "rational", "choice"}:
        raise ParameterSamplingError(f"지원하지 않는 scalar 타입: {spec.type}")
    policy = _sampling_option(spec, "rational_policy", "legacy")
    if policy == "reduced_mixture" and spec.type == "rational":
        return _mixed_rational(spec, rng)
    if policy != "legacy" or any(getattr(spec, key, None) is not None for key in _MIXTURE_FIELDS):
        raise ParameterSamplingError("분수 혼합 옵션에는 rational 타입과 reduced_mixture 정책이 필요합니다.")
    if spec.type == "rational":
        spec = spec.model_copy(update={
            "choices": [_exact_rational(v) for v in spec.choices],
            "exclude": [_exact_rational(v) for v in spec.exclude],
        })
    if spec.type == "integer":
        for label in ("min", "max", "step"):
            if getattr(spec, label) is not None:
                _integer(getattr(spec, label), label)
    if spec.choices:
        candidates = []
        for candidate in spec.choices:
            candidate = _validate_scalar(candidate, spec, check_choices=False, check_exclude=False)
            if not any(_equal(candidate, excluded) for excluded in spec.exclude):
                candidates.append(candidate)
        if not candidates:
            raise ParameterSamplingError("choices에서 exclude를 제외한 값이 없습니다.")
        return rng.choice(candidates)
    if spec.type == "choice":
        raise ParameterSamplingError("choice 타입에는 choices가 필요합니다.")
    if spec.min is None or spec.max is None:
        raise ParameterSamplingError("min과 max가 필요합니다.")
    lower, upper = _number(spec.min), _number(spec.max)
    if lower > upper:
        raise ParameterSamplingError("min이 max보다 큽니다.")
    if spec.type == "real" and spec.step is None:
        lo, hi = float(lower), float(upper)
        if not math.isfinite(lo) or not math.isfinite(hi) or not math.isfinite(hi - lo):
            raise ParameterSamplingError("float로 샘플링할 수 없는 real 범위입니다.")
        # 연속 실수에 대한 유한한 exclude 재선택이다. Rule Constraint 재시도가 아니다.
        for _ in range(128):
            value = rng.uniform(lo, hi)
            if not any(_equal(value, excluded) for excluded in spec.exclude):
                return _validate_scalar(value, spec)
        raise ParameterSamplingError("real 범위에서 제외값을 피할 수 없습니다.")
    start = lower
    if spec.step is not None:
        step = _number(spec.step)
        if step <= 0:
            raise ParameterSamplingError("step은 양수여야 합니다.")
    elif spec.type == "integer":
        step = sp.Integer(1)
    else:
        denominator = _integer(_sampling_option(spec, "denominator", 10), "denominator")
        if denominator < 1:
            raise ParameterSamplingError("denominator는 1 이상이어야 합니다.")
        step = sp.Rational(1, denominator)
        start = sp.ceiling(lower * denominator) / denominator
    count = int(sp.floor((upper - start) / step)) + 1
    value = _grid_sample(start, step, count, spec.exclude, rng)
    if spec.type == "integer":
        value = int(value)
    return _validate_scalar(value, spec)


def _element_spec(spec: ParameterSpec) -> ParameterSpec:
    return _scalar_options(spec, "element")


def _scalar_options(spec: ParameterSpec, prefix: str) -> ParameterSpec:
    # Only forward scalar fields. Explicit prefixed values override legacy fields.
    options = {"type": spec.element_type or "integer"}
    keys = ("type", "min", "max", "step", "choices", "exclude", "denominator",
            "rational_policy", *_MIXTURE_FIELDS)
    for key in keys:
        scoped = getattr(spec, f"{prefix}_{key}", None)
        if scoped is not None:
            options[key] = scoped
        elif key != "type" and getattr(spec, key, None) is not None:
            options[key] = getattr(spec, key)
    if prefix == "coefficient":
        options.setdefault("min", -3)
        options.setdefault("max", 3)
    else:
        options["distribution"] = _sampling_option(spec, "element_distribution", spec.distribution)
    return ParameterSpec(**options)


def sample_vector(spec: ParameterSpec, shape: Mapping[str, int], rng: Random) -> Any:
    if spec.allowed_families:
        raise ParameterSamplingError("vector의 allowed_families는 아직 지원하지 않습니다.")
    dimension = _integer(shape.get("dimension", shape.get("length")), "vector 차원")
    if dimension < 1:
        raise ParameterSamplingError("vector 차원은 1 이상이어야 합니다.")
    if spec.generator == "small_gaussian_vector":
        if dimension != 2:
            raise ParameterSamplingError("small_gaussian_vector는 길이 2만 지원합니다.")
        element = _element_spec(spec)
        if _sampling_option(element, "rational_policy", "legacy") == "reduced_mixture":
            imaginary = element.model_copy(update={"exclude": [*element.exclude, 0]})
            return Matrix([sample_scalar(element, rng) + sp.I * sample_scalar(imaginary, rng)
                           for _ in range(dimension)])
        # 복소 성분이 실제로 등장하며, seed마다 독립적으로 변한다.
        return Matrix([rng.choice((-2, -1, 1, 2)) + rng.choice((-1, 1)) * sp.I,
                       rng.choice((-2, -1, 1, 2)) + rng.choice((-1, 1)) * sp.I])
    element = _element_spec(spec)
    vector = Matrix([sample_scalar(element, rng) for _ in range(dimension)])
    if vector.is_zero_matrix and (getattr(spec, "nonzero", False)
                                  or _sampling_option(element, "rational_policy", "legacy") == "reduced_mixture"):
        raise ParameterSamplingError("0벡터는 허용되지 않습니다.")
    return vector


_MATRIX_FAMILIES = {
    "general": "general", "matrix": "general", "general_matrix": "general",
    "square": "square", "square_matrix": "square",
    "symmetric": "symmetric", "symmetric_matrix": "symmetric",
    "diagonal": "diagonal", "diagonal_matrix": "diagonal",
}


def _families(spec: ParameterSpec) -> list[str]:
    result = []
    for family in spec.allowed_families or ["general"]:
        if family not in _MATRIX_FAMILIES:
            raise ParameterSamplingError(f"미지원 행렬 family입니다: {family}")
        result.append(_MATRIX_FAMILIES[family])
    return result


_MATRIX_STRUCTURE_MODES = ("legacy", "extended")
# SVD와 Compact SVD는 같은 생성기를 사용한다. 범위와 정답 계산기가
# 확장 구조를 지원할 때까지 두 생성기의 실제 문제 생성은 legacy로 유지한다.
_LEGACY_ONLY_MATRIX_GENERATORS = frozenset({
    "small_svd_matrix",
    "defective_jordan_matrix",
})

# extended 후보의 원소는 모두 이 범위의 정수다(최대 |12|, SVD 회전).
# 원소 조건을 통과하는 정수를 이 범위에서 미리 골라 생성기에 넘긴다.
_EXTENDED_ENTRY_WINDOW = range(-12, 13)


def _matrix_structure_mode(spec: ParameterSpec) -> str:
    # ponytail: 필드 이름은 가칭이다. Part 4 정책 규격이 정해지면 이름만 맞춘다.
    mode = getattr(spec, "matrix_structure_mode", None)
    if mode is None:
        return "legacy"
    if mode not in _MATRIX_STRUCTURE_MODES:
        raise ParameterSamplingError(f"미지원 matrix_structure_mode입니다: {mode!r}")
    return mode


def _allowed_entries(element: ParameterSpec) -> frozenset[int]:
    allowed = set()
    for value in _EXTENDED_ENTRY_WINDOW:
        try:
            _validate_scalar(value, element)
        except ParameterSamplingError:
            continue  # 이 값은 원소 조건 밖이다. 허용 집합에서 뺀다.
        allowed.add(value)
    return frozenset(allowed)


def sample_matrix(spec: ParameterSpec, shape: Mapping[str, int], rng: Random) -> Any:
    """행렬 파라미터를 생성한다.

    특수 generator는 spec의 matrix_structure_mode(기본 legacy)를 받는다.
    legacy는 이전 구현과 rng 호출 순서까지 같아 seed 결과가 보존된다.
    extended는 원소 조건을 통과하는 정수 집합(allowed)을 받아, 같은 수학
    조건을 지키는 후보 중 범위 안의 것만 고른다. 어떤 구조 종류에 범위 안
    후보가 없으면 ParameterSamplingError로 설정 문제를 알린다.
    SVD·Compact SVD·Jordan의 문제 생성에는 legacy를 적용한다.
    일반/정사각/대칭/대각 family 경로는 이전과 같다.
    """
    rows, cols = _integer(shape.get("rows"), "rows"), _integer(shape.get("cols"), "cols")
    if rows < 1 or cols < 1:
        raise ParameterSamplingError("행렬 크기는 1 이상이어야 합니다.")
    # 선형대수에서 답의 계산 난이도를 제어하는 명시적 generator.
    # 일반 행렬을 대량 생성한 뒤 정답만 거르는 방식은 사용하지 않는다.
    special = {
        "orthogonal_integer_norm_columns": _easy_orthogonal_columns,
        "small_integer_spectrum_symmetric": _small_integer_spectrum_symmetric,
        "elementary_matrix": _elementary_matrix,
        "small_svd_matrix": _small_svd_matrix,
        "rank_one_pseudoinverse_matrix": _rank_one_pseudoinverse_matrix,
        "centered_pca_matrix": _centered_pca_matrix,
        "defective_jordan_matrix": _defective_jordan_matrix,
    }
    if spec.generator in special:
        mode = _matrix_structure_mode(spec)
        if spec.generator in _LEGACY_ONLY_MATRIX_GENERATORS:
            mode = "legacy"
        generator = special[spec.generator]
        if generator is _elementary_matrix:
            result = generator(rows, cols, rng)
            element = _element_spec(spec)
        elif mode == "legacy":
            result = generator(rows, cols, rng, mode=mode)
            element = _element_spec(spec)
        else:
            element = _element_spec(spec)
            result = generator(rows, cols, rng, mode=mode, allowed=_allowed_entries(element))
        try:
            for entry in result:
                _validate_scalar(entry, element)
        except ParameterSamplingError as error:
            if mode == "legacy" or generator is _elementary_matrix:
                raise
            # extended 후보는 allowed로 걸렀으므로 여기 오면 생성기 결함이다.
            raise ParameterSamplingError(
                f"{spec.generator}(extended) 생성기 결함: 걸러진 후보가 원소 조건을 벗어났습니다: {error}"
            ) from error
        if spec.allowed_families:
            families = _families(spec)
            if not any(
                family == "general"
                or (family == "square" and rows == cols)
                or (family == "symmetric" and result == result.T)
                or (family == "diagonal" and result.is_diagonal() is True)
                for family in families
            ):
                raise ParameterSamplingError("전용 generator가 allowed_families와 충돌합니다.")
        return result
    families = [family for family in _families(spec) if family == "general" or rows == cols]
    if not families:
        raise ParameterSamplingError("지정한 행렬 family에는 정사각형 크기가 필요합니다.")
    family = families[0] if len(families) == 1 else rng.choice(families)
    element = _element_spec(spec)
    if family in {"general", "square"}:
        return Matrix(rows, cols, [sample_scalar(element, rng) for _ in range(rows * cols)])
    result = sp.zeros(rows, cols)
    if family == "symmetric":
        for row in range(rows):
            for col in range(row, cols):
                result[row, col] = result[col, row] = sample_scalar(element, rng)
    else:
        if rows > 1:
            # 구조상 필요한 0이 금지된 설정은 조용히 무시하지 않는다.
            _validate_scalar(0, element)
        for row in range(rows):
            result[row, row] = sample_scalar(element, rng)
    return result


Candidates = dict[str, tuple[tuple[int, ...], ...]]
# (생성기, 크기, 구조 종류, allowed) -> 걸러진 후보. 후보 목록이 고정이라 결과도 고정이다.
# 같은 템플릿의 원소 조건을 쓰는 여러 시드에서 후보 목록을 재사용한다.
_FILTERED_CANDIDATES: dict[tuple, tuple[tuple[int, ...], ...]] = {}


def _pick_extended(name: str, candidates: Candidates, rows: int, cols: int,
                   rng: Random, allowed: frozenset[int] | None) -> Any:
    """구조 종류를 고른 뒤 그 종류의 후보(행 우선 정수 튜플) 하나를 고른다.

    allowed가 있으면 모든 원소가 allowed에 드는 후보만 남긴다. 어떤 구조
    종류든 남는 후보가 없으면 다른 종류로 넘어가지 않고 오류를 낸다.
    """
    if allowed is not None:
        filtered = {}
        for label, group in candidates.items():
            key = (name, rows, label, allowed)
            if key not in _FILTERED_CANDIDATES:
                _FILTERED_CANDIDATES[key] = tuple(
                    entries for entries in group if all(x in allowed for x in entries))
            kept = _FILTERED_CANDIDATES[key]
            if not kept:
                raise ParameterSamplingError(
                    f"{name}(extended): 원소 조건에서 '{label}' 후보가 없습니다 (범위 밖 {len(group)}개)"
                )
            filtered[label] = kept
        candidates = filtered
    label = rng.choice(list(candidates))
    return Matrix(rows, cols, list(rng.choice(candidates[label])))


def _unique(entries) -> tuple[tuple[int, ...], ...]:
    return tuple(dict.fromkeys(tuple(int(x) for x in e) for e in entries))


# (a, b, c): a^2 + b^2 = c^2. c=1은 부호 있는 순열(legacy 구조), c=5는 조밀한 회전.
_PLANE_ROTATIONS = ((1, 0, 1), (0, 1, 1), (3, 4, 5), (4, 3, 5))


@lru_cache(maxsize=1)
def _svd_candidates() -> Candidates:
    """A = U·diag(c·k1, c·k2)·P. U = [[a, -f·b], [b, f·a]]/c라 U·Σ의 열은
    k1·(a, b), k2·(-f·b, f·a)로 정수다. P는 열 교환과 열 부호."""
    groups: dict[str, list] = {"부호 있는 순열": [], "회전": []}
    for a, b, c in _PLANE_ROTATIONS:
        for flip in (-1, 1):
            for k1, k2 in permutations((1, 2, 3, 4) if c == 1 else (1, 2, 3), 2):
                columns = [(a * k1, b * k1), (-flip * b * k2, flip * a * k2)]
                for swap in (False, True):
                    ordered = columns[::-1] if swap else columns
                    for s1, s2 in product((-1, 1), repeat=2):
                        (x1, y1), (x2, y2) = ordered
                        groups["부호 있는 순열" if c == 1 else "회전"].append(
                            (s1 * x1, s2 * x2, s1 * y1, s2 * y2))
    return {label: _unique(group) for label, group in groups.items()}


def _small_svd_matrix(rows: int, cols: int, rng: Random, *, mode: str = "legacy",
                      allowed: frozenset[int] | None = None) -> Any:
    """서로 다른 양의 정수 특이값을 가진 2x2 행렬.

    legacy: 부호 있는 대각/반대각 행렬.
    extended: A = U·diag(s1, s2)·P. U는 피타고라스 수 유리 회전·반사,
    P는 부호 있는 순열이다. s를 U 분모(1 또는 5)의 배수로 잡아 원소가 정수다.
    s1 != s2 > 0이라 최적 rank-1 근사가 유일하다. AᵀA가 대각이라 기존
    정답 계산기(_advanced_svd)의 조건을 만족한다.
    """
    if (rows, cols) != (2, 2):
        raise ParameterSamplingError("small_svd_matrix는 2x2만 지원합니다.")
    if mode == "legacy":
        large, small = rng.sample((1, 2, 3, 4), 2)
        if rng.choice((True, False)):
            return Matrix([[rng.choice((-1, 1)) * large, 0],
                           [0, rng.choice((-1, 1)) * small]])
        return Matrix([[0, rng.choice((-1, 1)) * large],
                       [rng.choice((-1, 1)) * small, 0]])
    return _pick_extended("small_svd_matrix", _svd_candidates(), rows, cols, rng, allowed)


@lru_cache(maxsize=1)
def _rank_one_candidates() -> Candidates:
    vectors = [v for v in product(range(-3, 4), repeat=2) if any(v)]
    return {"rank-1": _unique((u[0] * v[0], u[0] * v[1], u[1] * v[0], u[1] * v[1])
                               for u in vectors for v in vectors)}


def _rank_one_pseudoinverse_matrix(rows: int, cols: int, rng: Random, *, mode: str = "legacy",
                                   allowed: frozenset[int] | None = None) -> Any:
    """rank 1 행렬. extended는 A = u·vᵀ (u, v는 성분 -3..3인 비영 정수 벡터).

    A⁺ = Aᵀ / (|u|²|v|²)라 정확한 유리수로 계산된다.
    성분에 0이 섞이므로 성긴 형태와 조밀한 형태가 함께 나온다.
    """
    if (rows, cols) != (2, 2):
        raise ParameterSamplingError("rank_one_pseudoinverse_matrix는 2x2만 지원합니다.")
    if mode == "legacy":
        a, b = rng.sample((1, 2, 3), 2)
        a, b = rng.choice((-1, 1)) * a, rng.choice((-1, 1)) * b
        return Matrix([[a, 0], [b, 0]]) if rng.choice((True, False)) else Matrix([[0, a], [0, b]])
    return _pick_extended("rank_one_pseudoinverse_matrix", _rank_one_candidates(), rows, cols, rng, allowed)


# 원시 정수 방향 (p, q). 직교 방향은 (-q, p)로 노름이 같다.
_PCA_DIRECTIONS = ((1, 0), (1, 1), (1, 2), (2, 1), (1, 3), (3, 1))


@lru_cache(maxsize=1)
def _pca_candidates() -> Candidates:
    """정렬 전 표본 행렬 (a·u, -a·u, b·v, -b·v)를 행 우선으로 펼친 것."""
    samples = []
    for a, b in permutations((1, 2, 3), 2):
        for p, q in _PCA_DIRECTIONS:
            for sign in (-1, 1):
                u = (p, sign * q)
                v = (-u[1], u[0])
                samples.append((a * u[0], a * u[1], -a * u[0], -a * u[1],
                                b * v[0], b * v[1], -b * v[0], -b * v[1]))
    return {"주성분 방향": _unique(samples)}


def _centered_pca_matrix(rows: int, cols: int, rng: Random, *, mode: str = "legacy",
                         allowed: frozenset[int] | None = None) -> Any:
    """표본 4개 x 변수 2개, 열 평균 0인 PCA 입력.

    표본은 ±a·u, ±b·v (u ⊥ v, |u| = |v|). 공분산 고윳값은 a²|u|², b²|u|²에
    비례하므로 a != b면 최대 고윳값이 유일하고 주성분은 ±u(부호 동치)다.
    extended는 방향 u를 축·45도 외의 원시 정수 방향과 부호까지 넓힌다.
    """
    if (rows, cols) != (4, 2):
        raise ParameterSamplingError("centered_pca_matrix는 4x2만 지원합니다.")
    if mode == "legacy":
        a, b = rng.sample((1, 2, 3), 2)
        # Both coordinate axes and 45-degree axes occur. Distinct scales avoid
        # ambiguous leading principal components.
        directions = ((1, 0), (0, 1)) if rng.choice((True, False)) else ((1, 1), (1, -1))
        u, v = directions
        samples = [[a * u[0], a * u[1]], [-a * u[0], -a * u[1]],
                   [b * v[0], b * v[1]], [-b * v[0], -b * v[1]]]
    else:
        samples = _pick_extended("centered_pca_matrix", _pca_candidates(), rows, cols, rng, allowed).tolist()
    rng.shuffle(samples)
    return Matrix(samples)


@lru_cache(maxsize=1)
def _jordan_candidates() -> Candidates:
    """A = λI + c·x·yᵀ, y = (x1, -x0). N = c·x·yᵀ의 원소는
    (c·x0·x1, -c·x0², c·x1², -c·x0·x1)이다."""
    entries = []
    for lam in range(-3, 4):
        for c in (-2, -1, 1, 2):
            for x0, x1 in product(range(-2, 3), repeat=2):
                if x0 or x1:
                    entries.append((lam + c * x0 * x1, -c * x0 * x0, c * x1 * x1, lam - c * x0 * x1))
    return {"결함 행렬": _unique(entries)}


def _defective_jordan_matrix(rows: int, cols: int, rng: Random, *, mode: str = "legacy",
                             allowed: frozenset[int] | None = None) -> Any:
    """고윳값 λ 하나, 기하적 중복도 1인 2x2 결함 행렬.

    extended: A = λI + c·x·yᵀ, x = (p, q), y = (q, -p). yᵀx = 0이라
    N = c·x·yᵀ는 N ≠ 0, N² = 0인 멱영행렬이고 A는 Jordan 블록 J(λ)와
    닮음(A = P·J·P⁻¹)이다. x = (1, 0)이면 legacy의 상삼각 형태가 된다.
    """
    if (rows, cols) != (2, 2):
        raise ParameterSamplingError("defective_jordan_matrix는 2x2만 지원합니다.")
    if mode == "legacy":
        lam = rng.randrange(-3, 4)
        return Matrix([[lam, rng.choice((-3, -2, -1, 1, 2, 3))], [0, lam]])
    return _pick_extended("defective_jordan_matrix", _jordan_candidates(), rows, cols, rng, allowed)


_ORTHOGONAL_BASES = (
    ((1, 0, 0), (0, 1, 0)),
    ((3, 4, 0), (4, -3, 0)),
    ((3, 4, 0), (0, 0, 1)),
)
# 행끼리 직교하고 노름이 모두 3인 정수 행렬의 행. extended에서 두 개를 고른다.
_NORM_THREE_ROWS = ((1, 2, 2), (2, 1, -2), (2, -2, 1))


def _orthogonal_arrangements(bases) -> tuple[tuple[int, ...], ...]:
    """직교 열쌍에 행 순열·열 부호·열 순서를 적용한 3x2 행렬(행 우선)."""
    result = []
    for first, second in bases:
        for perm in permutations(range(3)):
            for s1, s2 in product((-1, 1), repeat=2):
                c1 = [s1 * first[i] for i in perm]
                c2 = [s2 * second[i] for i in perm]
                for left, right in ((c1, c2), (c2, c1)):
                    result.append(tuple(x for row in zip(left, right) for x in row))
    return _unique(result)


@lru_cache(maxsize=1)
def _orthogonal_candidates() -> Candidates:
    norm_three = [
        (tuple(k1 * x for x in first), tuple(k2 * x for x in second))
        for first, second in permutations(_NORM_THREE_ROWS, 2)
        for k1, k2 in product((1, 2), repeat=2)  # 열마다 하나의 배율
    ]
    return {"기본 조합": _orthogonal_arrangements(_ORTHOGONAL_BASES),
            "노름 3 쌍": _orthogonal_arrangements(norm_three)}


def _easy_orthogonal_columns(rows: int, cols: int, rng: Random, *, mode: str = "legacy",
                             allowed: frozenset[int] | None = None) -> Any:
    """작은 정수 성분과 정수 노름을 가진 직교 열벡터 2개 (3x2).

    legacy: 노름 1 또는 5인 기본 조합 3개.
    extended: legacy 조합 + 노름 3인 조밀한 직교쌍(각 열 1배 또는 2배, 노름 3·6).
    열 직교·full column rank·정수 노름이 유지되어 Q는 유리수다.
    """
    if (rows, cols) != (3, 2):
        raise ParameterSamplingError("orthogonal_integer_norm_columns는 3x2만 지원합니다.")
    if mode != "legacy":
        return _pick_extended("orthogonal_integer_norm_columns", _orthogonal_candidates(),
                              rows, cols, rng, allowed)
    base = rng.choice(_ORTHOGONAL_BASES)
    permutation = rng.sample(range(3), 3)
    columns = []
    for column in base:
        sign = rng.choice((-1, 1))
        columns.append(Matrix([sign * column[index] for index in permutation]))
    if rng.randrange(2):
        columns.reverse()
    return Matrix.hstack(*columns)


# [[a, b], [b, a-d]]의 판별식 d² + 4b²가 제곱수인 (d, b), b != 0.
# 고윳값 (2a - d ± m)/2는 d ≡ m (mod 2)라 정수이고 b != 0이라 서로 다르다.
_INTEGER_SPECTRUM_BLOCKS = tuple(
    (d, b)
    for d in range(-8, 9)
    for b in (-4, -3, -2, -1, 1, 2, 3, 4)
    if math.isqrt(d * d + 4 * b * b) ** 2 == d * d + 4 * b * b
)


@lru_cache(maxsize=1)
def _dense_integer_spectrum_3x3() -> tuple[tuple[int, ...], ...]:
    """대각 -3..3, 비대각 ±1..±3(0 없음)인 3x3 대칭행렬 중 고윳값이 서로 다른
    정수인 것 (a, b, c, a01, a02, a12). 특성다항식의 정수근을 직접 센다.
    Gershgorin 원판으로 |λ| <= 9라 -12..12 탐색으로 충분하다. 1,656개."""
    found = []
    diagonal = range(-3, 4)
    off_diagonal = (-3, -2, -1, 1, 2, 3)
    for a, b, c in product(diagonal, repeat=3):
        for d, e, f in product(off_diagonal, repeat=3):
            trace = a + b + c
            minors = a * b + a * c + b * c - d * d - e * e - f * f
            det = a * (b * c - f * f) - d * (d * c - f * e) + e * (d * f - b * e)
            roots = [x for x in range(-12, 13) if x ** 3 - trace * x * x + minors * x - det == 0]
            if len(roots) == 3:
                found.append((a, b, c, d, e, f))
    return tuple(found)


def _permuted_symmetric(matrices) -> tuple[tuple[int, ...], ...]:
    """대칭행렬마다 PᵀAP(모든 순열 P)를 펼친다. 대칭성과 고윳값이 유지된다."""
    result = []
    for matrix in matrices:
        n = matrix.rows
        for perm in permutations(range(n)):
            result.append(tuple(matrix.extract(list(perm), list(perm))))
    return _unique(result)


@lru_cache(maxsize=2)
def _symmetric_candidates(size: int) -> Candidates:
    blocks = []
    for d, b in _INTEGER_SPECTRUM_BLOCKS:
        for a in range(-3, 4):
            blocks.append((a, b, d))
    if size == 2:
        return {"정수 스펙트럼 블록": _permuted_symmetric(Matrix([[a, b], [b, a - d]]) for a, b, d in blocks)}
    block_plus_scalar = []
    for a, b, d in blocks:
        m = math.isqrt(d * d + 4 * b * b)
        block_eigenvalues = {(2 * a - d + m) // 2, (2 * a - d - m) // 2}
        for e in range(-3, 4):
            if e not in block_eigenvalues:  # 고윳값이 모두 단순
                block_plus_scalar.append(Matrix([[a, b, 0], [b, a - d, 0], [0, 0, e]]))
    dense = (Matrix([[a, d, e], [d, b, f], [e, f, c]]) for a, b, c, d, e, f in _dense_integer_spectrum_3x3())
    return {"블록 ⊕ 스칼라": _permuted_symmetric(block_plus_scalar), "조밀": _permuted_symmetric(dense)}


def _small_integer_spectrum_symmetric(rows: int, cols: int, rng: Random, *, mode: str = "legacy",
                                      allowed: frozenset[int] | None = None) -> Any:
    """정수 고윳값을 가진 작은 대칭행렬 (2x2 / 3x3).

    legacy: [[d, b], [b, d]] 블록 (고윳값 d±b).
    extended: 판별식이 제곱수인 [[a, b], [b, c]] 블록으로 대각 원소가 달라도
    고윳값이 정수다. 3x3은 블록 ⊕ 스칼라(스칼라는 블록 고윳값과 겹치지 않음)
    또는 비대각이 모두 0이 아닌 조밀한 후보 중 하나다. 어느 쪽이든
    고윳값이 모두 단순(중복도 1)이다.
    """
    if rows != cols or rows not in (2, 3):
        raise ParameterSamplingError("small_integer_spectrum_symmetric는 2x2/3x3만 지원합니다.")
    if mode != "legacy":
        return _pick_extended("small_integer_spectrum_symmetric", _symmetric_candidates(rows),
                              rows, cols, rng, allowed)
    result = sp.zeros(rows)
    diagonal = rng.randint(-2, 2)
    off_diagonal = rng.choice((-2, -1, 1, 2))
    result[0, 0] = result[1, 1] = diagonal
    result[0, 1] = result[1, 0] = off_diagonal
    if rows == 3:
        result[2, 2] = rng.randint(-3, 3)
    permutation = rng.sample(range(rows), rows)
    return result.extract(permutation, permutation)


def _elementary_matrix(rows: int, cols: int, rng: Random) -> Any:
    """한 번의 기본행연산에 대응하는 진짜 기본행렬."""
    if rows != cols or rows < 2:
        raise ParameterSamplingError("elementary_matrix는 2차 이상 정사각행렬만 지원합니다.")
    result = sp.eye(rows)
    first, second = rng.sample(range(rows), 2)
    if rng.randrange(2):
        result.row_swap(first, second)
    else:
        result[first, second] = rng.choice((-3, -2, -1, 1, 2, 3))
    return result


def evaluate_derived_parameter(
    name: str,
    spec: ParameterSpec,
    generated: Mapping[str, Any],
    rng: Random,
) -> Any:
    """파생값을 계산한 뒤 선언한 타입·범위·선택지·제외값을 검증한다."""
    try:
        value = _evaluate_derived_parameter_impl(name, spec, generated, rng)
        if spec.type in {'expression', 'function', 'univariate_function',
                         'multivariate_function', 'transform_function', 'complex_function'}:
            if not isinstance(value, sp.Expr) or value.has(sp.nan, sp.oo, -sp.oo, sp.zoo):
                raise ParameterSamplingError(f'{name}: 유한한 SymPy 수식이 필요합니다.')
            return value
        if spec.type in {"matrix", "vector"}:
            if not isinstance(value, sp.MatrixBase):
                raise ParameterSamplingError(f"{name}: Matrix 결과가 필요합니다.")
            if spec.type == "vector" and value.cols != 1:
                raise ParameterSamplingError(f"{name}: 열벡터 결과가 필요합니다.")
            element = _element_spec(spec)
            for item in value:
                _validate_scalar(item, element)
            if spec.type == "matrix":
                valid_family = {
                    "general": True,
                    "square": value.rows == value.cols,
                    "symmetric": value.rows == value.cols and value == value.T,
                    "diagonal": value.rows == value.cols and value.is_diagonal() is True,
                }
                if not any(valid_family[family] for family in _families(spec)):
                    raise ParameterSamplingError(f"{name}: 파생 행렬이 allowed_families를 만족하지 않습니다.")
            elif spec.allowed_families:
                raise ParameterSamplingError("vector의 allowed_families는 미지원입니다.")
            return value
        # type='derived'는 반환 타입을 특정하지 않는다. 구체 타입 검증이 필요하면
        # type='integer' 등과 derived 설정을 함께 사용한다.
        return _validate_scalar(value, spec)
    except ParameterSamplingError:
        raise
    except Exception as exc:
        raise ParameterSamplingError(f"파생 파라미터 {name!r} 실행에 실패했습니다.") from exc


def _evaluate_derived_parameter_impl(
    name: str,
    spec: ParameterSpec,
    generated: Mapping[str, Any],
    rng: Random,
) -> Any:
    """다른 파라미터로부터 파생되는 값을 안전하게 계산한다."""

    derived = spec.derived

    if derived is None:
        raise ParameterSamplingError(
            f"파라미터 '{name}'에 derived 설정이 없습니다."
        )

    missing = [
        dependency
        for dependency in derived.depends_on
        if dependency not in generated
    ]

    if missing:
        raise ParameterSamplingError(
            f"파라미터 '{name}' 계산에 필요한 값이 "
            f"아직 생성되지 않았습니다: {', '.join(missing)}"
        )

    context = {
        dependency: generated[dependency]
        for dependency in derived.depends_on
    }

    if spec.type in {'expression', 'function', 'univariate_function',
                     'multivariate_function', 'transform_function', 'complex_function'}:
        defaults = ('x',)
        if spec.type == 'multivariate_function':
            defaults = ('x','y')
        elif spec.type == 'complex_function':
            defaults = ('z',)
        elif spec.type == 'transform_function':
            defaults = ('t',)
        for variable in _variables(spec, defaults, complex_variable=spec.type == 'complex_function'):
            if str(variable) in context:
                raise ParameterSamplingError('기호 이름과 파라미터 이름이 충돌합니다.')
            context[str(variable)] = variable

    if derived.engine == "registry":
        result = _evaluate_safe_expression(
            derived.expression,
            context,
            rng,
            allow_registry=True,
        )

    elif derived.engine == "sympy":
        result = _evaluate_safe_expression(
            derived.expression,
            context,
            rng,
            allow_registry=False,
        )

    elif derived.engine in {"python", "numpy"}:
        raise ParameterSamplingError(
            f"derived engine '{derived.engine}'은 "
            "아직 안전한 실행기가 구현되지 않았습니다."
        )

    else:
        raise ParameterSamplingError(
            f"지원하지 않는 derived engine입니다: "
            f"{derived.engine}"
        )

    if derived.selection is None:
        return result

    try:
        candidates = list(result)
    except TypeError as exc:
        raise ParameterSamplingError(
            f"파라미터 '{name}'의 selection을 적용할 수 없습니다."
        ) from exc

    if not candidates:
        raise ParameterSamplingError(
            f"파라미터 '{name}'의 파생 결과가 비어 있습니다."
        )

    if derived.selection == "first":
        return candidates[0]

    if derived.selection == "random":
        return rng.choice(candidates)

    raise ParameterSamplingError(
        f"지원하지 않는 selection입니다: "
        f"{derived.selection}"
    )


# ---------------------------------------------------------------------------
# 미적분·공업수학·확률통계용 샘플러
# ParameterSpec.extra 필드로 설정을 전달하며 새 Schema 파일은 필요하지 않다.
# ---------------------------------------------------------------------------


def _option(spec: ParameterSpec, name: str, default: Any = None) -> Any:
    return getattr(spec, name, default)


def _symbol(value: Any, *, integer: bool = False, complex_variable: bool = False) -> sp.Symbol:
    if isinstance(value, sp.Symbol):
        if integer and value.is_integer is not True:
            raise ParameterSamplingError('수열 인덱스에는 정수 기호가 필요합니다.')
        if not integer and not complex_variable and value.is_real is not True:
            raise ParameterSamplingError('실수 함수에는 real=True 기호가 필요합니다.')
        return value
    if not isinstance(value, str) or not value.isidentifier() or value.startswith('_'):
        raise ParameterSamplingError('변수 이름은 유효한 공개 식별자여야 합니다.')
    if integer:
        return sp.Symbol(value, integer=True, positive=True)
    if complex_variable:
        return sp.Symbol(value)
    return sp.Symbol(value, real=True)


def _variables(spec: ParameterSpec, default: tuple[str, ...], *, complex_variable: bool = False) -> tuple[sp.Symbol, ...]:
    names = _option(spec, 'variables', None)
    if names is None:
        names = [_option(spec, 'variable', default[0])] if len(default) == 1 else list(default)
    if not isinstance(names, (list, tuple)) or not 1 <= len(names) <= 3:
        raise ParameterSamplingError('variables는 서로 다른 변수 1~3개의 목록이어야 합니다.')
    variables = tuple(_symbol(name, complex_variable=complex_variable) for name in names)
    if len(set(variables)) != len(variables):
        raise ParameterSamplingError('변수 이름이 중복됩니다.')
    return variables


def _family(spec: ParameterSpec, rng: Random, allowed: set[str], default: str) -> str:
    selected = _option(spec, 'family', None)
    if spec.generator is not None:
        if selected is not None and selected != spec.generator:
            raise ParameterSamplingError('family와 generator가 서로 다릅니다.')
        selected = spec.generator
    candidates = list(spec.allowed_families) or [selected or default]
    if selected is not None:
        if selected not in candidates:
            raise ParameterSamplingError('family가 allowed_families에 없습니다.')
        candidates = [selected]
    unknown = set(candidates) - allowed
    if unknown:
        raise ParameterSamplingError(f'미지원 함수/분포족: {sorted(unknown)}')
    return rng.choice(candidates)


def _coefficient_spec(spec: ParameterSpec) -> ParameterSpec:
    return _scalar_options(spec, "coefficient")


def _coeff(spec: ParameterSpec, rng: Random, *, nonzero: bool = False) -> Any:
    scalar = _coefficient_spec(spec)
    if nonzero:
        scalar = scalar.model_copy(update={'exclude': [*scalar.exclude, 0]})
    return sample_scalar(scalar, rng)


def _degree(spec: ParameterSpec, rng: Random) -> int:
    fixed = _option(spec, 'degree', None)
    lower = _integer(fixed if fixed is not None else _option(spec, 'degree_min', 1), 'degree_min')
    upper = _integer(fixed if fixed is not None else _option(spec, 'degree_max', 3), 'degree_max')
    if not 0 <= lower <= upper <= 8:
        raise ParameterSamplingError('다항식 차수는 0~8의 범위여야 합니다.')
    return rng.randint(lower, upper)


def _generated_function(spec: ParameterSpec, rng: Random, variables: tuple[sp.Symbol, ...], family: str) -> sp.Expr:
    x = variables[0]
    if family == 'polynomial':
        degree = _degree(spec, rng)
        # 상수항은 한 번만 생성하여 다변수에서도 계수 범위를 보존한다.
        result = _coeff(spec, rng, nonzero=degree == 0)
        for variable in variables:
            for power in range(1, degree + 1):
                result += _coeff(spec, rng, nonzero=power == degree) * variable**power
        return sp.expand(result)
    if len(variables) != 1:
        raise ParameterSamplingError('다변수 자동 함수족은 polynomial만 지원합니다.')
    a = _coeff(spec, rng, nonzero=True)
    b = _coeff(spec, rng)
    if family == 'rational':
        return (a*x + b)/(x + _coeff(spec, rng))
    if family == 'exponential':
        return a*sp.exp(_coeff(spec, rng, nonzero=True)*x) + b
    if family == 'logarithmic':
        return a*sp.log(x + b)
    if family == 'trigonometric':
        return a*rng.choice([sp.sin, sp.cos])(_coeff(spec, rng, nonzero=True)*x) + b
    if family == 'gaussian':
        return a*sp.exp(-rng.randint(1, 3)*x**2)
    raise ParameterSamplingError(f'미지원 함수족: {family}')


def sample_univariate_function(spec: ParameterSpec, generated: Mapping[str, Any], rng: Random) -> Any:
    """작은 일변수 SymPy 식을 반환한다. 정의역은 Rule의 별도 interval로 선언한다.

    variable='x', degree_min/max, min/max(계수 범위), allowed_families를 사용한다.
    표현식 문자열을 eval/sympify로 실행하지 않는다.
    """
    variables = _variables(spec, ('x',))
    if len(variables) != 1:
        raise ParameterSamplingError('일변수 함수에는 변수 하나가 필요합니다.')
    family = _family(spec, rng, {'polynomial','rational','exponential','logarithmic','trigonometric'}, 'polynomial')
    return _generated_function(spec, rng, variables, family)


def _reference(value: Any, generated: Mapping[str, Any]) -> Any:
    if isinstance(value, str):
        if value not in generated:
            raise ParameterSamplingError(f'선언하고 먼저 생성해야 할 참조: {value}')
        return generated[value]
    return value


def sample_interval(spec: ParameterSpec, generated: Mapping[str, Any], rng: Random) -> sp.Interval:
    """lower/upper로 고정값 또는 파라미터 이름을 지정한다. 없으면 두 끝점을 뽑는다."""
    if spec.generator is not None or spec.allowed_families:
        raise ParameterSamplingError('interval에는 generator/allowed_families를 사용하지 않습니다.')
    lower, upper = _option(spec, 'lower'), _option(spec, 'upper')
    if (lower is None) != (upper is None):
        raise ParameterSamplingError('lower와 upper는 함께 지정해야 합니다.')
    if lower is None:
        scalar = _coefficient_spec(spec)
        a = sample_scalar(scalar, rng)
        second = scalar.model_copy(update={'exclude': [*scalar.exclude, a]})
        b = sample_scalar(second, rng)
        lower, upper = sorted((a, b))
    else:
        lower = _number(_reference(lower, generated))
        upper = _number(_reference(upper, generated))
    if not lower < upper:
        raise ParameterSamplingError('구간은 lower < upper여야 합니다.')
    left_open = _option(spec, 'left_open', False)
    right_open = _option(spec, 'right_open', False)
    if type(left_open) is not bool or type(right_open) is not bool:
        raise ParameterSamplingError('구간의 개폐 설정은 bool이어야 합니다.')
    return sp.Interval(lower, upper, left_open=left_open, right_open=right_open)


def sample_sequence(spec: ParameterSpec, generated: Mapping[str, Any], rng: Random) -> dict[str, Any]:
    """일반항·인덱스·시작점·분류를 반환한다. geometric/p_series/arithmetic 지원."""
    n = _symbol(_option(spec, 'index', 'n'), integer=True)
    start = _integer(_reference(_option(spec, 'start', 1), generated), 'start')
    if start < 1:
        raise ParameterSamplingError('수열의 start는 1 이상이어야 합니다.')
    family = _family(spec, rng, {'geometric','p_series','arithmetic'}, 'geometric')
    a = _coeff(spec, rng, nonzero=True)
    if family == 'geometric':
        ratio = _option(spec, 'ratio', None)
        ratio = sp.Rational(rng.choice([-3,-2,-1,1,2,3]), 4) if ratio is None else _number(_reference(ratio, generated))
        term = a*ratio**(n-start)
    elif family == 'p_series':
        p = _integer(_reference(_option(spec, 'power', 2), generated), 'power')
        term = a/n**p
    else:
        term = a + _coeff(spec, rng)*(n-start)
    return {'term': term, 'index': n, 'start': start, 'family': family}


def sample_multivariate_function(spec: ParameterSpec, generated: Mapping[str, Any], rng: Random) -> sp.Expr:
    variables = _variables(spec, ('x','y'))
    if len(variables) < 2:
        raise ParameterSamplingError('다변수 함수에는 2~3개 변수가 필요합니다.')
    family = _family(spec, rng, {'polynomial'}, 'polynomial')
    return _generated_function(spec, rng, variables, family)


def sample_integration_region(spec: ParameterSpec, generated: Mapping[str, Any], rng: Random) -> dict[str, Any]:
    """직교좌표의 직사각형/직육면체 또는 2차원 삼각형 영역.

    box: variables=['x','y'], bounds=[[0,2],[0,3]] (숫자/참조 이름).
    triangle: extent=2 -> 0<=x<=2, 0<=y<=2-x. bounds 순서는 바깥 변수부터다.
    """
    variables = _variables(spec, ('x','y'))
    family = _family(spec, rng, {'box','triangle'}, 'box')
    if _option(spec, 'coordinate_system', 'cartesian') != 'cartesian':
        raise ParameterSamplingError('현재 영역 샘플러는 직교좌표만 지원합니다.')
    if family == 'triangle':
        if len(variables) != 2:
            raise ParameterSamplingError('triangle에는 변수 2개가 필요합니다.')
        extent = _number(_reference(_option(spec, 'extent', rng.randint(1, 4)), generated))
        if extent <= 0:
            raise ParameterSamplingError('extent는 양수여야 합니다.')
        x,y = variables
        bounds = ((x, sp.Integer(0), extent), (y, sp.Integer(0), extent-x))
    else:
        raw = _option(spec, 'bounds', None)
        if raw is None:
            raw = [[0, rng.randint(1,4)] for _ in variables]
        if not isinstance(raw, (list,tuple)) or len(raw) != len(variables):
            raise ParameterSamplingError('bounds 수와 변수 수가 다릅니다.')
        bounds = []
        for variable, pair in zip(variables, raw):
            if not isinstance(pair,(list,tuple)) or len(pair) != 2:
                raise ParameterSamplingError('각 경계에는 lower/upper가 필요합니다.')
            lower,upper = (_number(_reference(v,generated)) for v in pair)
            if not lower < upper:
                raise ParameterSamplingError('적분 영역의 lower < upper 조건이 필요합니다.')
            bounds.append((variable,lower,upper))
        bounds = tuple(bounds)
    return {'variables': variables, 'bounds': bounds, 'coordinate_system': 'cartesian', 'family': family}


def sample_vector_field(spec: ParameterSpec, generated: Mapping[str, Any], rng: Random) -> sp.Matrix:
    variables = _variables(spec, ('x','y','z'))
    family = _family(spec, rng, {'polynomial'}, 'polynomial')
    return Matrix([_generated_function(spec,rng,variables,family) for _ in variables])


def sample_differential_equation(spec: ParameterSpec, generated: Mapping[str, Any], rng: Random) -> dict[str, Any]:
    """상수계수 선형 1/2차 ODE와 같은 점에서의 초기조건을 생성한다.

    반환값: equation(Eq), variable, function, order, initial_conditions(list).
    ODE 시스템·PDE·경계값 문제를 임의로 추측하지 않는다.
    """
    family = _family(spec, rng, {'linear_constant'}, 'linear_constant')
    variables = _variables(spec, ('t',))
    if len(variables) != 1:
        raise ParameterSamplingError('ODE에는 독립변수 하나가 필요합니다.')
    t = variables[0]
    order = _integer(_option(spec, 'order', 1), 'order')
    if order not in (1,2):
        raise ParameterSamplingError('ODE 자동 생성 차수는 1 또는 2입니다.')
    name = _option(spec, 'function_name', 'y')
    if not isinstance(name,str) or not name.isidentifier() or name.startswith('_'):
        raise ParameterSamplingError('미지함수 이름이 올바르지 않습니다.')
    y = sp.Function(name)(t)
    lhs = sp.diff(y,t,order)
    for k in range(order):
        lhs += _coeff(spec,rng)*sp.diff(y,t,k)
    point = _number(_reference(_option(spec,'initial_point',0),generated))
    conditions = [{'order':k, 'point':point, 'value':_coeff(spec,rng)} for k in range(order)]
    return {'equation':sp.Eq(lhs,_coeff(spec,rng)), 'variable':t, 'function':y,
            'order':order, 'initial_conditions':conditions, 'family':family}


def sample_transform_function(spec: ParameterSpec, generated: Mapping[str, Any], rng: Random) -> sp.Expr:
    variables = _variables(spec, ('t',))
    if len(variables) != 1:
        raise ParameterSamplingError('변환 함수에는 변수 하나가 필요합니다.')
    family = _family(spec,rng,{'polynomial','exponential','trigonometric','gaussian'},'exponential')
    return _generated_function(spec,rng,variables,family)


def sample_complex_function(spec: ParameterSpec, generated: Mapping[str, Any], rng: Random) -> sp.Expr:
    variables = _variables(spec, ('z',), complex_variable=True)
    if len(variables) != 1:
        raise ParameterSamplingError('복소함수에는 변수 하나가 필요합니다.')
    family = _family(spec,rng,{'polynomial','rational','exponential','trigonometric'},'polynomial')
    return _generated_function(spec,rng,variables,family)


def sample_probability_distribution(spec: ParameterSpec, generated: Mapping[str, Any], rng: Random) -> dict[str, Any]:
    """분포족과 모수를 반환한다. sampling distribution 옵션과 문제의 분포족은 별개다.

    family='binomial', parameters={'n':5,'p':'p'}처럼 참조 이름을 사용할 수 있다.
    모수 검사는 constraint_evaluator.is_valid_probability_distribution이 담당한다.
    """
    family = _family(spec,rng,{'bernoulli','binomial','poisson','normal','uniform','exponential'},'binomial')
    raw = _option(spec,'parameters',{})
    if not isinstance(raw, Mapping):
        raise ParameterSamplingError('분포의 parameters는 객체여야 합니다.')
    defaults = {'bernoulli':{'p':sp.Rational(rng.randint(1,9),10)},
                'binomial':{'n':rng.randint(2,8),'p':sp.Rational(rng.randint(1,9),10)},
                'poisson':{'rate':rng.randint(1,4)},
                'normal':{'mu':rng.randint(-3,3),'sigma':rng.randint(1,3)},
                'uniform':{'lower':0,'upper':rng.randint(1,5)},
                'exponential':{'rate':rng.randint(1,4)}}[family]
    if set(raw)-set(defaults):
        raise ParameterSamplingError(f'해당 분포의 미지원 모수: {set(raw)-set(defaults)}')
    parameters = {key:_number(_reference(raw.get(key,value),generated)) for key,value in defaults.items()}
    p = parameters.get('p')
    if p is not None and not 0 <= p <= 1:
        raise ParameterSamplingError('확률 p는 0~1이어야 합니다.')
    if family=='binomial' and (parameters['n'].is_Integer is not True or parameters['n']<0):
        raise ParameterSamplingError('이항분포 n은 음이 아닌 정수여야 합니다.')
    for key in ('sigma','rate'):
        if key in parameters and parameters[key]<=0:
            raise ParameterSamplingError(f'{key}는 양수여야 합니다.')
    if family=='uniform' and not parameters['lower']<parameters['upper']:
        raise ParameterSamplingError('균등분포 lower < upper 조건이 필요합니다.')
    return {'family':family,'parameters':parameters}


def sample_statistical_dataset(spec: ParameterSpec, generated: Mapping[str, Any], rng: Random) -> Any:
    """numeric_data를 list 또는 행 단위 list로 반환한다.

    shape.size로 표본 수, variable_count로 열 수를 지정한다(최대 10000 x 20).
    data_family='uniform'은 원소 조건을 적용하고 'normal'은 실수 정규표본을 만든다.
    표본 자체에 독립성/정규성의 증명이 포함된 것으로 취급하지 않는다.
    """
    if spec.generator is not None or spec.allowed_families:
        raise ParameterSamplingError('numeric_data에는 data_family를 사용하세요.')
    shape = resolve_shape('dataset',spec.shape,spec,generated,rng)
    size = shape.get('size',shape.get('length'))
    columns = _integer(_option(spec,'variable_count',1),'variable_count')
    if size is None or not 1<=size<=10000 or not 1<=columns<=20:
        raise ParameterSamplingError('표본 수 1~10000, 열 수 1~20을 명시해야 합니다.')
    family = _option(spec,'data_family','uniform')
    element = _element_spec(spec)
    if family=='uniform':
        rows = [[sample_scalar(element,rng) for _ in range(columns)] for _ in range(size)]
    elif family=='normal':
        if spec.element_type not in (None,'real'):
            raise ParameterSamplingError('정규표본의 element_type은 real이어야 합니다.')
        mu = float(_number(_reference(_option(spec,'mu',0),generated)))
        sigma = float(_number(_reference(_option(spec,'sigma',1),generated)))
        if not math.isfinite(mu) or not math.isfinite(sigma) or sigma<=0:
            raise ParameterSamplingError('유한한 평균과 양의 표준편차가 필요합니다.')
        element = element.model_copy(update={'type':'real'})
        rows = [[_validate_scalar(rng.gauss(mu,sigma),element) for _ in range(columns)] for _ in range(size)]
    else:
        raise ParameterSamplingError(f'미지원 표본 생성 방식: {family}')
    if columns==1:
        return [row[0] for row in rows]
    return rows


NEW_TYPE_SAMPLERS = {
    'expression':sample_univariate_function, 'function':sample_univariate_function,
    'univariate_function':sample_univariate_function, 'interval':sample_interval,
    'sequence':sample_sequence, 'series':sample_sequence,
    'multivariate_function':sample_multivariate_function,
    'integration_region':sample_integration_region, 'vector_field':sample_vector_field,
    'differential_equation':sample_differential_equation,
    'transform_function':sample_transform_function, 'complex_function':sample_complex_function,
    'probability_distribution':sample_probability_distribution,
    'numeric_data':sample_statistical_dataset, 'statistical_dataset':sample_statistical_dataset,
}

# eval 없이 사용할 수 있는 파생 수식 함수. 기존 선형대수 함수 계약은 유지한다.
SYMBOLIC_DERIVED_FUNCTIONS = {
    'sin':sp.sin, 'cos':sp.cos, 'exp':sp.exp, 'log':sp.log, 'sqrt':sp.sqrt,
    'Abs':sp.Abs, 'diff':sp.diff,
}


def step1_seed_allowed(template, seed: int) -> bool:
    """비싼 고유값 계산에 앞서 정수 고유값이 있는 표본을 선택한다.

    네 유형에만 적용하는 연습용 정책이다. 난수 생성 규칙을 바꾸지 않으므로
    같은 템플릿과 실제 seed로 기존 생성기를 호출해 결과를 재현할 수 있다.
    """
    if template.classification.problem_type not in {
        "eigenvalue_calculation", "matrix_diagonalization",
        "orthogonal_diagonalization_calculation", "spectral_decomposition_calculation"
    }:
        return True
    # 2·3차 정수 행렬의 특성다항식이 유리수 범위에서 일차식으로 분해되는지 본다.
    try:
        a = sample_parameters(template.parameters, seed=seed)["A"]
        return all(f.degree() == 1 for f, _ in a.charpoly().factor_list()[1])
    except ParameterSamplingError:
        return False
