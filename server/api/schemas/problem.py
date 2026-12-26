from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    field_validator,
    model_validator,
)

# 지원하는 답안 형식과 실제 답안 값의 타입을 정의한다.
AnswerFormat = Literal["integer", "integer_matrix"]
Answer = StrictInt | list[list[StrictInt]]


def check_answer_shape(answer: Answer) -> None:
    # 배열로 입력된 답안은 비어 있지 않은 직사각형 행렬이어야 한다.
    if isinstance(answer, list):
        if not answer or not answer[0]:
            raise ValueError("행렬에는 적어도 한 행과 한 열이 필요합니다.")
        if any(len(row) != len(answer[0]) for row in answer):
            raise ValueError("행렬의 모든 행은 길이가 같아야 합니다.")


class ManualProblem(BaseModel):
    # 아래에 정의하지 않은 입력 항목이 들어오면 오류를 낸다.
    model_config = ConfigDict(extra="forbid")

    subject: str = "linear_algebra"
    chapter: str = Field(min_length=1)
    statement: str = Field(min_length=1)
    answer_format: AnswerFormat
    answer: Answer
    explanation: str = Field(min_length=1)
    source: Literal["manual"] = "manual"

    @field_validator("subject", "chapter", "statement", "explanation")
    @classmethod
    def nonblank(cls, value: str) -> str:
        # 앞뒤 공백을 제거하고, 공백만 들어온 입력을 거부한다.
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("빈 문자열을 사용할 수 없습니다.")
        return cleaned

    @model_validator(mode="after")
    def answer_matches_format(self):
        # 개별 필드 검사가 끝나면 답안 형태와 지정한 형식을 함께 검사한다.
        check_answer_shape(self.answer)
        expects_integer = self.answer_format == "integer"
        has_integer = isinstance(self.answer, int)

        if expects_integer != has_integer:
            raise ValueError("답안 형식과 정답 값이 일치해야 합니다.")
        return self


class PublicProblem(BaseModel):
    # 출제할 때 학생에게 보여줄 필드만 정의한다.
    problem_id: UUID
    revision_id: UUID
    version: int = Field(ge=1)
    subject: str
    chapter: str
    statement: str
    answer_format: AnswerFormat