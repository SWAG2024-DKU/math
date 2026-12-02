# 선형대수 문제 검수 Part 4 변경 내역

Part 4 패치는 별도 Git 브랜치에 적용되어 있습니다. 이번 패치는 선형대수 생성 규칙에 유형별 다양화 정책을 도입하고, 기존 검수 정보와 정답 계약을 유지한 채 검수용 후보 카탈로그를 별도 경로에 생성합니다.

## 변경한 파일

| 경로 | 역할 |
|---|---|
| `app/schemas/generation_rule.py` | `ParameterSpec` 범위·가중치·파생 설정 검증. 선택 정책의 `null`은 미지정으로 처리하고 가중치 `0`은 유지합니다. |
| `scripts/problems/common/generate_generation_rules.py` | 기본 규칙 동기화 복원과 별도 경로의 후보 카탈로그·정책 명세 생성 |
| `scripts/problems/linear_algebra/linear_algebra_diversity_profiles.py` | 6단원·62유형 정책, 검수 계약 비교, 정책 충돌 확인 |
| `scripts/problems/linear_algebra/activate_advanced_linear_algebra.py` | 고급 유형 활성화 시 기존 검수 이력 보존 |
| `scripts/problems/linear_algebra/migrate_linear_algebra_runtime_rules.py` | 런타임 보정의 재적용과 기존 생성기 설정 보존 |
| `scripts/problems/linear_algebra/limit_eigenvector_spectrum.py` | 고유벡터 유형의 스펙트럼 제한과 확장 모드 호환 |
| `tests/todo_linear_algebra_diversity.py` | 공용 테스트 중 Part 4의 `test_review_metadata_preserved_and_policy_idempotent`만 구현 |

## 정책 동작

- `legacy`는 기존 생성 규칙을 사용합니다. `extended`에서는 62개 유형 중 행렬 구조 6개와 유리수 원소 4개의 설정을 확장합니다. SVD·Compact SVD·Jordan은 `legacy`를 적용합니다.
- 행렬 구조 확장 6개는 `eigenvector_calculation`, `gram_schmidt_orthogonalization`, `pca_calculation`, `pseudoinverse_calculation`, `qr_factorization_calculation`, `quadratic_form_transformation`입니다. 전용 생성기에 전달할 필드는 `matrix_structure_mode=extended`입니다.
- 유리수 원소 확장 4개는 `matrix_multiplication`, `matrix_to_vector_equation`, `standard_matrix_derivation`, `transpose_algebra`입니다. 기약분수 혼합(`reduced_mixture`) 설정은 분자 −3~3, 분모 2~3, 정수 대 비정수 선택 가중치 3 대 1입니다.
- 후보 카탈로그의 `status`와 `executable`은 원본 승인 정보를 보존합니다. `manifest.json`에는 정책 버전, 시드, 원본·후보 SHA-256, 유형별 실제 모드(`effective_mode`)와 후보 검수 상태(`candidate_review_status`)를 기록합니다. 확장 후보는 검수 대기로 표시하고, 모든 후보에 `publishable=false`를 기록합니다.

## 확인한 결과

| 항목 | 결과 |
|---|---|
| `LA-T01` | 직접 실행하여 통과했습니다. 검수 정보·사용자 제약 보존, 입력 불변성, 반복 적용 시 동일 결과, 정책 충돌 거부를 확인했습니다. |
| 기본 동기화 | 5개 과목 556개 규칙에서 변경 0개였습니다. |
| `legacy` 후보 | 6개 단원 62개 유형이 원본 규칙과 의미상 동일했습니다. |
| `extended` 후보 | 62개 유형 중 10개 유형의 설정이 바뀌었습니다. 정책 버전 `1.0.0`과 시드 `0`으로 두 번 생성했을 때 카탈로그와 명세가 바이트 단위로 일치했습니다. |

검증 범위는 규칙과 후보 카탈로그 생성까지입니다. 실제 문제 표본 생성, 독립 정답 검증, 전체 통합 테스트(`LA-T06`)는 이번 검증 범위 밖입니다.
