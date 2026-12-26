"""선형대수 문제 다양화 공동 테스트."""


def test_review_metadata_preserved_and_policy_idempotent():
    import copy
    import json
    from pathlib import Path
    import pytest
    from scripts.problems.linear_algebra.linear_algebra_diversity_profiles import (
        apply_policy, get_policy, snapshot_reviewed_contract, validate_candidate,
    )

    catalog = json.loads((Path(__file__).resolve().parents[1] /
                          "data/generation_rules/linear_algebra.json").read_text(encoding="utf-8"))
    changed = set()
    for original in catalog["rules"]:
        untouched = copy.deepcopy(original)
        kind = original["problem_type"]
        assert apply_policy(original, get_policy(kind, "legacy")) == original
        policy = get_policy(kind, "extended")
        candidate = apply_policy(original, policy)
        assert original == untouched
        assert snapshot_reviewed_contract(candidate) == snapshot_reviewed_contract(original)
        assert apply_policy(candidate, policy) == candidate
        report = validate_candidate(original, candidate)
        assert report["publishable"] is False
        assert report["changed"] == (policy["effective_mode"] == "extended")
        if report["changed"]:
            changed.add(kind)
            name, updates = next(iter(policy["parameters"].items()))
            field, value = next(iter(updates.items()))
            conflict = copy.deepcopy(original)
            conflict["parameter_spec"][name][field] = "incompatible" if isinstance(value, str) else value + 1
            with pytest.raises(ValueError):
                apply_policy(conflict, policy)
    assert len(catalog["rules"]) == 62
    assert len(changed) == 10
    assert not changed & {"svd_calculation", "compact_svd_approximation", "jordan_canonical_form_calculation"}


def test_exact_rational_sampling_and_serialization():
    import json
    from random import Random
    import pytest
    import sympy as sp
    from app.schemas.generation_rule import ParameterSpec
    from scripts.problems.common.parameter_sampler import sample_scalar, ParameterSamplingError
    from scripts.problems.common.problem_instance_generator import _json_value
    from scripts.problems.common.independent_instance_validator import parse

    options = dict(type="rational", rational_policy="reduced_mixture",
                   numerator_min=-3, numerator_max=3, denominator_min=1, denominator_max=3,
                   integer_weight=1, fraction_weight=1)
    spec = ParameterSpec(**options)
    alias_options = {k: v for k, v in options.items() if k != "rational_policy"}
    alias_spec = ParameterSpec(**alias_options, rational_mode="reduced_mixture")
    assert alias_spec.rational_policy == "reduced_mixture"
    with pytest.raises(ValueError):
        ParameterSpec(**options, rational_mode="legacy")
    values = [sample_scalar(spec, Random(seed)) for seed in range(100)]
    assert values == [sample_scalar(spec, Random(seed)) for seed in range(100)]
    assert {v.q for v in values} == {1, 2, 3}
    assert any(v < 0 for v in values) and 0 in values and any(v > 0 for v in values)
    assert all(parse(json.loads(json.dumps(_json_value(v)))) == v for v in values)
    constrained = ParameterSpec(**options, min=-1, max=1, step=0.5,
                                exclude=[0], choices=["-1/2", "1/2", "0"])
    assert {sample_scalar(constrained, Random(seed)) for seed in range(50)} == {sp.Rational(-1, 2), sp.Rational(1, 2)}
    with pytest.raises(ValueError):
        ParameterSpec(**{**options, "denominator_min": 0})
    with pytest.raises(ParameterSamplingError):
        sample_scalar(ParameterSpec(**options, choices=["7/5"]), Random(17))


