"""현재 기본 템플릿만 선택한다. 과거 후보는 별도 이력에서 확인한다."""
import json
from app.schemas.problem_template import ProblemTemplate
from app.problems.generation_rule_registry import get_template_rule, load_rule_catalog
from app.problems.template_builder import pattern_from_template
from scripts.problems.common.catalog_audit import digest, index
from scripts.problems.common.knowledge_resolver import resolve


def registry(root, concepts):
    # STEP 0과 같은 원본 JSON 해시를 사용한다. 모델 기본값을 넣기 전에 비교한다.
    rules = index(json.loads((root / "data/generation_rules/linear_algebra.json").read_bytes())["rules"], "rule")
    load_rule_catalog.cache_clear()
    result = {}
    for file in sorted((root / "data/problem_templates/linear_algebra").glob("*/*.json")):
        if file.name.startswith("manifest"):
            continue
        raw = json.loads(file.read_bytes())
        t = ProblemTemplate.model_validate(raw)
        k = t.classification.problem_type
        if k in result or t.status != "ready" or not t.executable or t.taxonomy.subject_id != "linear_algebra":
            raise ValueError(f"중복 또는 실행 불가 {k}")
        r = get_template_rule(t)
        pattern = pattern_from_template(t, r, digest(raw), digest(rules[r.rule_id, r.rule_version]))
        result[k] = (t, pattern, resolve(t, concepts))
    if len(result) != 62 or len(rules) != 62:
        raise ValueError("선형대수 62종의 규칙과 템플릿을 확인하세요.")
    return result
