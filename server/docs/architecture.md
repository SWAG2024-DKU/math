# 시스템 구조

> **읽는 법** · 행렬식 문제 한 건을 떠올려 보세요. 행렬 크기 범위는 생성 규칙에, 실제 뽑힌 숫자는 Preview에, 학생이 푼 버전은 서비스 DB에 연결됩니다.

## 현재 동작

> **읽는 법** · 아래 번호는 역할을 설명합니다. 한 명령으로 모든 단계가 자동 실행되는 것은 아닙니다.

1. data/concepts의 개념과 data/generation_rules의 규칙을 app/problems에서 템플릿으로 연결한다.
2. scripts/problems/common/problem_instance_generator.py가 파라미터와 문장, 정답, 검증 이력이 들어간 Preview를 만든다.
3. independent_instance_validator.py는 선형대수 문장의 재구성, 제약조건 및 수학적 조건을 점검한다.
4. server/preview_linear_algebra_explanations.py는 행렬식·RREF·SVD 해설을 출력한다.
5. server/ingest_generated_problems.py는 별도의 검토 배치 형식에서 문제·버전·정답을 초안으로 저장한다. 통합 620문항 JSON을 이 명령에 직접 넣지 않는다.

## 저장소별 책임

> **읽는 법** · 스키마는 데이터베이스 안에서 관련 표를 묶는 이름입니다. 예를 들어 kb.concepts는 kb 안의 concepts 표입니다.

| 위치 | 책임 | 이후 연결 |
|---|---|---|
| kb | concepts, concept_chunks 및 768차원 벡터 | concept_id와 개념 내부 formula_id를 우선 사용 |
| problem | problem_templates와 template_concepts, 생성 및 검증 실험 | 생성 버전·해시로 서비스 문항을 추적 |
| problem_bank | problems, problem_revisions, answer_keys, explanations, attempts, submissions | 공개 상태와 출제 기준의 단일 원천 |

생성 연구용 confirmed와 서비스 published는 별개의 상태다. STEP 0은 기존 DB를 조회하거나 상태를 전환하지 않는다.

## 후속 경계

> **읽는 법** · 검증 통과와 공개 승인을 따로 둬서 검토 중인 문제가 학생에게 노출되지 않게 합니다.

생성기는 파일을 입력받아 검증 가능한 묶음을 반환한다. 등록 서비스가 한 문항의 데이터를 트랜잭션으로 저장한다. 관리자가 동일한 내용의 검수 결과를 승인한 뒤 공개한다. 사용자 API는 공개된 문항의 허용 필드만 반환한다. 채점기는 학생이 시작한 버전으로 채점한다. Worker는 승인 권한을 갖지 않는다.
