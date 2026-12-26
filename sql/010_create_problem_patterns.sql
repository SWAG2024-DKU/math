-- STEP 1 선택 작업. 기존 005~007의 problem 스키마와 템플릿 테이블이 필요하다.
-- 학생 화면에 노출할 수 없는 정답 계산식이 있으므로 내부 운영자만 사용한다.
BEGIN;
CREATE TABLE IF NOT EXISTS problem.problem_patterns (
    pattern_id text NOT NULL,
    pattern_version text NOT NULL,
    template_id varchar(500) NOT NULL,
    template_version varchar(30) NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (pattern_id, pattern_version),
    FOREIGN KEY (template_id, template_version)
        REFERENCES problem.problem_templates(template_id, template_version)
);
ALTER TABLE problem.problem_patterns ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON problem.problem_patterns FROM PUBLIC;
COMMIT;
