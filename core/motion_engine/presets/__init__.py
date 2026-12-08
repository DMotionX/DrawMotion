"""Modular preset solvers for DrawMotion's Motion Engine."""

from .kinetic_float import solve_kinetic_float
from .pendulum_swing import solve_pendulum_swing
from .registry import PRESET_REGISTRY, resolve_motion_preset
from .spring_snap import solve_spring_snap

__all__ = [
    "PRESET_REGISTRY",
    "resolve_motion_preset",
    "solve_spring_snap",
    "solve_pendulum_swing",
    "solve_kinetic_float",
]
