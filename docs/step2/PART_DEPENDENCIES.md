# 담당자별 공통 기능

Part 1 공통 ZIP을 먼저 병합한 후 담당 파트만 적용한다. 표의 TODO에는 각 파트의 테스트 설계 함수 1개가 포함된다.

|담당|TODO|추천 도구|
|---|---:|---|
|Part 2|23|add_scaled_row, apply_row_operation, augment_matrix, build_parametric_solution, calculate_rank, classify_solution, eliminate_with_trace, get_free_columns, get_matrix_shape, get_pivot_columns, is_square_matrix, is_symmetric_matrix, record_matrix_operation, select_pivot, solve_linear_system, split_augmented_matrix, to_matrix, validate_dimensions|
|Part 3|19|calculate_rank, eliminate_with_trace, extract_column, get_basis_dimension, get_column_space_basis, get_left_null_space_basis, get_matrix_shape, get_null_space_basis, get_pivot_columns, get_row_space_basis, is_in_span, is_linearly_independent, is_square_matrix, is_zero_vector, record_formula_application, solve_linear_system, to_matrix|
|Part 4|10|complex_inner_product, get_null_space_basis, gram_schmidt, is_orthonormal, normalize_vector, project_vector, solve_linear_system, to_column_vector, vector_norm|
|Part 5|14|characteristic_polynomial, get_eigenspace, get_eigenvalues, get_geometric_multiplicity, gram_schmidt, is_symmetric_matrix, normalize_vector, sort_eigenpairs|
|Part 6|8|review_case와 독립 검산|
|Part 7|8|team_doubles와 명시적 함수 주입|

- Part 2~5는 다른 파트의 설명 함수를 호출하지 않는다. 입력 복원은 Part 1이 맡고 반환은 steps와 final_answer로 통일한다.
- Part 6은 같은 풀이 함수를 재실행하는 대신 원래 정의로 검산한다. Part 7은 지연 로딩과 모의 객체를 사용한다. 예시 판정은 실제 승인 자료로 사용하지 않는다.
- 테스트에서는 tests/step2_specs를 사용한다. 운영 코드가 테스트 패키지를 import해서는 안 된다.
- 최종 병합 시 실제 함수 등록, 정상·실패·미지원 분리, 30건 예비 실행과 620건 배치 검증이 필요하다. 새 연산은 이름, 입력, 출력, 참조와 반례를 Part 6에 공유한다.
- Part 2의 explanations/row_operations.py는 기존 경로를 유지하는 연결 파일이다. 수정할 계산 코드는 common/row_operations.py에만 있다.
