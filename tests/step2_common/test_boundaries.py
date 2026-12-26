"""예외 입력과 수학적 불변량을 공통 함수 외부의 기준으로 확인한다."""
import itertools
import unittest
import sympy as sp
from scripts.problems.linear_algebra.common import (
    row_operations as ro, orthogonal_utils as ort, matrix_utils as mat,
    linear_system_utils as ls, spectral_utils as eig, expression_utils as expr,
    trace_utils as traces)


class Boundary(unittest.TestCase):
    def test_elimination(self):
        # 영행렬, 특이행렬, 첫 피벗 교환, 분수 피벗을 포함한다.
        for entries in itertools.product((-1,0,2),repeat=4):
            a = sp.Matrix(2,2,entries)
            for reduced in (True,False):
                output = ro.eliminate_with_trace(a,reduced)
                self.assertEqual(output["matrix"].det(),a.det()*output["det_factor"])
                self.assertEqual(output["pivots"],list(a.rref()[1]))
                if reduced:
                    self.assertEqual(output["matrix"],a.rref()[0])
                last = a
                for i,s in enumerate(output["steps"],1):
                    self.assertEqual(i,s["number"])
                    self.assertEqual(last,mat.to_matrix(s["before"]["matrix"]))
                    last = mat.to_matrix(s["after"]["matrix"])
                self.assertEqual(last,output["matrix"])
                self.assertEqual(a,sp.Matrix(2,2,entries))

    def test_rectangular(self):
        for a in (sp.Matrix([[0,2,3],[0,4,7]]),sp.Matrix([[1],[2],[3]])):
            self.assertEqual(ro.eliminate_with_trace(a,True)["matrix"],a.rref()[0])

    def test_failures(self):
        for func,args in [(mat.to_matrix,([[1],[2,3]],)),(ro.swap_rows,([[1],[2]],-1,0)),
                          (ro.scale_row,([[2]],0,0)),(ort.project_vector,([1],[0])),
                          (ort.normalize_vector,([0],)),(ort.gram_schmidt,([[1,2],[2,4]],)),
                          (eig.get_eigenvalues,([[1,2]],)),(expr.to_exact_number,("foo()",)),
                          (traces.record_formula_application,([],{"a":1},{"b":1},[]))]:
            with self.subTest(func=func.__name__), self.assertRaises(ValueError):
                func(*args)

    def test_complex(self):
        q = ort.gram_schmidt([[1,"I"],["I",1]])
        self.assertTrue(ort.is_orthonormal(q))

    def test_solution(self):
        a = sp.Matrix([[1,2,3],[2,4,6]])
        b = sp.Matrix([1,2])
        self.assertEqual(a*ls.build_parametric_solution(a,b),b)
        self.assertIsNone(ls.build_parametric_solution(a,[1,3]))
