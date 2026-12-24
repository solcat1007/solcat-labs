import re
import unittest

from automata_engine import check_equivalence, compile_regex, main


class TestAutomataCompiler(unittest.TestCase):
    def test_dragon_book_classic_abb_minimization(self):
        # Dragon Book Example 3.29: (a|b)*abb minimizes strictly to 4 states!
        nfa, dfa, min_dfa = compile_regex("(a|b)*abb")
        self.assertGreater(nfa.num_states, len(dfa.states))
        self.assertEqual(len(min_dfa.states), 4)
        for s in ["abb", "aabb", "babb", "abababb", "bbbbabb"]:
            self.assertTrue(min_dfa.accepts_string(s)[0], s)
        for s in ["", "a", "ab", "abba", "abbb", "ba"]:
            self.assertFalse(min_dfa.accepts_string(s)[0], s)

    def test_char_classes_quantifiers_match_python_re(self):
        pat = "[a-c]+(0|1)?x*"
        _, _, min_dfa = compile_regex(pat)
        py_re = re.compile(f"^(?:{pat})$")
        samples = ["a", "abc1xxx", "cc0", "b1", "", "0x", "abc11", "d0x", "acx"]
        for s in samples:
            self.assertEqual(min_dfa.accepts_string(s)[0], bool(py_re.match(s)), f"mismatch on {s!r}")

    def test_algebraic_regex_identities_equivalence(self):
        # Classic Kleene algebra identities: (a|b)* == (a*b*)* and a(ba)* == (ab)*a
        r1 = check_equivalence("(a|b)*", "(a*b*)*")
        self.assertTrue(r1["equivalent"])
        self.assertIsNone(r1["counterexample"])

        r2 = check_equivalence("a(ba)*", "(ab)*a")
        self.assertTrue(r2["equivalent"])

    def test_non_equivalent_shortest_counterexample_witness(self):
        # Common student fallacy: a(b|c)* vs ab*|ac* -> shortest counterexample is "abc" or "acb" (length 3)
        res = check_equivalence("a(b|c)*", "ab*|ac*")
        self.assertFalse(res["equivalent"])
        w = res["counterexample"]
        self.assertIsNotNone(w)
        self.assertEqual(len(w), 3)
        self.assertTrue(res["accepted_by_a"])
        self.assertFalse(res["accepted_by_b"])

    def test_cli_easter_and_equiv(self):
        self.assertEqual(main(["--easter"]), 0)
        self.assertEqual(main(["--compile", "(a|b)*abb", "--test", "aabb"]), 0)
        self.assertEqual(main(["--equiv", "(a|b)*", "(a*b*)*"]), 0)


if __name__ == "__main__":
    unittest.main()
