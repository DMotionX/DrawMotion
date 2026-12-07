"""
Airborne Pen Lift Controller for WritingHandItem.
Simulates subtle vertical pen elevation and perspective scale lift when the
writing hand hops across word spaces, line breaks, or detached dots/diacritics.
"""

import math
from typing import Any, Optional, Tuple
from PySide6.QtCore import QPointF


class AirborneLiftController:
    """
    Ergonomic Pen-Lift Physics Model:
    - Keeps exact 0.0px Y-offset and 1.0x scale during continuous ink contact.
    - Detects inter-word/dot airborne leaps in scene space and produces a smooth,
      brief upward arc (-Y lift up to 10px, scale boost up to +3.5%) before
      touching down cleanly back to exact paper contact.
    - Preserves legacy `item=None` zero-drift positioning invariants.
    """

    JUMP_MIN_PX = 24.0
    JUMP_MAX_PX = 600.0
    MAX_LIFT_PX = 10.0
    MAX_SCALE_BOOST = 0.035
    TOUCHDOWN_DECAY = 0.30

    def __init__(self):
        self._prev_pos: Optional[QPointF] = None
        self._prev_item: Optional[Any] = None
        self._lift_strength: float = 0.0

    @property
    def lift_strength(self) -> float:
        return self._lift_strength

    def reset(self) -> Tuple[float, float]:
        """Resets lift state to exact paper-contact neutral (0.0, 1.0)."""
        self._prev_pos = None
        self._prev_item = None
        self._lift_strength = 0.0
        return 0.0, 1.0

    def update(
        self,
        scene_tip_pos: QPointF,
        item: Any = None,
        is_writing: bool = True,
        enabled: Optional[bool] = None,
    ) -> Tuple[float, float]:
        """
        Computes `(lift_y_offset, scale_multiplier)` for the current frame.
        Returns `(0.0, 1.0)` when on paper, disabled, or when `item is None`.
        """
        if enabled is None:
            try:
                from core.settings_manager import SettingsManager
                enabled = bool(SettingsManager().get("writing_hand_dynamics", True))
            except Exception:
                enabled = True

        if not enabled or not is_writing or item is None:
            return self.reset()

        if self._prev_pos is None or (self._prev_item is not None and item is not self._prev_item):
            self._prev_pos = QPointF(scene_tip_pos)
            self._prev_item = item
            self._lift_strength = 0.0
            return 0.0, 1.0

        dist = math.hypot(
            float(scene_tip_pos.x() - self._prev_pos.x()),
            float(scene_tip_pos.y() - self._prev_pos.y()),
        )
        self._prev_pos = QPointF(scene_tip_pos)
        self._prev_item = item

        if dist > self.JUMP_MAX_PX:
            # Large timeline seek: do not pop artificially
            self._lift_strength = 0.0
            return 0.0, 1.0

        if dist >= self.JUMP_MIN_PX:
            # Trigger smooth upward lift arc proportional to hop distance
            impulse = min(1.0, max(0.35, (dist - self.JUMP_MIN_PX) / 48.0 + 0.35))
            self._lift_strength = max(self._lift_strength, impulse)
        else:
            # Soft landing back onto exact paper contact
            self._lift_strength = max(0.0, self._lift_strength - self.TOUCHDOWN_DECAY)

        lift_y = -self.MAX_LIFT_PX * self._lift_strength
        scale_mult = 1.0 + self.MAX_SCALE_BOOST * self._lift_strength
        return lift_y, scale_mult
