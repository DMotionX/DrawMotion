"""Tests for Step B-3: Modular Presets Registry and Spring & Snap style."""

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath

from components.inspector import InspectorPanel
from core.motion_engine.motion_solver import MotionSolver
from core.motion_engine.presets import (
    PRESET_REGISTRY,
    resolve_motion_preset,
    solve_spring_snap,
)
from graphics.animated_stroke_item import AnimatedStrokeItem


def test_presets_registry_and_resolution():
    assert "spring_snap" in PRESET_REGISTRY
    assert resolve_motion_preset("spring_snap") is solve_spring_snap
    assert resolve_motion_preset("Spring & Snap") is solve_spring_snap
    assert resolve_motion_preset("spring-snap") is solve_spring_snap
    # Built-in styles must remain delegated to legacy branches
    assert resolve_motion_preset("hand_drag") is None
    assert resolve_motion_preset("slide") is None
    assert resolve_motion_preset("elastic_pop") is None


def test_spring_snap_trajectory_overshoot_and_zero_drift():
    artboard = QRectF(0, 0, 1920, 1080)
    item_rect = QRectF(0, 0, 240, 120)
    target = QPointF(800, 450)

    # Pre-start is invisible and off-screen
    sol_pre = MotionSolver.solve_frame(
        time_in_item=-0.1,
        motion_duration=1.5,
        motion_style="spring_snap",
        direction="left",
        easing="smooth",
        target_pos=target,
        item_rect=item_rect,
        item_scale=1.0,
        artboard_rect=artboard,
    )
    assert sol_pre["item_opacity"] == 0.0
    assert sol_pre["hand_visible"] is False

    # Active snap launch shows directional inertia tilt, scaling up, and whoosh hint
    sol_launch = MotionSolver.solve_frame(
        time_in_item=0.14,
        motion_duration=1.5,
        motion_style="spring_snap",
        direction="left",
        easing="smooth",
        target_pos=target,
        item_rect=item_rect,
        item_scale=1.0,
        artboard_rect=artboard,
    )
    assert abs(sol_launch["item_rotation_offset"]) > 0.3
    assert sol_launch["item_scale_mult"] > 0.72
    assert sol_launch["sfx_hint"] == "whoosh"
    assert sol_launch["hand_visible"] is False

    # Overshoot occurs past target before settling back
    samples_x = [
        MotionSolver.solve_frame(
            time_in_item=(i / 30.0) * 1.275,
            motion_duration=1.5,
            motion_style="spring_snap",
            direction="left",
            easing="smooth",
            target_pos=target,
            item_rect=item_rect,
            item_scale=1.0,
            artboard_rect=artboard,
        )["item_pos"].x()
        for i in range(1, 30)
    ]
    assert max(samples_x) > target.x()

    # Exact settle & zero drift after snap duration (1.5 * 0.85 = 1.275s)
    sol_settle = MotionSolver.solve_frame(
        time_in_item=1.30,
        motion_duration=1.5,
        motion_style="spring_snap",
        direction="left",
        easing="smooth",
        target_pos=target,
        item_rect=item_rect,
        item_scale=1.0,
        artboard_rect=artboard,
    )
    assert sol_settle["sfx_hint"] == "pop"
    assert sol_settle["item_pos"] == target
    assert sol_settle["item_scale_mult"] == 1.0
    assert sol_settle["item_rotation_offset"] == 0.0
    assert sol_settle["item_opacity"] == 1.0


def test_inspector_panel_spring_snap_selection_and_direction_enabled(qtbot):
    inspector = InspectorPanel()
    qtbot.addWidget(inspector)

    idx = inspector.motion_style_cb.findData("spring_snap")
    assert idx >= 0

    path = QPainterPath()
    path.addRect(0, 0, 100, 100)
    item = AnimatedStrokeItem(path)
    item.entrance_mode = "motion"
    item.motion_settings = {
        "style": "spring_snap",
        "direction": "right",
        "duration": 1.2,
        "easing": "spring",
        "sfx": "pop",
    }

    inspector.on_item_selected(item)
    assert inspector.motion_style_cb.currentData() == "spring_snap"
    assert inspector.motion_dir_cb.isEnabled() is True

    dir_idx = inspector.motion_dir_cb.findData("top_left")
    inspector.motion_dir_cb.setCurrentIndex(dir_idx)
    assert item.motion_settings["style"] == "spring_snap"
    assert item.motion_settings["direction"] == "top_left"
