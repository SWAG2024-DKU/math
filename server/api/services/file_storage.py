from uuid import UUID

import httpx

from ..auth import auth_headers
from ..config import supabase_base_url

# 004_file_storage.sql에서 정한 버킷 이름과 업로드 제한을 사용한다.
BUCKET = "learning-assets"
MAX_SIZE = 5 * 1024 * 1024
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
}


def object_path(student_id: UUID, version_id: UUID, extension: str) -> str:
    # 허용한 확장자만 받아 학생별 파일 경로를 만든다.
    if extension not in CONTENT_TYPES:
        raise ValueError("확장자는 pdf, png, jpg만 사용할 수 있습니다.")

    return f"{student_id}/{version_id}.{extension}"


def upload_file(
    client: httpx.Client,
    access_token: str,
    student_id: UUID,
    version_id: UUID,
    extension: str,
    data: bytes,
) -> str:
    path = object_path(student_id, version_id, extension)

    # 요청을 보내기 전에 빈 파일과 크기 제한을 초과한 파일을 걸러낸다.
    if not 1 <= len(data) <= MAX_SIZE:
        raise ValueError("파일 크기는 1바이트 이상, 5 MiB 이하여야 합니다.")

    # 사용자 토큰과 파일 유형을 전달하고 기존 파일의 덮어쓰기를 막는다.
    headers = auth_headers(access_token)
    headers.update({
        "Content-Type": CONTENT_TYPES[extension],
        "x-upsert": "false",
        "Cache-Control": "max-age=0",
    })

    # 파일 바이트를 POST 요청의 본문에 담는다.
    response = client.post(
        f"{supabase_base_url()}/storage/v1/object/{BUCKET}/{path}",
        headers=headers,
        content=data,
        timeout=15,
    )

    # 성공한 경우에만 저장 경로를 반환한다.
    response.raise_for_status()
    return path


def download_file(
    client: httpx.Client,
    access_token: str,
    student_id: UUID,
    version_id: UUID,
    extension: str,
) -> bytes:
    path = object_path(student_id, version_id, extension)

    # 사용자 토큰을 넣어 비공개 파일의 다운로드를 요청한다.
    response = client.get(
        f"{supabase_base_url()}/storage/v1/object/authenticated/{BUCKET}/{path}",
        headers=auth_headers(access_token),
        timeout=15,
    )

    # 접근 거부 등은 예외로 처리하고 성공하면 파일 바이트를 반환한다.
    response.raise_for_status()
    return response.content