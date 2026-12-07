"""Damped harmonic spring and inertia physics package for DrawMotion's Motion Engine."""

from .harmonic_spring import damped_spring_ease
from .inertia_tilt import compute_inertia_tilt
from .retreat_vector import compute_hand_retreat_offset

__all__ = [
    "damped_spring_ease",
    "compute_inertia_tilt",
    "compute_hand_retreat_offset",
]
