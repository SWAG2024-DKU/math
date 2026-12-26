"""공식 이름만으로 다른 개념의 동명 공식을 선택하지 않도록 한다."""


def retrieve_formulas(concepts, ids):
    result = []
    for fid in ids:
        matches = [(c["concept_id"], f) for c in concepts for f in c["formulas"]
                   if f["formula_id"] == fid]
        if len(matches) != 1:
            raise ValueError(f"공식 {fid} 참조 건수 {len(matches)}")
        cid, formula = matches[0]
        result.append({"owner": cid, "formula": formula})
    return result
