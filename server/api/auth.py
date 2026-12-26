from dataclasses import dataclass
from uuid import UUID

import httpx

from .config import require_setting, supabase_base_url

@dataclass(frozen=True)
class Identity:
    # Supabase에서 확인한 사용자 ID와 관리자 여부를 담는다.
    user_id: UUID
    is_admin: bool

def auth_headers(access_token: str) -> dict[str, str]:
    # 토큰이 비어있으면 Supabase에 요청을 보내기 전에 중단한다.
    if not access_token:
        raise PermissionError("액세스 토큰이 필요합니다.")

    # 프로젝트 공개 키와 로그인 사용자의 토큰을 요청 헤더에 담는다
    return {
        "apikey": require_setting("SUPABASE_PUBLIC_KEY"),
        "Authorization": f"Bearer {access_token}",
    }

def get_identity(client: httpx.Client, access_token: str) -> Identity:
    # Supabase Auth에 토큰을 보내 현재 로그인한 사용자를 확인한다.
    response = client.get(
        f"{supabase_base_url()}/auth/v1/user",
        headers=auth_headers(access_token),
        timeout=5,
    )

    # Supabase가 인증을 거부하면 사용자 정보를 반환하지 않는다.
    if response.status_code in (401, 403):
        raise PermissionError("유효한 로그인 토큰이 필요합니다.")

    # 그 밖의 HTTP 오류도 예외로 처리한다.
    response.raise_for_status()

    # 002의 관리자 정책과 같은 메타데이터 키를 사용한다.
    user = response.json()
    metadata = user.get("app_metadata") or {}

    return Identity(
        user_id = UUID(user["id"]),
        is_admin = metadata.get("app_role") == "admin",
    )