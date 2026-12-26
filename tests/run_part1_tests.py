"""STEP 0 → STEP 1 → STEP 2 Part 1. 프로젝트 루트에서 python tests/run_part1_tests.py"""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import sys
import unittest

# tests에서 직접 실행해도 프로젝트 패키지를 가져올 수 있도록 루트를 등록한다.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def run_tests(label, filename, expected):
    """각 단계의 테스트만 선택한다. 누락, 건너뜀, 실패를 통과로 집계하지 않는다."""
    print(f"\n[{label}] {filename}", flush=True)
    suite = unittest.TestLoader().discover(str(ROOT / "tests"), pattern=filename)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    check(result.wasSuccessful() and not result.skipped and not result.expectedFailures
          and result.testsRun >= expected, f"{label} failed, skipped or missing tests")
    return result.testsRun


def verify(folder):
    """보고서 수량과 실제 원본 이력을 비교한다. 교체 문항은 기존 해시를 사용한다."""
    from scripts.problems.common.catalog_audit import PREVIEW, read, digest
    from scripts.problems.linear_algebra.explanation_input import load_batch
    batch = load_batch(folder)
    s = batch["summary"]
    check(s["existing"] == s["independent_passed"] == 620 and s["new_count"] == 1240
          and s["diversity_passed_types"] == len(batch["patterns"]) == 62
          and s["requested_per_type"] == 20 and not s["short_types"], "Unexpected STEP 1 counts")
    original = read(ROOT / PREVIEW)["problems"]
    check(len(original) == 620, "Expected 620 source rows")
    for row, item in enumerate(original, 1):
        evidence = batch["existing_checks"].get(digest(item))
        check(evidence and evidence["source_row"] == row, f"Source changed at row {row}")
    print("STEP 1:", s["status"], "| existing=620 | generated=1240 | candidates=620"
          f" | replacements={len(batch['replacements'])} | publishable=false", flush=True)


def main():
    os.chdir(ROOT)
    print("Python:", sys.executable, sys.version.split()[0], flush=True)
    check(any((ROOT/"reports/part1_runs").glob("*/candidates/*")),
          "Missing reports/part1_runs candidate history. Restore the original reports folder.")
    total = run_tests("STEP 0", "test_step0.py", 8)
    total += run_tests("STEP 1", "test_step1.py", 15)
    folder = ROOT / "reports/step1/generate"
    if folder.exists() and any(folder.iterdir()):
        print("Reusing STEP 1 reports:", folder, flush=True)
        verify(folder)
    else:
        # 새 보고서가 정상일 때만 옮긴다. 기존 결과를 자동으로 덮어쓰지 않는다.
        from scripts.problems.linear_algebra.step1 import run
        folder.parent.mkdir(parents=True, exist_ok=True)
        print("Generating STEP 1 reports (20 per type). Please wait.", flush=True)
        with TemporaryDirectory(dir=folder.parent) as tmp:
            work = Path(tmp) / "generate"
            run(work, count=20, seed=1001, limit=2000)
            verify(work)
            if folder.exists():
                folder.rmdir()  # 비어 있을 때만 제거된다.
            work.rename(folder)
    total += run_tests("STEP 2 Part 1", "test_step2_part1.py", 13)
    print(f"\nPASS | {total} tests | 0 skipped | 620 candidates | 62 types")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, ImportError, TypeError) as exc:
        print(f"STOP | {exc}\nSee tests/PART1_TEST_GUIDE.md", file=sys.stderr)
        sys.exit(1)
