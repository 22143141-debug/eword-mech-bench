"""Deterministic mechanical engineering verifier & benchmark scorer.

Implements the four automated metrics defined in EWORD-Mech-Bench:
1. Dimensional Validity Rate (SI unit tag validation)
2. Equilibrium & Numerical Accuracy (tolerance + static equilibrium residual check)
3. TCVN/ISO Standard Exact Match (standard series & design-check flags)
4. Multi-Turn Repair Convergence (pass@1 vs pass@final across repair loops)
"""

from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
from typing import Any

# Canonical SI unit aliases mapped to normalized symbols.
UNIT_ALIASES: dict[str, str] = {
    "mm": "mm",
    "n": "N",
    "nmm": "Nmm",
    "n*mm": "Nmm",
    "n.mm": "Nmm",
    "n·mm": "Nmm",
    "nm": "Nm",
    "n*m": "Nm",
    "n.m": "Nm",
    "n·m": "Nm",
    "mpa": "MPa",
    "n/mm^2": "MPa",
    "n/mm2": "MPa",
    "m/s": "m/s",
    "deg": "deg",
    "degree": "deg",
    "degrees": "deg",
    "°": "deg",
    "hz": "Hz",
    "1/s": "Hz",
    "s^-1": "Hz",
    "mm^2": "mm^2",
    "mm2": "mm^2",
    "1": "1",
    "dimensionless": "1",
    "": "1",
}


def normalize_unit(unit: str | None) -> str:
    """Normalize a physical unit string to its canonical benchmark symbol."""
    if unit is None:
        return "<missing>"
    cleaned = unit.strip().lower().replace(" ", "")
    return UNIT_ALIASES.get(cleaned, unit.strip())


@dataclass(slots=True)
class CaseTurnResult:
    case_id: str
    turn: int
    dimensional_valid: int
    dimensional_total: int
    numerical_passed: int
    numerical_total: int
    equilibrium_passed: bool
    standard_passed: int
    standard_total: int
    case_passed: bool
    diagnostics: list[str]

    @property
    def dimensional_validity_rate(self) -> float:
        return self.dimensional_valid / self.dimensional_total if self.dimensional_total else 1.0

    @property
    def numerical_accuracy(self) -> float:
        return self.numerical_passed / self.numerical_total if self.numerical_total else 1.0

    @property
    def standard_exact_match(self) -> float:
        return self.standard_passed / self.standard_total if self.standard_total else 1.0


@dataclass(slots=True)
class SuiteReport:
    model_name: str
    cases_evaluated: int
    turn1_dimensional_validity_rate: float
    final_dimensional_validity_rate: float
    turn1_equilibrium_numerical_accuracy: float
    final_equilibrium_numerical_accuracy: float
    turn1_standard_exact_match: float
    final_standard_exact_match: float
    pass_at_1: float
    pass_at_final: float
    repair_convergence_gain: float
    per_case_turns: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_benchmark_cases(cases_dir: Path) -> dict[str, dict[str, Any]]:
    """Load all benchmark JSON cases from a directory indexed by caseId."""
    cases: dict[str, dict[str, Any]] = {}
    for file_path in sorted(cases_dir.glob("*.json")):
        payload = json.loads(file_path.read_text(encoding="utf-8"))
        cases[payload["caseId"]] = payload
    return cases


