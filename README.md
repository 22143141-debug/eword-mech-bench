# EWORD-Mech-Bench

**A Bilingual (Vietnamese/English) Neuro-Symbolic Benchmark & Deterministic Verification Suite for Mechanical Engineering Design**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pyproject.toml)

`eword-mech-bench` is an open research benchmark and deterministic evaluation harness designed to measure and reduce physical, dimensional, equilibrium, and engineering-standard hallucinations in multimodal Large Language Models (LLMs) on mechanical engineering design tasks.

Developed alongside the **EWORD** deterministic engineering computation engine at Ho Chi Minh City University of Technology and Education (**HCMUTE**), this repository publishes the open benchmark schema, verified ground-truth mechanical design cases (Vietnamese/English, aligned with TCVN/ISO standards), and reproducible solver-in-the-loop evaluation scripts.

---

## Research Motivation

General-purpose multimodal models increasingly assist engineers with technical problems, yet they frequently fail on deterministic engineering constraints:
- **Dimensional & unit drift:** Confusing `N·m` vs `N·mm`, `MPa` (`N/mm²`) vs `Pa`, or `kW` vs `W`.
- **Equilibrium & sign-convention errors:** Flipping reaction signs or missing concentrated moment jumps (`Ma = Fa · d/2`) across helical gear stations.
- **Standard-table hallucinations:** Fabricating non-standard shaft diameters or metric bolt core diameters instead of matching **TCVN / ISO** series (`ISO 724`, `TCVN 1917`).

```mermaid
flowchart LR
    A["Multimodal Problem\n(Schematic + VN/EN Spec)"] --> B["Gemini API\n(Structured JSON Output)"]
    B --> C["EWORD Deterministic Verifier\n(SI Units + Equilibrium + TCVN/ISO)"]
    C -- "Pass" --> D["Verified Engineering Solution"]
    C -- "Violation Diagnostics" --> E["Multi-Turn Repair Feedback"]
    E --> B
```

---

## Evaluation Metrics

All model runs are scored automatically without subjective LLM-as-a-judge grading using four exact metrics implemented in `src/eword_mech_bench/evaluator.py`:

| Metric | What It Measures |
| :--- | :--- |
| **Dimensional Validity Rate** | Fraction of predicted quantities carrying exact, physically consistent SI unit tags (`mm`, `N`, `Nmm`, `MPa`, `m/s`, `deg`, `Hz`). |
| **Equilibrium & Numerical Accuracy** | Fraction of numerical quantities within relative tolerance (`<= 1%`) **and** satisfying static force/moment equilibrium residuals (`ΣFx = 0`, `ΣFy = 0`, `ΣMz = 0`). |
| **TCVN / ISO Standard Exact Match** | Exact match rate on discrete engineering standard selections (standard shaft diameter series, ISO metric bolt designations, Euler anti-slip & strength checks). |
| **Multi-Turn Repair Convergence** | Pass-rate gain from Turn 1 (`pass@1`) to final turn (`pass@k`) after receiving structured verifier diagnostics. |

---

## Included Seed Benchmark Cases

| Case ID | Domain | Standards / Reference | Key Verification Checks |
| :--- | :--- | :--- | :--- |
| `01_flat_belt_drive` | Flat Belt Transmission | HCMUTE `MEMD230323E` | Belt velocity, tensions (`F0`, `F1`, `F2`, `Fr`), wrap angle, Euler anti-slip & max stress check |
| `02_shaft_3d_macaulay` | 3D Gearbox Intermediate Shaft | HCMUTE `MEMD230323E`, TCVN shaft series | 3D support reactions (`Rx`, `Ry`), 6-station Macaulay moments (`Mx`, `My`, `Tz`, `Mtd`), static equilibrium residuals, Von Mises `d_min`, standard diameter selection |
| `03_eccentric_bolt_group` | Eccentric Shear Bolt Group (4 Bolts) | `ISO 724` / `TCVN 1917` | Centroid, torsional moment, vector shear forces per bolt, critical bolts, required preload, ISO metric bolt designation (`M42`) |

*(Expanded multimodal schematic sets and cross-model Gemini evaluation trajectories will be released iteratively as experiments progress.)*

---

## Quickstart

Requires **Python 3.12+** (no third-party packages required to run the offline deterministic evaluator).

```bash
# 1. Run the evaluator on the included 2-turn sample trajectory
python scripts/run_eval.py --predictions examples/sample_trajectory.json

# 2. Run the unit test suite
python -m unittest discover -s tests -v
```

### Sample Output (`examples/sample_trajectory.json`)

The bundled sample demonstrates a typical multimodal failure mode on Turn 1 (a `N·m` vs `N·mm` unit mistake on `maxMtdNmm`, an inverted support reaction sign on `Rx_A`, and a non-standard bolt selection) followed by deterministic verifier feedback leading to 100% convergence on Turn 2.

---

## Repository Structure

```text
eword-mech-bench/
├── benchmarks/cases/          # Bilingual ground-truth engineering JSON cases
├── examples/                  # Sample multi-turn prediction trajectories
├── schema/                    # JSON Schema (Draft 2020-12) for cases & predictions
├── scripts/run_eval.py        # CLI evaluation runner
├── src/eword_mech_bench/      # Deterministic metric & equilibrium verifier
└── tests/                     # Automated unit tests
```

---

## Roadmap

- [x] Release bilingual JSON schema and 3 verified HCMUTE seed benchmark cases
- [x] Release deterministic unit, equilibrium, standard-table, and multi-turn convergence evaluator
- [ ] Add multimodal schematic SVG/PNG prompts paired with each benchmark case (20+ mechanical design tasks)
- [ ] Run controlled ablations on Gemini models (zero-shot vs. multimodal reasoning vs. multi-turn verifier repair)
- [ ] Publish technical report and open evaluation traces

---

## Author & Attribution

- **Author:** Nguyen Minh Phuc (`22143141@student.hcmute.edu.vn`)
- **Affiliation:** Mechanical Engineering, Ho Chi Minh City University of Technology and Education (HCMUTE)
- **License:** Released under the [MIT License](LICENSE).
