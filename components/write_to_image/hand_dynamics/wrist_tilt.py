"""
Ergonomic Wrist Tilt Controller for WritingHandItem.
Computes smooth, low-pass damped wrist inclination angles bounded strictly within
safe limits [-5.5, +5.5] degrees around the calibrated pen tip origin (0, 0).
"""

import math
from typing import Any, Optional
from PySide6.QtCore import QPointF


class WristTiltController:
    """
    Smooth damped wrist inclination solver:
    - Uses hyperbolic tangent velocity mapping to suppress 1px staircase noise.
    - Applies Exponential Moving Average (EMA) + slew-rate clamping for 60 FPS fluidity.
    - Guarantees immediate zero-angle reset on hide/stop/item transitions.
    """

    MAX_TILT_DEG = 5.5
    EMA_ALPHA = 0.22
    MAX_STEP_DEG = 1.2
    JUMP_RESET_DIST = 140.0

    def __init__(self):
        self._prev_pos: Optional[QPointF] = None
        self._prev_item: Optional[Any] = None
        self._smoothed_angle: float = 0.0

    @property
    def current_angle(self) -> float:
        return self._smoothed_angle

    def reset(self) -> float:
        """Clears state and returns neutral 0.0 degree angle."""
        self._prev_pos = None
        self._prev_item = None
        self._smoothed_angle = 0.0
        return 0.0

    def update(
        self,
        scene_tip_pos: QPointF,
        item: Any = None,
        hand_type: str = "right",
        is_writing: bool = True,
        enabled: Optional[bool] = None,
    ) -> float:
        """
        Updates and returns the damped wrist tilt rotation angle in degrees.
        """
        if enabled is None:
            try:
                from core.settings_manager import SettingsManager
                enabled = bool(SettingsManager().get("writing_hand_dynamics", True))
            except Exception:
                enabled = True

        if not enabled or not is_writing:
            return self.reset()

        if self._prev_pos is None or (item is not None and self._prev_item is not None and item is not self._prev_item):
            self._prev_pos = QPointF(scene_tip_pos)
            self._prev_item = item
            self._smoothed_angle = 0.0
            return 0.0

        dx = float(scene_tip_pos.x() - self._prev_pos.x())
        dy = float(scene_tip_pos.y() - self._prev_pos.y())
        dist = math.hypot(dx, dy)

        self._prev_pos = QPointF(scene_tip_pos)
        if item is not None:
            self._prev_item = item

        # Large seeks or line-to-line jumps gently relax tilt rather than snapping wildly
        if dist > self.JUMP_RESET_DIST:
            self._smoothed_angle *= 0.35
            return self._smoothed_angle

        if dist < 0.35:
            # Relax smoothly toward neutral 0 during subtle holds without freezing
            target_angle = 0.0
        else:
            # Ergonomic wrist roll: right hand leans slightly differently from left hand
            sign = -1.0 if str(hand_type).lower() == "left" else 1.0
            impulse = (dx * 0.055 - dy * 0.045) * sign
            target_angle = self.MAX_TILT_DEG * math.tanh(impulse)

        # Low-pass EMA + slew-rate limiter eliminates all micro-jitter
        ema_next = (1.0 - self.EMA_ALPHA) * self._smoothed_angle + self.EMA_ALPHA * target_angle
        delta = ema_next - self._smoothed_angle
        if delta > self.MAX_STEP_DEG:
            delta = self.MAX_STEP_DEG
        elif delta < -self.MAX_STEP_DEG:
            delta = -self.MAX_STEP_DEG

        self._smoothed_angle = max(-self.MAX_TILT_DEG, min(self.MAX_TILT_DEG, self._smoothed_angle + delta))
        return self._smoothed_angle
