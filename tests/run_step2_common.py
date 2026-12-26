"""기존 36개 회귀 검사와 별도로 공통 함수와 모의 입력을 확인한다."""
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def main():
    sys.path.insert(0, str(ROOT))
    sys.path.insert(1, str(ROOT/"tests"))
    suite = unittest.TestLoader().discover(str(ROOT/"tests/step2_common"))
    result = unittest.TextTestRunner(verbosity=2,stream=sys.stdout).run(suite)
    if not result.wasSuccessful() or result.skipped or result.testsRun < 67:
        return 1
    print(f"PASS | {result.testsRun} common tests | 0 skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
