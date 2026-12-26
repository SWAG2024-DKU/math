# 003_kb_search.sql 노트 정리

- **설치 위치를 확인한다.** `pg_extension`과 `pg_namespace`를 조회해 pgvector가 설치된 스키마를 찾는다. pgvector나 `kb.concepts`, `kb.concept_chunks`가 없으면 검색 함수 생성을 중단한다. `checks/inspect_existing_database.py`로 이 항목들을 미리 확인할 수 있다.
- **설치 위치를 함수 정의에 넣는다.** `DO` 블록은 마이그레이션을 실행할 때 한 번 수행한다. `format()`의 `%1$I`는 첫 번째 인자인 스키마 이름을 SQL 식별자로 삽입한다. 이렇게 pgvector 타입과 연산자를 설치 위치에 맞춰 지정한다.
- **기존 KB를 조회한다.** 검색 함수는 `problem_bank.search_kb()`에 두고, 지식 자료는 기존 `kb` 스키마에서 읽는다. `kb.concept_chunks`의 청크와 `kb.concepts`의 원본 개념을 `concept_id`로 연결한다.
- **검색 대상을 제한한다.** 공개 상태가 `published`인 개념의 현재 버전 청크만 검색한다. 과목이 일치하고, 청크가 검색 벡터와 같은 임베딩 모델로 만들어졌는지도 확인한다.
- **검색 벡터와 저장된 벡터를 비교한다.** 문자열로 전달받은 검색 벡터를 `vector(768)`로 변환한다. `<=>`로 계산한 코사인 거리가 작은 순서대로 정렬한다. 요청 개수가 비어 있으면 5개를 사용하고, 지정한 개수는 1~20 범위로 제한한다. 조건에 맞는 청크가 적으면 그만큼만 반환한다. [pgvector 검색 문서](https://github.com/pgvector/pgvector#querying)
- **함수 실행 권한을 제한한다.** `SECURITY DEFINER`로 함수 소유자의 권한으로 조회하므로, 검색 이용자에게 KB 테이블의 직접 조회 권한을 추가할 필요가 없다. `search_path`를 고정하고, 함수 생성과 권한 설정을 한 트랜잭션에서 처리한다. `PUBLIC`과 `anon`의 실행 권한을 회수하고 `authenticated`에 부여한다. [PostgreSQL 함수 권한 문서](https://www.postgresql.org/docs/current/sql-createfunction.html#SQL-CREATEFUNCTION-SECURITY)
