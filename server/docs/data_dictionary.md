# 데이터 사전

> **읽는 법** · 한 문제의 정답이 −20이면 expected_answer는 −20, answer_type은 scalar입니다. answer_format은 서비스가 그 값을 저장하는 방식을 뜻합니다.

| 항목 | 형식과 기준 | 용도 |
|---|---|---|
| subject_id | linear_algebra | 생성 과목. 서비스의 subject에 매핑 |
| unit_id | taxonomy 내부 문자열 | 단원. 서비스의 chapter에 매핑 |
| concept_ids | 문자열 배열 | kb.concepts의 concept_id |
| formula_ids | 문자열 배열 | 해당 개념의 formulas 안에서 조회 |
| problem_type | 문자열 | 패턴 및 해설·채점기 선택. 선형대수 62종 |
| rule_id, rule_version | 규칙의 복합키 | Preview의 generation_rule_id, generation_rule_version과 비교 |
| template_id, template_version | 템플릿의 복합키 | template_snapshot 및 카탈로그 조회 |
| parameters | JSON 객체 | 생성 당시 실제 값. Snapshot 내부 parameters는 생성 규격 |
| seed | 정수 | 실제 선택된 Seed. 재시도 전 시작 Seed와 구분 |
| expected_answer | JSON | 공개 응답에서 제외. 저장 시 answer_keys.value |
| answer_type | 수학 답안 구조 | 입력 위젯과 파서 선택 |
| answer_format | 서비스 저장 방식 | integer, integer_matrix 또는 exact_json |
| statement | 문자열 | 문제 본문 |
| statement_latex | 문자열 또는 null | 수식 단독일 수 있어 본문을 대체하지 않음 |
| validation_trace | 객체 | 생성 중 검사 기록. 독립 검증 이력은 별도 |
| review_status, publishable | 문자열, 불리언 | Preview 상태. 서비스의 공개 상태와 분리 |
| problem_id | UUID | 문항의 안정적 식별자 |
| revision_id | UUID | 학생이 풀게 되는 특정 버전 |
| attempt_id | UUID | 한 번의 풀이와 제출 연결 |
| grading_status | pending, correct, incorrect | 현재 제출 상태 |

## 선형대수 정답 구조

> **읽는 법** · matrix는 행렬 하나입니다. SVD의 matrix_tuple은 순서가 정해진 U, Σ, V 세 행렬을 함께 담습니다.

- 숫자 및 수식은 scalar, scalar_list, expression, vector_expression, equation을 사용한다.
- 배열은 matrix, vector, vector_list, matrix_pair, matrix_list, matrix_tuple을 사용한다.
- 판정과 선택은 boolean, single_choice, multiple_choice를 사용한다.

실제 채점은 problem_type과 함께 결정한다. 기저, 고유벡터, SVD에는 수학적으로 유효한 복수 표현이 존재한다.

## STEP 0 보고서

> **읽는 법** · 예를 들어 row가 7이면 원본 배열에서 problems[6]을 확인합니다. 보고서는 1부터, Python 배열 위치는 0부터 셉니다.

lineage.json의 row는 원본 problems 배열의 1부터 시작하는 순번이다. payload_hash는 해당 Preview 객체 전체, snapshot_hash는 내장 템플릿, current_template_hash와 current_rule_hash는 현재 기본 파일을 지칭한다. matching_candidates는 템플릿 내용이 같은 후보 폴더와 그 안의 규칙 해시다. candidate_rule_diff는 후보 규칙 해시 중 현재 규칙과 같은 것이 없을 때 참이다.
