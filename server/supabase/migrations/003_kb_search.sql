BEGIN;

DO $migration$
DECLARE
    vector_schema name;
BEGIN
    -- pgvector가 설치된 스키마 이름을 찾는다.
    SELECT n.nspname INTO vector_schema
    FROM pg_extension AS e
    JOIN pg_namespace AS n ON n.oid = e.extnamespace
    WHERE e.extname = 'vector';

    -- 검색에 필요한 확장과 KB 테이블이 모두 있는지 확인한다.
    IF vector_schema IS NULL
        OR to_regclass('kb.concepts') IS NULL
        OR to_regclass('kb.concept_chunks') IS NULL THEN
        RAISE EXCEPTION 'Apply the existing KB schema and pgvector first';
    END IF;

    -- %1$I에 pgvector의 스키마 이름을 넣어 타입과 연산자의 위치를 지정한다.
    EXECUTE format($definition$
        CREATE FUNCTION problem_bank.search_kb(
            p_subject text,
            p_model text,
            p_embedding text,
            p_limit integer
        )
        RETURNS TABLE (
            concept_id varchar,
            heading text,
            content_text text,
            distance double precision
        )
        LANGUAGE sql
        STABLE
        -- 함수 소유자의 권한으로 조회하고, 이름 검색 경로를 고정한다.
        SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        AS $query$
            -- 검색 벡터를 768차원으로 변환하고 코사인 거리를 계산한다.
            SELECT c.concept_id,
                   c.heading,
                   c.content_text,
                   c.embedding OPERATOR(%1$I.<=>) p_embedding::%1$I.vector(768)
            FROM kb.concept_chunks AS c
            JOIN kb.concepts AS k ON k.concept_id = c.concept_id
            -- 공개된 개념의 현재 버전 중 과목과 임베딩 모델이 일치하는 청크를 고른다.
            WHERE k.status = 'published'
              AND c.source_content_version = k.content_version
              AND k.subject_id = p_subject
              AND c.subject_id = p_subject
              AND c.embedding_model = p_model
            -- 가까운 순으로 정렬한다. 기본 요청 개수는 5개, 허용 범위는 1~20개다.
            ORDER BY c.embedding OPERATOR(%1$I.<=>) p_embedding::%1$I.vector(768)
            LIMIT least(greatest(coalesce(p_limit, 5), 1), 20)
        $query$
    $definition$, vector_schema);
END;
$migration$;

-- 기본 실행 권한을 회수하고 로그인 역할에 함수 실행을 허용한다.
REVOKE ALL ON FUNCTION problem_bank.search_kb(text, text, text, integer)
    FROM PUBLIC, anon;

GRANT EXECUTE ON FUNCTION problem_bank.search_kb(text, text, text, integer)
    TO authenticated;

COMMIT;