# -*- coding: utf-8 -*-
"""solcat-sat-lab 单元测试"""
import unittest
from sat_solver import (
    encode_graph_coloring,
    encode_n_queens,
    parse_dimacs,
    parse_formula,
    solve_dpll,
)


class TestSATLab(unittest.TestCase):
    def test_knights_and_knaves_unique_model(self):
        # A says: "At least one of us is a knave" -> A <-> (~A | ~B)
        # (A -> (~A | ~B)) == (~A | ~B)
        # ((~A | ~B) -> A) == (A | A) & (B | A) -> (A) & (A | B)
        # Wait: ~(~A | ~B) = A & B, so (~A | ~B) -> A is (~(~A) | A) & (~(~B) | A) = (A) & (B | A)!
        clauses, names = parse_formula("(~Alice | ~Bob) & (Alice) & (Bob | Alice)")
        res = solve_dpll(clauses, var_names=names)
        self.assertTrue(res.satisfiable)
        m = res.named_model()
        self.assertTrue(m["Alice"])
        self.assertFalse(m["Bob"])

    def test_unsat_pigeonhole_3_into_2(self):
        # 3 pigeons into 2 holes -> UNSAT
        dimacs = """
        c 3 pigeons in 2 holes
        p cnf 6 9
        1 2 0
        3 4 0
        5 6 0
        -1 -3 0
        -1 -5 0
        -3 -5 0
        -2 -4 0
        -2 -6 0
        -4 -6 0
        """
        _, clauses = parse_dimacs(dimacs)
        res = solve_dpll(clauses)
        self.assertFalse(res.satisfiable)
        self.assertGreater(res.conflicts, 0)

    def test_n_queens_sat_and_unsat(self):
        c3, n3 = encode_n_queens(3)
        self.assertFalse(solve_dpll(c3, var_names=n3).satisfiable)

        c4, n4 = encode_n_queens(4)
        r4 = solve_dpll(c4, var_names=n4)
        self.assertTrue(r4.satisfiable)
        placed = [k for k, v in r4.named_model().items() if v]
        self.assertEqual(len(placed), 4)

    def test_graph_3_coloring_k4_unsat_and_cycle_sat(self):
        nodes = ["V1", "V2", "V3", "V4"]
        k4_edges = [("V1", "V2"), ("V1", "V3"), ("V1", "V4"), ("V2", "V3"), ("V2", "V4"), ("V3", "V4")]
        c_k4, _ = encode_graph_coloring(nodes, k4_edges, ["R", "G", "B"])
        self.assertFalse(solve_dpll(c_k4).satisfiable)

        wheel_edges = [("V1", "V2"), ("V2", "V3"), ("V3", "V1"), ("V3", "V4")]
        c_ok, n_ok = encode_graph_coloring(nodes, wheel_edges, ["R", "G", "B"])
        res = solve_dpll(c_ok, var_names=n_ok)
        self.assertTrue(res.satisfiable)


if __name__ == "__main__":
    unittest.main(verbosity=2)
