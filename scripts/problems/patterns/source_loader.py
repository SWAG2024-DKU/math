"""한 줄에 JSON 객체 하나인 UTF-8 JSONL 자료를 순서대로 읽는다."""
import json


def load(path):
    seen = set()
    with path.open(encoding="utf-8-sig") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            item = json.loads(line)
            # 같은 문제를 두 번 넣거나 출처를 빠뜨리는 실수를 막는다.
            if not isinstance(item, dict) or not all(isinstance(item.get(k), str)
                    and item[k].strip() for k in ("id", "source", "rights", "statement")):
                raise ValueError(f"{n}행에 id, source, rights, statement 문자열이 필요합니다.")
            if item["id"] in seen:
                raise ValueError(f"{n}행의 ID 중복")
            seen.add(item["id"])
            yield item
