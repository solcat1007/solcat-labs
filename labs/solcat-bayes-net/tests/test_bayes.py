import itertools
import unittest

from bayes_engine import BUILTIN_NETWORKS, BayesianNetwork, main


class TestBayesianEngine(unittest.TestCase):
    def test_exact_ve_matches_brute_force_enumeration(self):
        bn = BayesianNetwork(BUILTIN_NETWORKS["microservice_cascade"])
        evidence = {"PagerAlert": "Triggered", "DBPoolExhausted": "No"}
        ve_res = bn.variable_elimination("MemoryLeak", evidence=evidence)["posterior"]

        # Brute-force full joint distribution enumeration
        totals = {"Yes": 0.0, "No": 0.0}
        order = bn.nodes
        for combo in itertools.product(*(bn.domains[v] for v in order)):
            assign = dict(zip(order, combo))
            if any(assign[k] != v for k, v in evidence.items()):
                continue
            p = 1.0
            for nid in order:
                pt = tuple(assign[par] for par in bn.parents[nid])
                p *= bn.cpts[nid][pt][assign[nid]]
            totals[assign["MemoryLeak"]] += p

        z = sum(totals.values())
        brute = {k: v / z for k, v in totals.items()}
        for st in ("Yes", "No"):
            self.assertAlmostEqual(ve_res[st], brute[st], places=7)

    def test_simpson_paradox_observational_vs_do_intervention(self):
        bn = BayesianNetwork(BUILTIN_NETWORKS["simpson_paradox"])
        # Observational conditioning reverses direction due to Severity confounder:
        obs_drug = bn.variable_elimination("Recovery", evidence={"Treatment": "Drug"})["posterior"]["Yes"]
        obs_ctrl = bn.variable_elimination("Recovery", evidence={"Treatment": "Control"})["posterior"]["Yes"]
        self.assertLess(obs_drug, obs_ctrl)

        # Pearl do(Treatment) graph surgery cuts Severity -> Treatment and reveals true positive causal effect:
        do_drug = bn.variable_elimination("Recovery", interventions={"Treatment": "Drug"})["posterior"]["Yes"]
        do_ctrl = bn.variable_elimination("Recovery", interventions={"Treatment": "Control"})["posterior"]["Yes"]
        self.assertGreater(do_drug, do_ctrl)
        # Analytical ACE = 0.5*(0.93+0.73) - 0.5*(0.87+0.69) = 0.83 - 0.78 = +0.05
        self.assertAlmostEqual(do_drug - do_ctrl, 0.05, places=6)

    def test_do_intervention_leaves_upstream_cause_invariant(self):
        bn = BayesianNetwork(BUILTIN_NETWORKS["microservice_cascade"])
        prior_spike = bn.variable_elimination("TrafficSpike")["posterior"]["High"]
        obs_spike = bn.variable_elimination("TrafficSpike", evidence={"AuthLatency": "High"})["posterior"]["High"]
        do_spike = bn.variable_elimination("TrafficSpike", interventions={"AuthLatency": "High"})["posterior"]["High"]

        self.assertGreater(obs_spike, prior_spike)
        self.assertAlmostEqual(do_spike, prior_spike, places=7)

    def test_bayes_ball_collider_and_fork(self):
        bn = BayesianNetwork(BUILTIN_NETWORKS["respiratory_triage"])
        # Marginal independence of two root causes before observing collider NasalCongestion
        r1 = bn.d_separated("SeasonalFlu", "AllergicRhinitis", given=[])
        self.assertTrue(r1["independent"])

        # Observing collider NasalCongestion activates Explaining-Away trail
        r2 = bn.d_separated("SeasonalFlu", "AllergicRhinitis", given=["NasalCongestion"])
        self.assertFalse(r2["independent"])

        # Fork Fever <- SeasonalFlu -> RapidAntigen blocked when SeasonalFlu is observed
        r3 = bn.d_separated("Fever", "RapidAntigen", given=["SeasonalFlu"])
        self.assertTrue(r3["independent"])

    def test_cli_easter_and_list(self):
        self.assertEqual(main(["--easter"]), 0)
        self.assertEqual(main(["--list"]), 0)


if __name__ == "__main__":
    unittest.main()
