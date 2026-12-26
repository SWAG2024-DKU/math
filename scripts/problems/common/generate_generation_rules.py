"""5과목 GenerationRule catalog 생성·동기화 및 보완 Rule 반영.

기존 문제 설계를 보존하고 초안의 누락 메타데이터만 보완한다.
--rule-overrides에는 GenerationRuleCatalog 형식의 JSON을 지정한다.
과목별 실행 엔진·수학 검증기는 별도 구현 대상이며, 이 스크립트의 실행만으로
초안이 실행 가능하거나 검수 완료 상태로 승격되지는 않는다.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.schemas.concept import Concept, ConceptCatalog
from app.schemas.generation_rule import GenerationRule, GenerationRuleCatalog


from scripts.problems.linear_algebra.linear_algebra_diversity_profiles import (
    POLICY_VERSION, apply_policy, get_policy, validate_candidate,
)


DEFAULT_CONCEPT_DIR = PROJECT_ROOT / "data" / "concepts"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "generation_rules"

AUTO_NOTE = (
    "Concept generation_profile과 수학 메타데이터에서 자동 생성한 초안. "
    "parameter_spec, answer_spec.expression, construction을 실제 생성 엔진 연결 전에 검토해야 한다."
)

DEFAULT_DIFFICULTY_FACTORS = {
    "parameter_complexity": "파라미터 범위/차원/항의 수를 증가시켜 조절",
    "operation_steps": "필요 계산 단계 수를 증가시켜 조절",
}

SQUARE_MATRIX_KEYWORDS = (
    "determinant",
    "eigen",
    "inverse",
    "diagonal",
    "trace",
    "characteristic",
    "positive_definite",
    "spectral_decomposition",
    "lu_factorization",
)

PARAMETER_LIBRARY: dict[str, dict[str, Any]] = {
    "input": {
        "type": "symbolic_input",
        "description": "해당 problem_type에 필요한 입력값. 세부 샘플러 규칙은 후속 검토 필요",
    },
    "f": {
        "type": "expression",
        "description": "문제 유형에 적합한 단순 함수/수식",
        "allowed_families": [
            "polynomial",
            "rational",
            "exponential",
            "logarithmic",
            "trigonometric",
        ],
    },
    "A": {
        "type": "matrix",
        "description": "문제 유형에 맞는 작은 정수/유리수 행렬",
        "shape": {
            "rows": {"min": 2, "max": 4},
            "cols": {"min": 2, "max": 4},
        },
        "element_type": "integer",
        "element_min": -5,
        "element_max": 5,
    },
    "B": {
        "type": "matrix",
        "description": "A와 연산 가능한 작은 정수/유리수 행렬",
        "shape": {
            "rows": {"min": 2, "max": 4},
            "cols": {"min": 2, "max": 4},
        },
        "element_type": "integer",
        "element_min": -5,
        "element_max": 5,
    },
    "u": {
        "type": "vector",
        "description": "작은 정수 성분을 갖는 벡터",
        "shape": {"dimension": {"min": 2, "max": 3}},
        "element_type": "integer",
        "element_min": -5,
        "element_max": 5,
    },
    "v": {
        "type": "vector",
        "description": "u와 호환되는 차원의 벡터",
        "shape": {"dimension": "u.dimension"},
        "depends_on": ["u"],
        "element_type": "integer",
        "element_min": -5,
        "element_max": 5,
    },
    "equation": {
        "type": "equation",
        "description": "문제 유형에 맞는 미분방정식/변환 문제",
    },
    "data": {
        "type": "numeric_data",
        "description": "통계 문제 유형에 맞는 표본 또는 요약 통계량",
        "shape": {"size": {"min": 3, "max": 30}},
    },
}

SYMBOL_LIBRARY: dict[str, dict[str, Any]] = {
    "x": {
        "role": "independent_variable",
        "description": "주 독립변수",
    },
    "t": {
        "role": "independent_variable",
        "description": "시간 또는 주 독립변수",
    },
    "n": {
        "role": "index",
        "assumptions": {"integer": True, "nonnegative": True},
        "description": "수열·급수의 인덱스",
    },
}


class GenerationRuleBuildError(RuntimeError):
    pass


def _unique(items: Iterable[Any]) -> list[Any]:
    result: list[Any] = []
    for item in items:
        if item not in result:
            result.append(item)
    return result


def _resolve_path(path: Path) -> Path:
    return path if path.is_absolute() else PROJECT_ROOT / path


def _load_concept_groups(
    concept_dir: Path,
    *,
    subject_filter: str | None = None,
) -> dict[tuple[str, str], list[Concept]]:
    """Concept JSON을 검증하고 (subject_id, problem_type)별로 묶는다."""

    groups: dict[tuple[str, str], list[Concept]] = defaultdict(list)

    files = sorted(concept_dir.rglob("*.json"))
    if not files:
        raise GenerationRuleBuildError(
            f"Concept JSON을 찾을 수 없습니다: {concept_dir}"
        )

    for path in files:
        with path.open("r", encoding="utf-8") as file:
            raw = json.load(file)

        catalog = ConceptCatalog.model_validate(raw)
        subject_id = catalog.subject.subject_id

        if subject_filter and subject_id != subject_filter:
            continue

        for concept in catalog.concepts:
            profile = concept.generation_profile
            if not profile.enabled:
                continue

            for problem_type in profile.supported_problem_types:
                groups[(subject_id, problem_type)].append(concept)

    return groups


def _normalize_legacy_constraint_encoding(rule: GenerationRule) -> GenerationRule:
    """JSON object가 문자열로 이중 저장된 기존 Constraint만 안전하게 변환한다."""

    data = rule.model_dump(mode="python", exclude_unset=True)
    changed = False

    for constraint in data.get("constraints", []):
        expression = constraint.get("expression")
        if not isinstance(expression, str):
            continue

        try:
            decoded = json.loads(expression)
        except json.JSONDecodeError:
            continue

        if not isinstance(decoded, dict):
            continue
        if not {"constraint_id", "rule"}.issubset(decoded):
            continue

        constraint["expression"] = decoded
        changed = True

    return GenerationRule.model_validate(data) if changed else rule


def _load_existing_rules(
    rule_dir: Path,
) -> dict[tuple[str, str], GenerationRule]:
    """현재 Rule catalog을 읽는다. 기존 curated/reviewed Rule 보존에 사용한다."""

    existing: dict[tuple[str, str], GenerationRule] = {}

    if not rule_dir.exists():
        return existing

    for path in sorted(rule_dir.glob("*.json")):
        if path.name == "manifest.json":
            continue

        with path.open("r", encoding="utf-8") as file:
            raw = json.load(file)

        catalog = GenerationRuleCatalog.model_validate(raw)
        if catalog.rule_count != len(catalog.rules):
            raise GenerationRuleBuildError(
                f"rule_count 불일치: {path} "
                f"({catalog.rule_count} != {len(catalog.rules)})"
            )

        for rule in catalog.rules:
            key = (rule.subject_id, rule.problem_type)
            if key in existing:
                raise GenerationRuleBuildError(
                    "중복 Generation Rule이 있습니다: "
                    f"{rule.subject_id} / {rule.problem_type}"
                )
            existing[key] = rule

    return existing


def _aggregate_metadata(concepts: list[Concept]) -> dict[str, Any]:
    if not concepts:
        raise GenerationRuleBuildError("빈 Concept 그룹입니다.")

    source_concept_ids = sorted({concept.concept_id for concept in concepts})
    source_formula_ids = sorted(
        {
            formula.formula_id
            for concept in concepts
            for formula in concept.formulas
            if formula.formula_id
        }
    )
    supported_answer_types = sorted(
        {
            answer_type
            for concept in concepts
            for answer_type in concept.generation_profile.supported_answer_types
        }
    )
    validators = sorted(
        {
            validator
            for concept in concepts
            for validator in concept.generation_profile.recommended_validators
        }
    )

    semantic_structure = _unique(
        objective.description
        for concept in concepts
        for objective in concept.learning_objectives
        if objective.description
    )[:4]

    constraints: list[dict[str, Any]] = []
    seen_conditions: set[str] = set()
    for concept in concepts:
        for condition in concept.application_conditions:
            rule = condition.rule
            condition_key = json.dumps(
                {
                    "left": rule.property,
                    "operator": rule.operator,
                    "right": rule.value,
                    "description": condition.description,
                },
                ensure_ascii=False,
                sort_keys=True,
                default=str,
            )
            if condition_key in seen_conditions:
                continue

            seen_conditions.add(condition_key)
            item = {
                "type": "concept_application_condition",
                "expression": {
                    "constraint_id": (
                        f"auto.{concept.concept_id}.{len(constraints) + 1}"
                    ),
                    "scope": "generation",
                    "description": condition.description,
                    "rule": {
                        "left": rule.property,
                        "operator": rule.operator,
                        "right": rule.value,
                    },
                    "on_failure": "resample",
                },
                "required": True,
                "description": condition.description,
            }
            constraints.append(item)
            if len(constraints) >= 12:
                break
        if len(constraints) >= 12:
            break

    difficulty_min = min(
        concept.generation_profile.difficulty_range.min
        for concept in concepts
    )
    difficulty_max = max(
        concept.generation_profile.difficulty_range.max
        for concept in concepts
    )

    return {
        "source_concept_ids": source_concept_ids,
        "source_formula_ids": source_formula_ids,
        "supported_answer_types": supported_answer_types,
        "validators": validators,
        "semantic_structure": semantic_structure,
        "constraints": constraints,
        "difficulty_min": difficulty_min,
        "difficulty_max": difficulty_max,
    }


def _fallback_parameter_names(subject_id: str, problem_type: str) -> list[str]:
    """
    신규 problem_type용 보수적 추론.

    기존 Rule이 있으면 그 parameter_spec을 그대로 보존한다. 이 함수는
    아직 Rule이 전혀 없는 신규 problem_type에만 사용되며, 자동 초안은
    executable=False / manual_review_required=True로 생성된다.
    """

    text = problem_type.lower()

    if subject_id == "probability_statistics":
        return ["data"]

    matrix_keywords = (
        "matrix",
        "eigen",
        "determinant",
        "rank",
        "svd",
        "pseudoinverse",
        "decomposition",
    )
    vector_keywords = (
        "vector",
        "dot_product",
        "cross_product",
        "projection",
        "orthogonality",
        "normal_line",
        "surface_normal",
    )
    vector_pair_keywords = (
        "dot_product",
        "cross_product",
        "projection",
        "orthogonality",
        "angle",
        "area_via_cross_product",
    )
    equation_keywords = (
        "ode",
        "pde",
        "differential_equation",
        "laplace",
        "boundary_condition",
    )
    function_keywords = (
        "derivative",
        "differentiation",
        "integral",
        "limit",
        "series",
        "optimization",
        "function",
        "extrema",
    )

    names: list[str] = []

    if any(keyword in text for keyword in matrix_keywords):
        names.append("A")
        if "matrix_multiplication" in text:
            names.append("B")

    if any(keyword in text for keyword in vector_keywords):
        names.append("u")
        if any(keyword in text for keyword in vector_pair_keywords):
            names.append("v")

    if any(keyword in text for keyword in function_keywords):
        names.append("f")

    if any(keyword in text for keyword in equation_keywords):
        names.append("equation")

    return _unique(names) or ["input"]


def _fallback_parameter_spec(subject_id: str, problem_type: str) -> dict[str, Any]:
    specs = {
        name: copy.deepcopy(PARAMETER_LIBRARY[name])
        for name in _fallback_parameter_names(subject_id, problem_type)
    }

    text = problem_type.lower()
    if "A" in specs and any(
        keyword in text for keyword in SQUARE_MATRIX_KEYWORDS
    ):
        specs["A"]["shape"] = {
            "rows": {"min": 2, "max": 4},
            "cols": "A.rows",
        }

    if "A" in specs and "B" in specs and "matrix_multiplication" in text:
        specs["B"]["shape"] = {
            "rows": "A.cols",
            "cols": {"min": 2, "max": 4},
        }
        specs["B"]["depends_on"] = ["A"]

    if "A" in specs and problem_type == "eigenvector_calculation":
        specs["lambda_val"] = {
            "type": "derived",
            "description": "A의 고윳값 중 하나",
            "depends_on": ["A"],
            "derived": {
                "depends_on": ["A"],
                "expression": "choose_eigenvalue(A)",
                "engine": "registry",
                "selection": "uniform",
            },
        }

    return specs


def _fallback_symbol_spec(subject_id: str, problem_type: str) -> dict[str, Any]:
    """신규 초안에 필요한 비샘플링 수학 기호를 보수적으로 선언한다."""

    text = problem_type.lower()
    symbols: dict[str, Any] = {}

    function_keywords = (
        "derivative",
        "differentiation",
        "integral",
        "limit",
        "series",
        "optimization",
        "function",
        "extrema",
    )
    if any(keyword in text for keyword in function_keywords):
        symbols["x"] = copy.deepcopy(SYMBOL_LIBRARY["x"])

    if any(keyword in text for keyword in ("ode", "laplace", "time", "motion")):
        symbols["t"] = copy.deepcopy(SYMBOL_LIBRARY["t"])

    if "series" in text or "sequence" in text:
        symbols["n"] = copy.deepcopy(SYMBOL_LIBRARY["n"])

    return symbols


def _legacy_range_to_shape(
    spec: dict[str, Any],
    minimum_key: str,
    maximum_key: str,
) -> int | dict[str, int] | None:
    minimum = spec.get(minimum_key)
    maximum = spec.get(maximum_key)
    if not isinstance(minimum, int) or not isinstance(maximum, int):
        return None

    spec.pop(minimum_key, None)
    spec.pop(maximum_key, None)
    if minimum == maximum:
        return minimum
    return {"min": minimum, "max": maximum}


def _migrate_draft_structure(
    data: dict[str, Any],
    *,
    subject_id: str,
    problem_type: str,
) -> None:
    """draft_auto의 기존 평면형 파라미터를 신규 Schema로 자동 변환한다."""

    parameters = data.setdefault("parameter_spec", {})
    symbols = data.setdefault("symbol_spec", {})
    moved_symbols: set[str] = set()

    for name, spec in list(parameters.items()):
        if spec.get("type") == "symbol":
            fallback = copy.deepcopy(
                SYMBOL_LIBRARY.get(
                    name,
                    {
                        "role": "independent_variable",
                        "description": spec.get("description"),
                    },
                )
            )
            symbols.setdefault(name, fallback)
            parameters.pop(name)
            moved_symbols.add(name)
            continue

        if spec.get("shape") is not None:
            continue

        if spec.get("type") == "matrix":
            rows = _legacy_range_to_shape(spec, "rows_min", "rows_max")
            cols = _legacy_range_to_shape(spec, "cols_min", "cols_max")
            shape = {
                key: value
                for key, value in (("rows", rows), ("cols", cols))
                if value is not None
            }
            if shape:
                spec["shape"] = shape
        elif spec.get("type") == "vector":
            dimension = _legacy_range_to_shape(
                spec,
                "dimension_min",
                "dimension_max",
            )
            if dimension is not None:
                spec["shape"] = {"dimension": dimension}
        elif spec.get("type") == "numeric_data":
            size = _legacy_range_to_shape(spec, "size_min", "size_max")
            if size is not None:
                spec["shape"] = {"size": size}

    required_objects = data.get("construction", {}).get("required_objects", [])
    if moved_symbols:
        data["construction"]["required_objects"] = [
            name for name in required_objects if name not in moved_symbols
        ]

    fallback_symbols = _fallback_symbol_spec(subject_id, problem_type)
    for name, spec in fallback_symbols.items():
        if name not in parameters:
            symbols.setdefault(name, spec)

    text = problem_type.lower()
    if "A" in parameters and any(
        keyword in text for keyword in SQUARE_MATRIX_KEYWORDS
    ):
        if parameters["A"].get("shape") is None:
            parameters["A"]["shape"] = {}
        shape = parameters["A"]["shape"]
        if shape.get("rows") is not None:
            shape.setdefault("cols", "A.rows")

    if "A" in parameters and "B" in parameters and "matrix_multiplication" in text:
        if parameters["B"].get("shape") is None:
            parameters["B"]["shape"] = {}
        shape = parameters["B"]["shape"]
        shape.setdefault("rows", "A.cols")
        if shape.get("rows") == "A.cols":
            parameters["B"]["depends_on"] = _unique(
                [*parameters["B"].get("depends_on", []), "A"]
            )

    if "u" in parameters and "v" in parameters:
        if parameters["v"].get("shape") is None:
            parameters["v"]["shape"] = {}
        shape = parameters["v"]["shape"]
        shape.setdefault("dimension", "u.dimension")
        if shape.get("dimension") == "u.dimension":
            parameters["v"]["depends_on"] = _unique(
                [*parameters["v"].get("depends_on", []), "u"]
            )


def _ensure_linear_algebra_matrix_multiplication_shape(
    data: dict[str, Any],
) -> None:
    """기존 curated Rule에도 AB의 행렬 크기 관계를 채운다.

    A의 이미 검수한 크기와 B의 열 크기는 유지한다. B.rows만 A.cols에
    연결하며, 명시적인 의존관계도 기록한다. 재실행해도 같은 결과가 나온다.
    """

    if (data.get("subject_id"), data.get("problem_type")) != (
        "linear_algebra", "matrix_multiplication"
    ):
        return

    parameters = data.get("parameter_spec", {})
    left, right = parameters.get("A"), parameters.get("B")
    if not isinstance(left, dict) or not isinstance(right, dict):
        raise GenerationRuleBuildError(
            "linear_algebra/matrix_multiplication: A와 B 파라미터가 필요합니다."
        )
    if left.get("type") != "matrix" or right.get("type") != "matrix":
        raise GenerationRuleBuildError(
            "linear_algebra/matrix_multiplication: A와 B는 행렬이어야 합니다."
        )

    left_shape = left.setdefault("shape", {})
    right_shape = right.setdefault("shape", {})
    if not isinstance(left_shape, dict) or not isinstance(right_shape, dict):
        raise GenerationRuleBuildError(
            "linear_algebra/matrix_multiplication: shape는 객체여야 합니다."
        )
    left_shape.setdefault("rows", {"min": 2, "max": 3})
    left_shape.setdefault("cols", {"min": 2, "max": 3})
    if right_shape.setdefault("rows", "A.cols") != "A.cols":
        raise GenerationRuleBuildError("B.rows conflicts with A.cols")
    right_shape.setdefault("cols", {"min": 2, "max": 3})
    right["depends_on"] = _unique([*right.get("depends_on", []), "A"])


def _migrate_linear_algebra_runtime_requirements(data: dict[str, Any]) -> None:
    """열 가지 curated 선형대수 Rule의 실행 가능한 전제조건을 채운다.

    같은 JSON에 여러 번 실행해도 항목을 중복 추가하지 않는다. 기존 정답식,
    검증기 및 사용자가 작성한 Constraint는 보존한다.
    """

    if data.get("subject_id") != "linear_algebra":
        return

    problem_type = data.get("problem_type")
    parameters = data.get("parameter_spec", {})
    constraints = data.setdefault("constraints", [])

    def spec(name: str, expected_type: str) -> dict[str, Any]:
        value = parameters.get(name)
        if not isinstance(value, dict) or value.get("type") != expected_type:
            raise GenerationRuleBuildError(
                f"linear_algebra/{problem_type}: {name}은 "
                f"{expected_type} 파라미터여야 합니다."
            )
        return value

    def shape(name: str, expected_type: str, **dimensions: Any) -> dict[str, Any]:
        value = spec(name, expected_type)
        current = value.setdefault("shape", {})
        if not isinstance(current, dict):
            raise GenerationRuleBuildError(
                f"linear_algebra/{problem_type}: {name}.shape는 객체여야 합니다."
            )
        for field, dimension in dimensions.items():
            current.setdefault(field, dimension)
        return value

    def dependent_shape(name: str, expected_type: str, dependency: str, **dimensions: Any) -> None:
        value = shape(name, expected_type, **dimensions)
        value["depends_on"] = _unique([*value.get("depends_on", []), dependency])

    def require(expression: str | dict[str, Any], label: str) -> None:
        if any(c.get("expression") == expression for c in constraints if isinstance(c, dict)):
            return
        constraints.append({
            "type": "generation_precondition",
            "expression": expression,
            "required": True,
            "description": label,
        })

    def property_constraint(name: str, operator: str, label: str) -> None:
        require({
            "constraint_id": f"migration.{problem_type}.{name}.{operator}",
            "scope": "generation",
            "description": label,
            "rule": {"left": name, "operator": operator},
            "on_failure": "resample",
        }, label)

    square = {"rows": {"min": 2, "max": 3}, "cols": "A.rows"}

    if problem_type == "elementary_matrix_construction":
        spec("n", "integer")
        for name in ("source_row", "target_row"):
            spec(name, "integer")
            require(f"{name} < n", f"{name}은 n보다 작아야 한다.")
        # 서로 다른 행이라는 기존 조건을 삭제하지 않는다.

    elif problem_type == "lu_factorization":
        shape("A", "matrix", **square)
        property_constraint("A", "lu_without_pivoting", "A는 행 교환 없이 LU 분해 가능")

    elif problem_type == "gram_schmidt_orthogonalization":
        shape("V", "matrix", rows=3, cols=2)
        require("rank(V) == V.cols", "V의 열벡터가 선형독립")

    elif problem_type == "least_squares_calculation":
        shape("A", "matrix", rows={"min": 3, "max": 4}, cols=2)
        dependent_shape("b", "vector", "A", dimension="A.rows")
        require("rank(A) == A.cols", "A는 full column rank")

    elif problem_type == "linear_regression_calculation":
        design = shape("X", "matrix", rows={"min": 3, "max": 4}, cols=2)
        design.setdefault("generator", "regression_design_matrix")
        dependent_shape("y", "vector", "X", dimension="X.rows")
        require("rank(X) == X.cols", "X는 full column rank")
        # 전용 샘플러가 첫 열을 1로 고정하고 나머지 열은 무작위로 채운다.

    elif problem_type == "eigenvector_calculation":
        matrix = shape("A", "matrix", **square)
        matrix.setdefault("allowed_families", ["symmetric"])
        value = spec("lambda_val", "integer") if parameters.get("lambda_val", {}).get("type") == "integer" else spec("lambda_val", "derived")
        if value.get("derived"):
            return
        if any(value.get(field) for field in ("choices", "exclude", "step")):
            raise GenerationRuleBuildError("Cannot migrate custom eigenvalue sampling constraints")
        value["type"] = "derived"
        for field in ("min", "max", "step", "choices", "exclude", "distribution"):
            value.pop(field, None)
        value["depends_on"] = _unique([*value.get("depends_on", []), "A"])
        value["derived"] = {
            "depends_on": ["A"],
            "expression": "list(A.eigenvals().keys())",
            "engine": "sympy",
            "selection": "random",
        }

    elif problem_type == "matrix_diagonalization":
        shape("A", "matrix", **square)
        property_constraint("A", "diagonalizable", "A는 실수 범위에서 대각화 가능")

    elif problem_type in {
        "orthogonal_diagonalization_calculation",
        "spectral_decomposition_calculation",
        "positive_definite_test",
    }:
        matrix = shape("A", "matrix", **square)
        matrix.setdefault("allowed_families", ["symmetric"])
        property_constraint("A", "symmetric", "A는 실수 대칭행렬")


def _migrate_linear_algebra_curated_shapes(data: dict[str, Any]) -> None:
    """curated 선형대수 Rule의 행렬·벡터 크기 관계를 완성한다.

    기존에 사람이 검수해 넣은 shape 필드는 보존하고 누락 필드만 채운다.
    다른 파라미터를 참조하는 경우 depends_on도 함께 추가한다. 같은 입력에
    여러 번 실행해도 결과가 바뀌지 않는 반복 가능한 마이그레이션이다.
    """

    if data.get("subject_id") != "linear_algebra" or data.get("status") != "curated":
        return

    problem_type = data.get("problem_type")
    parameters = data.get("parameter_spec", {})
    ranged = {"min": 2, "max": 3}

    # (parameter name, shape, explicit dependencies)
    mappings: dict[str, list[tuple[str, dict[str, Any], list[str]]]] = {
        "algebraic_expansion_verification": [
            ("A", {"rows": ranged, "cols": "A.rows"}, []),
            ("B", {"rows": "A.rows", "cols": "A.cols"}, ["A"]),
        ],
        "basis_verification": [("V", {"rows": "n", "cols": "n"}, ["n"])],
        "block_matrix_determinant": [
            ("B", {"rows": ranged, "cols": "B.rows"}, []),
            ("C", {"rows": ranged, "cols": "C.rows"}, []),
        ],
        "change_of_basis_calculation": [
            ("B", {"rows": ranged, "cols": "B.rows"}, []),
            ("C", {"rows": "B.rows", "cols": "B.cols"}, ["B"]),
        ],
        "column_space_basis": [("A", {"rows": 3, "cols": 3}, [])],
        "consistency_check": [("Aug", {"rows": 2, "cols": 3}, [])],
        "cramer_rule_solution": [
            ("A", {"rows": ranged, "cols": "A.rows"}, []),
            ("b", {"dimension": "A.rows"}, ["A"]),
        ],
        "determinant_by_ero": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "determinant_cofactor_expansion": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "eigenvalue_calculation": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "eigenvector_calculation": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "elementary_inverse_calculation": [("E", {"rows": 3, "cols": 3}, [])],
        "equation_to_matrix": [
            ("A", {"rows": 2, "cols": 2}, []),
            ("b", {"dimension": "A.rows"}, ["A"]),
        ],
        "equivalence_theorem_check": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "ero_application": [("A", {"rows": 3, "cols": 3}, [])],
        "free_variable_identification": [("A", {"rows": 2, "cols": 3}, [])],
        "geometric_area_volume_calculation": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "gram_schmidt_orthogonalization": [("V", {"rows": 3, "cols": 2}, [])],
        "inverse_calculation": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "invertibility_determination": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "kernel_image_calculation": [("A", {"rows": 3, "cols": 3}, [])],
        "least_squares_calculation": [
            ("A", {"rows": {"min": 3, "max": 4}, "cols": 2}, []),
            ("b", {"dimension": "A.rows"}, ["A"]),
        ],
        "left_null_space_basis": [("A", {"rows": 3, "cols": 2}, [])],
        "linear_independence_test": [("V", {"rows": 3, "cols": 2}, [])],
        "linear_regression_calculation": [
            ("X", {"rows": {"min": 3, "max": 4}, "cols": 2}, []),
            ("y", {"dimension": "X.rows"}, ["X"]),
        ],
        "linear_transformation_verification": [
            ("A", {"rows": 2, "cols": 2}, []),
            ("b", {"dimension": "A.rows"}, ["A"]),
        ],
        "lu_factorization": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "matrix_diagonalization": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "matrix_multiplication": [
            ("A", {"rows": ranged, "cols": ranged}, []),
            ("B", {"rows": "A.cols", "cols": ranged}, ["A"]),
        ],
        "matrix_power_calculation": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "matrix_to_vector_equation": [
            ("A", {"rows": 2, "cols": 2}, []),
            ("b", {"dimension": "A.rows"}, ["A"]),
        ],
        "norm_distance_calculation": [
            ("u", {"dimension": ranged}, []),
            ("v", {"dimension": "u.dimension"}, ["u"]),
        ],
        "null_space_basis": [("A", {"rows": 2, "cols": 3}, [])],
        "orthogonal_complement_calculation": [("W", {"rows": 3, "cols": 2}, [])],
        "orthogonal_diagonalization_calculation": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "orthogonal_projection_calculation": [
            ("a", {"dimension": ranged}, []),
            ("b", {"dimension": "a.dimension"}, ["a"]),
        ],
        "orthonormal_verification": [("Q", {"rows": 3, "cols": 2}, [])],
        "parametric_solution_extraction": [
            ("A", {"rows": 2, "cols": 3}, []),
            ("b", {"dimension": "A.rows"}, ["A"]),
        ],
        "positive_definite_test": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "qr_factorization_calculation": [("A", {"rows": 3, "cols": 2}, [])],
        "quadratic_form_transformation": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "rank_calculation": [("A", {"rows": ranged, "cols": ranged}, [])],
        "rank_nullity_calculation": [("A", {"rows": 2, "cols": 3}, [])],
        "ref_identification": [("A", {"rows": 3, "cols": 4}, [])],
        "row_space_basis": [("A", {"rows": 2, "cols": 3}, [])],
        "rref_calculation": [("A", {"rows": 3, "cols": 4}, [])],
        "singular_matrix_identification": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "solve_by_lu": [
            ("A", {"rows": ranged, "cols": "A.rows"}, []),
            ("b", {"dimension": "A.rows"}, ["A"]),
        ],
        "span_membership_test": [
            ("V", {"rows": 3, "cols": 2}, []),
            ("b", {"dimension": "V.rows"}, ["V"]),
        ],
        "spectral_decomposition_calculation": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "standard_matrix_derivation": [("images", {"rows": 3, "cols": 2}, [])],
        "subspace_verification": [
            ("A", {"rows": 2, "cols": 3}, []),
            ("b", {"dimension": "A.rows"}, ["A"]),
        ],
        "symmetry_classification": [("A", {"rows": ranged, "cols": "A.rows"}, [])],
        "transpose_algebra": [
            ("A", {"rows": 2, "cols": 3}, []),
            ("B", {"rows": "A.cols", "cols": 2}, ["A"]),
        ],
    }

    # 스칼라 파라미터만 사용하는 두 유형은 shape 마이그레이션 대상이 아니다.
    no_shape_required = {"elementary_matrix_construction", "matrix_rank_property"}
    entries = mappings.get(problem_type)
    if entries is None:
        if problem_type in no_shape_required:
            return
        # 새로 완성된 유형의 기존 shape/generator를 레거시 기본값으로 덮지 않는다.
        # 유형명이 목록에 없어도 모든 행렬·벡터의 크기가 명시되어 있으면 보존한다.
        missing = [
            name for name, spec in parameters.items()
            if isinstance(spec, dict) and spec.get("type") in {"matrix", "vector"}
            and (
                not isinstance(spec.get("shape"), dict)
                or any(spec["shape"].get(field) is None for field in (
                    ("rows", "cols") if spec["type"] == "matrix" else ("dimension",)
                ))
            )
        ]
        if missing:
            raise GenerationRuleBuildError(
                f"linear_algebra/{problem_type}: 크기 규칙을 명시해야 합니다: {missing}"
            )
        return

    for name, dimensions, dependencies in entries:
        spec = parameters.get(name)
        if not isinstance(spec, dict) or spec.get("type") not in {"matrix", "vector"}:
            raise GenerationRuleBuildError(
                f"linear_algebra/{problem_type}: {name}은 matrix/vector 파라미터여야 합니다."
            )
        current = spec.setdefault("shape", {})
        if not isinstance(current, dict):
            raise GenerationRuleBuildError(
                f"linear_algebra/{problem_type}: {name}.shape는 객체여야 합니다."
            )
        for field, value in dimensions.items():
            current.setdefault(field, copy.deepcopy(value))
        if dependencies:
            spec["depends_on"] = _unique([*spec.get("depends_on", []), *dependencies])

    missing = [
        name
        for name, spec in parameters.items()
        if isinstance(spec, dict)
        and spec.get("type") in {"matrix", "vector"}
        and not spec.get("shape")
    ]
    if missing:
        raise GenerationRuleBuildError(
            f"linear_algebra/{problem_type}: 크기 규칙 누락: {', '.join(missing)}"
        )


def _fallback_answer_engine(subject_id: str, answer_type: str) -> tuple[str, str | None]:
    if subject_id == "probability_statistics" or answer_type == "numerical_approximation":
        return "numpy", None

    if answer_type in {"boolean", "classification", "string", "single_choice", "multiple_choice"}:
        return "python", None

    return "sympy", "simplify"


def _new_draft_rule(
    subject_id: str,
    problem_type: str,
    metadata: dict[str, Any],
) -> GenerationRule:
    supported = metadata["supported_answer_types"]
    answer_type = supported[0] if supported else "expression"
    engine, canonicalization = _fallback_answer_engine(subject_id, answer_type)
    parameter_spec = _fallback_parameter_spec(subject_id, problem_type)
    symbol_spec = _fallback_symbol_spec(subject_id, problem_type)
    source_formula_ids = metadata["source_formula_ids"]
    primary_formula_id = (
        source_formula_ids[0] if len(source_formula_ids) == 1 else None
    )

    semantic_structure = metadata["semantic_structure"] or [
        f"{problem_type} 유형의 수학 객체를 제시한다.",
        "문제에서 요구한 연산 또는 판정을 수행하도록 한다.",
    ]

    return GenerationRule.model_validate(
        {
            "rule_id": f"{subject_id}.{problem_type}.v1",
            "rule_version": "1.0.0",
            "status": "draft_auto",
            "executable": False,
            "manual_review_required": True,
            "subject_id": subject_id,
            "problem_type": problem_type,
            "source_concept_ids": metadata["source_concept_ids"],
            "source_formula_ids": source_formula_ids,
            "primary_formula_id": primary_formula_id,
            "supported_answer_types": supported,
            "parameter_spec": parameter_spec,
            "symbol_spec": symbol_spec,
            "constraints": metadata["constraints"],
            "construction": {
                "operation": problem_type,
                "required_objects": list(parameter_spec),
                "semantic_structure": semantic_structure,
                "text_templates": [
                    "다음 조건을 이용하여 "
                    f"'{problem_type.replace('_', ' ')}' 문제를 해결하시오."
                ],
                "latex_templates": [],
                "builder_expression": None,
            },
            "answer_spec": {
                "answer_type": answer_type,
                "engine": engine,
                "expression": None,
                "latex_expression": None,
                "canonicalization": canonicalization,
            },
            "validation": {
                "validators": metadata["validators"],
                "all_required": True,
                "max_generation_attempts": 100,
            },
            "difficulty": {
                "min": metadata["difficulty_min"],
                "max": metadata["difficulty_max"],
                "factors": dict(DEFAULT_DIFFICULTY_FACTORS),
            },
            "notes": AUTO_NOTE,
        }
    )


def _refresh_existing_rule(
    existing: GenerationRule,
    metadata: dict[str, Any],
    policy_mode: str | None = None,
) -> GenerationRule:
    """
    Concept에서 기계적으로 유도되는 필드만 최신화한다.

    parameter_spec, executable expression, curated construction 등 사람이 검토하거나
    실행 엔진과 연결한 정보는 보존한다.
    """

    if policy_mode is not None:
        if existing.subject_id != "linear_algebra":
            return existing.model_copy(deep=True)
        candidate = apply_policy(existing, get_policy(existing.problem_type, policy_mode))
        validate_candidate(existing, candidate)
        return candidate

    # curated/reviewed Rule의 수학 설계를 보존하면서, 선형대수 행렬 곱셈의
    # 누락된 크기 관계만 채운다. Validator 매핑 등 다른 검수 정보는 유지한다.
    if existing.status != "draft_auto":
        data = _normalize_legacy_constraint_encoding(existing).model_dump(
            mode="python", exclude_unset=True
        )
        _ensure_linear_algebra_matrix_multiplication_shape(data)
        _migrate_linear_algebra_runtime_requirements(data)
        _migrate_linear_algebra_curated_shapes(data)
        return GenerationRule.model_validate(data)

    data = _normalize_legacy_constraint_encoding(existing).model_dump(
        mode="python", exclude_unset=True
    )

    # 기존 초안도 매번 동일한 상태로 정규화한다. 예전 executable=True 값이
    # answer_type 변경 여부와 관계없이 다음 동기화 결과에 남지 않도록 한다.
    # curated/reviewed는 위 분기에서 반환하므로 이 초기화 대상이 아니다.
    data["executable"] = False
    data["manual_review_required"] = True

    data["source_concept_ids"] = metadata["source_concept_ids"]
    data["source_formula_ids"] = metadata["source_formula_ids"]
    data["supported_answer_types"] = metadata["supported_answer_types"]
    # 난이도도 문제 설계의 일부이므로 기존 범위를 변경하지 않는다.

    if existing.status == "draft_auto":
        source_formula_ids = metadata["source_formula_ids"]
        current_primary = data.get("primary_formula_id")
        if current_primary is not None and current_primary not in source_formula_ids:
            raise GenerationRuleBuildError(
                f"{existing.rule_id}: primary_formula_id={current_primary!r}이 "
                "현재 Concept에 없습니다. 공식의 대응 관계를 확인하세요."
            )
        if current_primary is None:
            data["primary_formula_id"] = (
                source_formula_ids[0] if len(source_formula_ids) == 1 else None
            )

        _migrate_draft_structure(
            data,
            subject_id=existing.subject_id,
            problem_type=existing.problem_type,
        )
        _ensure_linear_algebra_matrix_multiplication_shape(data)
        # 기존 조건·Validator·문제 문장의 의미를 보존하고 빈 항목만 보완한다.
        if not data.get("constraints"):
            data["constraints"] = metadata["constraints"]
        _migrate_linear_algebra_runtime_requirements(data)
        _migrate_linear_algebra_curated_shapes(data)
        if not data["construction"].get("semantic_structure"):
            data["construction"]["semantic_structure"] = metadata["semantic_structure"]
        if not data["validation"].get("validators"):
            data["validation"]["validators"] = metadata["validators"]

        supported = metadata["supported_answer_types"]
        current_answer_type = data["answer_spec"]["answer_type"]
        if supported and current_answer_type not in supported:
            if data["answer_spec"].get("expression") or data["answer_spec"].get("latex_expression"):
                raise GenerationRuleBuildError(
                    f"{existing.rule_id}: 기존 정답식의 answer_type="
                    f"{current_answer_type!r}이 Concept의 허용 유형 {supported!r}과 맞지 않습니다. "
                    "정답식을 삭제하지 않고 처리를 중단합니다."
                )
            data["answer_spec"]["answer_type"] = supported[0]
            data["answer_spec"]["expression"] = None
            data["answer_spec"]["latex_expression"] = None
            data["executable"] = False
            data["manual_review_required"] = True

    return GenerationRule.model_validate(data)


def build_rules(
    concept_groups: dict[tuple[str, str], list[Concept]],
    existing_rules: dict[tuple[str, str], GenerationRule],
    *,
    rule_overrides: dict[tuple[str, str], GenerationRule] | None = None,
    policy_mode: str | None = None,
) -> dict[str, list[GenerationRule]]:
    by_subject: dict[str, list[GenerationRule]] = defaultdict(list)

    for (subject_id, problem_type), concepts in sorted(concept_groups.items()):
        metadata = _aggregate_metadata(concepts)
        key = (subject_id, problem_type)
        existing = (rule_overrides or {}).get(key, existing_rules.get(key))

        if existing is None:
            rule = _new_draft_rule(subject_id, problem_type, metadata)
        else:
            rule = _refresh_existing_rule(existing, metadata, policy_mode)

        by_subject[subject_id].append(rule)

    # Concept에서 빠진 Rule과 --problem-type으로 선택하지 않은 Rule도 보존한다.
    # 이 동기화 스크립트는 기존 Rule을 삭제하지 않는다.
    for key, rule in existing_rules.items():
        if key not in concept_groups:
            by_subject[rule.subject_id].append(rule)

    for rules in by_subject.values():
        rules.sort(key=lambda rule: rule.problem_type)

    return dict(by_subject)


def _build_catalog(subject_id: str, rules: list[GenerationRule]) -> GenerationRuleCatalog:
    return GenerationRuleCatalog(
        schema_version="1.1.0",
        object_type="generation_rule_catalog",
        subject_id=subject_id,
        rule_count=len(rules),
        rules=rules,
    )


def _build_manifest(by_subject: dict[str, list[GenerationRule]]) -> dict[str, Any]:
    subjects: dict[str, Any] = {}
    all_rules: list[GenerationRule] = []

    for subject_id in sorted(by_subject):
        rules = by_subject[subject_id]
        all_rules.extend(rules)
        status_counts = Counter(rule.status for rule in rules)

        subjects[subject_id] = {
            "rule_count": len(rules),
            "status_counts": dict(status_counts),
            "executable_count": sum(bool(rule.executable) for rule in rules),
            "manual_review_required_count": sum(
                bool(rule.manual_review_required) for rule in rules
            ),
        }

    total_status_counts = Counter(rule.status for rule in all_rules)

    return {
        "total_subject_problem_pairs": len(all_rules),
        "subjects": subjects,
        "status_counts": dict(total_status_counts),
    }


def _write_outputs(
    output_dir: Path,
    by_subject: dict[str, list[GenerationRule]],
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    for subject_id in sorted(by_subject):
        catalog = _build_catalog(subject_id, by_subject[subject_id])
        target = output_dir / f"{subject_id}.json"
        _atomic_write_text(target,
            catalog.model_dump_json(indent=2, exclude_unset=True),
        )

    # --subject 실행 시에도 기존 다른 과목을 manifest에서 지우지 않는다.
    manifest_rules = dict(by_subject)
    for path in sorted(output_dir.glob("*.json")):
        if path.name == "manifest.json" or path.stem in manifest_rules:
            continue
        with path.open("r", encoding="utf-8") as file:
            catalog = GenerationRuleCatalog.model_validate(json.load(file))
        manifest_rules[catalog.subject_id] = list(catalog.rules)

    manifest = _build_manifest(manifest_rules)
    _atomic_write_text(output_dir / "manifest.json",
        json.dumps(manifest, ensure_ascii=False, indent=2),
    )


def _atomic_write_text(target: Path, content: str) -> None:
    """내용이 달라졌을 때만 임시 파일을 완성한 뒤 대상 파일을 교체한다.

    각 JSON 파일의 쓰기는 원자적으로 처리한다. 여러 과목 파일 전체에 대한
    트랜잭션은 아니므로 실행 중 실패했다면 동일 명령으로 다시 동기화한다.
    """
    if target.exists() and target.read_text(encoding="utf-8") == content:
        return
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=target.parent,
            prefix=f".{target.name}.", suffix=".tmp", delete=False,
        ) as file:
            temporary = file.name
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, target)
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.unlink(temporary)


def _load_rule_overrides(paths: list[Path]) -> dict[tuple[str, str], GenerationRule]:
    """과목별로 보완한 Rule catalog을 읽는다.

    --rule-overrides로 지정한 JSON은 GenerationRuleCatalog 형식이어야 한다.
    rules에는 교체할 유형만 담아도 된다. 파라미터·조건·문장·정답식·Validator는
    해당 Rule 전체를 사용하므로 일부 필드만 적는 patch 파일은 허용하지 않는다.
    이 입력 자체가 검수 완료를 의미하지 않으며 draft_auto는 비실행 상태를 유지한다.
    """
    overrides: dict[tuple[str, str], GenerationRule] = {}
    for path in paths:
        catalog = GenerationRuleCatalog.model_validate_json(
            _resolve_path(path).read_text(encoding="utf-8")
        )
        if catalog.rule_count != len(catalog.rules):
            raise GenerationRuleBuildError(f"보완 파일의 rule_count 불일치: {path}")
        for rule in catalog.rules:
            key = (rule.subject_id, rule.problem_type)
            if key in overrides:
                raise GenerationRuleBuildError(f"보완 파일에 중복 Rule이 있습니다: {key}")
            overrides[key] = rule
    return overrides


def _compare_with_existing(
    output_rules: dict[str, list[GenerationRule]],
    existing_rules: dict[tuple[str, str], GenerationRule],
) -> tuple[list[str], list[str], list[str]]:
    generated = {
        (rule.subject_id, rule.problem_type): rule
        for rules in output_rules.values()
        for rule in rules
    }

    missing = sorted(
        f"{subject}/{problem_type}"
        for subject, problem_type in generated.keys() - existing_rules.keys()
    )
    stale = sorted(
        f"{subject}/{problem_type}"
        for subject, problem_type in existing_rules.keys() - generated.keys()
    )

    changed: list[str] = []
    for key in sorted(generated.keys() & existing_rules.keys()):
        if generated[key].model_dump(mode="json") != existing_rules[key].model_dump(mode="json"):
            changed.append(f"{key[0]}/{key[1]}")

    return missing, stale, changed


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Concept JSON에서 GenerationRule catalog을 동기화/생성합니다. "
            "기존 수학 설계를 보존하고 과목별 보완 Rule을 반영합니다."
        )
    )
    parser.add_argument(
        "--concept-dir",
        type=Path,
        default=DEFAULT_CONCEPT_DIR,
        help="Concept JSON 루트 디렉터리",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="GenerationRule catalog 저장 디렉터리",
    )
    parser.add_argument(
        "--subject",
        type=str,
        default=None,
        help="특정 subject_id만 처리",
    )
    parser.add_argument(
        "--problem-type",
        action="append", default=[],
        help="처리할 문제 유형. 여러 번 지정 가능하며 --subject와 함께 사용합니다.",
    )
    parser.add_argument(
        "--rule-overrides", type=Path, action="append", default=[],
        help="전체 Rule 정의가 들어 있는 보완 catalog JSON. 여러 번 지정 가능합니다.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="파일을 쓰지 않고 현재 catalog와 동기화 결과 차이만 검사",
    )
    parser.add_argument("--policy", choices=("legacy", "extended"),
                        help="Generate review candidates from the source catalog")
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=0, help="Seed for downstream preview")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def _generate_candidates(args: argparse.Namespace, output_dir: Path) -> int:
    source_dir = _resolve_path(args.source_dir).resolve()
    output_dir = output_dir.resolve()
    for protected in (source_dir, DEFAULT_OUTPUT_DIR.resolve()):
        if output_dir == protected or output_dir in protected.parents or protected in output_dir.parents:
            raise SystemExit("Candidate output must be separate from source catalogs")
    if not (args.check or args.dry_run) and output_dir.exists() and any(output_dir.iterdir()):
        raise SystemExit("Candidate output directory must be empty")
    source = (source_dir / "linear_algebra.json").read_bytes()
    catalog = json.loads(source)
    checked = GenerationRuleCatalog.model_validate(catalog)
    if checked.subject_id != "linear_algebra":
        raise ValueError("Expected a linear_algebra catalog")
    selected = set(args.problem_type)
    kinds = {rule["problem_type"] for rule in catalog["rules"]}
    if selected - kinds:
        raise ValueError(f"Unknown problem types: {sorted(selected - kinds)}")
    reports = {}
    for index, original in enumerate(catalog["rules"]):
        kind = original["problem_type"]
        mode = args.policy if not selected or kind in selected else "legacy"
        policy = get_policy(kind, mode)
        candidate = apply_policy(original, policy)
        reports[kind] = {**validate_candidate(original, candidate), **policy}
        catalog["rules"][index] = candidate

    GenerationRuleCatalog.model_validate(catalog)
    content = json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"
    manifest = {
        "policy_version": POLICY_VERSION, "policy_mode": args.policy, "seed": args.seed,
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "candidate_sha256": hashlib.sha256(content.encode()).hexdigest(),
        "generated_files": ["linear_algebra.json"], "rules": reports,
        "criteria": {"review_status": "pending_part6_review",
                     "per_type": {k: v["criteria"] for k, v in reports.items()}},
    }
    changed = [kind for kind, report in reports.items() if report["changed"]]
    print(f"{len(reports)} rules, {len(changed)} changed: {', '.join(changed)}")
    if args.check or args.dry_run:
        return int(args.check and bool(changed))
    output_dir.mkdir(parents=True, exist_ok=True)
    _atomic_write_text(output_dir / "linear_algebra.json", content)
    _atomic_write_text(output_dir / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    args = parse_args()

    if args.problem_type and not args.subject:
        raise SystemExit("--problem-type은 --subject와 함께 지정하세요.")

    concept_dir = _resolve_path(args.concept_dir)
    output_dir = _resolve_path(args.output_dir)

    if args.policy is not None:
        if args.subject != "linear_algebra" or args.rule_overrides:
            raise SystemExit("--policy requires --subject linear_algebra and an unmodified source catalog")
        return _generate_candidates(args, output_dir)

    concept_groups = _load_concept_groups(
        concept_dir,
        subject_filter=args.subject,
    )
    if not concept_groups:
        raise SystemExit("생성 대상 Generation Rule이 없습니다.")

    if args.problem_type:
        unknown = set(args.problem_type) - {key[1] for key in concept_groups}
        if unknown:
            raise SystemExit(f"해당 과목의 Concept에 없는 문제 유형: {sorted(unknown)}")
        concept_groups = {
            key: concepts for key, concepts in concept_groups.items()
            if key[1] in args.problem_type
        }

    overrides = _load_rule_overrides(args.rule_overrides)
    unknown_overrides = set(overrides) - set(concept_groups)
    if unknown_overrides:
        raise GenerationRuleBuildError(
            f"보완 Rule이 선택한 Concept/과목/유형에 없습니다: {sorted(unknown_overrides)}"
        )

    existing_rules = _load_existing_rules(output_dir)
    if args.subject:
        existing_rules = {
            key: rule
            for key, rule in existing_rules.items()
            if key[0] == args.subject
        }

    by_subject = build_rules(concept_groups, existing_rules, rule_overrides=overrides)

    new_count = sum(
        1
        for rules in by_subject.values()
        for rule in rules
        if (rule.subject_id, rule.problem_type) not in existing_rules
    )

    print("=== GenerationRule 생성/동기화 ===")
    print(f"동기화 대상 subject/problem_type: {len(concept_groups)}")
    print(f"보완 파일에서 반영: {len(overrides)}")
    print(f"기존 Rule 동기화: {len(concept_groups) - new_count}")
    print(f"신규 Rule 생성: {new_count}")
    stale = sorted(f"{s}/{p}" for s, p in set(existing_rules) - set(concept_groups))
    print(f"선택 범위 밖의 기존 Rule 보존: {len(stale)}")

    if args.check or args.dry_run:
        missing, stale, changed = _compare_with_existing(
            by_subject,
            existing_rules,
        )
        print(f"현재 catalog에 없는 Rule: {len(missing)}")
        print(f"보존되지 않은 기존 Rule: {len(stale)}")
        print(f"동기화 시 변경될 Rule: {len(changed)}")

        for label, values in (
            ("NEW", missing),
            ("STALE", stale),
            ("CHANGED", changed),
        ):
            for value in values[:20]:
                print(f"[{label}] {value}")
            if len(values) > 20:
                print(f"[{label}] ... 외 {len(values) - 20}개")

        return int(args.check and bool(missing or stale or changed))

    _write_outputs(output_dir, by_subject)
    print(f"출력 디렉터리: {output_dir}")
    print("GenerationRule catalog 생성/동기화 완료")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
