"""이전 part1.zip의 루트 테스트 파일 3개만 정리한다. 기본은 미리보기다."""
import argparse
from hashlib import sha256
from pathlib import Path

FILES = {'run_part1_tests.py': ('9cab9e8a333d8778bbf7e9cd626cb30f2ec90092f99ab85619d4b1035adfde91', 'a5c32ac57d3542950d988d6f1e61bb43d541db71fa1b511c62c99a55bd489655'), 'run_part1_tests.cmd': ('88fc57bf9d82f75f77b7e5c7ec3fbea8ba889971dc9287831a6be733a4189de2', '4d179eaf2defe6682f5be678b78646511f303f78f7fc9c90f7f1e71f27fd4519'), 'PART1_TEST_GUIDE.md': ('72a25680dcd7adb624435556624c0eb2284bf10d810b9cc3678deb6b2d25b089', 'c6441ac8fdf3394afa31d6d83be1a5121187a27dd6f7ccf883d6ee21989348cd')}

def matches(path, checksum):
    if path.is_symlink() or not path.is_file():
        return False
    data = path.read_bytes()
    return checksum in {sha256(data).hexdigest(),
                        sha256(data.replace(b"\r\n", b"\n")).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    tests = Path(__file__).resolve().parent
    if tests.name != "tests" or not (tests / "test_step2_part1.py").is_file():
        raise SystemExit("Expected project/tests")
    for name, (old_hash, new_hash) in FILES.items():
        old = tests.parent / name
        if not old.exists():
            print("Absent:", name)
        elif not matches(old, old_hash) or not matches(tests / name, new_hash):
            print("Preserved:", name)
        elif args.apply:
            old.unlink()
            print("Removed:", name)
        else:
            print("Would remove:", name)


if __name__ == "__main__":
    main()
