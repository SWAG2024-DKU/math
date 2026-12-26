from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.schemas.generation_rule import GenerationRule, GenerationRuleCatalog


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RULE_DIR = PROJECT_ROOT / "data" / "generation_rules"


@lru_cache(maxsize=None)
def load_rule_catalog(subject_id: str) -> GenerationRuleCatalog:
    path = RULE_DIR / f"{subject_id}.json"

    if not path.exists():
        raise KeyError(f"Generation Rule catalog이 없습니다: {subject_id}")

    with path.open("r", encoding="utf-8") as f:
        raw = json.load(f)

    catalog = GenerationRuleCatalog.model_validate(raw)

    if catalog.rule_count != len(catalog.rules):
        raise ValueError(
            f"rule_count 불일치: {subject_id} "
            f"({catalog.rule_count} != {len(catalog.rules)})"
        )

    return catalog


def get_rule(subject_id: str, problem_type: str) -> GenerationRule:
    catalog = load_rule_catalog(subject_id)

    for rule in catalog.rules:
        if rule.problem_type == problem_type:
            return rule

    raise KeyError(
        f"Generation Rule이 없습니다: {subject_id} / {problem_type}"
    )


def has_rule(subject_id: str, problem_type: str) -> bool:
    try:
        get_rule(subject_id, problem_type)
        return True
    except KeyError:
        return False


def list_rules(subject_id: str | None = None) -> list[GenerationRule]:
    if subject_id is not None:
        return list(load_rule_catalog(subject_id).rules)

    results: list[GenerationRule] = []

    for path in sorted(RULE_DIR.glob("*.json")):
        if path.name == "manifest.json":
            continue
        results.extend(load_rule_catalog(path.stem).rules)

    return results


def registered_problem_types(subject_id: str) -> list[str]:
    return sorted(
        rule.problem_type
        for rule in load_rule_catalog(subject_id).rules
    )


def get_template_rule(template):
    """같은 유형이라도 버전이나 실제 파라미터가 다르면 등록을 중단한다."""
    rule = get_rule(template.taxonomy.subject_id, template.classification.problem_type)
    if ((rule.rule_id, rule.rule_version) != (template.generation_rule_id,
                                             template.generation_rule_version)
            or rule.parameter_spec != template.parameters
            or set(rule.source_concept_ids) != set(template.taxonomy.concept_ids)
            or rule.construction.text_templates != template.problem_builder.text_templates_ko
            or rule.answer_spec.answer_type != template.answer_spec.answer_type
            or not rule.executable):
        raise ValueError(f"현재 규칙과 템플릿 불일치 {template.template_id}")
    return rule