def test_matrix_structure_invariants_and_diversity():
    """[LA-T03] 특수 행렬 generator의 수학 조건·legacy 보존·extended 다양성.

    검사는 SymPy 기본 연산(rank, eigenvals, nullspace, pinv)으로 하고
    generator 내부 helper는 쓰지 않는다. 구조 의무가 없는 일반 family 경로는
    검사하지 않는다.
    """
    import hashlib
    import math
    from random import Random

    import pytest
    import sympy as sp

    from app.schemas.generation_rule import ParameterSpec
    from scripts.problems.common import parameter_sampler as ps

    seeds = range(200)

    def is_square(n):
        return n >= 0 and n == int(n) and math.isqrt(int(n)) ** 2 == n

    def check_svd(a):
        assert a.rank() == 2
        squares = sorted((a.T * a).eigenvals())
        assert len(squares) == 2 and all(is_square(s) and s > 0 for s in squares)  # 서로 다른 정수 특이값

    def check_rank_one(a):
        assert a.rank() == 1
        assert a.pinv() == a.T / sum(x ** 2 for x in a)  # 정확한 유리수 유사역행렬

    def check_pca(a):
        assert all(sum(a[:, col]) == 0 for col in range(a.cols))  # 표본 중심화
        values = (a.T * a).eigenvals()
        top = max(values)
        assert values[top] == 1 and len(values) == 2  # 최대 고윳값 유일

    def check_jordan(a):
        values = a.eigenvals()
        assert len(values) == 1
        lam = next(iter(values))
        n = a - lam * sp.eye(2)
        assert n != sp.zeros(2) and n * n == sp.zeros(2)
        assert len(n.nullspace()) == 1  # 기하적 중복도 1

    def check_orthogonal(a):
        gram = a.T * a
        assert a.rank() == 2 and gram[0, 1] == 0  # full column rank, 열 직교
        assert all(is_square(gram[i, i]) and gram[i, i] > 0 for i in range(2))  # 정수 노름

    def check_symmetric(a, simple):
        assert a == a.T
        values = a.eigenvals()
        assert all(v.is_integer for v in values)
        if simple:
            assert all(m == 1 for m in values.values())

    cases = [
        ("small_svd_matrix", ps._small_svd_matrix, (2, 2), check_svd),
        ("rank_one_pseudoinverse_matrix", ps._rank_one_pseudoinverse_matrix, (2, 2), check_rank_one),
        ("centered_pca_matrix", ps._centered_pca_matrix, (4, 2), check_pca),
        ("defective_jordan_matrix", ps._defective_jordan_matrix, (2, 2), check_jordan),
        ("orthogonal_integer_norm_columns", ps._easy_orthogonal_columns, (3, 2), check_orthogonal),
        ("small_integer_spectrum_symmetric", ps._small_integer_spectrum_symmetric, (2, 2),
         lambda a: check_symmetric(a, simple=False)),
        ("small_integer_spectrum_symmetric", ps._small_integer_spectrum_symmetric, (3, 3),
         lambda a: check_symmetric(a, simple=False)),
    ]
    # TODO 이전 원본(scripts/scripts/problems/common/parameter_sampler.py)의
    # seed 0~199 출력 repr을 이어 붙인 sha256 앞 16자리.
    legacy_digests = {
        ("small_svd_matrix", (2, 2)): "6588a322a7fad6e3",
        ("rank_one_pseudoinverse_matrix", (2, 2)): "cbd007f7eeb1383e",
        ("centered_pca_matrix", (4, 2)): "aba64d361223b0ad",
        ("defective_jordan_matrix", (2, 2)): "f1351be13d067fae",
        ("orthogonal_integer_norm_columns", (3, 2)): "0fd1409872165b31",
        ("small_integer_spectrum_symmetric", (2, 2)): "0b033fee0cf9d3c8",
        ("small_integer_spectrum_symmetric", (3, 3)): "f047028c86e5b165",
    }

    for name, generator, (rows, cols), check in cases:
        digest = hashlib.sha256()
        legacy = set()
        for seed in seeds:
            a = generator(rows, cols, Random(seed))
            assert a.shape == (rows, cols)
            check(a)
            digest.update(repr(a.tolist()).encode())
            legacy.add(tuple(a))
        assert digest.hexdigest()[:16] == legacy_digests[(name, (rows, cols))], f"{name} legacy seed 결과 변경"

        extended = [generator(rows, cols, Random(seed), mode="extended") for seed in seeds]
        for a in extended:
            assert a.shape == (rows, cols)
            assert all(x.is_integer for x in a), f"{name}: 정수 원소 계약 위반"
            check(a)
            if name == "small_integer_spectrum_symmetric":
                check_symmetric(a, simple=True)  # extended는 고윳값이 모두 단순
        assert [generator(rows, cols, Random(seed), mode="extended") for seed in seeds] == extended  # 재현성
        zero_patterns = {tuple(x == 0 for x in a) for a in extended}
        dense = [a for a in extended if all(x != 0 for x in a)]
        assert len(zero_patterns) >= 2, f"{name}: 구조가 한 가지뿐"
        assert dense, f"{name}: 조밀한 입력이 없음"
        assert {tuple(a) for a in extended} - legacy, f"{name}: legacy 밖의 입력이 없음"
        if rows == cols:
            assert any(not a.is_diagonal() for a in dense), f"{name}: 조밀한 비대각 입력이 없음"

    # sample_matrix 경로: mode 전달, 원소 범위 준수, 잘못된 mode 거부.
    # ParameterSpec 검증기(LA-D024)와 _element_spec(LA-D010)은 Part 3·4 담당이라
    # 검증을 건너뛰는 model_construct로 spec을 만든다. _element_spec이 구현되기
    # 전에는 이 부분이 NotImplementedError로 실패한다.
    for bad_mode in ("dense", ""):
        bad = ParameterSpec.model_construct(type="matrix", generator="small_svd_matrix",
                                            matrix_structure_mode=bad_mode)
        with pytest.raises(ps.ParameterSamplingError):
            ps.sample_matrix(bad, {"rows": 2, "cols": 2}, Random(0))

    # 실제 템플릿의 원소 범위(min/max, element_min/element_max)로 extended를 돌린다.
    # 범위를 벗어난 생성값은 ParameterSamplingError(호출자 시도 기록 대상)여야 하고,
    # 통과한 값 중에 조밀한 비대각 입력이 실제로 있어야 한다.
    import json
    import re
    from pathlib import Path

    from scripts.problems.common import math_validators

    checks = {name: (shape, check) for name, _, shape, check in cases}
    checks["small_integer_spectrum_symmetric"] = ((3, 3), lambda a: check_symmetric(a, simple=True))
    template_root = Path(__file__).resolve().parents[1] / "data" / "problem_templates" / "linear_algebra"
    seen, problems = set(), []
    for path in sorted(template_root.rglob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        for raw_spec in raw.get("parameters", {}).values():
            if raw_spec.get("generator") not in checks:
                continue
            name = raw_spec["generator"]
            seen.add(name)
            fields = {k: v for k, v in raw_spec.items() if k not in ("shape", "derived")}
            spec = ParameterSpec.model_construct(**fields, matrix_structure_mode="extended")
            (rows, cols), check = checks[name]
            element = ps._element_spec(spec)
            accepted, rejected = [], 0
            for seed in seeds:
                try:
                    a = ps.sample_matrix(spec, {"rows": rows, "cols": cols}, Random(seed))
                except ps.ParameterSamplingError as error:
                    assert "extended" in str(error)
                    rejected += 1
                    continue
                for x in a:
                    ps._validate_scalar(x, element)
                check(a)
                accepted.append(a)
            if name in {"small_svd_matrix", "defective_jordan_matrix"}:
                legacy_spec = ParameterSpec.model_construct(**fields, matrix_structure_mode="legacy")
                assert rejected == 0
                assert accepted == [ps.sample_matrix(legacy_spec, {"rows": rows, "cols": cols}, Random(seed)) for seed in seeds]
                continue
            dense = [a for a in accepted if all(x != 0 for x in a) and not (rows == cols and a.is_diagonal())]
            if not dense:
                problems.append(f"{path.stem}/{name}: 통과 {len(accepted)}, 범위 탈락 {rejected}, 조밀 비대각 0")
                continue
            # 정답식이 "함수(A)" 형태면 생성 단계 정답 계산기가 조밀 입력을 받는지도 본다.
            formula = re.fullmatch(r"(\w+)\(A\)", raw.get("answer_spec", {}).get("cas_template") or "")
            calculate = formula and math_validators._CALC_FUNCTIONS.get(formula.group(1))
            if calculate:
                computable = 0
                for a in dense:
                    try:
                        calculate(a)
                        computable += 1
                    except ValueError:
                        pass
                if not computable:
                    problems.append(f"{path.stem}/{name}: 조밀 비대각 {len(dense)}개 모두 정답 계산 "
                                    f"{formula.group(1)}()가 거부")
    assert seen == set(checks), f"템플릿에서 찾지 못한 generator: {set(checks) - seen}"
    assert not problems, "실제 원소 범위에서 extended가 구조를 넓히지 못함:\n" + "\n".join(problems)

    legacy_spec = ParameterSpec.model_construct(type="matrix", generator="defective_jordan_matrix")
    assert [ps.sample_matrix(legacy_spec, {"rows": 2, "cols": 2}, Random(seed)) for seed in seeds] == [
        ps._defective_jordan_matrix(2, 2, Random(seed)) for seed in seeds
    ]


def test_legacy_and_other_subjects_unchanged(tmp_path, monkeypatch):
    """LA-T04: 후보는 opt-in이고 원본/타 과목 경로가 바뀌지 않는다.

    Part 4의 ParameterSpec.validator TODO가 아직 미구현이므로, 이 회귀
    테스트는 외부 Rule 로더와 실제 수학 엔진을 stub으로 대체하여 Part 2의
    경로 선택·status·manifest·비파괴 실행 계약만 독립 검증한다.
    """
    import hashlib
    import json
    import sys
    from pathlib import Path
    from types import SimpleNamespace

    import scripts.problems.common.build_problem_templates as builder
    import scripts.problems.common.save_problem_previews as previews

    subjects = (
        "calculus_1", "calculus_2", "engineering_mathematics",
        "probability_statistics",
    )
    source_dir = tmp_path / "data" / "generation_rules"
    original_output = tmp_path / "data" / "problem_templates"
    for folder in (source_dir, original_output, tmp_path / "concepts"):
        folder.mkdir(parents=True, exist_ok=True)
    source = source_dir / "linear_algebra.json"
    source.write_bytes(b"LEGACY_RULES_PROTECTED\n")
    original = original_output / "protected.json"
    original.write_bytes(b"LEGACY_TEMPLATE_PROTECTED\n")
    protected_hashes = {
        path: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (source, original)
    }

    monkeypatch.setattr(builder, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(builder, "DEFAULT_OUTPUT_DIR", original_output)
    monkeypatch.setattr(builder, "DEFAULT_CONCEPT_DIR", tmp_path / "concepts")
    info = lambda subject: SimpleNamespace(
        subject_id=subject, unit_id=f"{subject}_u1",
        concept_id=f"{subject}.concept", problem_type="practice",
    )
    all_items = [info(s) for s in subjects] + [info("linear_algebra")]
    monkeypatch.setattr(builder, "extract_from_directory", lambda path: all_items)
    loaded = []
    def get_legacy_rule(subject, kind):
        loaded.append((subject,kind))
        return SimpleNamespace(subject_id=subject, problem_type=kind,
                               rule_id=f"{subject}:practice", notes=None,
                               status="reviewed")
    monkeypatch.setattr(builder, "get_rule", get_legacy_rule)
    monkeypatch.setattr(builder, "ensure_generation_rule_valid", lambda rule: [])

    def build_fake_template(item, rule, *, candidate_mode=False):
        return SimpleNamespace(
            template_id=f"{item.subject_id}.template",
            status="draft" if candidate_mode else "ready",
            executable=True,
            model_dump_json=lambda indent=2: json.dumps({
                "subject": item.subject_id, "type": item.problem_type,
                "candidate": candidate_mode, "rule_id": rule.rule_id,
            }, ensure_ascii=False, indent=indent),
        )
    monkeypatch.setattr(builder, "build_template", build_fake_template)

    def run_build(*args):
        monkeypatch.setattr(sys, "argv", ["build_problem_templates.py", *map(str,args)])
        builder.main()

    legacy_a = tmp_path / "legacy_a"
    legacy_b = tmp_path / "legacy_b"
    run_build("--concept-dir", tmp_path / "concepts", "--output-dir", legacy_a)
    before = len(loaded)

    # Part 4가 만든 후보 카탈로그를 가정. 후보 모드에서 get_rule(registry)
    # 호출이 증가하지 않는지 확인한다.
    candidate_file = tmp_path / "candidate_rules.json"
    candidate_file.write_text('{"stub":true}', encoding="utf-8")
    from app.schemas.generation_rule import GenerationRuleCatalog
    candidate_rule = SimpleNamespace(
        subject_id="linear_algebra", problem_type="practice",
        rule_id="LA_NEW_RULE", notes="candidate", status="reviewed",
    )
    monkeypatch.setattr(
        GenerationRuleCatalog, "model_validate_json",
        classmethod(lambda cls, data: SimpleNamespace(
            subject_id="linear_algebra", rules=[candidate_rule],
        )),
    )
    candidate_dir = tmp_path / "candidates" / "run1"
    run_build("--candidate-rule-catalog", candidate_file,
              "--subject", "linear_algebra", "--policy-version", "la-v2",
              "--output-dir", candidate_dir)
    assert len(loaded) == before, "후보 모드가 전역 Rule registry를 참조했습니다."
    cand_manifest = json.loads((candidate_dir / "manifest_linear_algebra.json").read_text(encoding="utf-8"))
    assert cand_manifest["candidate"] is True
    assert cand_manifest["policy_version"] == "la-v2"
    assert cand_manifest["candidate_rule_catalog_sha256"] == cand_manifest["source_rule_catalog_sha256"] == hashlib.sha256(candidate_file.read_bytes()).hexdigest()
    assert len(cand_manifest["generated_files"]) == 1
    cand_file = candidate_dir / cand_manifest["generated_files"][0]
    assert json.loads(cand_file.read_text(encoding="utf-8"))["candidate"] is True

    run_build("--concept-dir", tmp_path / "concepts", "--output-dir", legacy_b)
    for subject in subjects:
        rel = f"{subject}/{subject}_u1/{subject}.concept__practice.json"
        assert (legacy_a / rel).read_bytes() == (legacy_b / rel).read_bytes()
        assert json.loads((legacy_b / rel).read_text(encoding="utf-8"))["candidate"] is False
    for path, before_hash in protected_hashes.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == before_hash

    # 별도 후보 manifest에 포함된 하나만 프리뷰 생성. stale JSON을
    # 디렉터리에 함께 두어도 실행 대상이 되지 않아야 한다.
    stale = candidate_dir / "linear_algebra" / "stale.json"
    stale.write_text('{"object_type":"problem_template"}', encoding="utf-8")
    canonical = json.loads(cand_file.read_text(encoding="utf-8"))
    canonical.update({
        "object_type": "problem_template", "template_id": "la.t1",
        "taxonomy": {"subject_id":"linear_algebra", "unit_id":"la_01_matrix_algebra", "concept_ids":["linear_algebra.concept"]},
        "classification": {"problem_type":"practice"},
        "status": "draft", "executable": True,
    })
    cand_file.write_text(json.dumps(canonical), encoding="utf-8")
    cand_manifest["records"].append({
        "subject_id":"linear_algebra", "unit_id":"la_02_vector_spaces",
        "problem_type":"not_supported", "status":"failed",
        "error":"후보 Rule 미구현",
    })
    (candidate_dir / "manifest_linear_algebra.json").write_text(json.dumps(cand_manifest), encoding="utf-8")
    called = []
    def fake_save_previews(path, output_root, **kwargs):
        called.append(Path(path).resolve())
        folder = kwargs["output_dir_override"]
        folder.mkdir(parents=True)
        result = {
            "succeeded":1,"failed":0,"timed_out":0,
            "results":[{"passed":True,"requested_seed":17,"actual_seed":17,"attempts":1}],
        }
        (folder / "manifest.json").write_text(json.dumps(result), encoding="utf-8")
        return folder, result
    monkeypatch.setattr(previews, "save_previews", fake_save_previews)
    preview_dir, report = previews.save_subject_previews(
        candidate_dir / "linear_algebra", tmp_path / "preview",
        manifest_path=candidate_dir / "manifest_linear_algebra.json",
        include_draft=True, count=1,
    )
    assert called == [cand_file.resolve()]
    assert report["candidate"] is True and report["completed"] == 1
    assert report["upstream_failed"] == 1 and report["errors"] == 1
    assert report["candidate_rule_catalog_sha256"] == report["source_rule_catalog_sha256"] == cand_manifest["source_rule_catalog_sha256"]
    assert report == json.loads((preview_dir / "manifest.json").read_text(encoding="utf-8"))
    assert report["counts"]["requested_count"] == 2
    assert report["counts"]["failed"] == report["counts"]["not_run"] == 1
    assert report["success"] is False
    assert {r["status"] for r in report["templates"]} == {"completed", "failed"}
    completed = next(r for r in report["templates"] if r["status"] == "completed")
    assert (preview_dir / completed["manifest_path"]).is_file()
    assert (preview_dir / completed["result_dir"] / "manifest.json") == preview_dir / completed["manifest_path"]


def test_part2_preview_contract(tmp_path, monkeypatch):
    """Real Part 2 batch and seed manifest writers, with deterministic engine stub.

    No claims about mathematics or LA-T06: other parts are not implemented yet.
    """
    import json
    from types import SimpleNamespace
    import scripts.problems.common.save_problem_previews as previews

    root = tmp_path / "templates" / "linear_algebra"
    root.mkdir(parents=True)
    types = ("all_ok", "mixed", "all_fail", "excluded", "missing")
    declared, entries = [], []
    for i, kind in enumerate(types):
        rel = f"linear_algebra/u{i}/concept{i}__{kind}.json"
        declared.append(rel)
        entries.append(dict(template_file=rel, status="saved", template_id=f"t{i}", unit_id=f"u{i}", problem_type=kind))
        if kind == "missing":
            continue
        path = root.parent / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dict(object_type="problem_template", template_id=f"t{i}", status="draft", executable=kind != "excluded", taxonomy=dict(subject_id="linear_algebra", unit_id=f"u{i}", concept_ids=[f"concept{i}"]), classification=dict(problem_type=kind))), encoding="utf-8")
    source = root.parent / "manifest_linear_algebra.json"
    digest = "a" * 64
    manifest = dict(object_type="problem_template_manifest", subject_filter="linear_algebra", candidate=True, policy_version="test-v1", candidate_rule_catalog_sha256=digest, source_rule_catalog_sha256=digest, generated_files=declared, records=entries)
    source.write_text(json.dumps(manifest), encoding="utf-8")

    def validate(cls, data):
        raw = json.loads(data)
        return SimpleNamespace(taxonomy=SimpleNamespace(**raw["taxonomy"]), classification=SimpleNamespace(**raw["classification"]), template_id=raw["template_id"], status=raw["status"])
    monkeypatch.setattr(previews.ProblemTemplate, "model_validate_json", classmethod(validate))
    def generate(data, seed, max_attempts, timeout_seconds):
        kind = json.loads(data)["classification"]["problem_type"]
        if kind == "mixed" and seed == 18:
            raise TimeoutError("controlled timeout")
        if kind == "all_fail":
            raise RuntimeError("controlled generation error")
        return dict(publishable=False, statement=f"{kind} seed {seed}", expected_answer=seed), seed, 1
    monkeypatch.setattr(previews, "_generate_bounded", generate)
    def run(name):
        return previews.save_subject_previews(root, tmp_path / name, manifest_path=source, include_draft=True, count=3, seed_start=17, timeout_seconds=30)
    for name in ("a", "b"):
        dest, report = run(name)
        assert dest.is_absolute() and report == json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
        assert report["candidate_rule_catalog_sha256"] == digest and report["partial_failure"] == 1
        rows = {r["problem_type"]: r for r in report["templates"]}
        assert {k:r["status"] for k,r in rows.items()} == dict(all_ok="completed", mixed="partial", all_fail="failed", excluded="excluded", missing="failed")
        assert report["counts"] == dict(requested_count=15, succeeded=5, failed=10, timed_out=1, not_run=6, completed_types=1, partial_types=1, failed_types=2, excluded_types=1)
        assert report["success"] is False
        assert rows["excluded"]["manifest_path"] is None and rows["missing"]["result_dir"] is None
        assert rows["missing"]["template_id"] == "t4"
        for kind in ("all_ok", "mixed", "all_fail"):
            r = rows[kind]
            mpath = dest / r["manifest_path"]
            assert mpath == dest / r["result_dir"] / "manifest.json"
            m = json.loads(mpath.read_text(encoding="utf-8"))
            assert m["not_run"] == 0 and m["candidate_rule_catalog_sha256"] == digest
            assert m["results"] == r["results"]
            for seed_row in m["results"]:
                if seed_row["passed"]:
                    assert (mpath.parent / seed_row["file"]).is_file()
        if name == "a":
            first = {k:r["results"] for k,r in rows.items()}
        else:
            assert first == {k:r["results"] for k,r in rows.items()}
    # Reject inconsistent hash aliases before creating the output directory.
    import pytest
    manifest["source_rule_catalog_sha256"] = "b" * 64
    source.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA256"):
        run("bad_hash")
    assert not (tmp_path / "bad_hash").exists()


