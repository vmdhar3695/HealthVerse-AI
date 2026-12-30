"""Resource optimization sweep for doctor allocation under Priority Triage SLA targets."""

from __future__ import annotations

from ml.hospital.queue_simulation import run_queue_simulation


def optimize_doctor_allocation(
    arrivals: int,
    service: int,
    emergency_share: float = 0.15,
    target_emerg_wait_min: float = 5.0,
    target_p95_wait_min: float = 25.0,
    max_doctors: int = 12,
) -> dict:
    sweep = []
    recommended_doctors = None
    for c in range(1, max_doctors + 1):
        rho = (arrivals / 60.0) / (c * (1.0 / service))
        prio = run_queue_simulation(arrivals, c, service, emergency_share, prioritized=True)
        fifo = run_queue_simulation(arrivals, c, service, emergency_share, prioritized=False)
        emerg_ok = (prio["emergency_mean_wait_minutes"] or 0.0) <= target_emerg_wait_min
        p95_ok = prio["p95_wait_minutes"] <= target_p95_wait_min
        feasible = rho < 1.0 and emerg_ok and p95_ok
        if feasible and recommended_doctors is None:
            recommended_doctors = c
        sweep.append(
            {
                "doctors": c,
                "utilization_rho": round(rho, 3),
                "fifo_mean_wait": fifo["mean_wait_minutes"],
                "priority_mean_wait": prio["mean_wait_minutes"],
                "priority_emerg_wait": prio["emergency_mean_wait_minutes"],
                "priority_p95_wait": prio["p95_wait_minutes"],
                "meets_sla": feasible,
            }
        )
    return {
        "recommended_doctors": recommended_doctors,
        "targets": {
            "emergency_mean_wait_max_min": target_emerg_wait_min,
            "p95_wait_max_min": target_p95_wait_min,
        },
        "sweep": sweep,
        "assumption": "Exponential arrival/service SimPy staffing sweep; emergency acuity must be staff-assigned.",
    }
