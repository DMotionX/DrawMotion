"""Tests for Step B-4: Pendulum Swing, Kinetic Soft Float, and Multi-Item Serialization."""

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath, QPixmap

from components.inspector import InspectorPanel
from components.write_to_image.graphics_item import WriteToImageGraphicsItem
from components.write_to_image.models import WriteToImageModel
from core.drawing_engine.raster_engine.raster_item import AnimatedRasterItem
from core.motion_engine.motion_solver import MotionSolver
from core.motion_engine.presets import (
    PRESET_REGISTRY,
    resolve_motion_preset,
    solve_kinetic_float,
    solve_pendulum_swing,
)
from graphics.animated_image_item import AnimatedImageItem
from graphics.animated_stroke_item import AnimatedStrokeItem


def test_registry_contains_and_resolves_b4_presets():
    assert "pendulum_swing" in PRESET_REGISTRY
    assert "kinetic_float" in PRESET_REGISTRY
    assert resolve_motion_preset("pendulum_swing") is solve_pendulum_swing
    assert resolve_motion_preset("Pendulum Swing") is solve_pendulum_swing
    assert resolve_motion_preset("kinetic_float") is solve_kinetic_float
    assert resolve_motion_preset("Kinetic Soft Float") is solve_kinetic_float


def test_pendulum_swing_oscillation_and_zero_drift():
    artboard = QRectF(0, 0, 1920, 1080)
    item_rect = QRectF(0, 0, 200, 140)
    target = QPointF(600, 350)

    samples = [
        MotionSolver.solve_frame(
            time_in_item=(i / 40.0) * (1.5 * 0.88),
            motion_duration=1.5,
            motion_style="pendulum_swing",
            direction="left",
            easing="smooth",
            target_pos=target,
            item_rect=item_rect,
            item_scale=1.0,
            artboard_rect=artboard,
        )
        for i in range(1, 39)
    ]
    rotations = [s["item_rotation_offset"] for s in samples]
    assert max(rotations) > 6.0
    assert min(rotations) < -2.0  # Swings across neutral polarity at least once

    sol_end = MotionSolver.solve_frame(
        time_in_item=1.6,
        motion_duration=1.5,
        motion_style="pendulum_swing",
        direction="left",
        easing="smooth",
        target_pos=target,
        item_rect=item_rect,
        item_scale=1.0,
        artboard_rect=artboard,
    )
    assert sol_end["item_pos"] == target
    assert sol_end["item_scale_mult"] == 1.0
    assert sol_end["item_opacity"] == 1.0
    assert sol_end["item_rotation_offset"] == 0.0
    assert sol_end["hand_visible"] is False


def test_kinetic_float_directional_buoyancy_and_zero_drift():
    artboard = QRectF(0, 0, 1920, 1080)
    item_rect = QRectF(0, 0, 180, 100)
    target = QPointF(500, 420)

    sol_bottom = MotionSolver.solve_frame(
        time_in_item=0.25,
        motion_duration=1.5,
        motion_style="kinetic_float",
        direction="bottom",
        easing="smooth",
        target_pos=target,
        item_rect=item_rect,
        item_scale=1.0,
        artboard_rect=artboard,
    )
    sol_left = MotionSolver.solve_frame(
        time_in_item=0.25,
        motion_duration=1.5,
        motion_style="kinetic_float",
        direction="left",
        easing="smooth",
        target_pos=target,
        item_rect=item_rect,
        item_scale=1.0,
        artboard_rect=artboard,
    )
    assert sol_bottom["item_pos"].y() > target.y()
    assert sol_left["item_pos"].x() < target.x()
    assert 0.0 < sol_bottom["item_opacity"] < 1.0
    assert abs(sol_left["item_rotation_offset"]) <= 2.5

    sol_end = MotionSolver.solve_frame(
        time_in_item=1.6,
        motion_duration=1.5,
        motion_style="kinetic_float",
        direction="bottom",
        easing="smooth",
        target_pos=target,
        item_rect=item_rect,
        item_scale=1.0,
        artboard_rect=artboard,
    )
    assert sol_end["item_pos"] == target
    assert sol_end["item_scale_mult"] == 1.0
    assert sol_end["item_opacity"] == 1.0
    assert sol_end["item_rotation_offset"] == 0.0


def test_inspector_panel_enables_direction_for_b4_presets_only_where_valid(qtbot):
    inspector = InspectorPanel()
    qtbot.addWidget(inspector)

    assert inspector.motion_style_cb.findData("pendulum_swing") >= 0
    assert inspector.motion_style_cb.findData("kinetic_float") >= 0

    path = QPainterPath()
    path.addRect(0, 0, 80, 80)
    item = AnimatedStrokeItem(path)
    item.entrance_mode = "motion"

    for style_id, expected_dir_enabled in (
        ("pendulum_swing", True),
        ("kinetic_float", True),
        ("spring_snap", True),
        ("elastic_pop", False),
        ("flip_3d", False),
        ("gravity_drop", False),
    ):
        item.motion_settings = {"style": style_id, "direction": "bottom", "duration": 1.5, "easing": "smooth", "sfx": "none"}
        inspector.on_item_selected(item)
        assert inspector.motion_style_cb.currentData() == style_id
        assert inspector.motion_dir_cb.isEnabled() is expected_dir_enabled


def test_serialization_roundtrip_across_all_item_types():
    # 1. AnimatedStrokeItem -> pendulum_swing
    path = QPainterPath()
    path.addRect(0, 0, 100, 100)
    stroke = AnimatedStrokeItem(path)
    stroke.entrance_mode = "motion"
    stroke.motion_settings = {"style": "pendulum_swing", "direction": "top", "duration": 1.6, "easing": "smooth", "sfx": "whoosh"}
    restored_stroke = AnimatedStrokeItem.from_dict(stroke.to_dict())
    assert restored_stroke.motion_settings["style"] == "pendulum_swing"
    assert restored_stroke.motion_settings["direction"] == "top"

    # 2. WriteToImageGraphicsItem -> kinetic_float
    wti = WriteToImageGraphicsItem(WriteToImageModel(id="wti_b4", name="B4", text="Float"))
    wti.entrance_mode = "motion"
    wti.motion_settings = {"style": "kinetic_float", "direction": "bottom", "duration": 1.4, "easing": "smooth", "sfx": "none"}
    restored_wti = WriteToImageGraphicsItem.from_dict(wti.to_dict())
    assert restored_wti.motion_settings["style"] == "kinetic_float"
    assert restored_wti.motion_settings["direction"] == "bottom"

    # 3. AnimatedRasterItem -> pendulum_swing
    pix = QPixmap(80, 80)
    pix.fill()
    raster = AnimatedRasterItem(pix)
    raster.entrance_mode = "motion"
    raster.motion_settings = {"style": "pendulum_swing", "direction": "right", "duration": 1.9, "easing": "spring", "sfx": "pop"}
    restored_raster = AnimatedRasterItem.from_dict(raster.to_dict())
    assert restored_raster.motion_settings["style"] == "pendulum_swing"
    assert restored_raster.motion_settings["easing"] == "spring"

    # 4. AnimatedImageItem -> kinetic_float
    img_item = AnimatedImageItem(pix)
    img_item.entrance_mode = "motion"
    img_item.motion_settings = {"style": "kinetic_float", "direction": "left", "duration": 1.5, "easing": "smooth", "sfx": "whoosh"}
    restored_img = AnimatedImageItem.from_dict(img_item.to_dict())
    assert restored_img.motion_settings["style"] == "kinetic_float"
    assert restored_img.motion_settings["direction"] == "left"
