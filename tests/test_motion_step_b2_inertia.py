"""Tests for Step B-2: Inertia Tilt & Directional Hand Retreat."""

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath

from core.motion_engine.motion_engine import MotionEngine
from core.motion_engine.motion_solver import MotionSolver
from core.motion_engine.spring_physics import (
    compute_hand_retreat_offset,
    compute_inertia_tilt,
)
from graphics.animated_stroke_item import AnimatedStrokeItem


def test_inertia_tilt_bounds_direction_and_zero_endpoints():
    fn = MotionSolver.ease_spring
    assert compute_inertia_tilt(0.0, fn, "left", 5.5) == 0.0
    assert compute_inertia_tilt(1.0, fn, "left", 5.5) == 0.0
    assert compute_inertia_tilt(-0.2, fn, "left", 5.5) == 0.0
    assert compute_inertia_tilt(1.2, fn, "left", 5.5) == 0.0

    tilt_left = compute_inertia_tilt(0.2, fn, "left", 5.5)
    tilt_right = compute_inertia_tilt(0.2, fn, "right", 5.5)
    assert 0.5 < abs(tilt_left) <= 5.5
    assert 0.5 < abs(tilt_right) <= 5.5
    assert tilt_left * tilt_right < 0.0  # Opposite lean signs


def test_motion_solver_applies_inertia_tilt_and_zero_drift_on_settle():
    artboard = QRectF(0, 0, 1920, 1080)
    item_rect = QRectF(0, 0, 220, 140)
    target = QPointF(700, 420)

    for style in ("hand_drag", "hand_push", "slide", "arc_glide"):
        sol_mid = MotionSolver.solve_frame(
            time_in_item=0.16,
            motion_duration=1.5,
            motion_style=style,
            direction="left",
            easing="spring",
            target_pos=target,
            item_rect=item_rect,
            item_scale=1.0,
            artboard_rect=artboard,
        )
        assert abs(sol_mid["item_rotation_offset"]) > 0.2
        assert abs(sol_mid["item_rotation_offset"]) <= 6.0

        sol_end = MotionSolver.solve_frame(
            time_in_item=1.6,
            motion_duration=1.5,
            motion_style=style,
            direction="left",
            easing="spring",
            target_pos=target,
            item_rect=item_rect,
            item_scale=1.0,
            artboard_rect=artboard,
        )
        assert sol_end["item_pos"] == target
        assert sol_end["item_rotation_offset"] == 0.0


def test_directional_retreat_vectors_adapt_by_entry_direction():
    dx_l, _ = compute_hand_retreat_offset("left", 0.8, mode="push")
    dx_r, _ = compute_hand_retreat_offset("right", 0.8, mode="push")
    _, dy_t = compute_hand_retreat_offset("top", 0.8, mode="push")
    _, dy_b = compute_hand_retreat_offset("bottom", 0.8, mode="push")

    # Retreat off the corresponding entry side instead of hardcoded +600, +500
    assert dx_l < -100.0
    assert dx_r > 100.0
    assert dy_t < -100.0
    assert dy_b > 100.0

    artboard = QRectF(0, 0, 1920, 1080)
    item_rect = QRectF(0, 0, 200, 120)
    target = QPointF(800, 500)

    # Verify hand_push retreat phase exits cleanly toward the left when entering from left
    sol_settle = MotionSolver.solve_frame(
        time_in_item=1.28,
        motion_duration=1.5,
        motion_style="hand_push",
        direction="left",
        easing="smooth",
        target_pos=target,
        item_rect=item_rect,
        item_scale=1.0,
        artboard_rect=artboard,
    )
    sol_retreat = MotionSolver.solve_frame(
        time_in_item=1.45,
        motion_duration=1.5,
        motion_style="hand_push",
        direction="left",
        easing="smooth",
        target_pos=target,
        item_rect=item_rect,
        item_scale=1.0,
        artboard_rect=artboard,
    )
    assert sol_retreat["hand_visible"] is True
    assert sol_retreat["hand_pos"].x() < sol_settle["hand_pos"].x() - 100.0


def test_motion_engine_preserves_custom_base_rotation_after_inertia(qtbot):
    path = QPainterPath()
    path.addRect(0, 0, 140, 90)
    item = AnimatedStrokeItem(path)
    item.setPos(400.0, 300.0)
    item.setRotation(12.5)
    item.motion_settings = {"style": "slide", "direction": "left", "easing": "spring", "duration": 1.5}
    MotionEngine.capture_target_transform(item)

    artboard = QRectF(0, 0, 1920, 1080)
    MotionEngine.apply_motion_frame(item, None, time_sec=0.16, start_time=0.0, action_duration=1.5, artboard_rect=artboard)
    assert item.rotation() != 12.5

    MotionEngine.apply_motion_frame(item, None, time_sec=1.6, start_time=0.0, action_duration=1.5, artboard_rect=artboard)
    assert abs(item.rotation() - 12.5) < 1e-6
    assert item.pos() == QPointF(400.0, 300.0)
