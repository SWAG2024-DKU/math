"""검색용 복사본만 변환한다. 원본의 수학 기호와 대소문자는 보존한다."""
import unicodedata


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())
