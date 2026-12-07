from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QGraphicsScene

from components.write_to_image.hand_dynamics import AirborneLiftController
from components.write_to_image.hand_manager import WritingHandItem
from components.write_to_image.models import WriteToImageModel
from components.write_to_image.graphics_item import WriteToImageGraphicsItem
from core.settings_manager import SettingsManager


def test_airborne_lift_triggers_on_jumps_and_lands_smoothly():
    ctrl = AirborneLiftController()
    dummy_item = object()

    # Initial frame is anchored strictly on paper
    lift0, scale0 = ctrl.update(QPointF(100.0, 200.0), item=dummy_item, is_writing=True, enabled=True)
    assert lift0 == 0.0
    assert scale0 == 1.0

    # Small continuous writing step stays on paper
    lift1, scale1 = ctrl.update(QPointF(106.0, 201.0), item=dummy_item, is_writing=True, enabled=True)
    assert lift1 == 0.0
    assert scale1 == 1.0

    # Airborne hop across a space / diacritic (dx = 45px >= 16px) elevates pen cleanly
    lift_jump, scale_jump = ctrl.update(QPointF(151.0, 201.0), item=dummy_item, is_writing=True, enabled=True)
    assert -AirborneLiftController.MAX_LIFT_PX <= lift_jump < -2.0
    assert 1.0 < scale_jump <= 1.0 + AirborneLiftController.MAX_SCALE_BOOST + 1e-6

    # Subsequent continuous steps touch smoothly back down to paper contact
    for k in range(6):
        lift_touch, scale_touch = ctrl.update(QPointF(155.0 + k * 4.0, 201.0), item=dummy_item, is_writing=True, enabled=True)
    assert lift_touch == 0.0
    assert scale_touch == 1.0

    # Extreme timeline seeks (> 600px) do not falsely trigger lift pop
    ctrl.update(QPointF(180.0, 201.0), item=dummy_item, is_writing=True, enabled=True)
    lift_seek, scale_seek = ctrl.update(QPointF(1200.0, 500.0), item=dummy_item, is_writing=True, enabled=True)
    assert lift_seek == 0.0
    assert scale_seek == 1.0

    # item=None legacy behavior strictly stays anchored (0.0, 1.0)
    lift_legacy, scale_legacy = ctrl.update(QPointF(50.0, 50.0), item=None, is_writing=True, enabled=True)
    assert lift_legacy == 0.0
    assert scale_legacy == 1.0


def test_writing_hand_item_airborne_lift_and_reset_on_hide(qapp):
    sm = SettingsManager()
    orig_dyn = sm.get("writing_hand_dynamics", True)
    orig_style = sm.get("writing_hand_style", "default")
    try:
        sm.set("writing_hand_dynamics", True)
        sm.set("writing_hand_style", "default")

        scene = QGraphicsScene()
        hand = WritingHandItem(scene=scene)
        model = WriteToImageModel(id="wti_lift_test", name="Lift", text="Hi there")
        item = WriteToImageGraphicsItem(model)

        # Contact step establishes baseline scale
        hand.update_position(QPointF(100.0, 300.0), item=item, is_writing=True)
        base_scale = hand.scale()
        assert hand.pos().y() == 300.0

        # Inter-word hop (60px) triggers vertical lift and slight scale boost
        hand.update_position(QPointF(160.0, 300.0), item=item, is_writing=True)
        assert hand.pos().y() < 300.0
        assert hand.scale() > base_scale

        # Hiding/stopping immediately restores exact neutral rotation and base scale
        hand.hide()
        assert not hand.isVisible()
        assert hand.rotation() == 0.0
        assert abs(hand.scale() - base_scale) < 1e-6

        # Disabling feature flag turns airborne lift off immediately
        sm.set("writing_hand_dynamics", False)
        hand.update_position(QPointF(100.0, 300.0), item=item, is_writing=True)
        hand.update_position(QPointF(160.0, 300.0), item=item, is_writing=True)
        assert hand.pos().y() == 300.0
        assert abs(hand.scale() - base_scale) < 1e-6
    finally:
        sm.set("writing_hand_dynamics", orig_dyn)
        sm.set("writing_hand_style", orig_style)
