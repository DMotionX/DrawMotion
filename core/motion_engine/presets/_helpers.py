# Copyright (c) 2026 Mohamed Fadl & DrawMotion Team
# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared math utilities for modular motion presets."""

import math
from typing import Tuple


def direction_unit_vector(direction: str, fallback: Tuple[float, float] = (-1.0, 0.0)) -> Tuple[float, float]:
    """Returns normalized (dx, dy) pointing toward the configured entry side."""
    d = (direction or "").lower().replace("-", "_").replace(" ", "_")
    dx = -1.0 if "left" in d else (1.0 if "right" in d else 0.0)
    dy = -1.0 if "top" in d else (1.0 if "bottom" in d else 0.0)
    mag = math.hypot(dx, dy)
    if mag > 1e-6:
        return dx / mag, dy / mag
    return fallback
