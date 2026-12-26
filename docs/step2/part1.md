# STEP 2 · Part 1 · 입력 자료와 해설 데이터 규격

입력 어댑터와 결과 규격을 함께 관리합니다. 입력 해시가 바뀌면 과거 검증 결과를 다시 쓰지 않습니다.

**참고할 자료** · STEP 1 검토 배치

STEP 1 적용 후 프로젝트 루트에 병합합니다. 기존 수정 파일은 백업하고 직접 바꾼 부분이 있다면 맨 아래의 신규 연결 함수만 병합하세요. Part 1은 구현되어 있습니다. 아래 단계는 구현 해설입니다.

[전체 안내](../../STEP2_TODO.md)

## 구현 순서와 기존 코드 활용

먼저 `make_step`과 `make_draft`로 작은 풀이 한 건을 표현해 본다. 그 다음 `load_batch → match_evidence → resolve_context → decode_parameters` 순서로 STEP 1 자료를 연결한다. 검증 결과를 담는 `make_verdict`는 Part 6에서 사용하고, API 변환은 검증이 끝난 뒤 호출한다.

`scripts/problems/common/catalog_audit.py`의 `read`와 `digest`를 재사용한다. `app/problems/pattern_registry.py`의 `registry`로 현행 규격을 확인하되 검토 당시의 patterns.json과 knowledge.json을 보존한다. 기존 API의 Explanation 모델을 다시 정의할 필요는 없다.

한 단계만 받는 make_step은 번호가 양수인지 확인할 수 있다. 전체 순서가 1부터 연속인지는 make_draft에서 확인한다. 입력 해시는 문항이 바뀌었는지, 초안 해시는 풀이가 바뀌었는지 판단하는 데 쓴다.

## 손으로 확인할 예제

기존 422번의 차단된 해시와 교체 후보의 해시를 차례로 넣는다. 기존 것은 거부하고 교체본은 두 검증 기록이 모두 맞을 때만 채택한다. final_answer가 0 또는 False인 경우는 보존하고 누락된 경우만 거부한다.

## 파일별 작업 목록

### 신규 · `app/schemas/generated_explanation.py`

- `make_step` — 풀이 한 단계의 자료를 정의한다.
- `make_draft` — 한 문항의 해설 초안 규격을 정의한다.
- `make_verdict` — 검증 결과와 검사 대상을 연결한다.

### 신규 · `scripts/problems/linear_algebra/explanation_input.py`

- `load_batch` — 검토본과 관련 보고서를 한 실행 폴더에서 읽는다.
- `match_evidence` — 원본과 교체 후보의 검증 이력을 구분한다.
- `resolve_context` — 검토 시점의 개념과 공식을 가져온다.
- `decode_parameters` — 수학 풀이에 쓸 입력만 복원한다.

### 신규 · `scripts/problems/linear_algebra/explanations/__init__.py`

패키지 설명만 포함합니다.

### 수정 · `server/api/schemas/explanation.py`

- `to_explanation_fields` — 기존 API 모델과 연결할 필드를 고른다.

### 신규 · `tests/step2_specs/part1_spec.py`

- `check_part1` — 교체 이력 대조 시나리오를 준비한다.

## 함수별 구현 지침

### `app/schemas/generated_explanation.py`

#### `make_step`

풀이 한 단계의 자료를 정의한다.

`make_step(number: int, action: str, before: dict, after: dict, refs: list) -> dict`

1. 번호는 1부터 연속이어야 한다.
2. 연산 종류와 피연산자를 기계가 다시 계산할 수 있는 값으로 기록한다.
3. before·after의 원본 값과 설명용 문장을 구분하고 concept_id·formula_id의 출처를 묶는다.
4. 빈 단계와 잘못된 참조를 거부한 뒤 단계 객체를 반환한다.

#### `make_draft`

한 문항의 해설 초안 규격을 정의한다.

`make_draft(source: dict, steps: list, final_answer: object) -> dict`

1. 입력 해시·문제 유형·답안 유형·생성기 버전을 연결한다.
2. 비어 있는 풀이와 누락된 답을 거부하되 0과 False는 보존한다.
3. steps와 final_answer를 담고 publishable은 false로 유지한다.

#### `make_verdict`

검증 결과와 검사 대상을 연결한다.

`make_verdict(draft: dict, checks: list, version: str) -> dict`

1. 초안 해시와 검증기 버전을 함께 기록한다.
2. 필수 검사가 비거나 결과가 불확실하면 통과로 기록하지 않는다.
3. 단계 번호와 오류 코드를 모아 passed 또는 failed 또는 unsupported 상태를 반환한다.

### `scripts/problems/linear_algebra/explanation_input.py`

#### `load_batch`

검토본과 관련 보고서를 한 실행 폴더에서 읽는다.

`load_batch(folder: str) -> dict`

