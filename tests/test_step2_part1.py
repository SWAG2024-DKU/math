"""DB 없이 실행한다. 마지막 통합 검사에는 STEP 1의 generate 보고서가 필요하다."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from uuid import uuid4
import sympy as sp
from app.schemas.generated_explanation import as_data, make_step, make_draft, make_verdict, REQUIRED
from scripts.problems.common.catalog_audit import ROOT, read, digest, PREVIEW
from scripts.problems.linear_algebra.explanation_input import (
    load_batch, match_evidence, resolve_context, decode_parameters)
from server.api.schemas.explanation import to_explanation_fields
from step2_specs.part1_spec import check_part1

FIX = Path(__file__).parent / "step2_specs/fixtures/contract_v01"
REPORT = ROOT / "reports/step1/generate"


class Contract(unittest.TestCase):
    def setUp(self):
        self.sample = read(FIX / "matrix_example.json")
        self.d = self.sample["draft"]
        self.checks = [dict(name=n, code="OK", status="passed", step_number=None)
                       for n in sorted(REQUIRED)]

    def test_example(self):
        d = self.d
        self.assertEqual(make_draft(d["source"], d["steps"], d["final_answer"]), d)
        v = self.sample["verdict"]
        self.assertEqual(make_verdict(d, v["checks"], v["validator_version"]), v)

    def test_serialization(self):
        m = sp.Matrix([[sp.Rational(-4,3)]])
        step = make_step(1, "copy", {"A":m}, {"B":m}, [])
        m[0,0] = 99
        self.assertEqual(step["after"]["B"], [["-4/3"]])
        for v in [sp.zoo, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                as_data(v)

    def test_false_zero(self):
        for x in (False, 0):
            self.assertIs(make_draft(self.d["source"], self.d["steps"], x)["final_answer"], x)
        with self.assertRaises(ValueError):
            make_draft(self.d["source"], self.d["steps"], None)

    def test_bad_steps(self):
        for steps in ([], [dict(self.d["steps"][0], number=2)],
                      [dict(self.d["steps"][0], refs=[{}])]):
            with self.assertRaises(ValueError):
                make_draft(self.d["source"], steps, 0)

    def test_verdict(self):
        for checks in ([], self.checks[:-1]):
            self.assertEqual(make_verdict(self.d, checks, "v1")["status"], "unsupported")
        self.checks[0]["status"] = "failed"
        self.assertEqual(make_verdict(self.d, self.checks, "v1")["status"], "failed")

    def test_api(self):
        rid = uuid4()
        payload = dict(revision_id=rid, draft=self.d, body=" 풀이 ",
                       verdict=make_verdict(self.d, self.checks, "v1"))
        self.assertEqual(to_explanation_fields(rid, payload), dict(revision_id=rid, body="풀이"))
        with self.assertRaises(ValueError):
            to_explanation_fields(uuid4(), payload)
        self.d["final_answer"] = 42
        with self.assertRaises(ValueError):
            to_explanation_fields(rid, payload)

    def test_incomplete(self):
        with TemporaryDirectory() as tmp:
            (Path(tmp)/"summary.json").write_text('{"status":"INCOMPLETE"}')
            with self.assertRaisesRegex(ValueError, "BAD_RUN"):
                load_batch(tmp)

    def test_solver_fixtures(self):
        from step2_specs.samples import solver_sample
        for k in read(FIX / "type_index.json"):
            inputs, knowledge = solver_sample(k)
            self.assertTrue(inputs)
            self.assertIn("formulas", knowledge)
            self.assertNotIn("expected_answer", inputs)


@unittest.skipUnless((REPORT/"summary.json").exists(), "STEP 1 generate 보고서 필요")
class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = load_batch(REPORT)

    def test_batch(self):
        check_part1(self.b)
        self.assertEqual(len(self.b["problems"]), 620)
        kinds = set()
        for p in self.b["problems"]:
            evidence = match_evidence(p, self.b)
            knowledge = resolve_context(p, evidence, self.b)
            kinds.add(p["problem_type"])
            self.assertEqual(set(decode_parameters(p)), set(p["parameters"]))
            if p["problem_type"] == "rref_calculation":
                self.assertNotIn("inconsistent_condition",[f["formula_id"] for f in knowledge["formulas"]])
            self.assertEqual(evidence["payload_hash"], digest(p))
        self.assertEqual(len(kinds), 62)

    def test_blocked(self):
        original = read(ROOT/PREVIEW)["problems"]
        for change in self.b["replacements"].values():
            with self.assertRaisesRegex(ValueError, "BLOCKED"):
                match_evidence(original[change["source_row"]-1], self.b)

    def test_changed_validation(self):
        for h, rec in self.b["new_previews"].items():
            altered = deepcopy(rec)
            altered["checks"]["validation"]["payload_hash"] = "0"*64
            batch = dict(self.b, new_previews={h:altered})
            with self.assertRaises(ValueError):
                match_evidence(rec["problem"], batch)

    def test_changed_input(self):
        p = self.b["problems"][0]
        with self.assertRaises(ValueError):
            match_evidence(dict(p, seed=-999), self.b)
        with self.assertRaises(ValueError):
            decode_parameters(dict(p, parameters=dict(p["parameters"], expected_answer=1)))

    def test_invalid_matrix(self):
        p = next(p for p in self.b["problems"] if p["problem_type"]=="matrix_multiplication")
        for a in ([[1],[1,2]], [["arbitrary()"]], [[None]]):
            with self.assertRaises(ValueError):
                decode_parameters(dict(p, parameters=dict(p["parameters"], A=a)))
