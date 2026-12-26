"""긴 행렬 숫자 대신 핵심 단어를 벡터 검색에 보낸다."""
import re


def query(text):
    return " ".join(dict.fromkeys(re.findall(r"[가-힣a-z]{2,}", text)))[:300]