1. summary.json의 status와 candidate_batch를 확인한다.
2. ERROR·INCOMPLETE 또는 검토본 누락이면 멈춘다.
3. review_candidates.json의 problems와 patterns.json·knowledge.json을 읽는다.
4. 기존 620문항과 신규 1240문항 전체를 중복 합산하지 않는다.

#### `match_evidence`

원본과 교체 후보의 검증 이력을 구분한다.

`match_evidence(problem: dict, batch: dict) -> dict`

1. STEP 0 digest로 문항 해시를 구한다.
2. blocked.json의 원본 해시를 차단하고 기존 문항은 existing_checks.json과 대조한다.
3. 교체 문항은 replacements.json의 new_hash와 new_previews.jsonl의 checks.validation.payload_hash를 모두 확인한다.
4. 불일치·중복·누락이면 보류하고 일치한 출처와 검토 경고를 반환한다.

#### `resolve_context`

검토 시점의 개념과 공식을 가져온다.

`resolve_context(problem: dict, evidence: dict, batch: dict) -> dict`

1. problem_type으로 패턴과 KB를 찾고 당시 템플릿 사본의 개념 및 공식 ID를 대조한다.
2. 후보 규격과 현행 규격 차이를 남기고 선행 개념이 없으면 보완 요청을 기록한다.
3. RREF의 모순 판정 공식을 소거법의 근거로 잘못 인용하지 않는다.
4. 관련 조건·공식·검토 사유만 풀이기에 전달한다.

#### `decode_parameters`

수학 풀이에 쓸 입력만 복원한다.

`decode_parameters(problem: dict) -> dict`

1. 허용된 유한 수·분수·근호·행렬과 미리 선언된 기호만 읽는다.
2. 행 길이와 변수의 차원 및 크기 한도를 확인한다.
3. 문자열 실행을 금지하고 저장 정답 및 생성 검증 기록을 풀이 입력에서 제외한다.

### `scripts/problems/linear_algebra/explanations/__init__.py`

패키지 설명만 유지한다. import 시 배치 실행이나 파일 읽기를 시작하지 않는다.

### `server/api/schemas/explanation.py`

#### `to_explanation_fields`

기존 API 모델과 연결할 필드를 고른다.

`to_explanation_fields(revision_id: UUID, verified: dict) -> dict`

1. 검증 대상과 revision_id의 대응을 먼저 확인한다.
2. 학생 본인의 제출 여부는 호출 서비스에서 확인하도록 계약에 명시한다.
3. 기존 Explanation의 revision_id와 body만 반환하고 내부 근거와 정답 원문은 제외한다.

### `tests/step2_specs/part1_spec.py`

#### `check_part1`

교체 이력 대조 시나리오를 준비한다.

`check_part1(fixtures: dict) -> None`

1. 기존 422번과 대체 후보를 각각 읽는다.
2. 기존 해시는 거부하고 새 검증 해시와 일치하는 후보만 선택하는지 확인한다.
3. tests/test_step2_part1.py에서 테스트를 실행한다.

## 실행과 테스트

```shell
python -m unittest discover -s tests -p "test_step2_part1.py" -v
```

보고서가 있으면 13건이 실행된다. reports/step1/generate/summary.json이 없으면 통합 5건이 skipped로 표시된다. 단위 테스트 8건만으로 실제 데이터 연동을 확인할 수 없다. [공통 규격](PART1_CONTRACT.md)도 함께 읽는다.

```python
from scripts.problems.linear_algebra.explanation_input import (
    load_batch, match_evidence, resolve_context, decode_parameters
)
batch = load_batch("reports/step1/generate")
p = batch["problems"][0]
evidence = match_evidence(p, batch)
knowledge = resolve_context(p, evidence, batch)
inputs = decode_parameters(p)
print(len(batch["problems"]), evidence["origin"], list(inputs))
```

검토본을 먼저 읽고 승인과 분리한다. load_batch는 손상된 검토본을 차단한다. 보고서가 없으면 FileNotFoundError, 잘못된 필드나 입력이면 KeyError 또는 ValueError 등이 발생한다. 예외를 무시하고 정답을 복사하지 않는다.

추가 파일은 tests/test_step2_part1.py, tests/step2_specs/__init__.py, tests/step2_specs/samples.py, fixtures/contract_v01의 JSON 6개, PART1_CONTRACT.md다. as_data는 계산 결과를 복사하고 require_passed는 검증 결과를 다시 집계한다. API 객체의 revision_id는 UUID이며 JSON 직렬화는 기존 서버가 담당한다.

## 공통 계산 확장판

[함수별 사용법](COMMON_FUNCTIONS.md) · [실행 예제](COMMON_EXAMPLES.md) · [담당별 연결](PART_DEPENDENCIES.md)

운영 패키지는 scripts/problems/linear_algebra/common/ 아래 8개 모듈이다. tests/step2_common/의 67건은 별도 실행기 `python tests/run_step2_common.py`로 검사한다. tests/step2_specs/team_samples.py와 review_case.json은 Part 6·7의 독립 개발용이다. 다른 파트의 문제별 해설은 제공하지 않는다.
