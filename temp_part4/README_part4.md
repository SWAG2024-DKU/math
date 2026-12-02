# 문제 검수 (1) · Part 4

기준은 첨부 math.zip에 포함된 origin/Problem_confirm의 2689d40605b80c32bfcf2dc75fcea7bca242b9b1입니다. part4.patch에는 배정된 소스 6개 파일과 공용 테스트의 LA-T01 변경만 포함되어 있습니다. candidates/에는 실제 실행한 확장 후보와 유형별 정책 명세가 들어 있습니다.

## 적용 및 실행

프로젝트 루트의 해당 커밋 또는 이를 포함하는 작업 브랜치에서 아래 명령을 실행하십시오. 예시에서는 압축을 푼 디렉터리를 프로젝트 루트 아래의 Part4로 가정합니다.

```sh
git apply --check Part4/part4.patch
git apply Part4/part4.patch
python -m pytest -q tests/todo_linear_algebra_diversity.py::test_review_metadata_preserved_and_policy_idempotent
python -m scripts.problems.common.generate_generation_rules --subject linear_algebra --policy extended --seed 0 --output-dir review/part4
```

## 연동 규격

- Part 1은 manifest.json의 policy_mode, policy_version, rules[problem_type].effective_mode를 읽으십시오. 6개 행렬 구조 유형과 4개 유리수 원소 유형을 우선 확장했습니다. 나머지 52개 유형은 기존 모드를 사용합니다. SVD, Compact SVD, Jordan에는 조밀성 목표를 적용하지 않습니다.
- Part 2에는 생성된 linear_algebra.json과 policy_version을 전달하십시오. status와 executable은 원본 이력입니다. 후보별 검수 상태는 candidate_review_status, 실제 사용 가능 여부는 publishable에 구분했습니다. 모든 후보는 출제 불가로 기록됩니다.
- Part 3용 제안 규격은 element_type=rational, element_rational_mode=reduced_mixture, element_numerator_min/max, element_denominator_min/max, element_integer_weight/fraction_weight입니다. 분자 –3~3, 분모 2~3, 정수와 비정수 선택 가중치 3 대 1입니다. 유효 표본의 실제 비율은 입력 조건과 재시도에 따라 달라지며 Part 3 최종본과의 실측이 필요합니다.
- Part 5의 전용 행렬 생성기는 matrix_structure_mode=extended를 받습니다. 차원, 행렬 생성기 식별자, 허용 원소 범위와 답 난도는 원본을 유지합니다.
- Part 6 검토용 수치는 manifest의 criteria.per_type에 있습니다. 유리수 확장 유형은 비정수 유리수 비율 1% 이상, 행렬 구조 확장 유형은 비대각 표본 1건 이상을 제안합니다. 독립 검증 실측과 공동 승인 전에는 이 값을 승인된 기준으로 취급하지 마십시오.

## 확인 결과

LA-T01 함수를 직접 실행해 통과했습니다. 깨끗한 기준 커밋에 패치를 적용한 후 재실행했습니다. 두 확장 출력의 내용, 원본/후보 SHA-256, 기존 모드 62개 규칙의 의미상 동일성, Part 1의 원본 검수 계약 비교, 활성화·보정 스크립트 재적용 시 무변경을 확인했습니다. 기본 동기화 검사에서는 5개 과목 556개 규칙의 변경이 0개였습니다. 실제 문제 표본 생성 및 Part 6 독립 검증은 이 결과에 포함되지 않습니다.
