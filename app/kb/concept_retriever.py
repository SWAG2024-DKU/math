"""개념 ID로 조회한다. 오프라인 실행은 JSON만 사용한다."""
from pathlib import Path
import json


def load_concepts(root: Path) -> dict:
    # 선수 개념이 다른 과목에 있을 수 있어 전 과목을 한 번 읽는다.
    result = {}
    for file in sorted((root / "data/concepts").glob("*/*.json")):
        for concept in json.loads(file.read_bytes())["concepts"]:
            cid = concept["concept_id"]
            if cid in result:
                raise ValueError(f"중복 개념 ID {cid}")
            result[cid] = concept
    return result


def retrieve(catalog, ids):
    # 직접 인용한 개념은 누락되면 진행하지 않는다.
    missing = set(ids) - catalog.keys()
    if missing:
        raise ValueError(f"직접 참조 개념 누락 {sorted(missing)}")
    return [catalog[c] for c in ids]
