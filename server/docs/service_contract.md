# 선형대수 서비스 계약 v0.1

> **읽는 법** · 계약은 생성기·서버·웹 화면이 서로 어떤 데이터를 주고받을지 정리한 약속입니다.

이 문서는 기존 형식과 이후 단계의 목표를 구분한다. 새 필드의 선언만으로 API나 DB가 변경되지는 않는다.

## 현재 입력

> **읽는 법** · Preview는 검토용 문제입니다. 파일 속 verified가 620이어도 학생에게 공개된 문항 수를 뜻하지 않습니다.

- linear-algebra-620.json은 verified, per_type, problems를 가진 객체다. verified는 배치 수량이며 공개 승인을 뜻하지 않는다.
- problems의 한 항목은 template_snapshot, parameters, statement, expected_answer, validation_trace, seed를 보관한다. publishable은 false로 유지한다.
- 등록된 생성 문항은 answer_format=exact_json을 사용한다. 기존 수동 문항의 integer와 integer_matrix를 계속 지원한다. 현재 Python 공개·제출 스키마는 확장이 필요하다.

## 이후 생성 및 공개

> **읽는 법** · 문제 문장이 같아도 해설을 고치면 검토 대상이 바뀝니다. 새 버전으로 남기면 과거 풀이를 보존할 수 있습니다.

1. 과목, 유형, 규칙과 템플릿의 버전 및 내용 해시를 고정한다. 새 패턴과 Seed의 중복을 검사한다.
2. 독립 수학 검사, 품질 검사, 단계별 해설 검사 결과를 현재 내용과 연결한다. 실패와 미지원은 공개하지 않는다.
3. 관리자가 같은 내용에 승인한 후 draft에서 published로 전환한다. 기존 SQL 002는 정답·해설 존재와 상태 전이를 확인한다. 검증 이력 및 승인 강제 검사는 후속 작업이다.
4. published에서 withdrawn으로 철회할 수 있다. 내용 변경은 새 revision으로 처리하고 기존 풀이와 연결된 revision은 보존한다.

## 이후 출제 및 제출

> **읽는 법** · 같은 학생이 같은 문제를 두 번 풀면 문항 버전은 같을 수 있지만 풀이 번호는 두 개가 됩니다.

- 공개 응답의 허용 항목은 problem_id, revision_id, version, subject, chapter, problem_type, statement, statement_latex, answer_format, answer_type, 입력 형상이다. 정답, 생성 Snapshot, 검증 상세와 해설은 포함하지 않는다.
- 풀이 요청은 revision_id를 받는다. 학생 ID는 인증 결과로 결정하고 attempt_id와 revision_id를 고정한다. 제출 요청은 해당 attempt_id에 answer만 보낸다.
- 예를 들어 행렬식 제출은 {"answer":"-20"}, 행렬 제출은 {"answer":[["1","0"],["0","1"]]} 형식을 목표로 한다. SVD 입력은 U, Sigma, V를 이름으로 받아 내부 순서에 맞게 변환한다.
- 형식 오류는 422, 인증 누락은 401, 허용되지 않는 작업은 403, 타인의 풀이 등 숨겨야 하는 자원은 404, 중복 제출은 409로 처리한다. 계산기 오류는 오답으로 기록하지 않는다.
- 한 풀이에 제출 한 건을 저장한다. 본인 제출 완료 후에만 해당 버전의 해설을 제공한다. 재풀이는 새 attempt로 생성한다.
- Supabase 토큰 검증과 PostgreSQL 세션의 RLS 적용을 각각 확인한다. 서비스 전용 연결의 권한을 학생 요청에 그대로 사용하지 않는다.
