"""문장 중복은 같은 과목의 모든 유형에서, 파라미터 중복은 같은 유형에서 검사한다."""
import re
import unicodedata
from scripts.problems.common.catalog_audit import digest


def normalize(text):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


class Seen:
    def __init__(self, statements=()):
        self.text = {normalize(s) for s in statements}
        self.inputs = set()

    def add(self, item):
        # 검증을 마친 문제만 여기에 넣는다. 중복이면 집합에 아무것도 추가하지 않는다.
        text = normalize(item["statement"])
        key = (item["problem_type"], digest(item["parameters"]))
        if text in self.text or key in self.inputs:
            return False
        self.text.add(text)
        self.inputs.add(key)
        return True
