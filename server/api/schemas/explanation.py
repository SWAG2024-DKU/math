from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, StringConstraints


class Explanation(BaseModel):
    # 해설을 학생이 실제로 푼 문항 버전에 연결한다.
    revision_id: UUID

    # 앞뒤 공백을 제거한 뒤, 해설이 비어 있으면 거부한다.
    body: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1),
    ]

def to_explanation_fields(revision_id: UUID, verified: dict) -> dict:
    """서버에서 조회한 검증본만 사용한다. 제출 권한과 본문 출처는 호출 서비스가 확인한다."""
    from app.schemas.generated_explanation import require_passed

    if not isinstance(verified, dict) or not isinstance(revision_id, UUID) or str(
            verified.get("revision_id")) != str(revision_id):
        raise ValueError("REVISION_MISMATCH")
    require_passed(verified.get("draft"), verified.get("verdict"))
    # 외부 응답에는 원본 문제와 검증 기록이 포함되지 않는다.
    return Explanation(revision_id=revision_id, body=verified.get("body")).model_dump()
