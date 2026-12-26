"""테스트 모듈에서만 사용하는 모의 데이터의 일관성을 검사한다."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from step2_specs.team_samples import team_doubles
from app.schemas.generated_explanation import require_passed, as_data
from scripts.problems.linear_algebra.explanation_input import decode_parameters


class Samples(unittest.TestCase):
    def test_doubles(self):
        for mode in ("passed","failed","unsupported"):
            case, ports = team_doubles(mode)
            p = case["problem"]
            values = decode_parameters(p)
            result = ports["solver"](values,case["context"])
            self.assertEqual(result["final_answer"],as_data(values["A"]*values["B"]))
            self.assertEqual(result["steps"][0]["after"]["C"]==result["final_answer"],mode!="failed")
            v = ports["validator"](p,case["draft"],case["context"],case["evidence"])
            self.assertEqual(v["status"],mode)
            if mode=="passed":
                require_passed(case["draft"],v)
            else:
                with self.assertRaises(ValueError):
                    require_passed(case["draft"],v)
