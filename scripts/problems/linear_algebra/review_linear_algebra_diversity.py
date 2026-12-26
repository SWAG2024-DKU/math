"""Part 1: 선형대수 후보 규칙→템플릿→Preview→독립 검수→다양성 보고.

다른 파트의 코드는 수정하지 않으며, 출력은 별도의 run 폴더에만 작성한다.
현재 Part 2/4/6의 미구현 진입점은 DependencyBlocked로 명시한다.
검수 성공 != 사람 승인/출제 가능 상태.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import json
import math
import ntpath
import os
from pathlib import Path
import re
import subprocess
import sys
import traceback
from typing import Any
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

SUBJECT = "linear_algebra"
UNITS = tuple(f"la_{i:02d}_" for i in range(1, 7))
OTHER_SUBJECTS = ("calculus_1", "calculus_2", "engineering_mathematics", "probability_statistics")
DEFAULT_REVIEW_TIMEOUT = 120.0
NUMERIC = re.compile(r"^[+-]?\d+(?:/[+-]?\d+)?$")
SVD_TYPES = frozenset({"svd_calculation", "compact_svd_approximation"})
# Part 4/6 agreement reported in the integration review: keep these types legacy
# even when the surrounding run is extended. Do not waive independent validation.
LEGACY_HELD_TYPES = SVD_TYPES | {"jordan_canonical_form_calculation"}

def _effective_policy_mode(kind: str, run_mode: str) -> str:
    return "legacy" if kind in LEGACY_HELD_TYPES else run_mode

CRITERIA_METRICS = {
    "min_rational_fraction": "rational_fraction",
    "min_nondiagonal_count": "matrix_nondiagonal_count",
    "min_dense_offdiagonal_count": "matrix_dense_offdiagonal_count",
    "min_all_nonzero_matrix_count": "matrix_all_nonzero_count",
}


class Part1Error(RuntimeError):
    """Part 1 데이터 무결성 또는 실행 계약 오류."""


class DependencyBlocked(Part1Error):
    """다른 파트에 미구현/미확정 인터페이스가 있어 중단함."""


def _windows_extended_path(value: str) -> str:
    """Windows drive/UNC absolute path; prefix is idempotent. Never prefix a relative path."""
    if value.startswith(("\\\\?\\", "\\\\.\\")):
        return value
    absolute = ntpath.normpath(ntpath.abspath(value))
    if absolute.startswith("\\\\"):
        return "\\\\?\\UNC\\" + absolute[2:]
    if not ntpath.isabs(absolute) or not ntpath.splitdrive(absolute)[0]:
        raise Part1Error(f"Windows 절대경로 필요: {value}")
    return "\\\\?\\" + absolute


def _native(path: Path | str) -> Path:
    return Path(_windows_extended_path(os.fspath(path))) if os.name == "nt" else Path(path)


def _resolve(path: Path | str) -> Path:
    # Windows: apply extended prefix BEFORE resolve/stat/walk, not after a failed access.
    return _native(_native(path).resolve())


def _display(path: Path | str) -> str:
    value = os.fspath(path)
    if os.name == "nt":
        if value.startswith("\\\\?\\UNC\\"):
            return "\\\\" + value[8:]
        if value.startswith("\\\\?\\"):
            return value[4:]
    return value


def _walk_files(root: Path, *, reject_links: bool = True):
    """Do not silently omit inaccessible directories (Path.rglob can suppress OSError)."""
    root = _native(root)
    def onerror(exc):
        raise Part1Error(f"디렉터리 탐색 실패: {exc}") from exc
    for folder, dirs, files in os.walk(root, onerror=onerror, followlinks=False):
        base = Path(folder)
        for name in sorted(dirs):
            child = base / name
            if reject_links and (child.is_symlink() or getattr(child, "is_junction", lambda: False)()):
                raise Part1Error(f"디렉터리 링크는 지원하지 않습니다: {_display(child)}")
        dirs.sort()
        for name in sorted(files):
            path = base / name
            if reject_links and path.is_symlink():
                raise Part1Error(f"파일 심볼릭 링크는 지원하지 않습니다: {_display(path)}")
            yield path


def _relative(path: Path, root: Path) -> str:
    return _resolve(path).relative_to(_resolve(root)).as_posix()


def _inside(path: Path, parent: Path) -> bool:
    return _resolve(path).is_relative_to(_resolve(parent))


def _output_guard(root: Path, run_dir: Path) -> None:
    root, run_dir = _resolve(root), _resolve(run_dir)
    if run_dir == root or _inside(root, run_dir):
        raise Part1Error("출력 폴더가 프로젝트 루트 또는 그 상위일 수 없습니다.")
    for protected in (root / "data", root / "app", root / "scripts", root / "tests", root / ".git"):
        if run_dir == _resolve(protected) or _inside(run_dir, protected):
            raise Part1Error(f"원본 보호 경로에는 출력할 수 없습니다: {protected}")


def _json(path: Path) -> Any:
    try:
        return json.loads(_native(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise Part1Error(f"JSON 읽기 실패: {path}: {exc}") from exc


def _write_json(path: Path, data: Any) -> None:
    path = _native(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _hash(path: Path) -> str:
    h = hashlib.sha256()
    with _native(path).open("rb") as fp:
        for chunk in iter(lambda: fp.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _protected_snapshot(root: Path) -> dict[str, str]:
    # 후보 출력 경로와 무관하게 원본 Rule/Template, 다른 4과목을 보호한다.
    root = _resolve(root)
    protected = (root / "data" / "generation_rules", root / "data" / "problem_templates")
    result = {}
    for base in protected:
        if not base.is_dir():
            raise Part1Error(f"원본 데이터 디렉터리 누락: {base}")
        for f in _walk_files(base):
            if f.suffix.lower() == ".json":
                result[_relative(f, root)] = _hash(f)
    return result


def _templates(root: Path) -> dict[str, dict[str, Any]]:
    root = _resolve(root)
    if not root.is_dir():
        raise Part1Error(f"템플릿 경로 없음: {_display(root)}")
    found = {}
    for f in _walk_files(root):
        if f.suffix.lower() != ".json" or f.name == "manifest.json":
            continue
        data = _json(f)
        if not isinstance(data, dict) or data.get("object_type") != "problem_template":
            raise Part1Error(f"ProblemTemplate 객체가 아닙니다: {_display(f)}")
        tax = data.get("taxonomy") or {}
        cls = data.get("classification") or {}
        if not isinstance(tax, dict) or not isinstance(cls, dict):
            raise Part1Error(f"Template taxonomy/classification 오류: {_display(f)}")
        unit, kind, template_id = tax.get("unit_id"), cls.get("problem_type"), data.get("template_id")
        if tax.get("subject_id") != SUBJECT or not isinstance(unit, str) or not any(unit.startswith(p) for p in UNITS):
            raise Part1Error(f"선형대수 6단원 외 템플릿: {f}")
        if f.relative_to(root).parts[0] != unit:
            raise Part1Error(f"6단원 디렉터리와 Template.unit_id가 불일치: {f} ({unit})")
        if not isinstance(kind, str) or not kind.strip() or not isinstance(template_id, str) or not template_id.strip() or kind in found:
            raise Part1Error(f"유형/ID 누락 또는 유형 중복: {f} ({kind})")
        metadata = data.get("metadata") or {}
        if not isinstance(metadata, dict):
            raise Part1Error(f"Template metadata 오류: {_display(f)}")
        found[kind] = {"unit": unit, "template_id": template_id, "sha256": _hash(f),
                       "path": _display(_resolve(f)), "status": data.get("status"),
                       "review_status": metadata.get("review_status"),
                       "executable": data.get("executable")}
    if len({v["template_id"] for v in found.values()}) != len(found):
        raise Part1Error("template_id가 중복되었습니다.")
    unit_ids = {v['unit'] for v in found.values()}
    if not found or len(unit_ids) != 6 or {u[:6] for u in unit_ids} != set(UNITS):
        raise Part1Error("선형대수 6단원의 템플릿을 모두 찾지 못했습니다.")
    return found


def _rule_types(catalog: Path) -> set[str]:
    raw = _json(catalog)
    items = raw.get("rules")
    if not isinstance(items, list):
        raise Part1Error(f"rules 배열 없음: {catalog}")
    kinds = [x.get("problem_type") for x in items if isinstance(x, dict)]
    if (len(kinds) != len(items) or len(set(kinds)) != len(kinds) or
            not all(isinstance(k, str) and k.strip() for k in kinds)):
        raise Part1Error(f"규칙 문제 유형 중복/누락: {catalog}")
    if raw.get("rule_count") is not None and raw["rule_count"] != len(items):
        raise Part1Error(f"규칙의 rule_count 메타데이터 불일치: {catalog}")
    if any(item.get("subject_id", SUBJECT) != SUBJECT for item in items):
        raise Part1Error(f"다른 과목 Rule이 선형대수 catalog에 섞였습니다: {catalog}")
    return set(kinds)


def _rule_map(catalog: Path) -> dict[str, dict[str, Any]]:
    _rule_types(catalog)
    return {rule["problem_type"]: rule for rule in _json(catalog)["rules"]}


def _assert_review_contract_preserved(original: Path, candidate: Path) -> set[str]:
    """Part 4 후보가 승인·정답·문제 문장을 바꾸지 않았고 생성 입력만 확장했는지 확인한다.

    반환값은 parameter_spec이 실제로 변경된 문제 유형의 집합이다.
    확장된 파라미터 범위의 검수 승인은 별개이며 이 함수는 그것을 증명하지 않는다.
    """
    before, after = _rule_map(original), _rule_map(candidate)
    if before.keys() != after.keys():
        raise Part1Error("원본 Rule 유형과 후보 Rule 유형 불일치")
    immutable = ("rule_id", "rule_version", "subject_id", "problem_type", "status", "executable",
                 "manual_review_required", "source_concept_ids", "source_formula_ids",
                 "supported_answer_types", "constraints", "construction", "answer_spec",
                 "validation", "difficulty", "notes")
    changed_parameters = set()
    for kind in before:
        if before[kind].get("symbol_spec", {}) != after[kind].get("symbol_spec", {}):
            raise Part1Error(f"원본 검수/수학 계약 변경 금지: {kind}.symbol_spec")
        for field in immutable:
            if before[kind].get(field) != after[kind].get(field):
                raise Part1Error(f"원본 검수/수학 계약 변경 금지: {kind}.{field}")
        if before[kind].get("parameter_spec") != after[kind].get("parameter_spec"):
            changed_parameters.add(kind)
    return changed_parameters


def capture_baseline(project_root: Path, output_dir: Path) -> dict[str, Any]:
    root, out = _resolve(project_root), _resolve(output_dir)
    _output_guard(root, out)
    if not (root / "scripts" / "problems").is_dir():
        raise Part1Error("프로젝트 루트가 아닙니다 (scripts/problems 누락).")
    before = _protected_snapshot(root)
    ts = _templates(root / "data" / "problem_templates" / SUBJECT)
    kinds = _rule_types(root / "data" / "generation_rules" / f"{SUBJECT}.json")
    if kinds != set(ts):
        raise Part1Error(f"Rule/Template 유형 불일치: rule만={sorted(kinds-set(ts))}, template만={sorted(set(ts)-kinds)}")
    rule_map = _rule_map(root / "data" / "generation_rules" / f"{SUBJECT}.json")
    rule_reviews = {kind: {field: rule.get(field) for field in
                         ("rule_id", "rule_version", "status", "executable", "manual_review_required", "notes")}
                    for kind, rule in rule_map.items()}
    config_file = out / "run_config.json"
    config = _json(config_file) if config_file.is_file() else {}
    data = {"project_root": _display(root), "protected_sha256": before,
            "baseline_rules": rule_reviews,
            "seed_start": config.get("seed_start"), "count_per_type": config.get("count"),
            "baseline_templates": ts, "expected_types": {u: sorted(k for k, v in ts.items() if v['unit'] == u)
                                                       for u in sorted({v['unit'] for v in ts.values()})},
            "expected_count": len(ts)}
    _write_json(out / "baseline.json", data)
    return data


def _run_module(root: Path, module: str, args: list[str], timeout: float = 600) -> None:
    cmd = [sys.executable, "-m", module, *args]
    try:
        result = subprocess.run(cmd, cwd=_display(root) if len(_display(root)) < 240 else root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise DependencyBlocked(f"외부 단계 실행 시간 초과: {module} ({timeout}초)") from exc
    except OSError as exc:
        raise DependencyBlocked(f"외부 단계 시작 실패: {module}: {exc}") from exc
    if result.returncode:
        details = (result.stderr + "\n" + result.stdout)[-3500:]
        if "NotImplementedError" in details or "unrecognized arguments" in details:
            raise DependencyBlocked(f"협력 파트 진입점 미구현/CLI 계약 불일치: {module}: {details}")
        raise DependencyBlocked(f"협력 파트 실행 실패: {module} (exit={result.returncode}): {details}")


def _json_fingerprint(directory: Path) -> dict[str, str]:
    directory = _resolve(directory)
    if not directory.is_dir():
        raise Part1Error(f"생성 결과 디렉터리 없음: {directory}")
    files = sorted(f for f in _walk_files(directory) if f.suffix.lower() == ".json" and f.name != "manifest.json")
    if not files:
        raise Part1Error(f"생성 결과 JSON이 없습니다: {directory}")
    # JSON 공백/키 순서는 비교하지 않고 의미상 구조만 비교한다.
    return {f.relative_to(directory).as_posix(): hashlib.sha256(
        json.dumps(_json(f), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
            for f in files}


# Part 1/2 agreed proposal: canonical candidate hash, with optional migration alias.
CATALOG_HASH_FIELD = "candidate_rule_catalog_sha256"


def _catalog_digest(record: dict[str, Any], context: str, expected: str | None = None) -> str:
    value = record.get(CATALOG_HASH_FIELD)
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-fA-F]{64}", value) is None:
        raise DependencyBlocked(f"{context}: {CATALOG_HASH_FIELD} 누락/형식 오류 (Part 2 계약 확인 필요)")
    value = value.lower()
    if "source_rule_catalog_sha256" in record:
        alias = record["source_rule_catalog_sha256"]
        if not isinstance(alias, str) or alias.lower() != value:
            raise Part1Error(f"{context}: source_rule_catalog_sha256 별칭 불일치")
    if expected is not None and value != expected.lower():
        raise Part1Error(f"{context}: 후보 카탈로그 SHA256 불일치")
    return value


def _report_type_rows(report: dict[str, Any], templates: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw = report.get("templates")
    if not isinstance(raw, list):
        raise DependencyBlocked("Part 2 Preview 보고서 templates 목록 누락/형식 오류 (반환 계약 확인 필요)")
    result = {}
    for row in raw:
        if not isinstance(row, dict):
            raise Part1Error("Preview 유형 보고서 형식 오류")
        kind = row.get("problem_type")
        if not isinstance(kind, str) or kind not in templates or kind in result:
            raise Part1Error(f"Preview 보고서 미등록/중복 유형: {kind!r}")
        expected = templates[kind]
        if row.get("unit_id") != expected["unit"] or row.get("template_id") != expected["template_id"]:
            raise Part1Error(f"Preview 보고서 유형/단원/Template ID 불일치: {kind}")
        if row.get("status") not in ("completed", "partial", "failed", "excluded"):
            raise DependencyBlocked(f"Preview 보고서 상태 계약 오류: {kind}")
        if row["status"] in ("failed", "excluded") and not (
            isinstance(row.get("error"), str) and row["error"].strip()
            or isinstance(row.get("error_type"), str) and row["error_type"].strip()
        ):
            raise Part1Error(f"Preview 실패/제외 사유 누락: {kind}")
        result[kind] = row
    if set(result) != set(templates):
        raise Part1Error(f"Preview 과목 보고서 누락 유형: {sorted(set(templates)-set(result))}")
    return result


def _preview_relative(dest: Path, value: Any, field: str, kind: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise Part1Error(f"Preview {field} 누락/형식 오류: {kind}")
    normalized = value.replace("\\", "/")
    if (ntpath.isabs(normalized) or ntpath.splitdrive(normalized)[0]
            or any(part in ("", ".", "..") for part in normalized.split("/"))):
        raise Part1Error(f"Preview 안전하지 않은 {field}: {kind}")
    target = _resolve(dest / normalized)
    if not _inside(target, dest) or target == dest:
        raise Part1Error(f"Preview {field} 경로 이탈: {kind}")
    return target


def _check_count(source: dict[str, Any], field: str, expected: int, context: str, *, required: bool = True) -> None:
    if not required and field not in source:
        return
    if type(source.get(field)) is not int or source[field] != expected:
        raise Part1Error(f"{context} {field} 집계 누락/불일치 (기대 {expected})")


def _check_preview_report(report: dict[str, Any], inventory: dict[str, Any], templates: dict[str, Any], dest: Path) -> None:
    rows = _report_type_rows(report, templates)
    by_unit = defaultdict(Counter)
    total = Counter()
    status_counts = Counter()
    requested = inventory["count_per_type"]
    for kind, info in inventory["types"].items():
        row = rows[kind]
        actual = info["results"]
        succeeded = sum(r["passed"] for r in actual)
        missing = not info.get("manifest")
        status = row["status"]
        if "manifest_path" not in row or "result_dir" not in row:
            raise Part1Error(f"Preview 경로 필드 누락: {kind}")
        if missing:
            if status not in ("failed", "excluded") or row["manifest_path"] is not None:
                raise Part1Error(f"Preview 보고서와 유형 manifest 누락 상태 불일치: {kind}")
            if status == "excluded" and row["result_dir"] is not None:
                raise Part1Error(f"미실행 제외 유형에 결과 폴더가 있음: {kind}")
            if row["result_dir"] is not None:
                folder = _preview_relative(dest, row["result_dir"], "result_dir", kind)
                if not folder.is_dir() or (folder / "manifest.json").exists():
                    raise Part1Error(f"Preview 실패 유형 result_dir 불일치: {kind}")
        else:
            expected_status = "completed" if succeeded == requested else "partial" if succeeded else "failed"
            if status != expected_status:
                raise Part1Error(f"Preview 보고서와 실제 생성 상태 불일치: {kind}")
            folder = _preview_relative(dest, row["result_dir"], "result_dir", kind)
            manifest = _preview_relative(dest, row["manifest_path"], "manifest_path", kind)
            if manifest != _resolve(info["manifest"]) or manifest != _resolve(folder / "manifest.json"):
                raise Part1Error(f"Preview 보고서 유형 manifest/result_dir 경로 불일치: {kind}")
        counts = {"requested": requested, "succeeded": succeeded,
                  "failed": requested - succeeded,
                  "timed_out": sum(r.get("timed_out", False) for r in actual),
                  "not_run": requested if missing else 0}
        _check_count(row, "requested_count", requested, kind)
        for field in ("succeeded", "failed", "timed_out", "not_run"):
            _check_count(row, field, counts[field], kind, required=field != "not_run" or missing)
        info.update(generation_status=status, error_type=row.get("error_type"), error=row.get("error") or row.get("reason"),
                    reason=row.get("reason"), generation_counts=counts)
        by_unit[info["unit"]].update(counts)
        by_unit[info["unit"]][f"{status}_types"] += 1
        total.update(counts)
        status_counts[status] += 1
    if type(report.get("success")) is not bool or report["success"] != (total["failed"] == 0):
        raise Part1Error("Preview 보고서 success와 실제 생성 결과 불일치")
    _check_count(report, "partial_failure", status_counts["partial"], "Preview 과목 보고서")
    aggregate_counts = report.get("counts")
    if not isinstance(aggregate_counts, dict):
        raise Part1Error("Preview 과목 보고서 counts 형식 오류")
    for field in ("succeeded", "failed", "timed_out", "not_run"):
        _check_count(aggregate_counts, field, total[field], "Preview 과목 counts")
        _check_count(report, field, total[field], "Preview 과목 보고서", required=False)
    # Total requested is derivable from the mandatory per-type requested_count.
    # Proposal example omits aggregate requested; check it whenever provided.
    _check_count(aggregate_counts, "requested", total["requested"], "Preview 과목 counts", required=False)
    for status in ("completed", "partial", "failed", "excluded"):
        _check_count(aggregate_counts, f"{status}_types", status_counts[status], "Preview 과목 counts")
    inventory["generation_counts"] = dict(total)
    inventory["generation_by_unit"] = {unit: {key: counts[key] for key in (*total.keys(), "completed_types", "partial_types", "failed_types", "excluded_types")} for unit, counts in sorted(by_unit.items())}
    inventory["generation_status_counts"] = {status: status_counts[status] for status in ("completed", "partial", "failed", "excluded")}


def _candidate_template_manifest(template_root: Path, manifest_path: Path | None = None) -> tuple[Path, dict[str, Any], dict[str, dict[str, Any]]]:
    """Part 2 subject manifest paths are relative to its output directory."""
    template_root = _resolve(template_root)
    path = _resolve(manifest_path or template_root.parent / f"manifest_{SUBJECT}.json")
    if path.parent != template_root.parent or not path.is_file():
        raise DependencyBlocked(f"Part 2 후보 Template manifest 경로 오류/누락: {path}")
    manifest = _json(path)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("policy_version"), str) or not manifest["policy_version"].strip():
        raise DependencyBlocked("Part 2 Template manifest policy_version 누락/오류")
    if manifest.get("subject_filter", SUBJECT) != SUBJECT or manifest.get("subject_id", SUBJECT) != SUBJECT:
        raise Part1Error("Part 2 Template manifest 과목 불일치")
    _catalog_digest(manifest, "Part 2 Template manifest")
    files = manifest.get("generated_files")
    if not isinstance(files, list) or not files:
        raise DependencyBlocked("Part 2 Template manifest generated_files 누락/오류")
    registered = set()
    for entry in files:
        if not isinstance(entry, str) or not entry.strip():
            raise Part1Error("generated_files 경로 오류")
        normalized = entry.replace("\\", "/")
        if ntpath.isabs(normalized) or ntpath.splitdrive(normalized)[0] or ".." in normalized.split("/"):
            raise Part1Error(f"generated_files 안전하지 않은 경로: {entry}")
        target = _resolve(path.parent / normalized)
        if not _inside(target, template_root) or not target.is_file() or target in registered:
            raise Part1Error(f"generated_files 경로 이탈/누락/중복: {entry}")
        registered.add(target)
    templates = _templates(template_root)
    if registered != {_resolve(item["path"]) for item in templates.values()}:
        raise Part1Error("generated_files와 후보 Template 목록 불일치")
    return path, manifest, templates


def regenerate_candidates(project_root: Path, output_dir: Path, policy_mode: str) -> dict[str, Any]:
    root, out = _resolve(project_root), _resolve(output_dir)
    _output_guard(root, out)
    if policy_mode not in ("legacy", "extended"):
        raise Part1Error("--policy는 legacy 또는 extended여야 합니다.")
    baseline = _json(out / "baseline.json")
    # Part 4/2의 제출 피드백 기준: 후보 카탈로그 파일과 정책 버전을 전달한다.
    runs = []
    original_rule = root / "data" / "generation_rules" / f"{SUBJECT}.json"
    for suffix in ("a", "b"):
        stage = out / "candidates" / suffix
        rules, templates = stage / "rules", stage / "templates"
        for sub in (rules, templates):
            if sub.exists():
                raise Part1Error(f"이전 후보 출력에 덮어쓸 수 없습니다: {sub}")
        _run_module(root, "scripts.problems.common.generate_generation_rules", [
            "--subject", SUBJECT, "--policy", policy_mode, "--output-dir", str(rules)])
        manifest_path = rules / "manifest.json"
        if not manifest_path.is_file():
            raise DependencyBlocked("Part 4 후보 Rule manifest.json이 없습니다 (정책 버전/모드 추적 불가).")
        policy_manifest = _json(manifest_path)
        if (not isinstance(policy_manifest, dict) or
                policy_manifest.get("policy_mode") != policy_mode or
                not isinstance(policy_manifest.get("policy_version"), str) or
                not policy_manifest["policy_version"].strip()):
            raise DependencyBlocked("Part 4 정책 manifest 계약 불일치 (policy_mode/policy_version).")
        candidate_catalog = rules / f"{SUBJECT}.json"
        catalog_digest = _hash(candidate_catalog)
        if (policy_manifest.get("source_sha256") != _hash(original_rule) or
                policy_manifest.get("candidate_sha256") != catalog_digest):
            raise Part1Error("Part 4 Rule manifest SHA256 불일치")
        _run_module(root, "scripts.problems.common.build_problem_templates", [
            "--subject", SUBJECT, "--candidate-rule-catalog", str(rules / f"{SUBJECT}.json"),
            "--policy-version", policy_manifest["policy_version"], "--output-dir", str(templates)])
        source = templates / SUBJECT
        template_manifest_path, template_manifest, got = _candidate_template_manifest(source)
        if template_manifest["policy_version"] != policy_manifest["policy_version"]:
            raise Part1Error("Part 4/2 policy_version 불일치")
        _catalog_digest(template_manifest, "Part 2 Template manifest", catalog_digest)
        if _hash(candidate_catalog) != catalog_digest:
            raise Part1Error("Part 2 빌더 실행 중 후보 카탈로그 변경")
        if set(got) != set(baseline["baseline_templates"]):
            raise Part1Error("후보 템플릿 유형이 원본 62개 유형과 다릅니다.")
        for kind, info in got.items():
            old = baseline["baseline_templates"][kind]
            if info["unit"] != old["unit"] or info["template_id"] != old["template_id"]:
                raise Part1Error(f"후보 Template 단원/ID 계약 변경: {kind}")
            # A candidate may require fresh review, but must not gain approval
            # merely as a side effect of regenerating its inputs.
            approval_states = {"ready", "approved", "confirmed", "reviewed", "published", "publishable"}
            for field in ("status", "review_status"):
                new_value = info[field]
                if isinstance(new_value, str) and new_value.lower() in approval_states and new_value != old[field]:
                    raise Part1Error(f"후보 Template 검수 상태 자동 승격 금지: {kind}.{field}")
            if info["executable"] is True and old["executable"] is False:
                raise Part1Error(f"후보 Template 실행 상태 자동 승격 금지: {kind}.executable")
            original_template = _json(Path(old["path"]))
            candidate_template = _json(Path(info["path"]))
            # The current project scope permits input policy changes, not a new
            # question/answer contract or a change to storage/publishing policy.
            protected_fields = ("schema_version", "object_type", "generation_rule_id",
                                "generation_rule_version", "taxonomy", "classification",
                                "symbols", "constraints", "problem_builder", "answer_spec",
                                "solution_spec", "validation", "quality_rules", "storage_policy")
            for field in protected_fields:
                if original_template.get(field) != candidate_template.get(field):
                    raise Part1Error(f"후보 Template 수학/저장 계약 변경 금지: {kind}.{field}")

        if _rule_types(rules / f"{SUBJECT}.json") != set(got):
            raise Part1Error("후보 Rule/Template 유형이 일치하지 않습니다.")
        input_changed = _assert_review_contract_preserved(original_rule, rules / f"{SUBJECT}.json")
        reports = policy_manifest.get("rules")
        if not isinstance(reports, dict) or set(reports) != set(got):
            raise DependencyBlocked("Part 4 유형별 정책 목록 누락/불일치")
        effective_modes = {kind: report.get("effective_mode") for kind, report in reports.items()}
        if (any(mode not in ("legacy", "extended") for mode in effective_modes.values()) or
            {kind for kind, mode in effective_modes.items() if mode == "extended"} != input_changed or
            any(effective_modes[kind] != "legacy" for kind in LEGACY_HELD_TYPES & set(got))):
            raise Part1Error("유형별 정책과 실제 Rule 변경 불일치")
        template_input_changed = {
            kind for kind in got
            if _json(Path(baseline["baseline_templates"][kind]["path"])).get("parameters") !=
            _json(Path(got[kind]["path"])).get("parameters")
        }
        if policy_mode == "legacy":
            if input_changed or template_input_changed:
                raise Part1Error("legacy 정책에서 원본 Rule/Template 입력 파라미터가 변경되었습니다.")
        else:
            if not input_changed:
                raise DependencyBlocked("extended 정책인데 실제 Rule parameter_spec이 달라지지 않았습니다.")
            if not template_input_changed:
                raise DependencyBlocked("extended 정책의 후보 Template parameters가 원본과 같습니다. 정책 전달을 확인하세요.")
            if input_changed != template_input_changed:
                raise DependencyBlocked(
                    "extended 정책의 Rule/Template 변경 유형 불일치: "
                    f"Rule에만={sorted(input_changed-template_input_changed)}, "
                    f"Template에만={sorted(template_input_changed-input_changed)}. "
                    "Part 2/4 정책 전달 또는 정규화 계약을 확인하세요.")
        runs.append({"rules": _json_fingerprint(rules), "templates": _json_fingerprint(source),
                     "policy_version": policy_manifest["policy_version"],
                     CATALOG_HASH_FIELD: catalog_digest,
                     "registered_files": sorted(_relative(Path(v["path"]), templates) for v in got.values()),
                     "effective_policy_by_type": effective_modes,
                     "rule_changed_types": sorted(input_changed),
                     "template_changed_types": sorted(template_input_changed)})
        if _protected_snapshot(root) != baseline["protected_sha256"]:
            raise Part1Error("재생성 중 원본 Rule/Template JSON이 변경되었습니다.")
    if runs[0] != runs[1]:
        raise Part1Error("동일 정책으로 두 번 재생성한 후보 JSON/정책 버전이 일치하지 않습니다.")
    original_rule_sha = baseline["protected_sha256"].get(f"data/generation_rules/{SUBJECT}.json")
    candidate_rule = out / "candidates" / "a" / "rules" / f"{SUBJECT}.json"
    if policy_mode == "extended" and _hash(candidate_rule) == original_rule_sha:
        raise DependencyBlocked("extended 정책으로 재생성했지만 Rule JSON이 원본과 동일합니다. 정책 연결을 확인해야 합니다.")
    result = {"policy_mode": policy_mode, "policy_version": runs[0]["policy_version"], "candidate_templates": _display(out / "candidates" / "a" / "templates" / SUBJECT),
              "candidate_rules": _display(out / "candidates" / "a" / "rules"),
              CATALOG_HASH_FIELD: runs[0][CATALOG_HASH_FIELD],
              "candidate_template_manifest": _display(out / "candidates" / "a" / "templates" / f"manifest_{SUBJECT}.json"),
              "repeat_template_manifest": _display(out / "candidates" / "b" / "templates" / f"manifest_{SUBJECT}.json"), "deterministic": True,
              "type_count": len(baseline["baseline_templates"]),
              "effective_policy_by_type": runs[0]["effective_policy_by_type"],
              "rule_changed_types": runs[0]["rule_changed_types"],
              "template_changed_types": runs[0]["template_changed_types"]}
    _write_json(out / "candidates.json", result)
    return result


def _find_manifests(unit_output: Path) -> list[Path]:
    return sorted(f for f in _walk_files(unit_output) if f.name == "manifest.json" or (f.name.startswith("manifest_") and f.suffix.lower() == ".json"))


def _validate_seed_rows(rows: list[dict[str, Any]], start: int, kind: str) -> None:
    """Part 2 consumes seeds sequentially; retries can advance the next request.

    A failed row may not expose its final consumed seed. In that case only a lower
    bound can be verified; when the previous row succeeded the next seed is exact.
    """
    minimum = start
    exact = True
    actual_used = set()
    for row in rows:
        if not isinstance(row, dict) or type(row.get("passed")) is not bool:
            raise Part1Error(f"잘못된 생성 결과 형식: {kind}")
        requested, actual = row.get("requested_seed"), row.get("actual_seed")
        if type(requested) is not int or requested < minimum or (exact and requested != minimum):
            raise Part1Error(f"seed 중복/누락/순서 또는 실제 생성 seed 소비 규칙 오류: {kind}/{requested}")
        if type(row.get("timed_out", False)) is not bool or (row["passed"] and row.get("timed_out")):
            raise Part1Error(f"잘못된 timeout 상태: {kind}/{requested}")
        if actual is not None and (type(actual) is not int or actual < requested or actual in actual_used):
            raise Part1Error(f"실제 생성 seed 누락/중복/역행: {kind}/{actual}")
        if row["passed"] and actual is None:
            raise Part1Error(f"실제 생성 seed 누락: {kind}/{requested}")
        if actual is not None:
            actual_used.add(actual)
        minimum = (actual if actual is not None else requested) + 1
        exact = row["passed"]


def generate_by_unit(candidate_templates: Path, output_dir: Path, seeds: list[int], *, manifest_path: Path | None = None, expected_catalog_sha256: str | None = None) -> dict[str, Any]:
    template_root, out = _resolve(candidate_templates), _resolve(output_dir)
    if not seeds or any(type(s) is not int or s < 0 for s in seeds) or seeds != list(range(seeds[0], seeds[0] + len(seeds))):
        raise Part1Error("seeds는 0 이상의 연속된 정수 목록이어야 합니다.")
    manifest_path, template_manifest, templates = _candidate_template_manifest(template_root, manifest_path)
    catalog_digest = _catalog_digest(template_manifest, "Part 2 Template manifest", expected_catalog_sha256)
    candidate_catalog = template_root.parent.parent / "rules" / f"{SUBJECT}.json"
    catalog_exists = candidate_catalog.is_file()
    if catalog_exists and _hash(candidate_catalog) != catalog_digest:
        raise Part1Error("Preview 실행 전 실제 후보 카탈로그 SHA256 불일치")
    manifest_digest = _hash(manifest_path)
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise Part1Error(f"문제 출력 디렉터리가 비어있지 않습니다: {out}")
    try:
        from scripts.problems.common.save_problem_previews import save_subject_previews
    except (ImportError, ModuleNotFoundError) as exc:
        raise DependencyBlocked(f"Part 2 Preview 생성 모듈을 불러올 수 없습니다: {exc}") from exc
    runtime_file = out.parent / "run_config.json"
    runtime = _json(runtime_file) if runtime_file.exists() else {}
    timeout = runtime.get("timeout", DEFAULT_REVIEW_TIMEOUT)
    try:
        preview_result = save_subject_previews(
            template_root, out, subject_id=SUBJECT, manifest_path=manifest_path,
            seed_start=seeds[0], count=len(seeds), timeout_seconds=timeout, include_draft=True)
    except NotImplementedError as exc:
        raise DependencyBlocked("Part 2 save_subject_previews()가 미구현 상태입니다.") from exc
    except Exception as exc:
        raise DependencyBlocked(f"Part 2 과목 단위 생성 실패: {type(exc).__name__}: {exc}") from exc
    if not isinstance(preview_result, tuple) or len(preview_result) != 2:
        raise Part1Error("Part 2 Preview 반환값은 (Path, dict) 튜플이어야 합니다.")
    preview_dir, preview_report = preview_result
    if not isinstance(preview_dir, Path) or not preview_dir.is_absolute():
        raise Part1Error("Part 2 Preview 첫 반환값은 절대 Path여야 합니다.")
    dest = _resolve(preview_dir)
    if not _inside(dest, out) or not dest.is_dir() or not isinstance(preview_report, dict):
        raise Part1Error("Part 2 Preview 반환 경로/보고서 형식 오류")
    if preview_report.get("policy_version") != template_manifest["policy_version"]:
        raise Part1Error("Part 2 Preview 정책 버전 누락/불일치")
    _catalog_digest(preview_report, "Part 2 Preview 보고서", catalog_digest)
    if preview_report.get("subject_id", SUBJECT) != SUBJECT or preview_report.get("publishable", False) is not False:
        raise Part1Error("Part 2 Preview 보고서 과목/출제 가능 상태 오류")
    if ("seed_start" in preview_report and (type(preview_report["seed_start"]) is not int or preview_report["seed_start"] != seeds[0])) or ("requested_count" in preview_report and (type(preview_report["requested_count"]) is not int or preview_report["requested_count"] != len(seeds))):
        raise Part1Error("Part 2 Preview 보고서 seed/요청 건수 불일치")
    if _hash(manifest_path) != manifest_digest or (catalog_exists and (not candidate_catalog.is_file() or _hash(candidate_catalog) != catalog_digest)):
        raise Part1Error("Preview 실행 중 입력 manifest/후보 카탈로그 변경")
    if any(_hash(Path(info["path"])) != info["sha256"] for info in templates.values()):
        raise Part1Error("Preview 실행 중 후보 Template 변경")
    inventory: dict[str, Any] = {"seed_start": seeds[0], "count_per_type": len(seeds), "types": {},
                                 "policy_version": template_manifest["policy_version"],
                                 CATALOG_HASH_FIELD: catalog_digest,
                                 "template_manifest": _display(manifest_path),
                                 "preview_report": preview_report}
    batch_manifest = dest / "manifest.json"
    if not batch_manifest.is_file():
        raise Part1Error("Preview 과목 manifest.json 누락")
    if json.dumps(_json(batch_manifest), sort_keys=True, ensure_ascii=False) != json.dumps(preview_report, sort_keys=True, ensure_ascii=False):
        raise Part1Error("Preview 반환 보고서와 저장된 집계 manifest 불일치")
    accounted_json = {_resolve(batch_manifest)}
    for manifest_file in _find_manifests(dest):
        accounted_json.add(_resolve(manifest_file))
        if not _inside(manifest_file, dest):
            raise Part1Error(f"생성 manifest 경로가 출력 영역을 벗어남: {manifest_file}")
        m = _json(manifest_file)
        if not isinstance(m, dict):
            raise Part1Error(f"Preview manifest는 객체여야 합니다: {manifest_file}")
        # Only the agreed batch manifest is exempt from per-template checks.
        if _resolve(manifest_file) == _resolve(batch_manifest):
            if m.get("subject_id", SUBJECT) != SUBJECT:
                raise Part1Error(f"Preview 집계 manifest 과목/단원 불일치: {manifest_file}")
            if m.get("policy_version") != template_manifest["policy_version"]:
                raise Part1Error(f"Preview 집계 manifest 정책 버전 누락/불일치: {manifest_file}")
            _catalog_digest(m, "Preview 집계 manifest", catalog_digest)
            if m != preview_report:
                raise Part1Error(f"Preview 반환 보고서와 저장된 집계 manifest 불일치: {manifest_file}")
            continue
        tid = m.get("template_id")
        kinds = [k for k,v in templates.items() if v['template_id'] == tid]
        if len(kinds) != 1:
            raise Part1Error(f"예상하지 않은 템플릿의 manifest: {manifest_file} ({tid})")
        kind = kinds[0]
        unit = templates[kind]["unit"]
        if m.get("subject_id", SUBJECT) != SUBJECT or m.get("unit_id", unit) != unit:
            raise Part1Error(f"Preview manifest 과목/단원 불일치: {manifest_file}")
        if "policy_version" in m and m["policy_version"] != template_manifest["policy_version"]:
            raise Part1Error(f"Preview manifest 정책 버전 불일치: {kind}")
        if CATALOG_HASH_FIELD in m:
            _catalog_digest(m, f"Preview 유형 manifest {kind}", catalog_digest)
        elif "source_rule_catalog_sha256" in m:
            alias = m["source_rule_catalog_sha256"]
            if not isinstance(alias, str) or alias.lower() != catalog_digest:
                raise Part1Error(f"Preview 유형 manifest {kind}: 원본 카탈로그 해시 불일치")
        if m.get("template_sha256") != templates[kind]["sha256"]:
            raise Part1Error(f"다른 버전 템플릿으로 생성된 Preview: {kind}")
        if "template_file" in m and _resolve(m["template_file"]) != _resolve(templates[kind]["path"]):
            raise Part1Error(f"원본/이전 후보 템플릿이 섞였습니다: {kind}")
        if kind in inventory["types"]:
            raise Part1Error(f"중복 또는 잘못된 단원에서 생성: {kind}")
        if m.get("publishable") is True:
            raise Part1Error(f"검수용 manifest가 출제 가능으로 표시됨: {kind}")
        _check_count(m, "requested_count", len(seeds), f"{kind} manifest")
        result_rows = m.get("results")
        if not isinstance(result_rows, list) or len(result_rows) != len(seeds):
            raise Part1Error(f"유형별 요청 수가 맞지 않는 manifest: {kind}")
        if m.get("seed_start", seeds[0]) != seeds[0]:
            raise Part1Error(f"manifest 시작 seed 불일치: {kind}")
        _validate_seed_rows(result_rows, seeds[0], kind)
        items = []
        used_files = set()
        used_actual_seeds = set()
        for slot, row in enumerate(result_rows, 1):
            if not isinstance(row, dict) or type(row.get("passed")) is not bool:
                raise Part1Error(f"잘못된 생성 결과 형식: {kind}")
            if row.get("actual_seed") is not None and (type(row["actual_seed"]) is not int or row["actual_seed"] < row["requested_seed"]):
                raise Part1Error(f"actual_seed가 잘못됐습니다: {kind}")
            item = {"slot": slot, "requested_seed": row.get("requested_seed"), "actual_seed": row.get("actual_seed"),
                    "passed": row["passed"],
                    "timed_out": row.get("timed_out", False), "attempts": row.get("attempts"),
                    "duplicate_retries": row.get("duplicate_retries"),
                    "error_type": row.get("error_type"), "error": row.get("error")}
            if row["passed"]:
                if row.get("timed_out"):
                    raise Part1Error(f"timeout 결과가 성공 처리됨: {kind}")
                actual_seed = row.get("actual_seed")
                if type(actual_seed) is not int or actual_seed in used_actual_seeds:
                    raise Part1Error(f"실제 생성 seed 누락/중복: {kind}/{actual_seed}")
                used_actual_seeds.add(actual_seed)
                relname = row.get("file")
                if (not isinstance(relname, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*\.json", relname)
                        or ".." in relname or Path(relname).name != relname):
                    raise Part1Error(f"상대 파일 이름이 안전하지 않습니다: {kind}/{relname}")
                if relname in used_files:
                    raise Part1Error(f"여러 seed가 하나의 Instance 파일을 참조: {kind}/{relname}")
                used_files.add(relname)
                f = _resolve(manifest_file.parent / relname)
                if not _inside(f, manifest_file.parent) or not f.is_file():
                    raise Part1Error(f"생성 성공으로 기록됐으나 파일이 없습니다: {f}")
                payload = _json(f)
                if not isinstance(payload, dict):
                    raise Part1Error(f"Instance JSON은 객체여야 합니다: {f}")
                if payload.get("subject_id") != SUBJECT or payload.get("problem_type") != kind:
                    raise Part1Error(f"Instance 유형/과목이 manifest와 다릅니다: {f}")
                if type(payload.get("seed")) is not int or payload["seed"] != actual_seed:
                    raise Part1Error(f"Instance seed와 manifest actual_seed가 다릅니다: {f}")
                if payload.get("publishable") is not False:
                    raise Part1Error(f"검수 전 출제 허용 값이 발견되었습니다: {f}")
                if (not isinstance(payload.get("statement"), str) or not payload["statement"].strip()
                        or not isinstance(payload.get("parameters"), dict)
                        or "expected_answer" not in payload):
                    raise Part1Error(f"Instance 문장·파라미터·정답 필수 필드 오류: {f}")
                if payload.get("template_id") != tid:
                    raise Part1Error(f"Instance template_id 불일치: {f}")
                snapshot = payload.get("template_snapshot")
                if (not isinstance(snapshot, dict) or snapshot.get("template_id") != tid or
                        (snapshot.get("taxonomy") or {}).get("unit_id") != unit or
                        (snapshot.get("classification") or {}).get("problem_type") != kind):
                    raise Part1Error(f"Instance 원본 Template snapshot 불일치: {f}")
                # The manifest hash identifies the file on disk, while the
                # snapshot must identify the actual template used by the generator.
                expected_snapshot = _json(Path(templates[kind]["path"]))
                if snapshot != expected_snapshot:
                    raise Part1Error(f"Instance Template snapshot 내용 불일치: {f}")
                accounted_json.add(f)
                item["file"] = _display(f)
            items.append(item)
        referenced = {Path(x["file"]).name for x in items if x.get("file")}
        extra_json = {p.name for p in manifest_file.parent.glob("*.json") if p.name != "manifest.json"} - referenced
        if extra_json:
            raise Part1Error(f"manifest에 없는 Preview JSON이 섞였습니다: {kind}: {sorted(extra_json)}")
        for counter_name, actual in (("succeeded", sum(r["passed"] for r in items)),
                                     ("failed", sum(not r["passed"] for r in items)),
                                     ("timed_out", sum(r["timed_out"] for r in items))):
            _check_count(m, counter_name, actual, f"{kind} manifest")
        _check_count(m, "not_run", 0, f"{kind} manifest", required=False)
        inventory["types"][kind] = {"unit": unit, "template_id": tid, "manifest": _display(manifest_file), "results": items}
    untracked_json = {_resolve(f) for f in _walk_files(out) if f.suffix.lower() == ".json"} - accounted_json
    if untracked_json:
        raise Part1Error(f"manifest에 등록되지 않은 Preview JSON: {sorted(_display(f) for f in untracked_json)}")
    # 누락 유형은 사라지지 않도록 명시적으로 남긴다.
    for kind, info in templates.items():
        inventory["types"].setdefault(kind, {"unit": info["unit"], "template_id": info["template_id"],
                                              "manifest": None, "results": [], "missing": True})
    _check_preview_report(preview_report, inventory, templates, dest)
    _write_json(out / "inventory.json", inventory)
    return inventory



def _compare_instances(first: Path, second: Path) -> dict[str, Any]:
    """동일 후보 정책/seed로 생성한 실제 문제 내용의 재현성 검사."""
    left, right = _json(Path(first) / "inventory.json"), _json(Path(second) / "inventory.json")
    if left.get("policy_version") != right.get("policy_version"):
        raise Part1Error("반복 Preview 정책 버전 불일치")
    if left.get(CATALOG_HASH_FIELD) != right.get(CATALOG_HASH_FIELD):
        raise Part1Error("반복 Preview 후보 카탈로그 SHA256 불일치")
    if left["seed_start"] != right["seed_start"] or left["count_per_type"] != right["count_per_type"]:
        raise Part1Error("반복 Preview의 seed/요청 건수가 다릅니다.")
    if left.get("generation_counts") != right.get("generation_counts") or left.get("generation_by_unit") != right.get("generation_by_unit"):
        raise Part1Error("반복 Preview 생성 집계 재현성 실패")
    if set(left["types"]) != set(right["types"]):
        raise Part1Error("반복 Preview의 유형 목록이 다릅니다.")
    differences = []
    compared = 0
    for kind in sorted(left["types"]):
        one_info, two_info = left["types"][kind], right["types"][kind]
        if any(one_info.get(key) != two_info.get(key) for key in ("generation_status", "missing", "error_type")):
            differences.append(f"{kind}: 생성 상태/실패 종류가 다름")
        a, b = one_info["results"], two_info["results"]
        if len(a) != len(b):
            differences.append(f"{kind}: 생성 결과 개수가 다름")
            continue
        for one, two in zip(a, b):
            if (one["requested_seed"] != two["requested_seed"] or one["passed"] != two["passed"] or
                    one["actual_seed"] != two["actual_seed"] or one["timed_out"] != two["timed_out"]):
                differences.append(f"{kind}: seed/성공 여부가 다름")
                continue
            if one["passed"]:
                payload1, payload2 = _json(Path(one["file"])), _json(Path(two["file"]))
                comparable_fields = ("statement", "statement_latex", "parameters", "expected_answer",
                                     "template_id", "template_version", "problem_type", "answer_type",
                                     "seed", "generation_rule_id", "generation_rule_version")
                if any(payload1.get(field) != payload2.get(field) for field in comparable_fields):
                    differences.append(f"{kind}/seed={one['requested_seed']}: 문제/정답/파라미터가 다름")
                compared += 1
            elif one.get("error_type") != two.get("error_type"):
                differences.append(f"{kind}/seed={one['requested_seed']}: 생성 실패 종류가 다름")
    if differences:
        raise Part1Error("같은 정책/seed의 Instance 재현성 실패: " + "; ".join(differences[:10]))
    return {"instance_deterministic": True, "compared_instances": compared}

def _normalize_verdict(raw: Any) -> str:
    if not isinstance(raw, dict) or raw.get("result") not in ("passed", "failed", "unsupported", "timeout"):
        raise DependencyBlocked(f"Part 6 결과 계약 불일치: {raw!r}")
    result = raw["result"]
    report = raw.get("report", {})
    if not isinstance(report, dict) or ("timeout" in report and type(report["timeout"]) is not bool):
        raise DependencyBlocked(f"Part 6 report.timeout 계약 불일치: {raw!r}")
    if report.get("timeout") is True:
        if result == "passed":
            raise DependencyBlocked("Part 6 passed와 timeout=true가 동시에 반환됨")
        return "timeout"
    if result == "timeout" and report.get("timeout") is False:
        raise DependencyBlocked("Part 6 timeout과 report.timeout=false가 동시에 반환됨")
    return result


def independently_validate(preview_root: Path, output_dir: Path) -> dict[str, Any]:
    preview_root, out = _resolve(preview_root), _resolve(output_dir)
    inv = _json(preview_root / "inventory.json")
    out.mkdir(parents=True, exist_ok=True)
    try:
        from scripts.problems.common.InstanceDB_MAKE.validate_stored_instances import validate_with_timeout
    except (ImportError, ModuleNotFoundError) as exc:
        raise DependencyBlocked(f"Part 6 독립 검증 모듈을 불러올 수 없습니다: {exc}") from exc
    runtime_file = out.parent / "run_config.json"
    timeout = _json(runtime_file).get("timeout", DEFAULT_REVIEW_TIMEOUT) if runtime_file.exists() else DEFAULT_REVIEW_TIMEOUT
    rows = []
    counts = Counter()
    archive = out / "previews.zip"
    with ZipFile(archive, "x", compression=ZIP_DEFLATED, compresslevel=6) as z:
        z.write(preview_root / "inventory.json", "inventory.json")
        for kind, info in sorted(inv["types"].items()):
            if info.get("missing") or not info["results"]:
                counts["missing"] += inv["count_per_type"]
                for slot, seed in enumerate(range(inv["seed_start"], inv["seed_start"] + inv["count_per_type"]), 1):
                    rows.append({"type": kind, "unit": info['unit'], "result": "missing",
                                 "seed": seed, "slot": slot, "actual_seed": None, "message": info.get("error") or info.get("error_type") or "manifest 누락",
                                 "error_type": info.get("error_type"), "generation_status": info.get("generation_status")})
                continue
            for slot, r in enumerate(info["results"], 1):
                if not r["passed"]:
                    verdict = "timeout" if r["timed_out"] else "generation_failed"
                    counts[verdict] += 1
                    rows.append({"type": kind, "unit": info['unit'], "result": verdict, "seed": r['requested_seed'], "slot": slot, "actual_seed": r.get("actual_seed"),
                                 "error_type": r.get("error_type"), "message": r.get("error")})
                    continue
                f = _resolve(r["file"])
                if not f.is_file() or not _inside(f, preview_root):
                    counts["missing"] += 1
                    rows.append({"type": kind, "unit": info['unit'], "result": "missing", "seed": r['requested_seed'], "slot": slot, "actual_seed": r.get("actual_seed")})
                    continue
                z.write(f, f.relative_to(preview_root).as_posix())
                try:
                    verdict_obj = validate_with_timeout(_json(f), seconds=timeout)
                except NotImplementedError as exc:
                    raise DependencyBlocked("Part 6 validate_with_timeout/validate_payload 미구현") from exc
                except TimeoutError:
                    verdict_obj = {"result": "timeout"}
                except Exception as exc:
                    # Part 6의 코드 결함/인터페이스 오류를 문제 자체의 'unsupported'로 위장하지 않는다.
                    raise DependencyBlocked(
                        f"Part 6 검증 실행 자체가 실패: {type(exc).__name__}: {exc}"
                    ) from exc
                verdict = _normalize_verdict(verdict_obj)
                counts[verdict] += 1
                rows.append({"type": kind, "unit": info["unit"], "result": verdict, "seed": r['requested_seed'],
                             "slot": slot, "actual_seed": r.get("actual_seed"),
                             "file": f.relative_to(preview_root).as_posix(),
                             "message": verdict_obj.get("message"), "raw_result": verdict_obj})
    grouped = defaultdict(Counter)
    by_unit = defaultdict(Counter)
    for row in rows:
        grouped[(row['unit'], row['type'])][row['result']] += 1
        by_unit[row['unit']][row['result']] += 1
    result = {"seed_start": inv["seed_start"], "count_per_type": inv["count_per_type"],
              "counts": dict(counts), "by_unit": {u: dict(c) for u, c in sorted(by_unit.items())}, "by_type": {f"{u}/{k}": dict(c) for (u, k), c in sorted(grouped.items())},
              "results": rows, "archive": _display(archive), "total_checked": sum(counts.values())}
    _write_json(out / "validation.json", result)
    return result


def _fractions(value: Any):
    if isinstance(value, bool):
        return
    if isinstance(value, int):
        yield Fraction(value)
    elif isinstance(value, str) and NUMERIC.fullmatch(value):
        try:
            if "/" in value:
                a, b = value.split("/", 1)
                yield Fraction(int(a), int(b))
            else:
                yield Fraction(int(value))
        except (ZeroDivisionError, ValueError):
            return
    elif isinstance(value, (list, dict)):
        it = value.values() if isinstance(value, dict) else value
        for part in it:
            yield from _fractions(part)


def _matrices(value: Any):
    if isinstance(value, dict):
        for v in value.values():
            yield from _matrices(v)
    elif isinstance(value, list):
        if (value and all(isinstance(r, list) and r and
                              all(not isinstance(x, (list, dict)) for x in r) for r in value)
                and len({len(r) for r in value}) == 1):
            yield value
        else:
            for item in value:
                yield from _matrices(item)


def _declared_matrices(payload: dict[str, Any]):
    """벡터들의 목록과 진짜 행렬 파라미터를 혼동하지 않도록 Template 타입을 사용한다."""
    parameters = payload["parameters"]
    snapshot = payload.get("template_snapshot") or {}
    specs = snapshot.get("parameters") if isinstance(snapshot, dict) else None
    if not isinstance(specs, dict):
        raise Part1Error("Template snapshot의 parameters 선언이 없습니다.")
    # SVD/compact SVD의 조밀성은 실제 입력 A만 평가한다.
    if payload.get("problem_type") in SVD_TYPES:
        if not isinstance(specs.get("A"), dict) or specs["A"].get("type") != "matrix" or "A" not in parameters:
            raise Part1Error("SVD 입력 행렬 A 선언/값 누락")
        specs = {"A": specs["A"]}
    for key, spec in specs.items():
        if not isinstance(spec, dict) or spec.get("type") != "matrix":
            continue
        if key not in parameters:
            continue
        value = parameters[key]
        if (not isinstance(value, list) or not value or
                any(not isinstance(row, list) or not row for row in value) or
                len({len(row) for row in value}) != 1 or
                any(isinstance(x, (list, dict)) for row in value for x in row)):
            raise Part1Error(f"행렬 파라미터의 배열 형태가 잘못됐습니다: {key}")
        yield value


def _matrix_rank(m: list[list[Any]]) -> int | None:
    values = list(_fractions(m))
    if len(values) != len(m) * len(m[0]):
        return None  # 복소수/기호 행렬은 별도의 수학 검증기 담당
    a = [values[i:i + len(m[0])] for i in range(0, len(values), len(m[0]))]
    rank, cols = 0, len(a[0])
    for j in range(cols):
        pivot = next((i for i in range(rank, len(a)) if a[i][j]), None)
        if pivot is None:
            continue
        a[rank], a[pivot] = a[pivot], a[rank]
        pivot_val = a[rank][j]
        a[rank] = [x / pivot_val for x in a[rank]]
        for i in range(rank + 1, len(a)):
            factor = a[i][j]
            if factor:
                a[i] = [x - factor * y for x, y in zip(a[i], a[rank])]
        rank += 1
        if rank == len(a):
            break
    return rank


def _exact_input_key(value: Any) -> Any:
    """Canonical exact rational representations, without sorting vectors/matrices.

    1/2 and 2/4 denote the same exact scalar.  Non-numeric strings, floats,
    booleans, and array order are retained; no symbolic equivalence is inferred.
    """
    if isinstance(value, dict):
        return ["object", [[k, _exact_input_key(v)] for k, v in sorted(value.items())]]
    if isinstance(value, list):
        return ["array", [_exact_input_key(v) for v in value]]
    values = list(_fractions(value))
    if len(values) == 1:
        q = values[0]
        return ["rational", q.numerator, q.denominator]
    return [type(value).__name__, value]


def _attempt_diagnostics(info: dict[str, Any], rows: list[dict[str, Any]], preview_root: Path) -> dict[str, Any]:
    """Report recorded evidence only; failure-stage traces can be lost by old workers."""
    failures = Counter()
    stage_rejections = Counter()
    attempts_reported = duplicates = 0
    manifest_attempt_rows = trace_rows = 0
    generation_timeouts = 0
    for row in rows:
        if row.get("timed_out") is True:
            generation_timeouts += 1
        if not row.get("passed"):
            failures[str(row.get("error_type") or "unreported")] += 1
        for key in ("attempts", "duplicate_retries"):
            value = row.get(key)
            if type(value) is int and value >= 0:
                if key == "attempts":
                    attempts_reported += value
                    manifest_attempt_rows += 1
                else:
                    duplicates += value
        if row.get("passed"):
            path = _resolve(row["file"])
            if not _inside(path, preview_root) or not path.is_file():
                raise Part1Error(f"시도 기록 입력 경로 이탈/누락: {path}")
            trace = _json(path).get("validation_trace")
            stages = trace.get("attempts") if isinstance(trace, dict) else None
            if isinstance(stages, list) and stages and all(isinstance(a, dict) and
                       isinstance(a.get("stage"), str) and type(a.get("passed")) is bool for a in stages):
                trace_rows += 1
                for a in stages:
                    if not a["passed"]:
                        stage_rejections[a["stage"]] += 1
    return {"manifest_attempt_count_reported": attempts_reported,
            "manifest_attempt_rows": manifest_attempt_rows,
            "duplicate_retries_reported": duplicates,
            "trace_rows_with_stage_records": trace_rows,
            "trace_rows_without_stage_records": sum(bool(r.get("passed")) for r in rows) - trace_rows,
            "recorded_attempt_rejections_by_stage": dict(stage_rejections),
            "generation_failure_reasons": dict(failures),
            "generation_timeouts": generation_timeouts,
            "missing_manifest": bool(info.get("missing")),
            "coverage_note": "Only available manifest/trace records; duplicate retries and failed workers may omit internal stages."}


def measure_diversity(preview_root: Path, expected_types: dict[str, Any]) -> dict[str, Any]:
    preview_root = _resolve(preview_root)
    inv = _json(preview_root / "inventory.json")
    required = {typ for kinds in expected_types.values() for typ in kinds}
    if required != set(inv["types"]):
        raise Part1Error(f"다양성 측정의 유형 목록 불일치: 누락={sorted(required-set(inv['types']))}")
    output = {}
    for kind in sorted(required):
        info = inv["types"][kind]
        seen = Counter()
        scalar_count = rational_count = zero_count = negative_count = 0
        denoms = Counter()
        numeric_values = Counter()
        shapes = Counter()
        ranks = Counter()
        mat_total = mat_non_diag = mat_dense_off_diag = mat_symmetric = mat_all_nonzero = 0
        density_sum = 0.0
        density_eligible = 0
        successful = 0
        for row in info.get("results", []):
            if not row["passed"]:
                continue
            f = _resolve(row["file"])
            if not _inside(f, preview_root) or not f.is_file():
                raise Part1Error(f"다양성 입력 파일 누락/경로 이탈: {f}")
            payload = _json(f)
            p = payload.get("parameters")
            if not isinstance(p, dict):
                raise Part1Error(f"parameters가 dict가 아닙니다: {f}")
            successful += 1
            seen[json.dumps(_exact_input_key(p), ensure_ascii=False, separators=(",", ":"), allow_nan=False)] += 1
            for x in _fractions(p):
                scalar_count += 1
                rational_count += x.denominator != 1
                zero_count += x == 0
                negative_count += x < 0
                denoms[x.denominator] += 1
                numeric_values[str(x)] += 1
            for m in _declared_matrices(payload):
                mat_total += 1
                n, k = len(m), len(m[0]); shapes[f"{n}x{k}"] += 1
                rank = _matrix_rank(m)
                ranks[str(rank) if rank is not None else "unknown"] += 1
                vals = list(_fractions(m))
                if len(vals) != n*k:  # 복소/기호 데이터: 미지원 지표로 구분
                    continue
                nonzero = sum(bool(v) for v in vals)
                if nonzero == n*k:
                    mat_all_nonzero += 1
                density_sum += nonzero / (n*k)
                density_eligible += 1
                normalized = [vals[i:i+k] for i in range(0, len(vals), k)]
                if n == k:
                    if all(normalized[i][j] == normalized[j][i] for i in range(n) for j in range(n)):
                        mat_symmetric += 1
                if any(normalized[i][j] != 0 for i in range(n) for j in range(k) if i != j):
                    mat_non_diag += 1
                if n*k > 1 and all(normalized[i][j] != 0 for i in range(n) for j in range(k) if i != j):
                    mat_dense_off_diag += 1
        requested = inv["count_per_type"]
        output[kind] = {"unit": info['unit'], "requested": requested, "generated": successful,
                        "generation_failed": requested-successful, "exact_unique": len(seen),
                        "exact_duplicate_rate": (successful-len(seen))/successful if successful else None,
                        "rational_fraction": rational_count/scalar_count if scalar_count else None,
                        "negative_fraction": negative_count/scalar_count if scalar_count else None,
                        "zero_fraction": zero_count/scalar_count if scalar_count else None,
                        "denominators": dict(denoms), "numeric_values": dict(numeric_values),
                        "exact_numeric_scalar_count": scalar_count,
                        "generation_failure_rate": (requested-successful)/requested if requested else None,
                        "attempt_diagnostics": _attempt_diagnostics(info, info.get("results", []), preview_root),
                        "matrix_shapes": dict(shapes), "matrix_ranks": dict(ranks),
                        "matrix_count": mat_total, "matrix_nondiagonal_count": mat_non_diag, "matrix_dense_offdiagonal_count": mat_dense_off_diag,
                        "matrix_all_nonzero_count": mat_all_nonzero,
                        "matrix_symmetric_count": mat_symmetric,
                        "matrix_mean_density": density_sum / density_eligible if density_eligible else None,
                        "matrix_density_supported_count": density_eligible}
    by_unit = defaultdict(Counter)
    for row in output.values():
        by_unit[row["unit"]].update({"type_count": 1, "requested": row["requested"],
                                    "generated": row["generated"], "generation_failed": row["generation_failed"]})
    result = {"types": output, "type_count": len(output), "requested_count": sum(x['requested'] for x in output.values()),
              "by_unit": {u: dict(c) for u, c in sorted(by_unit.items())},
              "exact_duplicate_definition": "Ordered inputs with exact rational normalization; no sign/permutation equivalence."}
    # 함수 호출만으로 preview_root 밖(원본 data일 수도 있음)에 파일을 쓰지 않는다.
    # CLI/main에서 안전한 고유 run 폴더를 확인한 뒤 최종 보고서를 기록한다.
    return result


def assert_acceptance(baseline: dict[str, Any], candidate: dict[str, Any], *, technical_review: bool = False) -> None:
    reasons = []
    if not isinstance(baseline, dict) or not isinstance(candidate, dict):
        raise Part1Error("최종 검수 입력은 JSON 객체여야 합니다.")
    root = _resolve(baseline["project_root"])
    if _protected_snapshot(root) != baseline["protected_sha256"]:
        reasons.append("원본 Rule/Template 해시가 변경됨")
    validation, diversity = candidate.get("validation", {}), candidate.get("diversity", {})
    if not isinstance(validation, dict) or not isinstance(diversity, dict):
        raise Part1Error("검증 결과 및 다양성 요약은 객체여야 합니다.")
    types = {k for kinds in baseline["expected_types"].values() for k in kinds}
    measured = diversity.get("types", {})
    if not isinstance(measured, dict):
        raise Part1Error("다양성 유형 목록은 객체여야 합니다.")
    if set(measured) != types:
        reasons.append("대상 유형 누락 또는 초과")
    counts = validation.get("counts", {})
    records = validation.get("results", [])
    expected_instances = candidate.get("expected_instances")
    if type(expected_instances) is not int or expected_instances < 1:
        reasons.append("기대 인스턴스 수가 올바르지 않음")
        expected_instances = None
    elif not types or expected_instances % len(types):
        reasons.append("기대 인스턴스 수가 유형 수의 배수가 아님")
    if not isinstance(records, list) or not records:
        reasons.append("검증 결과 누락")
        records = []
    if isinstance(counts, dict):
        if any(type(v) is not int or v < 0 for v in counts.values()):
            reasons.append("검증 카운트는 0 이상의 정수여야 함")
        actual_counts = Counter(r.get("result") for r in records if isinstance(r, dict))
        if dict(actual_counts) != {k: v for k,v in counts.items() if v}:
            reasons.append("검증 카운트와 원본 결과 행이 불일치")
    else:
        counts = {}
        reasons.append("검증 카운트 형식 오류")
    if expected_instances is not None and len(records) != expected_instances:
        reasons.append("검증 결과 행 수가 총 요청 수와 불일치")
    unexpected = [r for r in records if not isinstance(r, dict) or r.get("type") not in types or
                  r.get("result") not in {"passed", "failed", "unsupported", "timeout", "missing", "generation_failed"} or
                  type(r.get("seed")) is not int or r["seed"] < 0]
    if unexpected:
        reasons.append("검증 결과에 예상 밖 유형이나 판정값이 포함됨")
    for record in records:
        if not isinstance(record, dict):
            continue
        if "raw_result" in record:
            try:
                if _normalize_verdict(record["raw_result"]) != record.get("result"):
                    reasons.append(f"{record.get('type')}: 독립 검증 원본 판정과 집계 불일치")
            except DependencyBlocked as exc:
                reasons.append(str(exc))
        elif record.get("result") == "passed":
            reasons.append(f"{record.get('type')}: 독립 검증 원본 결과 누락")
    reference_start = validation.get("seed_start")
    if type(reference_start) is not int or reference_start < 0:
        reasons.append("검증 시작 seed 누락/형식 오류")
    if baseline.get("seed_start") is not None and reference_start != baseline["seed_start"]:
        reasons.append("검증 시작 seed와 원본 실행 설정 불일치")
    if baseline.get("count_per_type") is not None and validation.get("count_per_type") != baseline["count_per_type"]:
        reasons.append("검증 요청 건수와 원본 실행 설정 불일치")
    for kind in types:
        expected_unit = next(unit for unit, kinds in baseline["expected_types"].items() if kind in kinds)
        listed = [r for r in records if isinstance(r, dict) and r.get("type") == kind and r.get("unit") == expected_unit]
        stat = measured.get(kind)
        if not isinstance(stat, dict):
            reasons.append(f"{kind}: 다양성 지표 형식 오류")
            continue
        if len(listed) != stat.get("requested"):
            reasons.append(f"{kind}: 검증 건수/단원 불일치")
        if expected_instances is not None and len(listed) != expected_instances // len(types):
            reasons.append(f"{kind}: 전체 요청에 비해 결과 건수 부족")
        seeds = [r.get("seed") for r in listed]
        if any(type(s) is not int or s < 0 for s in seeds) or len(set(seeds)) != len(seeds):
            reasons.append(f"{kind}: seed 누락/중복")
        else:
            slots = [r.get("slot") for r in listed]
            if any(type(slot) is not int for slot in slots) or slots != list(range(1, len(listed) + 1)):
                reasons.append(f"{kind}: 문제 순번 누락/중복/순서 오류")
            if type(reference_start) is int and listed:
                try:
                    _validate_seed_rows([
                        {"requested_seed": r["seed"], "actual_seed": r.get("actual_seed"),
                         "passed": r.get("result") in ("passed", "failed", "unsupported") or
                                   (r.get("result") == "timeout" and r.get("actual_seed") is not None)}
                        for r in listed], reference_start, kind)
                except Part1Error as exc:
                    reasons.append(str(exc))
        for metric in ("requested", "generated", "exact_unique"):
            if type(stat.get(metric)) is not int or stat[metric] < 0:
                reasons.append(f"{kind}: 다양성 {metric} 집계 오류")
        if all(type(stat.get(m)) is int for m in ("requested", "generated", "exact_unique")):
            if stat["generated"] > stat["requested"] or stat["exact_unique"] > stat["generated"]:
                reasons.append(f"{kind}: 다양성 건수 관계 오류")
        dup = stat.get("exact_duplicate_rate")
        if (dup is not None and (type(dup) not in (int, float) or not math.isfinite(dup) or not 0 <= dup <= 1)):
            reasons.append(f"{kind}: 중복률 지표 오류")
        elif type(stat.get("generated")) is int and type(stat.get("exact_unique")) is int:
            n, unique = stat["generated"], stat["exact_unique"]
            if (n == 0 and dup is not None) or (n > 0 and (dup is None or not math.isclose(dup, (n-unique)/n, abs_tol=1e-12))):
                reasons.append(f"{kind}: 중복률과 건수 불일치")
        total, eligible = stat.get("matrix_count"), stat.get("matrix_density_supported_count")
        dense = stat.get("matrix_all_nonzero_count")
        if (any(type(v) is not int or v < 0 for v in (total, eligible, dense)) or not 0 <= dense <= eligible <= total):
            reasons.append(f"{kind}: 조밀 행렬 집계 오류")
        elif kind in SVD_TYPES and type(stat.get("generated")) is int and total != stat["generated"]:
            reasons.append(f"{kind}: SVD 입력 행렬 A 집계 불일치")
    for verdict in ("generation_failed", "missing", "failed", "unsupported", "timeout"):
        if counts.get(verdict, 0):
            reasons.append(f"{verdict}={counts[verdict]}")
    if counts.get("passed", 0) != expected_instances:
        reasons.append("검증 통과 수가 총 요청 수와 다름")
    if candidate.get("deterministic") is not True:
        reasons.append("후보 Rule/Template 재생성 재현성이 미확인됨")
    if candidate.get("instance_deterministic") is not True:
        reasons.append("같은 seed에서 Instance 재현성이 미확인됨")
    if candidate.get("policy_mode") not in ("legacy", "extended") or not candidate.get("policy_version"):
        reasons.append("후보 정책 모드/버전 추적 정보 누락")
    criteria = candidate.get("criteria")
    if not isinstance(criteria, dict) or (
        criteria.get("review_status") != "pending_part6_review" if technical_review
        else criteria.get("approved_by") != "part4+part6"
    ):
        reasons.append("Part 4/6이 합의한 검수 임계 기준이 지정되지 않음")
    else:
        allowed = {"approved_by", "min_unique_per_type", "max_exact_duplicate_rate", "per_type"}
        if technical_review:
            allowed.add("review_status")
        unknown = set(criteria) - allowed
        if unknown:
            reasons.append(f"지원하지 않는 임계 기준: {sorted(unknown)}")
        min_unique = criteria.get("min_unique_per_type")
        max_duplicate = criteria.get("max_exact_duplicate_rate")
        per_type = criteria.get("per_type", {})
        if "min_unique_per_type" in criteria and (type(min_unique) is not int or min_unique < 0):
            reasons.append("min_unique_per_type은 음이 아닌 정수여야 함")
            min_unique = None
        if "max_exact_duplicate_rate" in criteria and (type(max_duplicate) not in (int, float) or
                not math.isfinite(max_duplicate) or not 0 <= max_duplicate <= 1):
            reasons.append("max_exact_duplicate_rate은 0~1 사이 유한 숫자여야 함")
            max_duplicate = None
        if not isinstance(per_type, dict):
            reasons.append("per_type은 객체여야 함")
            per_type = {}
        for kind, row in measured.items():
            if not isinstance(row, dict):
                continue
            if row.get("generated", 0) != row.get("requested"):
                reasons.append(f"{kind}: 생성 건수 부족")
            if min_unique is not None and type(row.get("exact_unique")) is int and row["exact_unique"] < min_unique:
                reasons.append(f"{kind}: 유형별 고유 입력 건수 미달")
            if max_duplicate is not None and (type(row.get("exact_duplicate_rate")) not in (int, float) or
                                             row["exact_duplicate_rate"] > max_duplicate):
                reasons.append(f"{kind}: 입력 중복률 기준 초과")
        if min_unique is None and max_duplicate is None and not per_type:
            reasons.append("다양성 임계 기준이 비어 있음")
        # Apply extension-only requirements to the effective type policy, not
        # the enclosing run. Explicit, approved criteria below remain binding.
        for kind in sorted(SVD_TYPES & types):
            if _effective_policy_mode(kind, candidate.get("policy_mode")) != "extended":
                continue
            limits = per_type.get(kind)
            minimum = limits.get("min_all_nonzero_matrix_count") if isinstance(limits, dict) else None
            if type(minimum) is not int or minimum <= 0:
                reasons.append(f"{kind}: 확장 SVD 완전 조밀 행렬의 양의 임계 기준 필요")
        for kind, limits in per_type.items():
            if kind not in measured:
                reasons.append(f"정책에 없는 유형: {kind}")
                continue
            if not isinstance(limits, dict) or not limits:
                reasons.append(f"{kind}: 유형별 기준은 비어 있지 않은 객체여야 함")
                continue
            unknown = set(limits) - CRITERIA_METRICS.keys()
            if unknown:
                reasons.append(f"{kind}: 지원하지 않는 임계 기준: {sorted(unknown)}")
            row = measured[kind]
            if not isinstance(row, dict):
                reasons.append(f"{kind}: 다양성 객체 형식 오류")
                continue
            for key, metric in CRITERIA_METRICS.items():
                if key not in limits:
                    continue
                limit = limits[key]
                valid = ((type(limit) in (int, float) and math.isfinite(limit) and 0 <= limit <= 1)
                         if key == "min_rational_fraction" else (type(limit) is int and limit >= 0))
                if not valid:
                    reasons.append(f"{kind}: {key}가 올바른 기준이 아님")
                elif (type(row.get(metric)) not in ((int, float) if key == "min_rational_fraction" else (int,)) or
                      not math.isfinite(row[metric]) or row[metric] < limit):
                    reasons.append(f"{kind}: {metric} 목표 미달 (actual={row.get(metric)!r}, min={limit})")
    if reasons:
        raise Part1Error("최종 수용 불가: " + "; ".join(reasons[:50]))


def _preflight(root: Path) -> dict[str, str]:
    checked = {
        "part4_rules": root / "scripts/problems/common/generate_generation_rules.py",
        "part2_templates": root / "scripts/problems/common/build_problem_templates.py",
        "part2_previews": root / "scripts/problems/common/save_problem_previews.py",
        "part6_validator": root / "scripts/problems/common/InstanceDB_MAKE/validate_stored_instances.py",
    }
    result = {}
    for name, path in checked.items():
        if not path.exists():
            result[name] = "missing"
        elif "raise NotImplementedError" in _native(path).read_text(encoding="utf-8"):
            result[name] = "todo_present"  # 정적 힌트; 실행 가능 여부는 실제 실행으로만 판정
        else:
            result[name] = "source_present"
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Part 1 선형대수 검수 파이프라인 (원본과 DB 읽기 전용)")
    parser.add_argument("--project-root", type=Path, default=_resolve(__file__).parents[3])
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--policy", choices=("legacy", "extended"), default="legacy")
    parser.add_argument("--seed-start", type=int, default=17)
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--timeout", type=float, default=DEFAULT_REVIEW_TIMEOUT)
    parser.add_argument("--criteria", type=Path, default=None, help="Part 4/6 승인된 JSON 임계 기준")
    parser.add_argument("--technical-review", action="store_true", help="Evaluate Part 4 proposed criteria before Part 6 approval")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="기본 동작: 원본 검토와 실행 준비도만 확인")
    mode.add_argument("--execute", action="store_true", help="협력 파트 진입점을 실제로 호출")
    args = parser.parse_args()
    if args.count < 1 or args.seed_start < 0 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("count>0, seed-start>=0, timeout>0 이어야 합니다.")
    if args.technical_review and (not args.execute or args.criteria):
        parser.error("--technical-review requires --execute and excludes --criteria")
    root = _resolve(args.project_root)
    safe_to_write_summary = False
    out = _resolve(args.output_dir or root / "reports" / "part1_runs" /
           f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{uuid4().hex[:8]}")
    try:
        _output_guard(root, out)
        if out.exists() and any(out.iterdir()):
            raise Part1Error(f"실행 디렉터리가 비어있지 않습니다: {out}")
        out.mkdir(parents=True, exist_ok=True)
        safe_to_write_summary = True
        config = {"project_root": _display(root), "output_dir": _display(out), "policy": args.policy,
                  "seed_start": args.seed_start, "count": args.count, "timeout": args.timeout,
                  "execute": args.execute, "seed_mode": "sequential_consumption",
                  "reproduction_argv": [sys.executable, "-m", "scripts.problems.linear_algebra.review_linear_algebra_diversity",
                    "--project-root", _display(root), "--policy", args.policy, "--seed-start", str(args.seed_start),
                    "--count", str(args.count), "--timeout", str(args.timeout),
                    *( ["--criteria", _display(_resolve(args.criteria))] if args.criteria else [] ),
                    *(["--technical-review"] if args.technical_review else []),
                    "--execute" if args.execute else "--dry-run"]}
        _write_json(out / "run_config.json", config)
        baseline = capture_baseline(root, out)
        if not args.execute:
            _write_json(out / "summary.json", {"status": "planned", "expected_type_count": baseline['expected_count'],
                                                "preflight": _preflight(root), "message": "외부 파트 실행/승인을 수행하지 않았습니다."})
            print(f"[PLAN] {baseline['expected_count']}개 유형, {len(baseline['expected_types'])}단원 | {out}")
            return 0
        regenerated = regenerate_candidates(root, out, args.policy)
        preview_root = out / "previews"
        seed_set = list(range(args.seed_start, args.seed_start + args.count))
        generate_by_unit(Path(regenerated['candidate_templates']), preview_root, seed_set,
                         manifest_path=Path(regenerated["candidate_template_manifest"]),
                         expected_catalog_sha256=regenerated[CATALOG_HASH_FIELD])
        preview_repeat = out / "previews_repeat"
        generate_by_unit(out / "candidates" / "b" / "templates" / SUBJECT, preview_repeat, seed_set,
                         manifest_path=Path(regenerated["repeat_template_manifest"]),
                         expected_catalog_sha256=regenerated[CATALOG_HASH_FIELD])
        repeat_check = _compare_instances(preview_root, preview_repeat)
        _write_json(out / "repeatability.json", repeat_check)
        validation = independently_validate(preview_root, out / "validation")
        diversity = measure_diversity(preview_root, baseline['expected_types'])
        _write_json(out / "diversity.json", diversity)
        if args.technical_review:
            draft = _json(Path(regenerated["candidate_rules"]) / "manifest.json")["criteria"]
            criteria = {"review_status": draft["review_status"],
                        "min_unique_per_type": 1,
                        "per_type": {kind: limits for kind, limits in draft["per_type"].items() if limits}}
            _write_json(out / "criteria_proposal.json", criteria)
        else:
            criteria = _json(args.criteria) if args.criteria else None
        candidate = {"validation": validation, "diversity": diversity, "criteria": criteria,
                     "policy_mode": regenerated["policy_mode"], "policy_version": regenerated["policy_version"],
                     "deterministic": regenerated["deterministic"],
                     "instance_deterministic": repeat_check["instance_deterministic"],
                     "expected_instances": baseline["expected_count"] * args.count}
        assert_acceptance(baseline, candidate, technical_review=args.technical_review)
        _write_json(out / "summary.json", {"status": ("passed_technical_checks_pending_policy_review" if args.technical_review else "passed_automatic_checks_only"), "candidate": {
            "validation_counts": validation['counts'], "diversity_type_count": diversity['type_count'],
            "validation_by_unit": validation['by_unit'], "diversity_by_unit": diversity['by_unit'],
            "deterministic": regenerated['deterministic']}, "note": "사람 승인 및 DB 기록은 수행하지 않음"})
        print(f"[PASS] {'기술 검수 통과, 정책 승인 대기' if args.technical_review else '자동 검수 기준 충족(사람 승인 아님)'} | {out}")
        return 0
    except (Part1Error, OSError, ValueError) as exc:
        if safe_to_write_summary and out.is_dir():
            _write_json(out / "summary.json", {"status": "blocked" if isinstance(exc, DependencyBlocked) else "failed",
                                                "error_type": type(exc).__name__, "message": str(exc)})
        print(f"[STOP] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        # 실행기의 예기치 않은 프로그래밍 오류는 타 파트의 '미지원' 판정과 엄격히 구분한다.
        if safe_to_write_summary and out.is_dir():
            _write_json(out / "summary.json", {"status": "internal_error",
                                                "error_type": type(exc).__name__, "message": str(exc),
                                                "traceback_file": "internal_error.txt"})
            (out / "internal_error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        print(f"[INTERNAL ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
