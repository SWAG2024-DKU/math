import os
from hashlib import sha256
from unittest.mock import Mock
from uuid import uuid4

import pytest

from api.database import connect_database
from api.repositories.kb import search_kb


@pytest.fixture
def kb_db():
    # 개발 DB 연결값이 없으면 DB 테스트만 건너뛴다.
    dsn = os.getenv("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("TEST_DATABASE_URL을 설정하세요.")

    # 테스트가 끝나면 임시 KB 데이터와 설정을 모두 되돌린다.
    with connect_database(dsn) as connection:
        with connection.transaction(force_rollback=True):
            yield connection


def test_rejects_invalid_vector():
    # DB에 연결하지 않고 잘못된 입력이 SQL 실행 전에 거부되는지 확인한다.
    connection = Mock()

    with pytest.raises(ValueError, match="768"):
        search_kb(
            connection,
            subject="linear_algebra",
            model="test-model",
            embedding=[1.0],
        )

    connection.cursor.assert_not_called()


def test_only_current_published_kb_chunk_is_returned(kb_db):
    # 기존 KB 자료와 섞이지 않도록 테스트용 과목과 개념 ID를 만든다.
    subject = f"test_{uuid4().hex}"
    published_id = f"{subject}_published"
    draft_id = f"{subject}_draft"
    model = "test-model"

    # 모든 청크와 검색 요청에 동일한 768차원 벡터를 사용한다.
    embedding = [1.0] + [0.0] * 767
    vector_text = "[" + ",".join(str(value) for value in embedding) + "]"

    # 공개 개념의 현재 버전은 2번, 초안 개념의 현재 버전은 1번이다.
    kb_db.execute(
        """
        INSERT INTO kb.concepts (
            concept_id, subject_id, chapter_id, name_ko,
            content, status, content_version
        )
        VALUES
            (%s, %s, 'matrix', '공개 개념', '{}', 'published', 2),
            (%s, %s, 'matrix', '초안 개념', '{}', 'draft', 1)
        """,
        (published_id, subject, draft_id, subject),
    )

    # 공개 개념의 이전·현재 버전과 초안 개념에 청크를 하나씩 넣는다.
    content_text = "행렬의 대응 성분"
    content_hash = sha256(content_text.encode("utf-8")).hexdigest()
    chunks = [
        (published_id, 1, 0, "이전 버전"),
        (published_id, 2, 1, "현재 버전"),
        (draft_id, 1, 0, "초안"),
    ]

    for concept_id, version, chunk_index, heading in chunks:
        kb_db.execute(
            """
            INSERT INTO kb.concept_chunks (
                concept_id, subject_id, chapter_id, chunk_index, chunk_type,
                heading, content_text, token_count, content_hash,
                source_content_version, embedding_model, embedding
            )
            VALUES (
                %s, %s, 'matrix', %s, 'definition',
                %s, %s, 4, %s, %s, %s, %s
            )
            """,
            (
                concept_id, subject, chunk_index, heading, content_text,
                content_hash, version, model, vector_text,
            ),
        )

    # 이 테스트에서는 벡터 인덱스의 근사 검색 영향을 제외한다.
    kb_db.execute("SET LOCAL enable_indexscan = off")

    # 로그인 역할로 전환한 뒤 problem_bank.search_kb()를 호출한다.
    kb_db.execute("SET LOCAL ROLE authenticated")
    results = search_kb(
        kb_db,
        subject=subject,
        model=model,
        embedding=embedding,
    )

    # 공개 개념의 현재 버전만 반환되고 코사인 거리가 0인지 확인한다.
    assert [(row["concept_id"], row["heading"]) for row in results] == [
        (published_id, "현재 버전")
    ]
    assert results[0]["distance"] == pytest.approx(0.0)