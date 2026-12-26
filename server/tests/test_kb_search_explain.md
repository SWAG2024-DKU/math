# test_kb_search.py 노트 정리

## 각 테스트가 필요한 이유

- **`test_rejects_invalid_vector()`**는 768차원이 아닌 벡터를 넘기면 `ValueError`가 발생하는지 확인한다. 가짜 연결 객체의 커서가 한 번도 호출되지 않았는지 검사해 잘못된 입력이 SQL 실행 전에 차단되는지 확인한다.
- **`test_only_current_published_kb_chunk_is_returned()`**는 공개 개념의 이전 버전과 현재 버전, 초안 개념을 DB에 잠시 등록한다. 셋에 같은 벡터를 넣어 거리 조건을 동일하게 만든다. `problem_bank.search_kb()`를 호출했을 때 공개 개념의 현재 버전만 반환되고, 검색 벡터와 거리가 0인지 확인한다.

## 테스트 구성

- **`kb_db` 픽스처**는 `TEST_DATABASE_URL`로 개발 DB에 연결한다. 테스트가 끝나면 트랜잭션을 롤백해 임시 KB 자료와 설정을 제거한다. 연결값이 비어 있으면 DB 테스트를 건너뛴다.
- **`SET LOCAL ROLE authenticated`**로 PostgreSQL의 로그인 역할에서 검색 함수가 실행되는지 확인한다. 검색 함수는 개인별 자료가 아닌 공개 KB 자료를 반환하므로 학생 UUID를 설정할 필요가 없다. DB 연결 계정에는 테스트 행을 등록하고 이 역할로 전환할 권한이 필요하다.
- **인덱스 스캔 설정은 테스트 트랜잭션에서만 변경한다.** 작은 테스트 데이터에 대해 검색 필터를 일정하게 검증한다. HNSW 인덱스의 성능과 검색 재현율은 별도로 측정한다.
- **고정 벡터로 테스트한다.** 테스트할 때 임베딩 모델을 불러올 필요가 없다. `INSERT`에는 벡터를 표현한 문자열을 매개변수로 전달한다. [Psycopg 타입 변환 문서](https://www.psycopg.org/psycopg3/docs/basic/adapt.html#strings-adaptation)
- **실행 전 개발 DB를 준비한다.** pgvector와 기존 `kb` 테이블을 준비하고 `001_service_tables.sql`, `003_kb_search.sql`을 적용한다. `api/`와 `test/`가 보이는 폴더에서 `python -m pytest test/test_kb_search.py -q`를 실행한다. 문제은행의 수동 문항 시드는 이 검색 테스트에서 사용하지 않는다.
