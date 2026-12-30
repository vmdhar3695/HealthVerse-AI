"""SimPy discrete-event queue simulation (FIFO vs staff-assigned Priority Triage)."""

from __future__ import annotations

import random
import statistics

import simpy


def run_queue_simulation(
    arrivals: int,
    doctors: int,
    service: int,
    emergency_share: float = 0.15,
    prioritized: bool = False,
    n_patients: int = 200,
) -> dict:
    rng = random.Random(42)
    env = simpy.Environment()
    resource = simpy.PriorityResource(env, capacity=doctors) if prioritized else simpy.Resource(env, capacity=doctors)
    all_waits: list[float] = []
    emerg_waits: list[float] = []
    routine_waits: list[float] = []

    def visit(is_emerg: bool):
        start = env.now
        req = resource.request(priority=0 if is_emerg else 1) if prioritized else resource.request()
        with req:
            yield req
            wait = env.now - start
            all_waits.append(wait)
            (emerg_waits if is_emerg else routine_waits).append(wait)
            yield env.timeout(rng.expovariate(1 / service))

    def arrivals_gen():
        for _ in range(n_patients):
            yield env.timeout(rng.expovariate(arrivals / 60))
            env.process(visit(rng.random() < emergency_share))

    env.process(arrivals_gen())
    env.run()
    sorted_w = sorted(all_waits)
    p95 = sorted_w[min(len(sorted_w) - 1, int(0.95 * len(sorted_w)))] if sorted_w else 0.0
    return {
        "mean_wait_minutes": round(statistics.mean(all_waits), 2),
        "p95_wait_minutes": round(float(p95), 2),
        "emergency_mean_wait_minutes": round(statistics.mean(emerg_waits), 2) if emerg_waits else None,
        "routine_mean_wait_minutes": round(statistics.mean(routine_waits), 2) if routine_waits else None,
        "patients": len(all_waits),
    }
