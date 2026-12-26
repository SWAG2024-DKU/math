# test_access.py 노트 정리

## 각 테스트가 필요한 이유

- **`test_manual_problem_and_public_contract()`**는 DB 연결 없이 입력 모델과 학생용 응답 모델을 검사한다. 수동 문항이 `manual` 출처로 등록되는지, 길이가 다른 행을 가진 행렬이 거부되는지 확인한다. 공개 응답 모델에 채점용 정답과 해설 필드가 없는지도 확인한다.
- **`test_students_only_see_their_own_attempts()`**는 공개 문항을 시작하고 제출한 뒤 해설을 보는 흐름을 검사한다. 학생 A에게 공개 문항만 보이고, 제출 전에는 해설이 보이지 않는지 확인한다. 학생 B가 A의 풀이를 읽거나 대신 제출할 수 없는지 확인한다. A가 채점 상태를 직접 지정할 수 없으며, 정상 제출은 `pending`으로 시작하는지도 확인한다. 관리자 역할로 초안 정답 조회와 문항 철회를 검사하고, 철회 후에는 학생의 풀이 기록이 보존되면서 해설 열람이 중단되는지 확인한다.
- **`test_anon_cannot_read_problem_bank()`**는 로그인하지 않은 역할이 문제은행 테이블을 직접 조회하면 권한 오류가 발생하는지 확인한다.

## 테스트 설정과 도구

- **`api`부터 가져온다.** 작업 폴더 바로 아래에 `api/`와 `tests/`를 둔 구조에서는 `from api.database import connect_database`와 `from api.schemas.problem import ManualProblem, PublicProblem`을 사용한다.

- **`db` 픽스처**는 `TEST_DATABASE_URL`의 개발 DB에 연결한다. 바깥 트랜잭션을 항상 롤백해 테스트 제출과 문항 철회가 DB에 남지 않도록 한다. 권한 오류가 예상되는 명령은 안쪽의 `db.transaction()`으로 감싸 해당 명령의 실패만 되돌리고 검사를 이어간다.
- **`set_actor()`**는 테스트 트랜잭션에서 PostgreSQL 역할과 Supabase가 참조할 JWT 클레임을 설정한다. 학생 A·B, 관리자, 비로그인 요청을 흉내 내며, 관리자 권한 검사는 `app_metadata.app_role`을 사용한다. 실제 로그인이나 토큰 발급은 이 테스트의 범위 밖에 둔다.
- **`PUBLISHED`와 `DRAFT`**는 `seed.sql`의 고정 문항 버전 ID를 사용한다. `TEST_STUDENT_A`와 `TEST_STUDENT_B`에는 개발 Supabase Auth에 등록한 서로 다른 학생의 UUID를 넣는다. A와 B는 같은 문항에 대한 접근 조건을 비교하는 데 사용한다.
- **실행 전에 개발 DB에 `001`, `002`, `seed.sql`을 적용한다.** `api/`와 `tests/`가 보이는 폴더에서 `python -m pytest tests/test_access.py -q`로 실행한다. 연결값이나 학생 ID가 필요한 테스트는 해당 설정이 비어 있으면 건너뛴다.
