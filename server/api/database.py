from contextlib import contextmanager

import psycopg

from .config import require_setting

@contextmanager
def connect_database(dsn: str | None = None):
    # 테스트 등에서 연결 문자열을 넘기면 그 값을 사용한다.
    # 전달받은 값이 없으면 DATABASE_URL 환경 변수에서 읽는다.
    connection_string = dsn or require_setting("DATABASE_URL")

    # DB 연결을 최대 5초 동안 시도하고, 연결되면 호출한 코드에 넘긴다.
    with psycopg.connect(connection_string, connect_timeout=5) as connection:
        yield connection

# **`dsn`**은 DB 연결 문자열 -> 평시에는 connect_database()로 호출하고, 
# 테스트에서는 connect_database(test_dsn)처럼 테스트 DB를 지정할 수 있다.
# @contextmanager와 yield 덕분에 호출하는 쪽에서 with connect_database() as connection:으로 쓸 수 있다. 
# yield에서 연결을 넘겨주고, 작업이 끝나면 연결을 정리합니다.
# **`with psycopg.connect(...)`**는 블록이 정상적으로 끝나면 변경사항을 커밋하고, 
# 예외가 발생하면 롤백한 뒤 연결을 닫아요.
# **`connect_timeout=5`**는 연결을 맺을 때의 대기 시간을 제한해요. SQL 실행 시간 제한은 별도로 설정합니다.