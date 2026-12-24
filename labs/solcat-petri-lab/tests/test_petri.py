import unittest

from petri_engine import BUILTIN_MODELS, PetriNet, main


class TestPetriVerifier(unittest.TestCase):
    def test_dining_philosophers_symmetry_deadlock_counterexample(self):
        net = PetriNet(BUILTIN_MODELS["dining_philosophers_deadlock"])
        rep = net.verify()
        self.assertFalse(rep["deadlock_free"])
        self.assertEqual(rep["deadlock_count"], 1)
        self.assertEqual(len(rep["first_deadlock_trace"]), 3)
        self.assertTrue(rep["invariants_hold"])

        # Replay counterexample trace from M_0 and confirm terminal marking has 0 enabled transitions
        m = net.initial_marking
        for tid in rep["first_deadlock_trace"]:
            m = net.fire(m, tid)
        self.assertEqual(net.enabled_transitions(m), [])

    def test_dining_philosophers_resource_hierarchy_is_deadlock_free(self):
        net = PetriNet(BUILTIN_MODELS["dining_philosophers_fixed"])
        rep = net.verify()
        self.assertTrue(rep["deadlock_free"])
        self.assertEqual(rep["deadlock_count"], 0)
        self.assertTrue(rep["all_transitions_quasi_live"])
        self.assertTrue(rep["invariants_hold"])

    def test_bounded_producer_consumer_mutual_exclusion_and_bounds(self):
        net = PetriNet(BUILTIN_MODELS["bounded_producer_consumer"])
        rep = net.verify()
        self.assertTrue(rep["deadlock_free"])
        self.assertEqual(rep["k_bound"], 3)
        self.assertEqual(rep["place_bounds"]["Mutex"], 1)
        self.assertEqual(rep["place_bounds"]["ProdWriting"], 1)
        self.assertEqual(rep["place_bounds"]["ConsReading"], 1)
        self.assertTrue(rep["invariants_hold"])

    def test_inhibitor_arc_zero_test_semantics(self):
        spec = {
            "id": "inhibitor_priority",
            "name": "抑制弧高优抢占测试",
            "places": [
                {"id": "HighQ", "tokens": 1},
                {"id": "LowQ", "tokens": 1},
                {"id": "Done", "tokens": 0},
            ],
            "transitions": [
                {"id": "RunHigh"},
                {"id": "RunLow"},
            ],
            "arcs": [
                {"from": "HighQ", "to": "RunHigh"},
                {"from": "RunHigh", "to": "Done"},
                {"from": "LowQ", "to": "RunLow"},
                {"from": "HighQ", "to": "RunLow", "type": "inhibitor"},
                {"from": "RunLow", "to": "Done"},
            ],
        }
        net = PetriNet(spec)
        # While HighQ > 0, RunLow MUST be blocked by inhibitor arc
        self.assertEqual(net.enabled_transitions(net.initial_marking), ["RunHigh"])
        m1 = net.fire(net.initial_marking, "RunHigh")
        # Once HighQ == 0, RunLow becomes enabled
        self.assertEqual(net.enabled_transitions(m1), ["RunLow"])

    def test_cli_easter_and_list(self):
        self.assertEqual(main(["--easter"]), 0)
        self.assertEqual(main(["--list"]), 0)


if __name__ == "__main__":
    unittest.main()
