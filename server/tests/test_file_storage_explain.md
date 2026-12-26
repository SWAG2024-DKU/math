# test_file_storage.py 노트 정리

## 각 테스트가 필요한 이유

- **`test_storage_requests_forward_user_token()`**은 실제 서버 연결 없이 파일 서비스가 올바른 요청을 만드는지 검사한다. `monkeypatch`로 테스트 URL과 공개 키를 설정하고, `httpx.MockTransport`로 요청을 가로채 응답을 돌려준다. 업로드는 관리자 토큰을 담은 `POST`인지, `learning-assets`의 올바른 경로로 파일 바이트를 보내는지, `Content-Type`과 `x-upsert`가 설정되는지 확인한다. 다운로드는 학생 토큰을 담은 인증용 `GET`인지 확인하고, 응답의 바이트가 호출자에게 돌아오는지 검사한다.
- **`test_real_storage_access()`**는 개발 Supabase의 비공개 버킷에서 같은 파일을 세 계정으로 조회한다. 먼저 각 토큰으로 사용자 정보를 확인해 파일을 배정받은 학생, 다른 학생, 관리자를 구분한다. 이어 배정받은 학생과 관리자가 같은 파일을 내려받고, 로그인한 다른 학생은 거부되는지 확인한다. 이 비교로 요청 형식 검사만으로는 확인하기 어려운 실제 Storage RLS 동작을 검증한다.

## 실행 준비

- 작업 폴더 바로 아래에 `api/`가 있으므로 테스트에서 `api.services.file_storage`와 `api.auth`로 가져온다.
- 실제 Storage 테스트에 앞서 개발 Supabase에 `004_file_storage.sql`을 적용한다. 관리자로 `learning-assets` 버킷에 테스트 파일을 올리고, 객체 경로 `학생UUID/파일버전UUID.확장자`를 `STORAGE_TEST_OBJECT`에 설정한다.
- `.env`에 `SUPABASE_URL`, `SUPABASE_PUBLIC_KEY`와 세 계정의 현재 액세스 토큰을 설정한다. `STORAGE_TEST_OWNER_TOKEN`은 파일을 배정받은 학생, `STORAGE_TEST_OTHER_TOKEN`은 다른 학생, `STORAGE_TEST_ADMIN_TOKEN`은 관리자 계정에 해당한다. 관리자는 `app_metadata.app_role`이 `admin`인 계정을 사용한다.
- `api/`와 `test/`가 보이는 폴더에서 `python -m pytest test/test_file_storage.py -q`로 실행한다. 실제 객체 경로나 토큰 설정이 비어 있으면 실연동 테스트를 건너뛴다.
