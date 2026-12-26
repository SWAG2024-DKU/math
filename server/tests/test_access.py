import json
import os
from uuid import UUID

import pytest
from psycopg.errors import InsufficientPrivilege
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from api.database import connect_database
from api.schemas.problem import ManualProblem, PublicProblem

# seed.sql에서 등록한 공개 문항과 초안 문항의 버전 ID를 사용한다.
PUBLISHED = UUID("20000000-0000-4000-8000-000000000001")
DRAFT = UUID("20000000-0000-4000-8000-000000000002")


@pytest.fixture
def db():
    # 개발 DB에 연결하고 테스트가 끝나면 모든 변경을 되돌린다.
    dsn = os.getenv("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("TEST_DATABASE_URL을 설정하세요.")

    with connect_database(dsn) as connection:
        with connection.transaction(force_rollback=True):
            yield connection


def set_actor(connection, user_id: UUID | None, *, admin: bool = False) -> None:
    # 이전 역할을 해제하고 다음 요청자의 JWT 클레임을 설정한다.
    connection.execute("RESET ROLE")
    claims = {
        "role": "authenticated" if user_id else "anon",
        "app_metadata": {"app_role": "admin"} if admin else {},
    }
    if user_id is not None:
        claims["sub"] = str(user_id)

    connection.execute(
        "SELECT set_config('request.jwt.claims', %s, true)",
        (json.dumps(claims),),
    )

    # 현재 테스트 트랜잭션 안에서만 요청자 역할을 적용한다.
    if user_id is None:
        connection.execute("SET LOCAL ROLE anon")
    else:
        connection.execute("SET LOCAL ROLE authenticated")


def student(name: str) -> UUID:
    # 개발 Supabase Auth에 등록한 학생의 UUID를 읽는다.
    value = os.getenv(f"TEST_STUDENT_{name}")
    if not value:
        pytest.skip(f"개발 학생 {name}의 UUID를 설정하세요.")
    return UUID(value)


def test_manual_problem_and_public_contract():
    # 수동 문항 모델과 학생용 공개 응답의 필드를 확인한다.
    problem = ManualProblem(
        chapter="matrix_operations",
        statement="행렬 A+B를 구하세요.",
        answer_format="integer_matrix",
        answer=[[4, 6], [4, 6]],
        explanation="같은 위치의 원소를 더합니다.",
    )
    assert problem.source == "manual"
    assert "answer" not in PublicProblem.model_fields
    assert "explanation" not in PublicProblem.model_fields

    # 행마다 길이가 다른 배열을 정수 행렬로 받아들이지 않는지 확인한다.
    with pytest.raises(ValidationError):
        ManualProblem.model_validate(
            {**problem.model_dump(), "answer": [[1, 2], [3]]}
        )


def test_students_only_see_their_own_attempts(db):
    student_a, student_b = student("A"), student("B")
    assert student_a != student_b
    answer = Jsonb([[4, 6], [4, 6]])

    # 학생 A에게 공개 문항만 보이고, 정답 원본과 제출 전 해설은 숨겨진다.
    set_actor(db, student_a)
    revisions = db.execute(
        "SELECT id FROM problem_bank.problem_revisions WHERE id IN (%s, %s)",
        (PUBLISHED, DRAFT),
    ).fetchall()
    assert revisions == [(PUBLISHED,)]
    assert db.execute(
        "SELECT value FROM problem_bank.answer_keys WHERE revision_id = %s",
        (PUBLISHED,),
    ).fetchone() is None
    assert db.execute(
        "SELECT body FROM problem_bank.explanations WHERE revision_id = %s",
        (PUBLISHED,),
    ).fetchone() is None

    # 예상한 권한 오류만 되돌리기 위해 안쪽 트랜잭션을 사용한다.
    with pytest.raises(InsufficientPrivilege), db.transaction():
        db.execute(
            "INSERT INTO problem_bank.attempts (revision_id) VALUES (%s)",
            (DRAFT,),
        )

    # 공개 문항에서는 학생 A가 풀이를 시작할 수 있다.
    attempt_id = db.execute(
        """
        INSERT INTO problem_bank.attempts (revision_id)
        VALUES (%s) RETURNING id
        """,
        (PUBLISHED,),
    ).fetchone()[0]

    # 학생 B는 A의 풀이 기록을 볼 수 없고 대신 제출할 수도 없다.
    set_actor(db, student_b)
    assert db.execute(
        "SELECT id FROM problem_bank.attempts WHERE id = %s", (attempt_id,)
    ).fetchone() is None
    with pytest.raises(InsufficientPrivilege), db.transaction():
        db.execute(
            "INSERT INTO problem_bank.submissions (attempt_id, answer) VALUES (%s, %s)",
            (attempt_id, answer),
        )

    # 학생 A도 채점 상태를 직접 지정할 수 없다.
    set_actor(db, student_a)
    with pytest.raises(InsufficientPrivilege), db.transaction():
        db.execute(
            """
            INSERT INTO problem_bank.submissions (attempt_id, answer, grading_status)
            VALUES (%s, %s, 'correct')
            """,
            (attempt_id, answer),
        )

    # 정상 제출은 pending으로 시작하며, 이후 해설을 열람할 수 있다.
    result = db.execute(
        """
        INSERT INTO problem_bank.submissions (attempt_id, answer)
        VALUES (%s, %s) RETURNING grading_status
        """,
        (attempt_id, answer),
    ).fetchone()
    assert result == ("pending",)
    assert db.execute(
        "SELECT body FROM problem_bank.explanations WHERE revision_id = %s",
        (PUBLISHED,),
    ).fetchone() is not None

    # 학생 B에게는 A의 제출 답안과 해설이 계속 숨겨진다.
    set_actor(db, student_b)
    assert db.execute(
        "SELECT answer FROM problem_bank.submissions WHERE attempt_id = %s",
        (attempt_id,),
    ).fetchone() is None
    assert db.execute(
        "SELECT body FROM problem_bank.explanations WHERE revision_id = %s",
        (PUBLISHED,),
    ).fetchone() is None

    # 테스트에서만 관리자 클레임을 설정해 초안 정답 조회와 문항 철회를 확인한다.
    set_actor(db, student_b, admin=True)
    assert db.execute(
        "SELECT value FROM problem_bank.answer_keys WHERE revision_id = %s",
        (DRAFT,),
    ).fetchone() == (7,)
    assert db.execute(
        "SELECT id FROM problem_bank.attempts WHERE id = %s", (attempt_id,)
    ).fetchone() is None
    db.execute(
        "UPDATE problem_bank.problem_revisions SET status = 'withdrawn' WHERE id = %s",
        (PUBLISHED,),
    )

    # 철회 후에도 A의 풀이 기록은 남고 해설 접근은 중단된다.
    set_actor(db, student_a)
    assert db.execute(
        "SELECT id FROM problem_bank.attempts WHERE id = %s", (attempt_id,)
    ).fetchone() == (attempt_id,)
    assert db.execute(
        "SELECT body FROM problem_bank.explanations WHERE revision_id = %s",
        (PUBLISHED,),
    ).fetchone() is None


def test_anon_cannot_read_problem_bank(db):
    # 비로그인 역할은 문제은행을 직접 조회할 수 없다.
    set_actor(db, None)
    with pytest.raises(InsufficientPrivilege), db.transaction():
        db.execute("SELECT id FROM problem_bank.problem_revisions")