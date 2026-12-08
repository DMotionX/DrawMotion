import math
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QGraphicsScene

from components.write_to_image.hand_dynamics import WristTiltController
from components.write_to_image.hand_manager import WritingHandItem
from core.settings_manager import SettingsManager


def test_wrist_tilt_bounds_smoothness_and_reset():
    ctrl = WristTiltController()

    # Initial frame returns 0.0
    a0 = ctrl.update(QPointF(100.0, 200.0), enabled=True)
    assert a0 == 0.0

    angles = [a0]
    # Simulate rightward diagonal writing stroke across multiple frames
    for i in range(1, 30):
        pos = QPointF(100.0 + i * 18.0, 200.0 - i * 4.0)
        ang = ctrl.update(pos, hand_type="right", enabled=True)
        angles.append(ang)
        assert abs(ang) <= WristTiltController.MAX_TILT_DEG + 1e-6

    # Smooth EMA + slew limiter guarantees gradual transitions without wild snaps
    max_step = max(abs(angles[i] - angles[i - 1]) for i in range(1, len(angles)))
    assert max_step <= WristTiltController.MAX_STEP_DEG + 1e-6
    assert abs(angles[-1]) > 1.0  # Measurable realistic tilt developed

    # Disabled feature flag immediately returns 0.0
    assert ctrl.update(QPointF(800.0, 150.0), enabled=False) == 0.0

    # Explicit reset restores 0.0 cleanly
    ctrl.update(QPointF(100.0, 100.0), enabled=True)
    ctrl.update(QPointF(160.0, 90.0), enabled=True)
    assert ctrl.reset() == 0.0
    assert ctrl.current_angle == 0.0


def test_writing_hand_item_applies_wrist_tilt_and_keeps_tip_anchored(qapp):
    sm = SettingsManager()
    orig_dyn = sm.get("writing_hand_dynamics", True)
    orig_style = sm.get("writing_hand_style", "default")
    try:
        sm.set("writing_hand_dynamics", True)
        sm.set("writing_hand_style", "default")

        scene = QGraphicsScene()
        hand = WritingHandItem(scene=scene)
        # Rotation pivot at local (0, 0) guarantees zero pen-tip drift regardless of angle
        assert hand.transformOriginPoint() == QPointF(0.0, 0.0)

        for i in range(12):
            tip = QPointF(200.0 + i * 16.0, 300.0 + i * 3.0)
            hand.update_position(tip, is_writing=True)
            assert hand.isVisible()
            # Pen tip mapped to scene stays pinned strictly on target tip position
            mapped_tip = hand.mapToScene(QPointF(0.0, 0.0))
            assert math.hypot(mapped_tip.x() - tip.x(), mapped_tip.y() - tip.y()) < 1e-5

        assert abs(hand.rotation()) > 0.2
        assert abs(hand.rotation()) <= 5.5 + 1e-6

        # Hiding/stopping immediately restores rotation back to exact 0.0
        hand.hide()
        assert not hand.isVisible()
        assert hand.rotation() == 0.0

        # When setting flag off, rotation remains strictly 0.0 during writing
        sm.set("writing_hand_dynamics", False)
        for i in range(5):
            hand.update_position(QPointF(300.0 + i * 20.0, 250.0), is_writing=True)
            assert hand.rotation() == 0.0
    finally:
        sm.set("writing_hand_dynamics", orig_dyn)
        sm.set("writing_hand_style", orig_style)
