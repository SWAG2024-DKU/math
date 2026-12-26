from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

from .problem import Answer, check_answer_shape


class AttemptCreate(BaseModel):
    # 풀이를 시작할 때 문항 버전 ID를 받는다.
    model_config = ConfigDict(extra="forbid")

    revision_id: UUID


class AttemptRead(BaseModel):
    # 서버가 생성한 풀이 ID와 시작 시각을 돌려준다.
    id: UUID
    revision_id: UUID
    started_at: datetime


class SubmissionCreate(BaseModel):
    # 학생의 제출 요청에서 답안만 받는다.
    model_config = ConfigDict(extra="forbid")

    answer: Answer

    @field_validator("answer")
    @classmethod
    def validate_shape(cls, value: Answer) -> Answer:
        # problem.py의 행렬 형태 검사를 재사용한다.
        check_answer_shape(value)
        return value


class SubmissionRead(BaseModel):
    # 제출 답안과 시각을 기록하고 채점 상태를 세 값으로 제한한다.
    attempt_id: UUID
    answer: Answer
    submitted_at: datetime
    grading_status: Literal["pending", "correct", "incorrect"]