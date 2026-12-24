import unittest

from csp_engine import BUILTIN_CSPS, CSP, main


class TestCSPEngine(unittest.TestCase):
    def test_ac3_alone_solves_classic_sudoku(self):
        csp = BUILTIN_CSPS["sudoku_classic"]()
        res = csp.solve(use_ac3_preprocess=True, use_mrv=True, use_lcv=True, use_mac=True)
        self.assertTrue(res["satisfiable"])
        self.assertTrue(csp.verify_solution(res["solution"]))
        # AC-3 reduces all 81 cells directly to singletons (domain sum == 81)!
        self.assertEqual(res["post_ac3_domain_sum"], 81)

    def test_hard_sudoku_mrv_mac_solves_and_verifies(self):
        csp = BUILTIN_CSPS["sudoku_hard"]()
        res = csp.solve(use_ac3_preprocess=True, use_mrv=True, use_lcv=True, use_mac=True)
        self.assertTrue(res["satisfiable"])
        self.assertTrue(csp.verify_solution(res["solution"]))

    def test_mrv_mac_dramatically_outperforms_naive_backtracking(self):
        csp = BUILTIN_CSPS["n_queens_8"]()
        naive = csp.solve(use_ac3_preprocess=False, use_mrv=False, use_lcv=False, use_mac=False)
        smart = csp.solve(use_ac3_preprocess=True, use_mrv=True, use_lcv=True, use_mac=True)
        self.assertTrue(naive["satisfiable"])
        self.assertTrue(smart["satisfiable"])
        self.assertTrue(csp.verify_solution(smart["solution"]))
        self.assertLess(smart["nodes_expanded"], naive["nodes_expanded"])

    def test_unsatisfiable_triangle_two_coloring_detected_by_search(self):
        csp = CSP("k3_2color", "三角形二着色不可满足测试", ["A", "B", "C"], {"A": [0, 1], "B": [0, 1], "C": [0, 1]})
        csp.add_not_equal("A", "B")
        csp.add_not_equal("B", "C")
        csp.add_not_equal("A", "C")
        res = csp.solve()
        self.assertFalse(res["satisfiable"])
        self.assertIsNone(res["solution"])

    def test_map_and_exam_scheduling(self):
        for pid in ("china_central_coloring", "exam_timetabling"):
            csp = BUILTIN_CSPS[pid]()
            res = csp.solve()
            self.assertTrue(res["satisfiable"], pid)
            self.assertTrue(csp.verify_solution(res["solution"]), pid)

    def test_cli_easter_and_compare(self):
        self.assertEqual(main(["--easter"]), 0)
        self.assertEqual(main(["--list"]), 0)
        self.assertEqual(main(["--problem", "n_queens_8", "--compare"]), 0)


if __name__ == "__main__":
    unittest.main()
