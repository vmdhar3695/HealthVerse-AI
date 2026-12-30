"""Shared formatting helpers."""

from __future__ import annotations


def clamp_float(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))
