"""DB나 외부 서비스를 사용하지 않는 STEP 0 회귀 테스트."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.problems.common.catalog_audit import ROOT, audit, changed, digest, index, read
from server.api.config import app_env, check_settings, require_setting, supabase_base_url


# 테스트 이름에서 확인할 기능을 읽을 수 있습니다. assertEqual은 두 값이 같아야 통과합니다.
# patch.dict는 테스트 동안만 임시 환경변수를 사용하고 끝나면 기존 설정을 복원합니다.
class SettingsTests(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    # DB 없이도 기본 진단이 가능하지만, 빈 DB 주소를 직접 요청하면 오류가 나야 합니다.
    def test_offline(self):
        check_settings("offline")
        self.assertEqual(app_env(), "development")
        with self.assertRaises(RuntimeError):
            require_setting("DATABASE_URL")

    @patch.dict(os.environ, {"APP_ENV": "production", "SUPABASE_URL": "http://localhost"}, clear=True)
    # 운영용 HTTP 주소를 거부하고 HTTPS 주소의 끝 /를 제거하는지 봅니다.
    # 마지막에는 공개 키가 빠져 있으므로 예외가 발생해야 통과합니다.
    def test_auth(self):
        with self.assertRaises(RuntimeError):
            supabase_base_url()
        os.environ["SUPABASE_URL"] = "https://example.test/"
        self.assertEqual(supabase_base_url(), "https://example.test")
        with self.assertRaises(RuntimeError):
            check_settings("auth")

    @patch.dict(os.environ, {"APP_ENV": "test", "DATABASE_URL": "live",
                             "TEST_DATABASE_URL": "live", "PROBLEM_BANK_INGEST_TEST_DSN": "test"},
                clear=True)
    # live와 test는 연결 문자열을 흉내 낸 글자입니다. 실제 DB에는 접속하지 않습니다.
    def test_separation(self):
        with self.assertRaises(RuntimeError):
            check_settings("test")
        os.environ["TEST_DATABASE_URL"] = "test"
        check_settings("test")

    # 지원하지 않는 이름을 잘못 입력하면 조용히 통과하지 않아야 합니다.
    def test_invalid_profile(self):
        with self.assertRaises(ValueError):
            check_settings("unknown")


# 검사 도구의 작은 함수와 실제 620문항을 차례로 검사합니다.
class AuditTests(unittest.TestCase):
    # 키 순서는 무시하지만 JSON의 false와 숫자 0은 구별해야 합니다.
    def test_hash(self):
        self.assertEqual(digest({"a": 1, "b": 2}), digest({"b": 2, "a": 1}))
        self.assertNotEqual(digest(False), digest(0))

    # 중첩된 n의 변경과 값이 null인 필드가 새로 생긴 경우를 모두 확인합니다.
    def test_snapshot_diff(self):
        self.assertEqual(changed({"parameters": {"n": 2}}, {"parameters": {"n": 3}}),
                         ["parameters"])
        self.assertEqual(changed({}, {"missing": None}), ["missing"])

    # 같은 규칙을 두 번 넣습니다. assertRaises 안에서 지정한 예외가 나와야 성공합니다.
    def test_duplicate(self):
        row = {"rule_id": "r", "rule_version": "1"}
        with self.assertRaises(ValueError):
            index([row, row], "rule")

    # 전체 데이터가 필요합니다. 임시 폴더에 보고서를 써서 기존 보고서를 보존합니다.
    # 오류가 없는지를 검사하므로 검토 경고(REVIEW)가 있어도 테스트는 통과할 수 있습니다.
    def test_catalog(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            result = audit(ROOT, out)
            self.assertEqual(result["errors"], [])
            self.assertEqual(result["preview_count"], 620)
            self.assertEqual(result["matched_candidate_rows"], 620)
            self.assertEqual(len(read(out / "catalog.json")), 62)
            self.assertEqual(len(read(out / "lineage.json")), 620)


# 이 모듈을 직접 실행하면 위 두 클래스에서 test_로 시작하는 검사를 찾습니다.
if __name__ == "__main__":
    unittest.main()
