"""CLI runner for EWORD-Mech-Bench deterministic evaluation."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from eword_mech_bench import evaluate_trajectory_file


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run EWORD-Mech-Bench deterministic verification on a trajectory JSON file."
    )
    parser.add_argument(
        "--cases-dir",
        type=Path,
        default=ROOT / "benchmarks" / "cases",
        help="Directory containing ground-truth benchmark case JSON files.",
    )
    parser.add_argument(
        "--predictions",
        type=Path,
        default=ROOT / "examples" / "sample_trajectory.json",
        help="Path to model prediction trajectory JSON file.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit full structured report as JSON.",
    )
    args = parser.parse_args()

    report = evaluate_trajectory_file(args.cases_dir, args.predictions)

    if args.json:
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
        return 0

    print(f"=== EWORD-Mech-Bench Report ({report.model_name}) ===")
    print(f"Cases evaluated                  : {report.cases_evaluated}")
    print(
        f"Dimensional Validity Rate        : "
        f"Turn 1 = {report.turn1_dimensional_validity_rate * 100:.1f}% -> "
        f"Final = {report.final_dimensional_validity_rate * 100:.1f}%"
    )
    print(
        f"Equilibrium & Numerical Accuracy : "
        f"Turn 1 = {report.turn1_equilibrium_numerical_accuracy * 100:.1f}% -> "
        f"Final = {report.final_equilibrium_numerical_accuracy * 100:.1f}%"
    )
    print(
        f"TCVN/ISO Standard Exact Match    : "
        f"Turn 1 = {report.turn1_standard_exact_match * 100:.1f}% -> "
        f"Final = {report.final_standard_exact_match * 100:.1f}%"
    )
    print(
        f"Multi-Turn Repair Convergence    : "
        f"pass@1 = {report.pass_at_1 * 100:.1f}% -> "
        f"pass@final = {report.pass_at_final * 100:.1f}% "
        f"(+{report.repair_convergence_gain * 100:.1f}%)"
    )

    for rec in report.per_case_turns:
        status = "PASS" if rec["case_passed"] else "FAIL"
        print(f"\n[{status}] {rec['case_id']} (Turn {rec['turn']})")
        for diag in rec["diagnostics"]:
            print(f"  - {diag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
