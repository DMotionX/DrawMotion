# Copyright (c) 2026 Mohamed Fadl & DrawMotion Team
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Directional Hand Retreat Vector Solver for Motion Graphics.

Computes exit trajectories for placement/pushing hands based on the entry
direction and interaction mode ("drag" or "push"), preventing hands from wiping
awkwardly back across newly placed artwork.
"""

import math
from typing import Tuple


_RETREAT_AXES = {
    "drag": {
        "left": (-0.70, 0.75),
        "right": (0.80, 0.70),
        "top": (0.45, -0.90),
        "bottom": (0.35, 0.95),
        "top_left": (-0.75, -0.75),
        "top_right": (0.75, -0.75),
        "bottom_left": (-0.80, 0.80),
        "bottom_right": (0.80, 0.80),
    },
    "push": {
        "left": (-0.90, 0.48),
        "right": (0.90, 0.48),
        "top": (0.32, -0.95),
        "bottom": (0.30, 0.95),
        "top_left": (-0.80, -0.65),
        "top_right": (0.80, -0.65),
        "bottom_left": (-0.80, 0.70),
        "bottom_right": (0.80, 0.70),
    },
}


def _normalize_dir_key(direction: str) -> str:
    d = (direction or "left").lower().replace("-", "_").replace(" ", "_")
    for key in ("top_left", "top_right", "bottom_left", "bottom_right", "right", "top", "bottom", "left"):
        if key in d:
            return key
    return "left"


def compute_hand_retreat_offset(
    direction: str,
    progress: float,
    mode: str = "drag",
    distance: float = 760.0,
) -> Tuple[float, float]:
    """
    Calculates (dx, dy) retreat displacement from the hand's release point.

    Args:
        direction: Entry direction identifier.
        progress: Normalized retreat progress in [0.0 .. 1.0].
        mode: Hand interaction mode ("drag" or "push").
        distance: Total scene-pixel retreat distance at progress == 1.0.

    Returns:
        (dx, dy) displacement tuple in scene pixels.
    """
    try:
        t = float(progress)
        dist = max(0.0, float(distance))
    except (TypeError, ValueError):
        return 0.0, 0.0

    if not math.isfinite(t) or not math.isfinite(dist) or t <= 0.0:
        return 0.0, 0.0

    t = min(1.0, t)
    eased = t * t

    mode_key = "push" if "push" in (mode or "").lower() else "drag"
    dir_key = _normalize_dir_key(direction)
    ux, uy = _RETREAT_AXES[mode_key].get(dir_key, (-0.70, 0.75))

    mag = math.hypot(ux, uy)
    if mag > 1e-6:
        ux /= mag
        uy /= mag

    return ux * dist * eased, uy * dist * eased
