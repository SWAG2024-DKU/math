BEGIN;

-- Supabase가 발급한 JWT의 app_metadata에서 관리자 여부를 확인한다.
CREATE FUNCTION problem_bank.is_admin()
RETURNS boolean
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
    SELECT coalesce(
        auth.jwt() -> 'app_metadata' ->> 'app_role' = 'admin',
        false
    )
$$;

REVOKE ALL ON FUNCTION problem_bank.is_admin() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION problem_bank.is_admin() TO authenticated;

-- 각 테이블에 행 수준 보안(RLS)을 켠다.
ALTER TABLE problem_bank.problems ENABLE ROW LEVEL SECURITY;
ALTER TABLE problem_bank.problem_revisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE problem_bank.answer_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE problem_bank.explanations ENABLE ROW LEVEL SECURITY;
ALTER TABLE problem_bank.attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE problem_bank.submissions ENABLE ROW LEVEL SECURITY;

-- 기존 권한을 걷어내고 로그인 계정에 필요한 동작만 허용한다.
-- 실제로 접근할 수 있는 행은 아래 RLS 정책에서 정한다.
REVOKE ALL ON ALL TABLES IN SCHEMA problem_bank FROM PUBLIC, anon, authenticated;
GRANT SELECT ON ALL TABLES IN SCHEMA problem_bank TO authenticated;

GRANT INSERT ON problem_bank.problems, problem_bank.problem_revisions,
    problem_bank.answer_keys, problem_bank.explanations TO authenticated;
GRANT UPDATE (status) ON problem_bank.problem_revisions TO authenticated;

-- 학생이 직접 입력할 수 있는 열을 제한한다.
-- 학생 ID와 채점 상태에는 001에서 정한 기본값을 사용한다.
GRANT INSERT (revision_id) ON problem_bank.attempts TO authenticated;
GRANT INSERT (attempt_id, answer) ON problem_bank.submissions TO authenticated;

-- 학생은 공개된 버전만 읽고, 관리자는 모든 버전을 읽는다.
CREATE POLICY revisions_read ON problem_bank.problem_revisions
    FOR SELECT TO authenticated
    USING (status = 'published' OR (SELECT problem_bank.is_admin()));

-- 학생에게는 공개 버전이 있는 문항의 과목과 단원만 보인다.
CREATE POLICY problems_read ON problem_bank.problems
    FOR SELECT TO authenticated
    USING (
        (SELECT problem_bank.is_admin()) OR EXISTS (
            SELECT 1
            FROM problem_bank.problem_revisions AS r
            WHERE r.problem_id = problems.id
              AND r.status = 'published'
        )
    );

-- 관리자는 문항을 만들고, 새 버전을 초안으로 등록한다.
CREATE POLICY problems_insert ON problem_bank.problems
    FOR INSERT TO authenticated
    WITH CHECK ((SELECT problem_bank.is_admin()));

CREATE POLICY revisions_insert ON problem_bank.problem_revisions
    FOR INSERT TO authenticated
    WITH CHECK ((SELECT problem_bank.is_admin()) AND status = 'draft');

-- 관리자만 공개 상태를 바꿀 수 있다.
-- UPDATE 권한은 위에서 status 열에만 부여했다.
CREATE POLICY revisions_update ON problem_bank.problem_revisions
    FOR UPDATE TO authenticated
    USING ((SELECT problem_bank.is_admin()))
    WITH CHECK ((SELECT problem_bank.is_admin()));

-- 관리자는 정답 원본을 조회하고, 초안에 정답을 등록한다.
CREATE POLICY keys_read ON problem_bank.answer_keys
    FOR SELECT TO authenticated
    USING ((SELECT problem_bank.is_admin()));

CREATE POLICY keys_insert ON problem_bank.answer_keys
    FOR INSERT TO authenticated
    WITH CHECK (
        (SELECT problem_bank.is_admin()) AND EXISTS (
            SELECT 1
            FROM problem_bank.problem_revisions AS r
            WHERE r.id = answer_keys.revision_id
              AND r.status = 'draft'
        )
    );

