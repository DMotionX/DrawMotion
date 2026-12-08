# Copyright (c) 2026 Mohamed Fadl & DrawMotion Team
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Pendulum Swing Motion Preset.

Ideal for badges, hanging headlines, cards, and callout graphics: glides in from
the configured direction and performs a graceful damped pendulum oscillation
before locking cleanly at 0.0 degrees.
"""

import math
from typing import Any, Callable, Dict
from PySide6.QtCore import QPointF, QRectF

from ..spring_physics import damped_spring_ease
from ._helpers import direction_unit_vector


def solve_pendulum_swing(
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
    """Solves a single frame of the `pendulum_swing` entrance preset."""
    w = item_rect.width() * item_scale
    h = item_rect.height() * item_scale
    swing_dur = motion_duration * 0.88

    if time_in_item <= swing_dur:
        progress = time_in_item / swing_dur if swing_dur > 0 else 1.0
        progress = max(0.0, min(1.0, progress))

        ux, uy = direction_unit_vector(direction, fallback=(-1.0, 0.0))
        # Controlled local travel envelope keeps the swinging graphic inside focal view
        travel_dist = min(280.0, max(150.0, max(w, h) * 0.65))
        start_x = target_pos.x() + ux * travel_dist
        start_y = target_pos.y() + uy * travel_dist - 40.0

        pos_eased = damped_spring_ease(progress, stiffness=145.0, damping=14.0, mass=1.0)
        base_x = start_x + (target_pos.x() - start_x) * pos_eased
        base_y = start_y + (target_pos.y() - start_y) * pos_eased

        scale_mult = 0.86 + 0.14 * (1.0 - (1.0 - progress) ** 3)
        curr_x = base_x + (w * (1.0 - scale_mult) * 0.5)
        curr_y = base_y + (h * (1.0 - scale_mult) * 0.5)

        polarity = 1.0 if ux <= 0.0 else -1.0
        envelope = math.exp(-3.6 * progress) * (1.0 - progress ** 3)
        rot_offset = polarity * 20.0 * envelope * math.cos(2.5 * math.pi * progress)

        opacity = min(1.0, max(0.0, progress * 2.8))

        return {
            "item_pos": QPointF(curr_x, curr_y),
            "item_scale_mult": scale_mult,
            "item_opacity": opacity,
            "item_rotation_offset": rot_offset,
            "hand_visible": False,
            "hand_pos": target_pos,
            "hand_scale": 1.0,
            "sfx_hint": "whoosh" if progress < 0.2 else None,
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
