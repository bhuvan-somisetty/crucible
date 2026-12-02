"""Small statistics helpers. Pass rates on a few dozen tasks are noisy, so every
rate in a report carries a Wilson 95% interval, and reliability across repeated
trials is reported as pass^k (the chance that k independent tries ALL succeed),
estimated without bias from n trials per task as C(c, k) / C(n, k)."""

from __future__ import annotations

from math import comb, sqrt


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def pass_hat_k(results_per_task: list[list[bool]], k: int) -> float | None:
    """Mean over tasks of C(c,k)/C(n,k). Tasks with fewer than k trials are skipped."""
    vals = []
    for trials in results_per_task:
        n, c = len(trials), sum(trials)
        if n >= k:
            vals.append(comb(c, k) / comb(n, k))
    return sum(vals) / len(vals) if vals else None


def fmt_rate(successes: int, n: int) -> str:
    if n == 0:
        return "n/a"
    lo, hi = wilson(successes, n)
    return f"{successes / n:.0%} ({successes}/{n}, CI {lo:.0%}-{hi:.0%})"
