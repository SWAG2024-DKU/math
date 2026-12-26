# 서버 설정과 테스트

> **읽는 법** · 예시로 로그인 설정을 확인하려면 auth를 사용합니다. 단순한 파일 점검에는 offline이면 충분합니다.

명령은 모두 프로젝트 루트에서 실행한다. STEP 0에는 HTTP 서버나 Worker 실행 진입점이 없다.

## 설정 경계

> **읽는 법** · 루트의 .env는 기존 KB 도구용이고 server/.env는 서비스용입니다. 한 파일을 바꿔도 다른 파일은 그대로입니다.

| 파일 | 사용처 | 필요한 시점 |
|---|---|---|
| 루트 .env | app/db/connection.py의 DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD | 기존 KB·템플릿 DB 도구 |
| server/.env | server/api/config.py와 서버 스크립트 | DB·인증·테스트를 사용할 때 |
| server/.env의 SUPABASE_DATABASE_URL | generate_problem_bank_topup.py가 직접 읽는 연결 문자열 | 별도 보충 생성 실행 시 |

두 .env는 서로 다른 파일이다. 기존 파일이 있으면 수동으로 필요한 키만 병합한다. 로컬 파일이 없는 경우에만 다음 명령으로 양식을 복사한다.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path server/.env)) { Copy-Item server/.env.example server/.env }
```

server/api/config.py에서는 이미 설정된 프로세스 환경변수가 우선한다. 비밀번호의 달러 문자를 보존하도록 dotenv 보간을 비활성화했다. 별도 topup 스크립트는 server/.env를 직접 확인하므로 프로세스 환경변수만 설정하면 동작하지 않을 수 있다.

## 설정 진단

> **읽는 법** · db 검사에 성공해도 비밀번호가 맞는지는 알 수 없습니다. 실제 접속 결과는 별도로 확인해야 합니다.

아래 명령들은 설정을 검사한다. 실제 DB 접속, 인증 성공, SSL 연결 또는 접근 권한을 확인하지 않는다.

| 명령 | 검사 대상 |
|---|---|
| python -m server.api.config offline | APP_ENV가 development, test, production 중 하나인지 검사 |
| python -m server.api.config db | DATABASE_URL |
| python -m server.api.config auth | SUPABASE_URL 및 SUPABASE_PUBLIC_KEY |
| python -m server.api.config topup | SUPABASE_DATABASE_URL |
| python -m server.api.config worker | REDIS_URL |
| python -m server.api.config test | APP_ENV=test 및 두 테스트 DSN, 서비스 문자열과 동일한 값 차단 |

테스트 DB는 별도의 일회용 프로젝트를 사용한다. 문자열이 달라도 같은 DB를 가리킬 수 있어 실제 호스트·프로젝트·DB·역할을 확인한다. 설정 진단은 명시적으로 실행하는 도구다. 기존 테스트에는 진단 호출이 자동 삽입되지 않는다. 일부 테스트는 환경변수가 없으면 건너뛴다.

pytest.ini는 기존 api.*와 server.api.* 임포트를 함께 지원한다. 신규 코드에서는 server.api.*로 통일한다. 기존 DB 테스트의 전제인 Migration, seed 및 두 테스트 계정은 이 단계에서 생성하지 않는다.
