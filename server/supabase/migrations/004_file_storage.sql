BEGIN;

-- 학습 자료를 보관할 비공개 버킷을 만든다.
-- 파일당 최대 5 MiB로 제한하고 PDF, PNG, JPEG를 허용한다.
INSERT INTO storage.buckets (
    id,
    name,
    public,
    file_size_limit,
    allowed_mime_types
)
VALUES (
    'learning-assets',
    'learning-assets',
    false,
    5242880,
    ARRAY['application/pdf', 'image/png', 'image/jpeg']
);

-- 관리자는 이 버킷의 파일을 읽을 수 있다.
-- 학생은 첫 번째 폴더 이름이 본인의 UUID인 파일만 읽을 수 있다.
CREATE POLICY learning_assets_read ON storage.objects
    FOR SELECT TO authenticated
    USING (
        bucket_id = 'learning-assets'
        AND (
            (SELECT problem_bank.is_admin())
            OR (storage.foldername(name))[1] = (SELECT auth.uid()::text)
        )
    );

-- 관리자만 새 파일을 올릴 수 있다.
-- 경로는 학생UUID/파일버전UUID.확장자 형식이어야 한다.
CREATE POLICY learning_assets_insert ON storage.objects
    FOR INSERT TO authenticated
    WITH CHECK (
        bucket_id = 'learning-assets'
        AND (SELECT problem_bank.is_admin())
        AND name ~ (
            '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/'
            || '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
            || '[.](pdf|png|jpg)$'
        )
    );

COMMIT;