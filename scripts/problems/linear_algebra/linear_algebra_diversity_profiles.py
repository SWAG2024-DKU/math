"""Versioned generation settings for candidate review."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.schemas.generation_rule import GenerationRule

POLICY_VERSION = "1.0.0"
UNIT_TYPES = {
    "la_01_matrix_algebra": (
        "algebraic_expansion_verification",
        "consistency_check",
        "elementary_inverse_calculation",
        "elementary_matrix_construction",
        "equation_to_matrix",
        "equivalence_theorem_check",
        "ero_application",
        "free_variable_identification",
        "inverse_calculation",
        "invertibility_determination",
        "lu_factorization",
        "matrix_multiplication",
        "matrix_rank_property",
        "matrix_to_vector_equation",
        "parametric_solution_extraction",
        "rank_calculation",
        "ref_identification",
        "rref_calculation",
        "singular_matrix_identification",
        "solve_by_lu",
        "symmetry_classification",
        "transpose_algebra",
    ),
    "la_02_vector_spaces": (
        "basis_verification",
        "change_of_basis_calculation",
        "column_space_basis",
        "left_null_space_basis",
        "linear_independence_test",
        "null_space_basis",
        "rank_nullity_calculation",
        "row_space_basis",
        "span_membership_test",
        "subspace_verification",
    ),
    "la_03_linear_transformations_determinants": (
        "block_matrix_determinant",
        "cramer_rule_solution",
        "determinant_by_ero",
        "determinant_cofactor_expansion",
        "geometric_area_volume_calculation",
        "kernel_image_calculation",
        "linear_transformation_verification",
        "standard_matrix_derivation",
    ),
    "la_04_orthogonality_optimization": (
        "gram_schmidt_orthogonalization",
        "least_squares_calculation",
        "linear_regression_calculation",
        "norm_distance_calculation",
        "orthogonal_complement_calculation",
        "orthogonal_projection_calculation",
        "orthonormal_verification",
        "qr_factorization_calculation",
    ),
    "la_05_eigenvalues_diagonalization": (
        "eigenvalue_calculation",
        "eigenvector_calculation",
        "matrix_diagonalization",
        "matrix_power_calculation",
        "orthogonal_diagonalization_calculation",
        "positive_definite_test",
        "quadratic_form_transformation",
        "spectral_decomposition_calculation",
    ),
    "la_06_advanced_applications": (
        "compact_svd_approximation",
        "complex_inner_product_calculation",
        "jordan_canonical_form_calculation",
        "pca_calculation",
        "pseudoinverse_calculation",
        "svd_calculation",
    ),
}
UNITS = {kind: unit for unit, kinds in UNIT_TYPES.items() for kind in kinds}
# Only these dedicated matrix generators consume Part 5's extended mode.
STRUCTURES = {
    "eigenvector_calculation": ("A", "small_integer_spectrum_symmetric"),
    "gram_schmidt_orthogonalization": ("V", "orthogonal_integer_norm_columns"),
    "qr_factorization_calculation": ("A", "orthogonal_integer_norm_columns"),
    "quadratic_form_transformation": ("A", "small_integer_spectrum_symmetric"),
    "pca_calculation": ("A", "centered_pca_matrix"),
    "pseudoinverse_calculation": ("A", "rank_one_pseudoinverse_matrix"),
}
# Opt-in only for arithmetic on unrestricted real matrix/vector entries.
FRACTIONS = {
    "matrix_multiplication": ("A", "B"),
    "transpose_algebra": ("A", "B"),
    "standard_matrix_derivation": ("images",),
    "matrix_to_vector_equation": ("A", "b"),
}
ELEMENT_OPTIONS = {
    "element_type": "rational", "element_rational_policy": "reduced_mixture",
    "element_numerator_min": -3, "element_numerator_max": 3,
    "element_denominator_min": 1, "element_denominator_max": 3,
    "element_integer_weight": 3, "element_fraction_weight": 1,
}


def get_policy(problem_type: str, mode: str = "legacy") -> dict[str, Any]:
    if mode not in ("legacy", "extended") or problem_type not in UNITS:
        raise ValueError(f"Unsupported policy: {problem_type}/{mode}")
    updates = {}
    criteria = {}
    if mode == "extended" and problem_type in STRUCTURES:
        name, _ = STRUCTURES[problem_type]
        updates[name] = {"matrix_structure_mode": "extended"}
        criteria["min_nondiagonal_count"] = 1
    if mode == "extended" and problem_type in FRACTIONS:
        updates = {name: dict(ELEMENT_OPTIONS) for name in FRACTIONS[problem_type]}
        criteria["min_rational_fraction"] = 0.01
    return {"problem_type": problem_type, "unit_id": UNITS[problem_type],
            "policy_version": POLICY_VERSION, "requested_mode": mode,
            "effective_mode": "extended" if updates else "legacy",
            "parameters": updates, "criteria": criteria}


def _data(rule):
    if isinstance(rule, GenerationRule):
        return rule.model_dump(exclude_unset=True)
    return deepcopy(rule)


def snapshot_reviewed_contract(rule: Any) -> dict[str, Any]:
    data = _data(rule)
    del data["parameter_spec"]
    return data


def apply_policy(rule: Any, policy: dict[str, Any]) -> Any:
    data = _data(rule)
    if data["subject_id"] == "linear_algebra":
        kind = data["problem_type"]
        if policy != get_policy(kind, policy["requested_mode"]):
            raise ValueError(f"{kind}: incompatible policy")
        for name, updates in policy["parameters"].items():
            spec = data["parameter_spec"][name]
            if kind in STRUCTURES and spec.get("generator") != STRUCTURES[kind][1]:
                raise ValueError(f"{kind}.{name}: generator conflicts with policy")
            if kind in FRACTIONS and (spec.get("type") not in ("matrix", "vector") or spec.get("generator")):
                raise ValueError(f"{kind}.{name}: incompatible element sampler")
            for key, value in updates.items():
                if spec.get(key) is not None and spec[key] != value:
                    raise ValueError(f"{kind}.{name}.{key}: existing setting conflicts with policy")
                spec[key] = value
    checked = GenerationRule.model_validate(data)
    return checked if isinstance(rule, GenerationRule) else data


def validate_candidate(before: Any, after: Any) -> dict[str, Any]:
    original, candidate = _data(before), _data(after)
    GenerationRule.model_validate(candidate)
    if snapshot_reviewed_contract(original) != snapshot_reviewed_contract(candidate):
        raise ValueError("Reviewed contract changed")
    kind = original["problem_type"]
    changed = original != candidate
    if changed and (original["subject_id"] != "linear_algebra" or
                    candidate != apply_policy(original, get_policy(kind, "extended"))):
        raise ValueError(f"{kind}: changes outside the generation policy")
    return {"changed": changed, "source_status": original["status"],
            "candidate_review_status": "pending_review" if changed else "source_scope",
            "independent_validation": "not_run", "publishable": False}
