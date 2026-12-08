# Copyright (c) 2026 Mohamed Fadl & DrawMotion Team
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Analytical Damped Harmonic Oscillator Easing Curve.

Solves m * x'' + c * x' + k * x = 0 analytically for underdamped, critically
damped, and overdamped regimes with exact [0.0, 1.0] endpoint normalization to
guarantee zero residual drift at animation completion.
"""

import math


def _raw_spring_response(t: float, stiffness: float, damping: float, mass: float) -> float:
    omega_0 = math.sqrt(stiffness / mass)
    zeta = damping / (2.0 * math.sqrt(stiffness * mass))

    if zeta < 1.0 - 1e-6:
        root = math.sqrt(1.0 - zeta * zeta)
        omega_d = omega_0 * root
        decay = math.exp(-zeta * omega_0 * t)
        return 1.0 - decay * (math.cos(omega_d * t) + (zeta / root) * math.sin(omega_d * t))

    if zeta <= 1.0 + 1e-6:
        decay = math.exp(-omega_0 * t)
        return 1.0 - decay * (1.0 + omega_0 * t)

    gamma = omega_0 * math.sqrt(zeta * zeta - 1.0)
    r1 = -zeta * omega_0 + gamma
    r2 = -zeta * omega_0 - gamma
    denom = r1 - r2
    if abs(denom) < 1e-9:
        decay = math.exp(-omega_0 * t)
        return 1.0 - decay * (1.0 + omega_0 * t)
    return 1.0 - (r1 * math.exp(r2 * t) - r2 * math.exp(r1 * t)) / denom


def damped_spring_ease(
    t: float,
    stiffness: float = 180.0,
    damping: float = 14.0,
    mass: float = 1.0,
) -> float:
    """
    Evaluates an exact normalized damped harmonic spring curve over t in [0.0, 1.0].

    Args:
        t: Normalized animation progress [0.0 .. 1.0].
        stiffness: Spring constant k (> 0). Default 180.0 yields crisp organic bounce.
        damping: Damping coefficient c (> 0). Default 14.0 yields subtle ~14% overshoot.
        mass: Oscillator mass m (> 0). Default 1.0.

    Returns:
        Progress multiplier guaranteed to be exact 0.0 at t <= 0.0 and 1.0 at t >= 1.0.
    """
    try:
        t_val = float(t)
    except (TypeError, ValueError):
        return 0.0

    if not math.isfinite(t_val):
        return 1.0 if t_val > 0 else 0.0

    if t_val <= 0.0:
        return 0.0
    if t_val >= 1.0:
        return 1.0

    try:
        k = float(stiffness)
        c = float(damping)
        m = float(mass)
    except (TypeError, ValueError):
        k, c, m = 180.0, 14.0, 1.0

    k = 180.0 if not math.isfinite(k) else max(1.0, min(k, 5000.0))
    c = 14.0 if not math.isfinite(c) else max(0.1, min(c, 500.0))
    m = 1.0 if not math.isfinite(m) else max(0.05, min(m, 100.0))

    raw_val = _raw_spring_response(t_val, k, c, m)
    end_val = _raw_spring_response(1.0, k, c, m)
    if abs(end_val) < 1e-9:
        return t_val
    return raw_val / end_val