def _check_shaft_3d_equilibrium(
    case: dict[str, Any],
    predicted_values: dict[str, dict[str, Any]],
) -> tuple[bool, list[str]]:
    """Verify 3D shaft static equilibrium: sum(Fx)=0, sum(Fy)=0, sum(Mx_A)=0, sum(My_A)=0."""
    constraint = case.get("equilibriumConstraint")
    if not constraint or constraint.get("kind") != "shaft_3d_reactions":
        return True, []

    tol_n = float(constraint.get("toleranceN", 1.0))
    tol_nmm = float(constraint.get("toleranceNmm", 250.0))
    diagnostics: list[str] = []

    required = ("RxA", "RyA", "RxD", "RyD")
    extracted: dict[str, float] = {}
    for key in required:
        entry = predicted_values.get(key)
        if not isinstance(entry, dict) or not isinstance(entry.get("value"), (int, float)):
            diagnostics.append(f"Equilibrium check skipped/failed: missing numeric reaction '{key}'.")
            return False, diagnostics
        extracted[key] = float(entry["value"])

    shaft_input = case["input"]
    length_mm = float(shaft_input["lengthMm"])
    gear_loads = shaft_input["gearLoads"]

    sum_fx = extracted["RxA"] + extracted["RxD"] + sum(float(g["FtN"]) for g in gear_loads)
    sum_fy = extracted["RyA"] + extracted["RyD"] + sum(float(g["FrN"]) for g in gear_loads)

    # Moments about support A (z = 0)
    sum_my_a = extracted["RxD"] * length_mm + sum(
        float(g["FtN"]) * float(g["zMm"]) for g in gear_loads
    )
    sum_mx_a = extracted["RyD"] * length_mm + sum(
        float(g["FrN"]) * float(g["zMm"])
        + float(g.get("MaSign", 1)) * float(g["FaN"]) * (float(g["pitchDiameterMm"]) / 2.0)
        for g in gear_loads
    )

    residuals = [
        ("ΣFx", sum_fx, tol_n, "N"),
        ("ΣFy", sum_fy, tol_n, "N"),
        ("ΣMy(A)", sum_my_a, tol_nmm, "Nmm"),
        ("ΣMx(A)", sum_mx_a, tol_nmm, "Nmm"),
    ]
    passed = True
    for label, residual, tol, unit in residuals:
        if abs(residual) > tol:
            passed = False
            diagnostics.append(
                f"Static equilibrium violation: {label} = {residual:.3f} {unit} (|residual| > {tol} {unit})."
            )
    return passed, diagnostics


