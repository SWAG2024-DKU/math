"""서버 설정. 환경변수가 server/.env보다 우선하며 접속은 하지 않는다."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

# config.py가 있는 api 폴더에서 한 단계 위로 가면 server 폴더입니다.
# 실행 위치가 바뀌어도 같은 server/.env를 읽습니다.
SERVER_DIR = Path(__file__).resolve().parents[1]
# override=False는 이미 설정된 환경변수를 우선합니다.
# interpolate=False는 비밀번호에 들어간 달러 기호 등을 변수로 바꾸지 않습니다.
load_dotenv(SERVER_DIR / ".env", override=False, interpolate=False)


# 필수 항목이 비어 있으면 키 이름만 알려 줍니다. 실제 비밀번호는 출력하지 않습니다.
def require_setting(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} 설정이 필요합니다.")
    return value


# APP_ENV가 없으면 개발 환경입니다. 대소문자와 양 끝 공백을 정리한 뒤 오타를 검사합니다.
def app_env() -> str:
    env = os.getenv("APP_ENV", "development").strip().lower()
    if env not in {"development", "test", "production"}:
        raise RuntimeError("APP_ENV는 development, test, production 중 하나여야 합니다.")
    return env


# 뒤에 /auth 등의 경로를 이어 붙일 때 슬래시가 겹치지 않도록 끝의 /를 제거합니다.
def supabase_base_url() -> str:
    url = require_setting("SUPABASE_URL").rstrip("/")
    try:
        # 주소를 프로토콜, 호스트 등으로 나눕니다. 계정 정보나 쿼리 등이 섞인 주소는 거절합니다.
        u = urlsplit(url)
        valid = (u.scheme in {"http", "https"} and u.hostname
                 and u.username is None and not u.query and not u.fragment
                 and not any(c.isspace() for c in url))
        # 포트가 숫자가 아니거나 범위를 벗어나면 이 속성을 읽을 때 ValueError가 발생합니다.
        _ = u.port
    except ValueError:
        valid = False
    # 운영 환경에서는 HTTPS만 허용합니다. 이 검사는 주소로 요청을 보내지 않습니다.
    if not valid or (app_env() == "production" and u.scheme != "https"):
        raise RuntimeError("SUPABASE_URL 형식을 확인하세요. 운영에서는 HTTPS가 필요합니다.")
    return url


def check_settings(profile: str) -> None:
    """요청한 기능의 설정만 검사한다. 비밀값을 출력하지 않는다."""
    env = app_env()
    # 프로필은 이번에 검사할 기능입니다. 예를 들어 offline에는 DB 주소가 필요 없습니다.
    # 항목 한 개짜리 튜플에는 쉼표가 필요합니다. 예를 들어 ("DATABASE_URL",)입니다.
    required = {
        "offline": (),
        "db": ("DATABASE_URL",),
        "auth": ("SUPABASE_PUBLIC_KEY",),
        "topup": ("SUPABASE_DATABASE_URL",),
        "worker": ("REDIS_URL",),
        "test": ("TEST_DATABASE_URL", "PROBLEM_BANK_INGEST_TEST_DSN"),
    }
    if profile not in required:
        raise ValueError("알 수 없는 설정 프로필")
    for key in required[profile]:
        require_setting(key)
    # 공개 키가 있는지 확인한 뒤 인증 서버 주소도 검사합니다.
    if profile == "auth":
        supabase_base_url()
    if profile == "test":
        if env != "test":
            raise RuntimeError("DB 테스트에는 APP_ENV=test가 필요합니다.")
        # 테스트에 서비스 주소를 그대로 넣은 실수를 찾습니다. 문자열만 비교하므로
        # 접속 주소가 달라도 같은 DB일 수 있습니다. 실제 프로젝트와 DB 이름도 확인하세요.
        live = {os.getenv(k, "").strip() for k in ("DATABASE_URL", "SUPABASE_DATABASE_URL")}
        if any(require_setting(k) in live for k in required["test"]):
            raise RuntimeError("테스트 DB 연결 문자열이 서비스 설정과 동일합니다.")


# 터미널에서 python -m server.api.config offline으로 실행하는 부분입니다.
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    # 프로필을 생략해도 offline으로 검사하므로 외부 서비스 설정 없이 시작할 수 있습니다.
    parser.add_argument("profile", nargs="?", default="offline")
    try:
        check_settings(parser.parse_args().profile)
    except (RuntimeError, ValueError) as error:
        parser.error(str(error))
    print("설정 검사 통과 (네트워크 연결 없음)")
