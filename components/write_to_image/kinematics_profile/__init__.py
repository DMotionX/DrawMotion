"""
Kinematics Profile Package for DrawMotion Text Handwriting Engine.
Provides isolated algorithm resolution and profile synchronization without
risking regressions in existing text rendering or animation loops.
"""

from .resolver import resolve_writing_algorithm, sync_writing_algorithm, DEFAULT_WRITING_ALGORITHM
from .pause_scaler import (
    detect_strokes,
    compute_chord_curvature,
    lognormal_asymmetric_envelope,
    apply_proportional_pauses,
)
from .stroke_orchestrator import (
    compute_word_ids_from_sorted_chars,
    orchestrate_writing_profile,
)

__all__ = [
    "resolve_writing_algorithm",
    "sync_writing_algorithm",
    "DEFAULT_WRITING_ALGORITHM",
    "detect_strokes",
    "compute_chord_curvature",
    "lognormal_asymmetric_envelope",
    "apply_proportional_pauses",
    "compute_word_ids_from_sorted_chars",
    "orchestrate_writing_profile",
]
