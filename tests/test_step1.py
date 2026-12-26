"""선형대수 STEP 1 전용 오프라인 검사. 원본 파일과 DB에 쓰지 않는다."""
import unittest
from copy import deepcopy

from app.kb.concept_retriever import load_concepts, retrieve
from app.kb.formula_retriever import retrieve_formulas
from app.problems.pattern_registry import registry
from app.problems.generation_rule_registry import get_template_rule
from scripts.problems.common.catalog_audit import ROOT, PREVIEW, read
from scripts.problems.common.independent_instance_validator import validate_step1
from scripts.problems.common.knowledge_validator import check_conditions
from scripts.problems.common.problem_instance_generator import step1_samples
from scripts.problems.common.quality.duplicate_checker import Seen
from scripts.problems.common.quality.diversity_checker import summarize
from scripts.problems.common.quality.quality_checker import assess
from scripts.problems.patterns.rule_based_extractor import suggest
from scripts.problems.patterns.source_loader import load


class LinearAlgebraStep1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 모든 테스트가 같은 입력을 공유하므로 변조할 때는 deepcopy로 복사한다.
        cls.reg = registry(ROOT, load_concepts(ROOT))
        cls.rows = read(ROOT / PREVIEW)["problems"]
        cls.by_kind = {p["problem_type"]: p for p in cls.rows}

    def test_registry(self):
        self.assertEqual(len(self.reg), 62)
        self.assertEqual(set(self.reg), set(self.by_kind))
        for _, pattern, kb in self.reg.values():
            self.assertTrue(kb["formulas"])
            self.assertEqual(len(pattern.rule_hash), 64)

    def test_missing_concept(self):
        with self.assertRaises(ValueError):
            retrieve({}, ["missing"])

    def test_bad_formula(self):
        with self.assertRaises(ValueError):
            retrieve_formulas([], ["missing"])

    def test_version(self):
        t = self.reg["rref_calculation"][0].model_copy(update={"generation_rule_version": "0"})
        with self.assertRaises(ValueError):
            get_template_rule(t)

    def test_bad_answer(self):
        # 고의로 만든 오답이 기존 생성 단계의 검증 기록 때문에 통과하면 안 된다.
        p = deepcopy(self.by_kind["determinant_by_ero"])
        p["expected_answer"] = int(p["expected_answer"]) + 1
        self.assertEqual(validate_step1(p)["result"], "failed")

    def test_bad_statement(self):
        p = deepcopy(self.rows[0])
        p["statement"] += " 문장 변경"
        self.assertEqual(validate_step1(p)["result"], "failed")

    def test_bad_dimensions(self):
        k = "matrix_multiplication"
        verdict = check_conditions(self.reg[k][2], {"A": [[1, 2]], "B": [[1]]}, k)
        self.assertEqual(verdict["failed"], ["matrix_inner_dimensions_equal"])

    def test_inconsistent_system(self):
        # 좌변이 서로 반대인데 우변이 -7과 0인 두 식에는 공통 해가 없다.
        # 공집합은 정답으로 가능하지만 매개변수형 해를 연습할 수 없어 제외한다.
        k = "parametric_solution_extraction"
        params = {"A": [[1, -5, -2], [-1, 5, 2]], "b": [[-7], [0]]}
        self.assertIn("is_consistent", check_conditions(self.reg[k][2], params, k)["failed"])
        params["b"][1] = [7]
        self.assertIn("is_consistent", check_conditions(self.reg[k][2], params, k)["passed"])

    def test_normalized_duplicate(self):
        p = self.rows[0]
        s = Seen([p["statement"].replace(" ", "   ")])
        self.assertFalse(s.add(p))

    def test_same_parameters(self):
        seen = Seen()
        self.assertTrue(seen.add(self.rows[0]))
        self.assertFalse(seen.add(dict(self.rows[0], statement="같은 입력을 다른 말로 표현")))

    def test_diversity(self):
        self.assertFalse(summarize([self.rows[0]] * 20, 20)["sufficient"])

    def test_choice_hint(self):
        k = "consistency_check"
        result = assess(self.by_kind[k], self.reg[k][2])
        self.assertIn("CHOICES_MISSING", result["review"])
        self.assertIn(self.by_kind[k]["expected_answer"], result["presentation_hint"]["choices"])

    def test_replay(self):
        # 후속 검토에서 실제로 채택한 seed로 같은 문장이 다시 나오는지 확인한다.
        for k in ("determinant_by_ero", "rref_calculation", "svd_calculation"):
            t, _, ctx = self.reg[k]
            seed, p, _ = next(x for x in step1_samples(t, ctx, 1001, 100) if x[1])
            again = next(step1_samples(t, ctx, seed, 1))[1]
            self.assertEqual(p["statement"], again["statement"])
            self.assertEqual(validate_step1(p)["result"], "passed")
            self.assertFalse(p["publishable"])

    def test_source(self):
        items = list(load(ROOT / "examples/step1_sources.jsonl"))
        for i, k in enumerate(("rref_calculation", "svd_calculation")):
            result = suggest(items[i], self.reg)
            self.assertEqual(result["candidate_types"], [k])
            self.assertFalse(result["publishable"])

    def test_unknown(self):
        item = dict(id="x", source="직접 작성", rights="직접 작성", statement="???")
        self.assertEqual(suggest(item, self.reg)["status"], "unresolved")


if __name__ == "__main__":
    unittest.main()
