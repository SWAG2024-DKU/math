BEGIN;

-- 1. 두 문항의 고유 ID와 과목·단원을 등록한다.
INSERT INTO problem_bank.problems (id, subject, chapter) VALUES
    ('10000000-0000-4000-8000-000000000001', 'linear_algebra', 'matrix_operations'),
    ('10000000-0000-4000-8000-000000000002', 'linear_algebra', 'determinants');

-- 2. 각 문항의 첫 번째 버전을 등록한다.
-- source와 status를 생략하면 기본값인 manual과 draft가 적용된다.
INSERT INTO problem_bank.problem_revisions
    (id, problem_id, version, statement, answer_format)
VALUES
    (
        '20000000-0000-4000-8000-000000000001',
        '10000000-0000-4000-8000-000000000001',
        1,
        'A = [[1, 2], [3, 4]], B = [[3, 4], [1, 2]]일 때 A + B를 구하세요.',
        'integer_matrix'
    ),
    (
        '20000000-0000-4000-8000-000000000002',
        '10000000-0000-4000-8000-000000000002',
        1,
        '행렬 [[2, 1], [3, 5]]의 행렬식을 구하세요.',
        'integer'
    );

-- 3. 채점용 정답을 문항 버전 ID에 연결한다.
-- 행렬은 JSON 배열로, 행렬식은 JSON 숫자로 저장한다.
INSERT INTO problem_bank.answer_keys (revision_id, value) VALUES
    ('20000000-0000-4000-8000-000000000001', '[[4, 6], [4, 6]]'::jsonb),
    ('20000000-0000-4000-8000-000000000002', '7'::jsonb);

-- 4. 각 문항 버전에 맞는 해설을 등록한다.
INSERT INTO problem_bank.explanations (revision_id, body) VALUES
    (
        '20000000-0000-4000-8000-000000000001',
        '같은 위치의 원소를 더하면 [[1+3, 2+4], [3+1, 4+2]] = [[4, 6], [4, 6]]입니다.'
    ),
    (
        '20000000-0000-4000-8000-000000000002',
        '2×2 행렬의 행렬식은 ad−bc이므로 2×5−1×3 = 7입니다.'
    );

-- 5. 정답과 해설을 등록한 뒤 행렬 덧셈 문항만 공개한다.
-- 행렬식 문항은 draft로 남겨 학생에게 숨겨지는지 확인한다.
UPDATE problem_bank.problem_revisions
SET status = 'published'
WHERE id = '20000000-0000-4000-8000-000000000001';

COMMIT;