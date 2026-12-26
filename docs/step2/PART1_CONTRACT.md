# STEP 2 공통 입출력 규격 v0.1

Part 1 구현 기준이다. Part 2~7은 이 규격을 사용하는 TODO 상태다. 함수 예시와 실제 수학 검증 결과를 구분한다.

## 1. 각 담당자가 제공하는 값

|담당|호출 및 반환|책임|
|---|---|---|
|Part 1|load_batch(folder) → batch|STEP 1 검토본과 검증 기록을 같은 실행 폴더에서 읽는다.|
|Part 1|match_evidence(problem, batch) → evidence|원본·교체본을 해시로 구분하고 차단·누락·불일치 시 중단한다.|
|Part 1|resolve_context(problem, evidence, batch) → knowledge|검토 시점 KB에서 조건과 공식 쌍을 추리고 누락된 선행 개념을 표시한다.|
|Part 1|decode_parameters(problem) → inputs|parameters만 허용해 수학 입력을 복원한다.|
|Part 2~5|explain_유형ID(inputs, knowledge) → solver_result|steps와 final_answer만 돌려준다. 정답 파일, 원본 전체, 검증 이력을 읽지 않는다.|
|Part 7|make_draft(source, steps, final_answer) 호출|Part 1의 함수로 출처와 풀이를 합친다.|
|Part 6|validate_explanation(problem, draft, context, evidence) → verdict|원본, 공식, 풀이, 정답을 독립 검사하고 Part 1의 make_verdict로 묶는다. context는 위 knowledge와 같다.|
|Part 7|render_solution(draft, verdict) → str|현재 초안과 일치하는 통과 판정만 화면용으로 변환한다.|
|API 연동|to_explanation_fields(revision_id, verified) → dict|향후 제출 권한과 실제 문항 버전을 확인한 뒤 revision_id와 body만 노출한다.|

Part 7은 풀이 호출 전에 Part 6의 validate_source로 원문을 확인한다. 전체 자료는 조립과 검증에만 쓴다. Part 2~5끼리 공유할 행 연산 등의 함수는 계산값과 기록을 반환한다. 다른 유형의 해설 함수 전체를 호출하지 않는다.

## 2. 필드와 자료형

- batch는 problems, patterns, knowledge, existing_checks, blocked, replacements, new_previews, summary를 키로 갖는 내부 사전이다. 뒷부분의 원본 보고서는 파일 형태에 맞춰 읽고, 교체본을 원본에 중복 추가하지 않는다.
- evidence는 payload_hash, origin(existing 또는 replacement), warnings(문자열 목록)를 담는다. source는 payload_hash, problem_type, answer_type, generator_version을 담는다. payload_hash는 STEP 0의 catalog_audit.digest에 검토 문항 전체를 넣은 값이다. 검증 기록과 대조한 뒤 사용한다.
- inputs는 A, B 등 해당 유형의 파라미터 사전이다. 예시는 JSON 저장 형태다. 계산 중에만 SymPy 객체로 바꾸고 결과를 저장하기 전에 JSON 값으로 되돌린다. 신뢰할 수 없는 문자열을 실행하지 않는다.
- knowledge는 conditions, formulas, missing_prerequisites를 담는다. formulas의 항목은 concept_id, formula_id, latex를 가진다. 실제 적용 조건을 확인하고 인용한다. 임의 공식 ID를 추가하지 않는다.
- 정수는 정수, 유리수는 기약분수 문자열, 불리언은 true/false로 유지한다. 0과 false를 누락으로 판단하지 않는다. 벡터의 행·열 방향을 보존한다. answer_type은 STEP 1 값을 유지한다. 같은 유형명이라도 저장 형태는 문제별로 확인한다. 지원하지 못하는 표현은 unsupported로 보낸다.
- make_step(number, action, before, after, refs)는 이 다섯 키를 반환한다. 단계 번호는 1부터 시작한다. 행·열 인덱스는 내부에서 0부터, 화면에서 1부터 센다. before와 after는 변하지 않는 사본으로 둔다. refs는 concept_id와 formula_id의 쌍 목록이다.
- 연산 인자는 before의 op 키에 둔다. 예를 들어 row_add는 before에 matrix와 op={“target”:1,“source”:0,“factor”:−2}, after에 matrix를 둔다. 이는 둘째 행에서 첫째 행의 두 배를 빼는 연산이다. 단계 간 비교는 실제 수학 상태를 대상으로 한다. matrix_multiply는 before에 A와 B, after에 C와 terms를 둔다. terms[i][j]는 내적에 사용한 인수 쌍의 목록이다.
- make_draft는 schema_version, source, steps, final_answer, publishable을 묶는다. 단계가 비거나 번호가 건너뛰면 거부한다. publishable은 항상 false다. 초안 자체에 자신의 해시를 넣지 않는다.
- make_verdict(draft, checks, version)는 draft_hash, validator_version, status, checks를 반환한다. draft_hash는 digest(draft)다. check는 name, status, code, step_number를 갖는다. 특정 단계가 없으면 step_number는 null이다. 검증한 뒤 초안이 바뀌면 다시 검사한다.
- verified는 향후 서비스에서 실제 revision_id, draft, verdict, body를 묶을 때 사용한다. STEP 1 검토본에는 실제 DB revision_id가 없으므로 가짜 UUID로 승인하지 않는다.

