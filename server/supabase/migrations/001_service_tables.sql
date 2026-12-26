-- 아래 작업을 한 묶음으로 실행한다. 중간에 실패하면 전체를 되돌린다.
BEGIN;

-- 문제은행과 풀이 기록을 담을 스키마를 만든다.
CREATE SCHEMA problem_bank;
REVOKE ALL ON SCHEMA problem_bank FROM PUBLIC, anon, authenticated;
GRANT USAGE ON SCHEMA problem_bank TO authenticated;

-- 문항의 고유 ID와 과목·단원을 저장한다.
CREATE TABLE problem_bank.problems (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    subject text NOT NULL CHECK (length(btrim(subject)) > 0),
    chapter text NOT NULL CHECK (length(btrim(chapter)) > 0)
);

-- 학생이 실제로 보게 될 본문과 답안 형식을 버전별로 저장한다.
CREATE TABLE problem_bank.problem_revisions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    problem_id uuid NOT NULL REFERENCES problem_bank.problems(id),
    version integer NOT NULL CHECK (version > 0),
    statement text NOT NULL CHECK (length(btrim(statement)) > 0),
    answer_format text NOT NULL
        CHECK (answer_format IN ('integer', 'integer_matrix')),
    source text NOT NULL DEFAULT 'manual' CHECK (source = 'manual'),
    status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'published', 'withdrawn')),

    -- 같은 문항에는 같은 버전 번호를 두 번 쓸 수 없다.
    UNIQUE (problem_id, version)
);

-- 채점용 정답을 해당 문항 버전에 연결한다.
-- 정수는 JSON 숫자로, 행렬은 JSON 배열로 저장한다.
CREATE TABLE problem_bank.answer_keys (
    revision_id uuid PRIMARY KEY REFERENCES problem_bank.problem_revisions(id),
    value jsonb NOT NULL CHECK (jsonb_typeof(value) IN ('array', 'number'))
);

-- 제출 후 보여줄 풀이를 해당 문항 버전에 연결한다.
CREATE TABLE problem_bank.explanations (
    revision_id uuid PRIMARY KEY REFERENCES problem_bank.problem_revisions(id),
    body text NOT NULL CHECK (length(btrim(body)) > 0)
);

-- 어느 학생이 어느 문항 버전을 풀기 시작했는지 기록한다.
-- 로그인한 학생의 ID는 Supabase의 auth.uid()에서 가져온다.
CREATE TABLE problem_bank.attempts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id),
    revision_id uuid NOT NULL REFERENCES problem_bank.problem_revisions(id),
    started_at timestamptz NOT NULL DEFAULT now()
);

-- 특정 학생의 풀이 기록이나 특정 문항 버전의 풀이 기록을 찾는 데 쓴다.
CREATE INDEX attempts_student_revision_idx
    ON problem_bank.attempts (student_id, revision_id);

-- 풀이 시도 한 건에 제출 한 건을 연결한다.
-- 채점 전에는 pending 상태로 시작한다.
CREATE TABLE problem_bank.submissions (
    attempt_id uuid PRIMARY KEY REFERENCES problem_bank.attempts(id),
    answer jsonb NOT NULL CHECK (jsonb_typeof(answer) IN ('array', 'number')),
    submitted_at timestamptz NOT NULL DEFAULT now(),
    grading_status text NOT NULL DEFAULT 'pending'
        CHECK (grading_status IN ('pending', 'correct', 'incorrect'))
);

COMMIT;

