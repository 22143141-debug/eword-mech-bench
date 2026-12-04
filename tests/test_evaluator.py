"""Unit tests for EWORD-Mech-Bench deterministic verifier."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from eword_mech_bench import evaluate_case_turn, evaluate_trajectory_file, load_benchmark_cases


class TestEvaluator(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cases_dir = ROOT / "benchmarks" / "cases"
        cls.cases = load_benchmark_cases(cls.cases_dir)

    def test_loads_all_seed_cases(self) -> None:
        self.assertEqual(
            sorted(self.cases.keys()),
            ["01_flat_belt_drive", "02_shaft_3d_macaulay", "03_eccentric_bolt_group"],
        )

    def test_sample_trajectory_convergence(self) -> None:
        report = evaluate_trajectory_file(
            self.cases_dir, ROOT / "examples" / "sample_trajectory.json"
        )
        self.assertEqual(report.cases_evaluated, 3)
        self.assertAlmostEqual(report.pass_at_1, 1 / 3, places=3)
        self.assertEqual(report.pass_at_final, 1.0)
        self.assertGreater(report.repair_convergence_gain, 0.6)

    def test_detects_shaft_equilibrium_sign_flip(self) -> None:
        shaft_case = self.cases["02_shaft_3d_macaulay"]
        bad_prediction = {
            "numericalOutputs": {
                k: {"value": v["value"], "unit": v["unit"]}
                for k, v in shaft_case["numericalTargets"].items()
            },
            "standardSelections": dict(shaft_case["standardSelections"]),
        }
        # Invert reaction sign on RxA -> breaks ΣFx = 0
        bad_prediction["numericalOutputs"]["RxA"]["value"] = 1350.0
        result = evaluate_case_turn(shaft_case, bad_prediction, turn=1)
        self.assertFalse(result.equilibrium_passed)
        self.assertFalse(result.case_passed)
        self.assertTrue(any("ΣFx" in d for d in result.diagnostics))

    def test_detects_unit_mismatch(self) -> None:
        bolt_case = self.cases["03_eccentric_bolt_group"]
        bad_prediction = {
            "numericalOutputs": {
                k: {"value": v["value"], "unit": v["unit"]}
                for k, v in bolt_case["numericalTargets"].items()
            },
            "standardSelections": dict(bolt_case["standardSelections"]),
        }
        bad_prediction["numericalOutputs"]["torsionalMomentM"]["unit"] = "Nm"
        result = evaluate_case_turn(bolt_case, bad_prediction, turn=1)
        self.assertEqual(result.dimensional_valid, result.dimensional_total - 1)
        self.assertFalse(result.case_passed)


if __name__ == "__main__":
    unittest.main()