def test_independent_validator_rejects_tampering():
    """정답·문장·조건 변조를 거부하고 동치 기저를 인정한다."""
    from copy import deepcopy
    import inspect

    import sympy as s

    from scripts.problems.common import (
        independent_instance_validator as iv,
    )

    def make_payload(kind, parameters, answer, specs, constraints=None):
        """테스트용 payload를 생성기 계산 helper 없이 구성한다."""
        contract = iv.STATEMENTS[kind]

        replacements = {}
        for name, value in parameters.items():
            parsed = iv.parse(value)
            if specs[name]["type"] == "matrix":
                parsed = iv.matrix(parsed)
            replacements[name] = str(parsed)

        statement = contract
        for name, value in replacements.items():
            statement = statement.replace(
                "{{ " + name + " }}", value
            )

        assert "{{" not in statement

        import json
        from pathlib import Path
        examples = json.loads((Path(__file__).parent / "independent_validation" / "representative_previews.json").read_text(encoding="utf-8"))
        example = next(item for item in examples if item["problem_type"] == kind)
        return {
            **example,
            "subject_id": "linear_algebra",
            "problem_type": kind,

            "parameters": parameters,
            "expected_answer": answer,
            "statement": statement,
            "template_snapshot": {
                **example["template_snapshot"],
                "symbols": {},
                "parameters": specs,
                "constraints": constraints or [],
                "problem_builder": {
                    "text_templates_ko": [contract],
                },
            },
        }

    matrix_specs = {
        "A": {
            "type": "matrix",
            "shape": {
                "rows": {"min": 2, "max": 3},
                "cols": 2,
                "dimension": None,
                "length": None,
                "size": None,
            },
            "element_type": "rational",
        },
        "B": {
            "type": "matrix",
            "shape": {"rows": "A.cols", "cols": {"min": None, "max": 2}},
            "element_type": "rational",
        },
    }

    # 1. 분수와 비대각 성분이 포함된 행렬 곱셈
    payload = make_payload(
        "matrix_multiplication",
        {
            "A": [["1/2", "1"], ["1", "2"]],
            "B": [["1", "1/3"], ["2", "1"]],
        },
        [
            ["5/2", "7/6"],
            ["5", "7/3"],
        ],
        matrix_specs,
        constraints=[
            {
                "required": True,
                "expression": {
                    "rule": {
                        "left": "A",
                        "operator": "symmetric",
                        "right": True,
                    }
                },
            }
        ],
    )

    result = iv.validate_payload(payload)
    assert result["result"] == "passed", result

    # 생성기와 같은 family 이름 및 기약분수 경계를 독립적으로 적용한다.
    policy_payload = deepcopy(payload)
    policy_a = policy_payload["template_snapshot"]["parameters"]["A"]
    policy_a.update(allowed_families=["square_matrix"], element_rational_policy="reduced_mixture",
                    element_numerator_min=-3, element_numerator_max=3,
                    element_denominator_min=1, element_denominator_max=3)
    assert iv.validate_payload(policy_payload)["result"] == "passed"
    wrong_family = deepcopy(policy_payload)
    wrong_family["template_snapshot"]["parameters"]["A"]["allowed_families"] = ["diagonal_matrix"]
    assert iv.validate_payload(wrong_family)["result"] == "failed"
    wrong_fraction = deepcopy(policy_payload)
    wrong_fraction["template_snapshot"]["parameters"]["A"]["element_denominator_max"] = 1
    result = iv.validate_payload(wrong_fraction)
    assert result["result"] == "failed" and "denominator_max" in result["report"]["checks"][-1]["message"]

    # 입력 구조 자체가 위반되면 독립 정답 계산 전 실패해야 한다.
    import pytest
    for generator, broken in (
        ("rank_one_pseudoinverse_matrix", s.eye(2)),
        ("centered_pca_matrix", s.Matrix([[1, 2], [3, 4]])),
        ("orthogonal_integer_norm_columns", s.Matrix([[1, 1], [0, 1]])),
    ):
        with pytest.raises(iv.Invalid):
            iv.parameter_checks({"parameters": {"A": {"type": "matrix", "generator": generator}}}, {"A": broken})

    # 정답과 문장은 그대로 맞더라도 명시된 크기 정책은 적용한다.
    for name, bounds, message in (
        ("A", {"shape": {"rows": {"min": 3}}}, "A.rows: 크기 하한 위반"),
        ("A", {"shape": {"rows": {"max": 1}}}, "A.rows: 크기 상한 위반"),
        ("B", {"shape": {"rows": "A.cols + 1"}}, "B.rows: 크기 조건 불일치"),
        ("B", {"rows_min": 3}, "B.rows: 크기 하한 위반"),
    ):
        wrong_size = deepcopy(payload)
        wrong_size["template_snapshot"]["parameters"][name].update(bounds)
        result = iv.validate_payload(wrong_size)
        assert result["result"] == "failed", result
        assert message in result["report"]["checks"][-1]["message"], result

    # 2. 정답 변조: 일부 숫자를 변경
    tampered_answer = deepcopy(payload)
    tampered_answer["expected_answer"][0][0] = "99"

    result = iv.validate_payload(tampered_answer)
    assert result["result"] == "failed", result

    # 3. 문제 문장 변조: 기존 계약과 다른 문장
    tampered_statement = deepcopy(payload)
    tampered_statement["statement"] += "\n변조된 조건"

    result = iv.validate_payload(tampered_statement)
    assert result["result"] != "passed", result

    # 4. 행렬 조건 변조: 대칭 조건 위반
    tampered_condition = deepcopy(payload)
    tampered_condition["parameters"]["A"][0][1] = "2"

    # 문장도 새로운 행렬과 일치시키므로
    # 문장 불일치가 아닌 실제 조건 위반을 검사한다.
    new_A = iv.matrix(
        iv.parse(tampered_condition["parameters"]["A"])
    )
    old_A = iv.matrix(iv.parse(payload["parameters"]["A"]))

    tampered_condition["statement"] = (
        payload["statement"].replace(str(old_A), str(new_A))
    )

    result = iv.validate_payload(tampered_condition)
    assert result["result"] == "failed", result

    # 5. 고유공간 기저: 상수배와 부호가 달라도 정답
    eigen_specs = {
        "A": {
            "type": "matrix",
            "shape": {"rows": 2, "cols": 2},
            "element_type": "integer",
        },
        "lambda_val": {
            "type": "integer",
        },
    }

    eigen_payload = make_payload(
        "eigenvector_calculation",
        {
            "A": [["2", "0"], ["0", "3"]],
            "lambda_val": "2",
        },
        [[["1"], ["0"]]],
        eigen_specs,
    )

    result = iv.validate_payload(eigen_payload)
    assert result["result"] == "passed", result

    scaled = deepcopy(eigen_payload)
    scaled["expected_answer"] = [[["5"], ["0"]]]

    result = iv.validate_payload(scaled)
    assert result["result"] == "passed", result

    negative = deepcopy(eigen_payload)
    negative["expected_answer"] = [[["-1"], ["0"]]]

    result = iv.validate_payload(negative)
    assert result["result"] == "passed", result

    # 6. 잘못된 고유공간 기저는 거부
    wrong_eigenvector = deepcopy(eigen_payload)
    wrong_eigenvector["expected_answer"] = [[["0"], ["1"]]]

    result = iv.validate_payload(wrong_eigenvector)
    assert result["result"] == "failed", result

    # 7. 검증기에서 생성기 계산 모듈을
    # 직접 참조하는 코드가 없는지 정적 확인
    validator_source = inspect.getsource(iv)
    assert "problem_instance_generator" not in validator_source


