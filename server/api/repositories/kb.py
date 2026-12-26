from math import isfinite
from typing import Sequence

from psycopg import Connection
from psycopg.rows import dict_row

def search_kb(
        connection: Connection,
        *,
        subject: str,
        model: str,
        embedding: Sequence[float],
        limit: int = 5,
) -> list[dict]:
    # 검색 벡터에 유한한 숫자가 768개 들어 있는지 확인한다.
    if len(embedding) != 768 or not all(isfinite(value) for value in embedding):
        raise ValueError("유한한 수 768개가 필요합니다.")

    # 영벡터는 방향이 없으므로 코사인 거리를 계산할 수 없다.
    if not any(embedding):
        raise ValueError("코사인 검색은 영벡터를 사용할 수 없습니다.")

    # 요청할 검색 결과 수를 1~20개로 제한한다.
    if not 1 <= limit <= 20:
        raise ValueError("결과 개수는 1~20으로 지정합니다.")

    # SQL 함수가 받는 문자열 형식으로 바꾼다. 예를 들어 "[0.1,0.2,...]
    vector = "[" + ",".join(str(float(value)) for value in embedding) + "]"

    # 각 결과 행을 열 이름으로 읽을 수 있게 딕셔너리로 받는다.
    with connection.cursor(row_factory=dict_row) as cursor:
        # SQL 문장과 입력값을 따로 전달한다.
        cursor.execute(
            "SELECT * FROM problem_bank.search_kb(%s, %s, %s, %s)",
            (subject, model, vector, limit),
        )

        # 검색 결과의 모든 행을 목록으로 가져온다.
        return cursor.fetchall()