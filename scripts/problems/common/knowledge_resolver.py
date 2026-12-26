"""설계도에 적힌 개념, 공식과 선행 지식을 모아 해설 단계로 넘긴다."""
from app.kb.concept_retriever import retrieve
from app.kb.formula_retriever import retrieve_formulas


def resolve(template, catalog):
    tax = template.taxonomy
    concepts = retrieve(catalog, tax.concept_ids)
    formulas = retrieve_formulas(concepts, tax.formula_ids)
    # 선수 개념은 미등록 항목을 따로 보고한다. 임의로 비슷한 개념과 연결하지 않는다.
    prereq = sorted({p["concept_id"] for c in concepts for p in c["prerequisites"]})
    return {
        "concepts": [{k: c[k] for k in ("concept_id", "name_ko", "definition",
                                         "application_conditions", "properties")} for c in concepts],
        "formulas": formulas,
        "prerequisites": {k: catalog[k]["name_ko"] for k in prereq if k in catalog},
        "missing_prerequisites": [k for k in prereq if k not in catalog],
        "conditions": [v for c in concepts for v in c["application_conditions"]],
    }