## 3. 검사 이름과 판정

필수 검사 이름은 `source`, `steps`, `formulas`, `answer`다. 각 검사에 name, status, code, step_number를 모두 넣는다. 검사 이름은 동일하더라도 한 건의 실패가 전체 판정을 막는다. Part 7은 서버가 관리하는 자료에만 require_passed를 적용한다. 해시는 변경 확인용이며 신뢰할 수 없는 클라이언트가 제출한 판정이나 본문의 진위를 보장하지 않는다.

실제 입력은 decode_parameters가 복원한 SymPy 수와 행렬이다. tests/step2_specs/samples.py의 solver_sample은 input_specs.json과 solver_inputs.json으로 같은 변환을 실행한다. RREF에는 모순 판정용 공식을 전달하지 않는다. 계산에 필요한 공식 누락은 Part 6에서 보류한다. 현행 규격과의 차이는 STEP 1이 기록한 version_review와 warnings를 사용한다.


1. 명백한 오류가 하나라도 있으면 failed로 분류한다. 예를 들어 STEP_GAP, WRONG_RESULT를 사용한다.
2. 필수 검사가 비거나 지원할 수 없으면 unsupported로 분류한다. 판단에 필요한 근거 누락도 이 범주로 둔다.
3. 원본 일치, 단계 재현, 공식 적용, 최종 답 검사가 모두 통과해야 passed다. 기저와 분해 결과는 원소 비교 외에 정의식도 확인한다.
4. 사람의 검토 사유는 review_reasons로 별도 보관한다. 선행 개념 누락만으로 계산이 틀렸다고 볼 수 없다. 예시에서는 해당 근거 검사를 필수로 가정해 보류했다. 팀에서 선택 검사로 정하면 경고만 남긴다.
5. 함수 입력 자체가 잘못된 경우 ValueError와 고정 코드로 중단하고 Part 7이 문항별 오류로 수집한다. 초안 생성 전의 오류에는 가짜 draft_hash를 만들지 않는다. NotImplementedError는 아직 개발 중이라는 표시다.

## 4. 파일을 이용한 병렬 개발

프로젝트 루트의 tests/step2_specs/fixtures/contract_v01/ 아래에 있다. 원본 검토본 620건에서 유형별 첫 문항을 하나씩 선택했다. 새 샘플을 생성하면 같은 순서를 보장할 수 없으므로 해시를 확인한다.

|파일|사용 방법|
|---|---|
|type_index.json|Part 7이 62개 유형의 등록명과 정답 형식을 확인한다. parameters는 관찰한 예시 키이며 모든 변형의 필수 키 목록은 아니다.|
|solver_inputs.json|Part 2~5가 유형 ID로 조회해 inputs와 knowledge를 사용한다. 복원 전 저장 형태이므로 분수 등은 계산 전에 변환한다.|
|validator_answers.json|Part 6의 비교용 정답과 해시다. 풀이기에 전달하지 않는다. 실제 validate_source 검사는 원본과 보고서까지 필요하다.|
|matrix_example.json|행렬곱 한 건의 결과, 초안, 가상 판정이다. 세 항목은 각각 별도 호출의 반환 예시다. 이 파일 전체를 풀이기에 주지 않는다.|

행렬곱 예시에서 두 번째 행과 두 번째 열의 내적은 1×(−1/3)+1×(−1)=−4/3이다. terms[1][1]로 재계산한다. 먼저 초안의 C만 바꿔 해시 불일치를 확인한 뒤, 새 해시로 다시 검산해 중간 계산 오류도 검출하는지 본다.

## 5. 합의 후 첫 테스트

- [ ] Part 1과 2가 matrix_multiply의 입력, 단계, 출력 모양을 확인한다.
- [ ] Part 6은 같은 예제에서 중간 결과 변조, refs 누락, 검증기 미지원을 구별한다.
- [ ] Part 7은 가상 unsupported 판정이 정상 해설로 출력되지 않는지 확인한다.
- [ ] Part 1은 빈 steps와 번호 누락을 거부하고 정답 0과 false를 구별한다.
- [ ] Part 3~5는 기저·정사영·SVD 중 한 건씩 골라 연산 이름과 검산에 필요한 값을 Part 6과 합의한다.
- [ ] 공통 필드나 자료형을 바꿀 때는 규격 버전, 예시, 테스트를 함께 수정한다. 기존에 직접 구현한 Python 파일을 덮어쓰지 않는다.

## 공통 모듈 확장

기존 데이터 규격 v0.1을 유지한다. [공통 함수](COMMON_FUNCTIONS.md)는 수치 행렬과 계산 단계에만 사용한다. [실행 예시](COMMON_EXAMPLES.md)에 행 연산 op의 실제 키가 있다. Part 7의 generate_explanation은 기존 두 인자에 선택적 키워드 services=None을 추가한다. 운영 실행에서는 실제 의존 함수를 선택한다. 모의 객체는 테스트에서만 전달한다.
