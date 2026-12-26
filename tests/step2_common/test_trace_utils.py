import unittest
import sympy as sp
from scripts.problems.linear_algebra.common.trace_utils import (
    append_step,
    record_matrix_operation,
    record_row_operation,
    record_formula_application,
    record_substitution,
    renumber_steps,
    merge_steps
)

step = dict(number=5, action="copy", before={"x":1}, after={"x":1}, refs=[])


class TestCommon(unittest.TestCase):
    def test_append_step(self):
        """목록 끝에 새 단계를 추가하고 그 단계 사본을 반환한다."""
        self.assertTrue(append_step([], "copy", {"x":1},{"x":1})["number"] == 1)

    def test_record_matrix_operation(self):
        """행렬 계산 전후의 이름 있는 값들을 기록한다."""
        self.assertTrue(record_matrix_operation([], "add", {"A":sp.eye(1)},{"C":sp.eye(1)})["after"]["C"] == [[1]])

    def test_record_row_operation(self):
        """행 연산을 재현할 수 있도록 인덱스와 배수를 함께 저장한다."""
        self.assertTrue(record_row_operation([],dict(action="row_swap",target=0,source=1),[[1],[2]],[[2],[1]])["before"]["op"]["source"] == 1)

    def test_record_formula_application(self):
        """공식 사용 단계는 최소 한 쌍의 실제 KB 참조를 요구한다."""
        self.assertTrue(record_formula_application([],{"x":2},{"y":4},[{"concept_id":"demo","formula_id":"square"}])["action"] == "formula")

    def test_record_substitution(self):
        """대입 전 식과 변수별 값을 보존한다."""
        self.assertTrue(record_substitution([],sp.Symbol("x"),{"x":2},2)["after"]["result"] == 2)

    def test_renumber_steps(self):
        """부분 풀이를 합칠 때 입력을 바꾸지 않고 연속 번호를 부여한다."""
        self.assertTrue(renumber_steps([step])[0]["number"] == 1)

    def test_merge_steps(self):
        """여러 풀이 목록을 인자 순서대로 병합한 새 목록을 반환한다."""
        self.assertTrue(merge_steps([step],[step])[1]["number"] == 2)