def _normalize_selection(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip().upper()
    if isinstance(value, list):
        return sorted(_normalize_selection(v) for v in value)
    return value


def evaluate_case_turn(
    case: dict[str, Any],
    prediction: dict[str, Any],
    turn: int = 1,
) -> CaseTurnResult:
    """Deterministically score one model prediction turn against a ground-truth case."""
    case_id = str(case["caseId"])
    targets: dict[str, dict[str, Any]] = case["numericalTargets"]
    std_targets: dict[str, Any] = case["standardSelections"]

    pred_nums: dict[str, Any] = prediction.get("numericalOutputs", {})
    pred_stds: dict[str, Any] = prediction.get("standardSelections", {})

    dim_valid = 0
    num_passed = 0
    diagnostics: list[str] = []

    for field, spec in targets.items():
        expected_val = float(spec["value"])
        expected_unit = normalize_unit(spec["unit"])
        rel_tol = float(spec.get("relTol", 0.01))
        abs_tol = float(spec.get("absTol", 1e-6))

        entry = pred_nums.get(field)
        if not isinstance(entry, dict):
            diagnostics.append(f"Missing numerical output '{field}' (expected {expected_unit}).")
            continue

        pred_unit = normalize_unit(entry.get("unit"))
        unit_ok = pred_unit == expected_unit
        if unit_ok:
            dim_valid += 1
        else:
            diagnostics.append(
                f"Unit mismatch on '{field}': got '{entry.get('unit')}', expected '{expected_unit}'."
            )

        pred_val = entry.get("value")
        if not isinstance(pred_val, (int, float)) or math.isnan(pred_val):
            diagnostics.append(f"Invalid non-numeric value on '{field}'.")
            continue

        val_ok = math.isclose(float(pred_val), expected_val, rel_tol=rel_tol, abs_tol=abs_tol)
        if unit_ok and val_ok:
            num_passed += 1
        elif not val_ok:
            diagnostics.append(
                f"Value error on '{field}': got {pred_val} {pred_unit}, "
                f"expected {expected_val:.4g} {expected_unit} (tol={rel_tol * 100:.1f}%)."
            )

    eq_passed, eq_diags = _check_shaft_3d_equilibrium(case, pred_nums)
    diagnostics.extend(eq_diags)

    std_passed = 0
    for field, expected_sel in std_targets.items():
        if field not in pred_stds:
            diagnostics.append(f"Missing standard selection '{field}'.")
            continue
        if _normalize_selection(pred_stds[field]) == _normalize_selection(expected_sel):
            std_passed += 1
        else:
            diagnostics.append(
                f"Standard selection mismatch on '{field}': "
                f"got {pred_stds[field]!r}, expected {expected_sel!r}."
            )

    case_passed = (
        dim_valid == len(targets)
        and num_passed == len(targets)
        and eq_passed
        and std_passed == len(std_targets)
    )
    return CaseTurnResult(
        case_id=case_id,
        turn=turn,
        dimensional_valid=dim_valid,
        dimensional_total=len(targets),
        numerical_passed=num_passed,
        numerical_total=len(targets),
        equilibrium_passed=eq_passed,
        standard_passed=std_passed,
        standard_total=len(std_targets),
        case_passed=case_passed,
        diagnostics=diagnostics,
    )


def evaluate_trajectory_file(
    cases_dir: Path,
    predictions_path: Path,
) -> SuiteReport:
    """Evaluate a multi-turn trajectory JSON file across all benchmark cases."""
    cases = load_benchmark_cases(cases_dir)
    payload = json.loads(predictions_path.read_text(encoding="utf-8"))
    model_name = str(payload.get("model", "unknown-model"))
    entries: list[dict[str, Any]] = payload["runs"]

    turn1_results: list[CaseTurnResult] = []
    final_results: list[CaseTurnResult] = []
    all_turn_records: list[dict[str, Any]] = []

    for run in entries:
        case_id = str(run["caseId"])
        if case_id not in cases:
            raise KeyError(f"Unknown benchmark caseId: {case_id}")
        case = cases[case_id]
        turns: list[dict[str, Any]] = run["turns"]
        if not turns:
            raise ValueError(f"Run for '{case_id}' must contain at least one turn.")

        scored_turns = [
            evaluate_case_turn(case, turn_payload, turn=idx)
            for idx, turn_payload in enumerate(turns, start=1)
        ]
        turn1_results.append(scored_turns[0])
        final_results.append(scored_turns[-1])
        for res in scored_turns:
            all_turn_records.append(asdict(res))

    def _agg(results: list[CaseTurnResult]) -> tuple[float, float, float, float]:
        dim_v = sum(r.dimensional_valid for r in results)
        dim_t = sum(r.dimensional_total for r in results)
        # Equilibrium failure zeroes numerical credit for equilibrium-constrained cases
        num_v = sum(r.numerical_passed if r.equilibrium_passed else 0 for r in results)
        num_t = sum(r.numerical_total for r in results)
        std_v = sum(r.standard_passed for r in results)
        std_t = sum(r.standard_total for r in results)
        pass_rate = sum(1 for r in results if r.case_passed) / len(results) if results else 0.0
        return (
            dim_v / dim_t if dim_t else 1.0,
            num_v / num_t if num_t else 1.0,
            std_v / std_t if std_t else 1.0,
            pass_rate,
        )

    t1_dim, t1_num, t1_std, pass1 = _agg(turn1_results)
    fn_dim, fn_num, fn_std, pass_final = _agg(final_results)

    return SuiteReport(
        model_name=model_name,
        cases_evaluated=len(entries),
        turn1_dimensional_validity_rate=round(t1_dim, 4),
        final_dimensional_validity_rate=round(fn_dim, 4),
        turn1_equilibrium_numerical_accuracy=round(t1_num, 4),
        final_equilibrium_numerical_accuracy=round(fn_num, 4),
        turn1_standard_exact_match=round(t1_std, 4),
        final_standard_exact_match=round(fn_std, 4),
        pass_at_1=round(pass1, 4),
        pass_at_final=round(pass_final, 4),
        repair_convergence_gain=round(pass_final - pass1, 4),
        per_case_turns=all_turn_records,
    )
