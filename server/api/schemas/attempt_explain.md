# attempt.py 노트 정리

- **`from .problem import Answer, check_answer_shape`**는 같은 폴더의 `problem.py`에서 답안 타입과 행렬 검사를 가져온다. 문항의 정답과 학생의 제출 답안에 같은 기본 형식을 적용한다.
- **`AttemptCreate`**는 학생이 풀이를 시작할 때 요청으로 받는 데이터 형식을 정의한다. `revision_id`로 실제로 제시된 문항 버전을 지정한다. `extra="forbid"`로 `student_id` 같은 정의되지 않은 요청 필드를 거부한다.
- **`AttemptRead`**는 서버가 돌려줄 풀이 기록의 형식을 정의한다. `id`는 풀이 시도를 식별하고, `revision_id`는 학생이 본 문제 버전을 가리키며, `started_at`은 풀이 시작 시각을 나타낸다.
- **`SubmissionCreate`**는 제출할 답안을 받는다. `Answer`로 정수 또는 정수 행렬인지 검사하고, `check_answer_shape()`로 빈 행렬이나 행 길이가 서로 다른 행렬을 거부한다. 문항별 답안 형식과 실제 답안이 일치하는지는 서버가 해당 문항 버전을 확인한 뒤 검사한다.
- **`SubmissionRead`**는 제출 답안, 제출 시각, 채점 상태를 돌려줄 형식을 정의한다. `attempt_id`로 해당 제출을 풀이 기록에 연결하고, `Literal`로 채점 상태를 `pending`, `correct`, `incorrect` 중 하나로 제한한다.
- **요청과 응답을 구분한다.** 학생이 보내는 요청에는 필요한 값만 포함한다. 풀이 시작 시각과 제출 시각은 서버가 기록하고, 채점 상태는 DB에서 `pending`으로 시작한다.
