# Copyright (c) 2026 Mohamed Fadl & DrawMotion Team
# SPDX-License-Identifier: GPL-3.0-or-later
"""Registry for modular Motion Graphics presets."""

from typing import Callable, Dict, Optional

from .kinetic_float import solve_kinetic_float
from .pendulum_swing import solve_pendulum_swing
from .spring_snap import solve_spring_snap


PRESET_REGISTRY: Dict[str, Callable] = {
    "spring_snap": solve_spring_snap,
    "pendulum_swing": solve_pendulum_swing,
    "kinetic_float": solve_kinetic_float,
}

_PRESET_ALIASES: Dict[str, str] = {
    "spring_snap": "spring_snap",
    "spring & snap": "spring_snap",
    "spring-snap": "spring_snap",
    "spring_&_snap": "spring_snap",
    "snap": "spring_snap",
    "pendulum_swing": "pendulum_swing",
    "pendulum swing": "pendulum_swing",
    "pendulum-swing": "pendulum_swing",
    "pendulum": "pendulum_swing",
    "kinetic_float": "kinetic_float",
    "kinetic soft float": "kinetic_float",
    "kinetic_soft_float": "kinetic_float",
    "soft_float": "kinetic_float",
}


def resolve_motion_preset(motion_style: Optional[str]) -> Optional[Callable]:
    """
    Resolves a style string to a modular preset solver if registered.
    Returns None for built-in legacy MotionSolver styles.
    """
    norm = (motion_style or "").lower().strip().replace(" ", "_")
    if norm in PRESET_REGISTRY:
        return PRESET_REGISTRY[norm]
    raw_lower = (motion_style or "").lower().strip()
    canonical = _PRESET_ALIASES.get(raw_lower) or _PRESET_ALIASES.get(norm)
    if canonical:
        return PRESET_REGISTRY.get(canonical)
    return None
