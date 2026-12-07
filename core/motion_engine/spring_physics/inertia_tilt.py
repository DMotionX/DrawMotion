# Copyright (c) 2026 Mohamed Fadl & DrawMotion Team
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Inertia Tilt Solver for Motion Graphics Elements.

Computes bounded rotational lean (`item_rotation_offset` in degrees) proportional
to travel speed and entry direction, smoothly tapering to strict 0.0 degrees at
both t <= 0.0 and t >= 1.0 to guarantee zero final rotational drift.
"""

import math
from typing import Callable


def _direction_tilt_sign(direction: str) -> float:
    d = (direction or "left").lower().replace("-", "_")
    if "right" in d:
        return -1.0
    if "left" in d:
        return 1.0
    if "top" in d:
        return 0.45
    if "bottom" in d:
        return -0.45
    return 1.0


def compute_inertia_tilt(
    progress: float,
    easing_fn: Callable[[float], float],
    direction: str = "left",
    max_tilt_deg: float = 5.5,
) -> float:
    """
    Computes instantaneous rotational inertia offset in degrees.

    Args:
        progress: Normalized active travel phase [0.0 .. 1.0].
        easing_fn: Easing callable used for the translation curve.
        direction: Entry direction identifier (8-way cardinal/diagonal).
        max_tilt_deg: Maximum allowed magnitude in degrees.

    Returns:
        Rotation offset in degrees, guaranteed 0.0 outside (0.0, 1.0).
    """
    try:
        p = float(progress)
        cap = max(0.0, float(max_tilt_deg))
    except (TypeError, ValueError):
        return 0.0

    if not math.isfinite(p) or not math.isfinite(cap) or p <= 0.0 or p >= 1.0 or cap <= 0.0:
        return 0.0

    eps = 0.02
    p0 = max(0.0, p - eps)
    p1 = min(1.0, p + eps)
    dt = max(1e-5, p1 - p0)

    try:
        v0 = float(easing_fn(p0))
        v1 = float(easing_fn(p1))
    except Exception:
        return 0.0

    raw_vel = (v1 - v0) / dt
    if not math.isfinite(raw_vel):
        return 0.0

    # Smooth zero-endpoint window guarantees exact 0.0 at arrival even with overshoot easings
    window = math.sin(math.pi * p) ** 0.85
    # Compress extreme peak velocities cleanly via tanh
    normalized = math.tanh(raw_vel * 0.55) * window
    angle = normalized * cap * _direction_tilt_sign(direction)
    return max(-cap, min(cap, angle))
