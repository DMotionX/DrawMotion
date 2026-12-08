# Copyright (c) 2026 Mohamed Fadl & DrawMotion Team
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Spring & Snap Motion Preset.

Delivers a crisp directional launch coupled with damped harmonic spring overshoot,
subtle dynamic scaling pop, and directional rotational inertia snap into exact target lock.
"""

from typing import Any, Callable, Dict
from PySide6.QtCore import QPointF, QRectF

from ..spring_physics import compute_inertia_tilt, damped_spring_ease


def solve_spring_snap(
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
    """Solves a single frame of the `spring_snap` entrance preset."""
    w = item_rect.width() * item_scale
    h = item_rect.height() * item_scale
    snap_dur = motion_duration * 0.85

    if time_in_item <= snap_dur:
        progress = time_in_item / snap_dur if snap_dur > 0 else 1.0
        progress = max(0.0, min(1.0, progress))

        spring_fn = lambda t: damped_spring_ease(t, stiffness=215.0, damping=13.5, mass=1.0)
        pos_eased = spring_fn(progress)

        start_pos = compute_entry_start_pos(direction, artboard_rect, item_rect, target_pos, item_scale)
        base_x = start_pos.x() + (target_pos.x() - start_pos.x()) * pos_eased
        base_y = start_pos.y() + (target_pos.y() - start_pos.y()) * pos_eased

        # Subtle crisp scale snap: 0.72 -> ~1.06 overshoot -> exact 1.00
        scale_eased = damped_spring_ease(progress, stiffness=260.0, damping=14.0, mass=1.0)
        scale_mult = max(0.1, 0.72 + 0.28 * scale_eased)
        curr_x = base_x + (w * (1.0 - scale_mult) * 0.5)
        curr_y = base_y + (h * (1.0 - scale_mult) * 0.5)

        opacity = min(1.0, max(0.0, progress * 3.0))
        rot_offset = compute_inertia_tilt(progress, spring_fn, direction, max_tilt_deg=7.0)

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
        "sfx_hint": "pop" if time_in_item <= snap_dur + 0.05 else None,
    }