def test_regeneration_and_all_six_units_end_to_end(tmp_path):
    """LA-T06: 실제 Part 1→2→3/4/5→6 경로를 격리 실행한다.

    생성기/검증기를 mock하지 않는다. 미구현, 실패, timeout은 테스트 실패다.
    LA_T06_CRITERIA가 있으면 승인 기준을, 없으면 Part 4 제안 기준을 기술 검수한다.
    """
    import hashlib
    import json
    import os
    from pathlib import Path
    import shutil
    import subprocess
    import sys
    from collections import Counter
    from zipfile import ZipFile

    from scripts.problems.linear_algebra.review_linear_algebra_diversity import _resolve
    root = _resolve(Path(__file__).parents[1])
    tmp_path = _resolve(tmp_path)
    sandbox = tmp_path / "project"
    sandbox.mkdir()
    protected = ("app", "scripts", "data/concepts", "data/generation_rules", "data/problem_templates")

    def snapshot(base):
        result = {}
        for name in protected:
            for path in (base / name).rglob("*"):
                if (path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
                        and path.name != ".env" and not path.name.startswith(".env.")):
                    result[path.relative_to(base).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        return result

    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))

    before = snapshot(root)
    for name in protected:
        # .env, git, 기존 가상환경 및 운영 DB 설정은 복사하지 않는다.
        shutil.copytree(root / name, sandbox / name,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".env", ".env.*"))
    sandbox_before = snapshot(sandbox)
    run = tmp_path / "run"
    guard = tmp_path / "guard"
    guard.mkdir()
    db_attempt = tmp_path / "db_attempt.txt"
    # 프로젝트가 사용하는 PostgreSQL 드라이버의 연결 경계만 차단한다.
    # 실제 생성/검증 함수는 대체하지 않으며 자식 프로세스에도 적용한다.
    (guard / "sitecustomize.py").write_text(
        "import os\nfrom pathlib import Path\n"
        "def deny(*args, **kwargs):\n"
        "    Path(os.environ['LA_T06_DB_ATTEMPT']).write_text('DB access attempted', encoding='utf-8')\n"
        "    raise RuntimeError('LA-T06: DB access forbidden')\n"
        "try:\n    import psycopg\nexcept ImportError:\n    pass\n"
        "else:\n    psycopg.connect = deny\n    psycopg.Connection.connect = deny\n"
        "    psycopg.AsyncConnection.connect = deny\n"
        "try:\n    import psycopg2\nexcept ImportError:\n    pass\n"
        "else:\n    psycopg2.connect = deny\n",
        encoding="utf-8",
    )
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("DB_", "PG")) and k.upper() not in
           {"DATABASE_URL", "POSTGRES_URL", "PYTHONPATH", "PYTHONHOME"}}
    env.update(PYTHONPATH=os.pathsep.join((str(guard), str(sandbox))),
               PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1",
               LA_T06_DB_ATTEMPT=str(db_attempt))
    seed_start = 17
    count = int(os.environ.get("LA_T06_COUNT", "3"))
    assert count >= 2, "LA-T06: 두 개 이상의 요청으로 재현성을 검사해야 합니다."
    timeout = float(os.environ.get("LA_T06_TIMEOUT", "120"))
    cmd = [sys.executable, "-m", "scripts.problems.linear_algebra.review_linear_algebra_diversity",
           "--project-root", str(sandbox), "--output-dir", str(run), "--policy", "extended",
           "--seed-start", str(seed_start), "--count", str(count), "--timeout", str(timeout), "--execute"]
    criteria = os.environ.get("LA_T06_CRITERIA")
    if criteria:
        criteria_path = Path(criteria).resolve()
        assert criteria_path.is_file(), f"승인 기준 파일 없음: {criteria_path}"
        cmd.extend(("--criteria", str(criteria_path)))
    else:
        cmd.append("--technical-review")
    try:
        result = subprocess.run(cmd, cwd=sandbox, env=env, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", check=False,
                                timeout=float(os.environ.get("LA_T06_RUN_TIMEOUT", "3600")))
    finally:
        assert not db_attempt.exists(), "LA-T06: 운영 DB 연결 시도가 감지되었습니다."
        assert snapshot(root) == before, "LA-T06: 원본 프로젝트 파일이 변경되었습니다."
        assert snapshot(sandbox) == sandbox_before, "LA-T06: 격리 프로젝트의 입력 파일이 변경되었습니다."
    summary_path = run / "summary.json"
    summary = read(summary_path) if summary_path.is_file() else {}
    assert result.returncode == 0, (
        f"LA-T06 실제 통합 실행 실패(exit={result.returncode}): {summary}\n"
        f"{result.stderr[-6000:]}\n{result.stdout[-2000:]}")
    expected_status = "passed_automatic_checks_only" if criteria else "passed_technical_checks_pending_policy_review"
    assert summary.get("status") == expected_status, summary

    baseline = read(run / "baseline.json")
    expected = baseline["expected_types"]
    kinds = {kind for values in expected.values() for kind in values}
    assert len(expected) == 6
    assert {unit[:6] for unit in expected} == {f"la_{i:02d}_" for i in range(1, 7)}
    assert len(kinds) == baseline["expected_count"] == 62
    assert sum(map(len, expected.values())) == 62
    total = 62 * count
    candidates = read(run / "candidates.json")
    assert candidates["deterministic"] is True
    assert candidates["type_count"] == 62
    assert candidates["policy_mode"] == "extended"
    effective = candidates["effective_policy_by_type"]
    assert set(effective) == kinds
    assert {k for k, mode in effective.items() if mode == "extended"} == set(candidates["rule_changed_types"])
    for kind in ("svd_calculation", "compact_svd_approximation", "jordan_canonical_form_calculation"):
        assert effective[kind] == "legacy"
    digest = candidates["candidate_rule_catalog_sha256"]
    for name in ("a", "b"):
        catalog = run / "candidates" / name / "rules" / "linear_algebra.json"
        assert hashlib.sha256(catalog.read_bytes()).hexdigest() == digest
    repeat = read(run / "repeatability.json")
    assert repeat["instance_deterministic"] is True
    assert repeat["compared_instances"] == total

    # 실제 Part 2 보고서와 Part 1 inventory를 A/B 각각 검사한다.
    inventories = []
    for folder in ("previews", "previews_repeat"):
        preview_root = run / folder
        inv = read(preview_root / "inventory.json")
        inventories.append(inv)
        assert inv["seed_start"] == seed_start and inv["count_per_type"] == count
        assert inv["candidate_rule_catalog_sha256"] == digest
        assert set(inv["types"]) == kinds
        assert inv["generation_counts"] == {"requested": total, "succeeded": total, "failed": 0, "timed_out": 0, "not_run": 0}
        assert set(inv["generation_by_unit"]) == set(expected)
        report = inv["preview_report"]
        assert report["success"] is True
        assert report["partial_failure"] == 0
        assert report["candidate_rule_catalog_sha256"] == digest
        report_paths = [p for p in preview_root.rglob("manifest.json")
                        if read(p) == report]
        assert len(report_paths) == 1, "반환 보고서와 저장 manifest 불일치/중복"
        report_root = report_paths[0].parent
        rows = report["templates"]
        assert len(rows) == 62 and {row["problem_type"] for row in rows} == kinds
        for row in rows:
            kind = row["problem_type"]
            info = inv["types"][kind]
            assert row["status"] == "completed" and info["generation_status"] == "completed"
            assert row["requested_count"] == row["succeeded"] == count
            assert row["failed"] == row["timed_out"] == row["not_run"] == 0
            assert isinstance(row["result_dir"], str) and isinstance(row["manifest_path"], str)
            manifest = _resolve(report_root / row["manifest_path"])
            assert manifest.is_relative_to(_resolve(report_root))
            assert manifest == _resolve(report_root / row["result_dir"] / "manifest.json")
            assert manifest == _resolve(info["manifest"])
            stored = read(manifest)
            assert len(stored["results"]) == count
            assert all(r["passed"] is True and not r.get("timed_out", False) for r in stored["results"])
            assert len(info["results"]) == count and not info.get("missing", False)
        for unit, unit_kinds in expected.items():
            assert {k for k, v in inv["types"].items() if v["unit"] == unit} == set(unit_kinds)
            assert inv["generation_by_unit"][unit] == {
                "requested": len(unit_kinds) * count, "succeeded": len(unit_kinds) * count,
                "failed": 0, "timed_out": 0, "not_run": 0, "completed_types": len(unit_kinds),
                "partial_types": 0, "failed_types": 0, "excluded_types": 0}

    validation = read(run / "validation" / "validation.json")
    diversity = read(run / "diversity.json")
    assert validation["total_checked"] == total
    assert {k: v for k, v in validation["counts"].items() if v} == {"passed": total}
    assert Counter(r["result"] for r in validation["results"]) == {"passed": total}
    assert set(validation["by_unit"]) == set(diversity["by_unit"]) == set(expected)
    assert diversity["type_count"] == 62 and set(diversity["types"]) == kinds
    assert diversity["requested_count"] == total
    for unit, unit_kinds in expected.items():
        requested = len(unit_kinds) * count
        assert validation["by_unit"][unit].get("passed") == requested
        assert diversity["by_unit"][unit]["requested"] == requested
        assert diversity["by_unit"][unit]["generated"] == requested
        for kind in unit_kinds:
            assert validation["by_type"][f"{unit}/{kind}"] == {"passed": count}
            assert diversity["types"][kind]["generated"] == count
            assert diversity["types"][kind]["generation_failed"] == 0
    archive = run / "validation" / "previews.zip"
    with ZipFile(archive) as z:
        assert z.testzip() is None
        expected_files = {_resolve(row["file"]).relative_to(run / "previews").as_posix()
                          for info in inventories[0]["types"].values() for row in info["results"]}
        assert len(expected_files) == total
        assert len(z.namelist()) == total + 1
        assert set(z.namelist()) == expected_files | {"inventory.json"}
        assert json.loads(z.read("inventory.json")) == inventories[0]
        for name in expected_files:
            assert z.read(name) == (run / "previews" / name).read_bytes()


