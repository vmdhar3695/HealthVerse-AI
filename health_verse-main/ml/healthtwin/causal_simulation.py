"""HealthTwin What-If & Causal Research Simulation Engine (DoWhy + Synthetic Cohort Validation)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ml.common.paths import ARTIFACTS_DIR


def run_synthetic_causal_validation(seed: int = 42, n: int = 2500) -> dict:
    """Validate DoWhy backdoor ATE recovery against a known-effect synthetic intervention cohort."""
    from dowhy import CausalModel

    rng = np.random.default_rng(seed)
    age = np.clip(rng.normal(45, 12, n), 18, 85)
    bmi_base = np.clip(rng.normal(27, 4.5, n) + 0.05 * (age - 45), 17, 48)
    propensity = 1.0 / (1.0 + np.exp(-(-0.04 * (age - 45) - 0.08 * (bmi_base - 27))))
    treatment = rng.binomial(1, propensity, n)

    eps_bmi = rng.normal(0, 0.7, n)
    eps_sbp = rng.normal(0, 6.0, n)
    u_prob = rng.uniform(0, 1, n)

    def _outcome(t_val: np.ndarray | int) -> tuple[np.ndarray, np.ndarray]:
        bmi_post = bmi_base - 1.8 * t_val + 0.01 * (age - 45) + eps_bmi
        sbp_post = 120 + 0.4 * (age - 45) + 1.2 * (bmi_post - 25) - 3.5 * t_val + eps_sbp
        logit = -3.4 + 0.045 * (age - 45) + 0.16 * (bmi_post - 25) + 0.02 * (sbp_post - 120) - 0.55 * t_val
        p_y = 1.0 / (1.0 + np.exp(-logit))
        return p_y, (u_prob < p_y).astype(float)

    p1, y1 = _outcome(1)
    p0, y0 = _outcome(0)
    true_ate_prob = float(np.mean(p1 - p0))
    true_ate_binary = float(np.mean(y1 - y0))

    _, y_obs = _outcome(treatment)
    df = pd.DataFrame({"age": age, "bmi_base": bmi_base, "treatment": treatment, "outcome": y_obs})
    naive_diff = float(df.loc[df["treatment"] == 1, "outcome"].mean() - df.loc[df["treatment"] == 0, "outcome"].mean())

    graph = """
    digraph {
      age -> bmi_base;
      age -> treatment;
      age -> outcome;
      bmi_base -> treatment;
      bmi_base -> outcome;
      treatment -> outcome;
    }
    """
    model = CausalModel(data=df, treatment="treatment", outcome="outcome", graph=graph)
    estimand = model.identify_effect(proceed_when_unidentifiable=True)
    estimate = model.estimate_effect(estimand, method_name="backdoor.propensity_score_weighting")
    est_ate = float(estimate.value)

    refute_placebo = model.refute_estimate(
        estimand, estimate, method_name="placebo_treatment_refuter", placebo_type="permute", num_simulations=20
    )
    refute_random = model.refute_estimate(
        estimand, estimate, method_name="random_common_cause", num_simulations=20
    )

    report = {
        "cohort_size": n,
        "true_ate_risk_diff": round(true_ate_prob, 4),
        "true_ate_empirical": round(true_ate_binary, 4),
        "naive_unadjusted_diff": round(naive_diff, 4),
        "dowhy_ipw_ate": round(est_ate, 4),
        "abs_recovery_error": round(abs(est_ate - true_ate_prob), 4),
        "naive_abs_error": round(abs(naive_diff - true_ate_prob), 4),
        "placebo_refutation_new_effect": round(float(refute_placebo.new_effect), 4),
        "random_common_cause_new_effect": round(float(refute_random.new_effect), 4),
        "assumptions": [
            "No unmeasured confounding given {age, bmi_base} (synthetic DGP)",
            "Positivity: 0 < P(T=1|X) < 1",
            "Valid only for synthetic recovery verification; NOT real-world clinical causal effect",
        ],
    }
    (ARTIFACTS_DIR / "causal_validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Saved causal_validation.json")
    return report


def estimate_lifestyle_causal_adjustment(
    base_risk: float,
    delta_bmi: float,
    delta_sbp: float,
    smoking_change: float,
) -> dict:
    """Assumption-explicit causal sensitivity estimate for interactive exploration."""
    p_clip = np.clip(base_risk, 1e-4, 1 - 1e-4)
    logit_base = np.log(p_clip / (1.0 - p_clip))
    delta_logit = 0.085 * delta_bmi + 0.012 * delta_sbp + 0.25 * smoking_change
    adj_prob = float(1.0 / (1.0 + np.exp(-(logit_base + delta_logit))))
    ci_half = min(0.15, 0.015 + 0.008 * (abs(delta_bmi) + abs(delta_sbp) / 10.0 + abs(smoking_change)))
    return {
        "estimated_probability": round(adj_prob, 4),
        "ate_risk_difference": round(adj_prob - base_risk, 4),
        "uncertainty_interval": [
            round(max(0.0, adj_prob - ci_half), 4),
            round(min(1.0, adj_prob + ci_half), 4),
        ],
        "assumptions": [
            "Assumes lifestyle modification shifts BMI/SBP without unmeasured confounding",
            "Calibrated for synthetic research demonstration; not clinical treatment guidance",
        ],
    }


if __name__ == "__main__":
    run_synthetic_causal_validation()
