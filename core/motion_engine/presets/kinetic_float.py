# Copyright (c) 2026 Mohamed Fadl & DrawMotion Team
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Kinetic Soft Float Motion Preset.

Silky presentation float ideal for icons, UI callouts, and subheadings: fades
in smoothly over a soft directional drift with gentle vertical buoyancy and
minimal rotational feathering before resting at exact target coordinates.
"""

import math
from typing import Any, Callable, Dict
from PySide6.QtCore import QPointF, QRectF

from ..spring_physics import compute_inertia_tilt
from ._helpers import direction_unit_vector


def solve_kinetic_float(
    time_in_item: float,
    motion_duration: float,
    direction: str,
    easing: str,
    target_pos: QPointF,
    item_rect: QRectF,
    item_scale: float,
    artboard_rect: QRectF,
    compute_entry_start_pos: Callable[[str, QRectF, QRectF, QPointF, float], QPointF],
) -> Dict[str, Any]:
    """Solves a single frame of the `kinetic_float` entrance preset."""
    w = item_rect.width() * item_scale
    h = item_rect.height() * item_scale
    float_dur = motion_duration * 0.88

    if time_in_item <= float_dur:
        progress = time_in_item / float_dur if float_dur > 0 else 1.0
        progress = max(0.0, min(1.0, progress))

        ease_cubic_out = lambda u: 1.0 - (1.0 - max(0.0, min(1.0, u))) ** 3
        eased = ease_cubic_out(progress)

        ux, uy = direction_unit_vector(direction, fallback=(0.0, 1.0))
        drift_dist = min(190.0, max(110.0, max(w, h) * 0.45))
        start_x = target_pos.x() + ux * drift_dist
        start_y = target_pos.y() + uy * drift_dist

        # Gentle vertical buoyancy wave tapering cleanly to 0 at both endpoints
        buoyancy_y = -12.0 * math.sin(math.pi * progress) * (1.0 - progress)

        base_x = start_x + (target_pos.x() - start_x) * eased
        base_y = start_y + (target_pos.y() - start_y) * eased + buoyancy_y

        scale_mult = 0.90 + 0.10 * eased
        curr_x = base_x + (w * (1.0 - scale_mult) * 0.5)
        curr_y = base_y + (h * (1.0 - scale_mult) * 0.5)

        opacity = min(1.0, max(0.0, progress * 1.85))
        rot_offset = compute_inertia_tilt(progress, ease_cubic_out, direction, max_tilt_deg=2.5)

        return {
            "item_pos": QPointF(curr_x, curr_y),
            "item_scale_mult": scale_mult,
            "item_opacity": opacity,
            "item_rotation_offset": rot_offset,
            "hand_visible": False,
            "hand_pos": target_pos,
            "hand_scale": 1.0,
            "sfx_hint": "whoosh" if progress < 0.15 else None,
        }

    return {
        "item_pos": target_pos,
        "item_scale_mult": 1.0,
        "item_opacity": 1.0,
        "item_rotation_offset": 0.0,
        "hand_visible": False,
        "hand_pos": target_pos,
        "hand_scale": 1.0,
        "sfx_hint": None,
    }
