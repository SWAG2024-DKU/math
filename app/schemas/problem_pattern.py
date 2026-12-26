"""문제 유형별 출제 설계와 버전 식별 정보를 한 묶음으로 보관한다."""
from pydantic import BaseModel, ConfigDict, Field


class ProblemPattern(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pattern_id: str
    version: str
    problem_type: str
    answer_type: str
    concept_ids: list[str] = Field(min_length=1)
    formula_ids: list[str]
    template_id: str
    template_version: str
    rule_id: str
    rule_version: str
    template_hash: str
    rule_hash: str
    statement: str
    solution_plan: list[dict]
    validators: list[str]
    difficulty: dict
