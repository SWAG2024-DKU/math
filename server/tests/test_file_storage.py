import os
from uuid import UUID, uuid4

import httpx
import pytest

from api.auth import get_identity
from api.services.file_storage import download_file, upload_file


def test_storage_requests_forward_user_token(monkeypatch):
    # 실제 Supabase 설정 대신 테스트용 URL과 공개 키를 사용한다.
    monkeypatch.setenv("SUPABASE_URL", "https://example.test")
    monkeypatch.setenv("SUPABASE_PUBLIC_KEY", "sample-public-key")

    student_id = uuid4()
    version_id = uuid4()
    path = f"{student_id}/{version_id}.pdf"
    file_bytes = b"sample bytes"
    methods = []

    def handle(request: httpx.Request) -> httpx.Response:
        # HTTP 요청을 가로채 메서드와 헤더를 검사한다.
        methods.append(request.method)
        assert request.url.host == "example.test"
        assert request.headers["apikey"] == "sample-public-key"

        if request.method == "POST":
            # 업로드 경로, 관리자 토큰, 파일 바이트를 확인한다.
            assert request.url.path == f"/storage/v1/object/learning-assets/{path}"
            assert request.headers["authorization"] == "Bearer admin-token"
            assert request.headers["content-type"] == "application/pdf"
            assert request.headers["x-upsert"] == "false"
            assert request.content == file_bytes
            return httpx.Response(200)

        # 다운로드는 학생 토큰을 사용해 비공개 객체에 GET 요청을 보낸다.
        assert request.method == "GET"
        assert request.url.path == (
            f"/storage/v1/object/authenticated/learning-assets/{path}"
        )
        assert request.headers["authorization"] == "Bearer student-token"
        return httpx.Response(200, content=file_bytes)

    # 실제 네트워크 요청 없이 업로드와 다운로드의 반환값을 검사한다.
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        assert upload_file(
            client, "admin-token", student_id, version_id, "pdf", file_bytes
        ) == path
        assert download_file(
            client, "student-token", student_id, version_id, "pdf"
        ) == file_bytes

    assert methods == ["POST", "GET"]


def test_real_storage_access():
    # 실제 테스트 파일 경로와 세 계정의 액세스 토큰을 읽는다.
    keys = (
        "STORAGE_TEST_OBJECT",
        "STORAGE_TEST_OWNER_TOKEN",
        "STORAGE_TEST_OTHER_TOKEN",
        "STORAGE_TEST_ADMIN_TOKEN",
    )
    values = [os.getenv(key, "").strip() for key in keys]
    if not all(values):
        pytest.skip("개발 Storage 객체와 세 계정의 토큰을 설정하세요.")

    path, owner_token, other_token, admin_token = values

    # 학생UUID/파일버전UUID.확장자를 다운로드 함수의 인자로 나눈다.
    student, filename = path.split("/")
    version, extension = filename.rsplit(".", 1)
    student_id = UUID(student)
    file_args = (student_id, UUID(version), extension)

    with httpx.Client() as client:
        # 토큰이 유효하고 각각 의도한 계정에 해당하는지 먼저 확인한다.
        owner = get_identity(client, owner_token)
        other_student = get_identity(client, other_token)
        admin = get_identity(client, admin_token)

        assert owner.user_id == student_id
        assert not owner.is_admin
        assert other_student.user_id != owner.user_id
        assert not other_student.is_admin
        assert admin.is_admin

        # 파일을 배정받은 학생과 관리자는 같은 파일을 내려받는다.
        owner_bytes = download_file(client, owner_token, *file_args)
        assert owner_bytes
        assert download_file(client, admin_token, *file_args) == owner_bytes

        # 같은 파일을 다른 학생의 토큰으로 요청하면 거부된다.
        with pytest.raises(httpx.HTTPStatusError) as exc:
            download_file(client, other_token, *file_args)

        assert exc.value.response.status_code in (400, 403, 404)