-- 관리자는 초안에 해설을 등록한다.
CREATE POLICY explanations_insert ON problem_bank.explanations
    FOR INSERT TO authenticated
    WITH CHECK (
        (SELECT problem_bank.is_admin()) AND EXISTS (
            SELECT 1
            FROM problem_bank.problem_revisions AS r
            WHERE r.id = explanations.revision_id
              AND r.status = 'draft'
        )
    );

-- 학생은 자기 풀이 기록을 읽고, 공개 문항에서만 풀이를 시작한다.
CREATE POLICY attempts_read ON problem_bank.attempts
    FOR SELECT TO authenticated
    USING (
        student_id = (SELECT auth.uid())
        AND NOT (SELECT problem_bank.is_admin())
    );

CREATE POLICY attempts_insert ON problem_bank.attempts
    FOR INSERT TO authenticated
    WITH CHECK (
        student_id = (SELECT auth.uid())
        AND NOT (SELECT problem_bank.is_admin())
        AND EXISTS (
            SELECT 1
            FROM problem_bank.problem_revisions AS r
            WHERE r.id = attempts.revision_id
              AND r.status = 'published'
        )
    );

-- 학교 계정의 제출을 해당 학생의 풀이 기록을 통해 확인한다.
-- 새 제출은 문항 버전이 여전히 공개 상태일 때만 허용한다.
CREATE POLICY submissions_read ON problem_bank.submissions
    FOR SELECT TO authenticated
    USING (EXISTS (
        SELECT 1
        FROM problem_bank.attempts AS a
        WHERE a.id = submissions.attempt_id
          AND a.student_id = (SELECT auth.uid())
    ));

CREATE POLICY submissions_insert ON problem_bank.submissions
    FOR INSERT TO authenticated
    WITH CHECK (EXISTS (
        SELECT 1
        FROM problem_bank.attempts AS a
        JOIN problem_bank.problem_revisions AS r ON r.id = a.revision_id
        WHERE a.id = submissions.attempt_id
          AND a.student_id = (SELECT auth.uid())
          AND r.status = 'published'
    ));

-- 학생은 공개 버전에 본인이 제출한 뒤에 해설을 읽는다.
-- 관리자는 검수에 필요한 해설을 읽을 수 있다.
CREATE POLICY explanations_read ON problem_bank.explanations
    FOR SELECT TO authenticated
    USING (
        (SELECT problem_bank.is_admin()) OR EXISTS (
            SELECT 1
            FROM problem_bank.attempts AS a
            JOIN problem_bank.submissions AS s ON s.attempt_id = a.id
            JOIN problem_bank.problem_revisions AS r ON r.id = a.revision_id
            WHERE a.student_id = (SELECT auth.uid())
              AND r.id = explanations.revision_id
              AND r.status = 'published'
        )
    );

-- 상태가 바뀌기 전에 허용된 전환인지 검사한다.
CREATE FUNCTION problem_bank.check_status_change()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
BEGIN
    IF NEW.status = OLD.status THEN
        RETURN NEW;
    END IF;

    -- 정답과 해설이 모두 등록된 초안만 공개한다.
    IF OLD.status = 'draft' AND NEW.status = 'published' THEN
        IF NOT EXISTS (
            SELECT 1 FROM problem_bank.answer_keys AS k WHERE k.revision_id = OLD.id
        ) OR NOT EXISTS (
            SELECT 1 FROM problem_bank.explanations AS e WHERE e.revision_id = OLD.id
        ) THEN
            RAISE EXCEPTION 'Publication requires an answer key and an explanation'
                USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;

    -- 공개된 버전은 철회할 수 있다.
    IF OLD.status = 'published' AND NEW.status = 'withdrawn' THEN
        RETURN NEW;
    END IF;

    RAISE EXCEPTION 'Invalid publication status transition'
        USING ERRCODE = '23514';
END;
$$;

CREATE TRIGGER check_revision_status
    BEFORE UPDATE OF status ON problem_bank.problem_revisions
    FOR EACH ROW EXECUTE FUNCTION problem_bank.check_status_change();

REVOKE ALL ON FUNCTION problem_bank.check_status_change() FROM PUBLIC;

COMMIT;

