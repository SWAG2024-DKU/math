from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

class JobStatus(BaseModel):
    # 작업 한 건을 고유하게 식별한다.
    id: UUID

    # 요청한 작업의 종류를 지정한다.
    kind: Literal["generate_problem", "generate_explanation"]

    # 작업의 현재 상태를 허용된 값 중 하나로 표현한다.
    state: Literal["queued", "running", "succeeded", "failed", "cancelled"]

    # 실행 횟수는 0부터 시작하고 음수는 허용하지 않는다.
    attempts: int = Field(default=0, ge=0)