def test_regeneration_and_all_six_units_end_to_end_rejects_invalid_reports(tmp_path):
    """LA-T06 보조 회귀: 실제 Part 1 acceptance의 실패 경로를 검증한다.

    아래 보고서는 테스트 전용 fixture다. 수학 생성/검증 완료를 뜻하지 않는다.
    실제 통합 테스트가 다른 파트 TODO로 막혀도 이 실패 판정은 따로 검사한다.
    """
    from collections import Counter
    from copy import deepcopy
    from pathlib import Path
    import pytest
    from scripts.problems.linear_algebra import review_linear_algebra_diversity as review

    root = Path(__file__).resolve().parents[1]
    baseline = review.capture_baseline(root, tmp_path)
    assert baseline["expected_count"] == 62 and len(baseline["expected_types"]) == 6
    rows = []
    measured = {}
    for unit, kinds in baseline["expected_types"].items():
        for kind in kinds:
            rows.append({"unit": unit, "type": kind, "seed": 17, "actual_seed": 17,
                         "slot": 1, "result": "passed", "raw_result": {"result": "passed"}})
            matrix_count = int(kind in {"svd_calculation", "compact_svd_approximation"})
            measured[kind] = {"unit": unit, "requested": 1, "generated": 1, "exact_unique": 1,
                              "exact_duplicate_rate": 0.0, "matrix_count": matrix_count,
                              "matrix_density_supported_count": matrix_count, "matrix_all_nonzero_count": 0}
    # synthetic positive control: legacy mode and a minimal test-only threshold.
    # Never use this criteria object as a real Part 4/6 approval document.
    good = {"validation": {"seed_start": 17, "count_per_type": 1,
                            "results": rows, "counts": {"passed": len(rows)}},
            "diversity": {"types": measured}, "expected_instances": len(rows),
            "policy_mode": "legacy", "policy_version": "test-fixture",
            "deterministic": True, "instance_deterministic": True,
            "criteria": {"approved_by": "part4+part6", "min_unique_per_type": 1}}
    review.assert_acceptance(baseline, good)
    kind = rows[0]["type"]
    for verdict in ("missing", "unsupported", "timeout", "generation_failed", "failed"):
        bad = deepcopy(good)
        row = bad["validation"]["results"][0]
        row["result"] = verdict
        if verdict in ("unsupported", "timeout", "failed"):
            row["raw_result"] = {"result": verdict}
        else:
            row.pop("raw_result")
            row["actual_seed"] = None
        bad["validation"]["counts"] = dict(Counter(r["result"] for r in bad["validation"]["results"]))
        with pytest.raises(review.Part1Error, match=verdict + "=1"):
            review.assert_acceptance(baseline, bad)
    bad = deepcopy(good)
    del bad["diversity"]["types"][kind]
    with pytest.raises(review.Part1Error, match="대상 유형 누락"):
        review.assert_acceptance(baseline, bad)
    bad = deepcopy(good)
    bad["diversity"]["types"][kind].update(generated=0, exact_unique=0, exact_duplicate_rate=None)
    with pytest.raises(review.Part1Error, match="생성 건수 부족"):
        review.assert_acceptance(baseline, bad)
    bad = deepcopy(good)
    bad["validation"]["results"] = []
    bad["validation"]["counts"] = {}
    with pytest.raises(review.Part1Error, match="검증 결과 누락"):
        review.assert_acceptance(baseline, bad)
