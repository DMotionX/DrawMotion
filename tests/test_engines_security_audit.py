"""
Step S-2: Adversarial Security Audit, DoS Shielding, Zip-Slip, Performance, & Export Integration Suite.
"""

import math
import os
import time
import zipfile
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath

import components.write_to_image.image_renderer as image_renderer
from components.canvas.workspace import CanvasWorkspace
from components.write_to_image.graphics_item import WriteToImageGraphicsItem
from components.write_to_image.image_renderer import render_text_to_image
from components.write_to_image.models import WriteToImageModel
from core.motion_engine.motion_engine import MotionEngine
from core.motion_engine.motion_solver import MotionSolver
from core.security_engine import SecurityEngine
from core.security_engine.engine_guards import MAX_TEXT_IMAGE_DIM
from graphics.animated_stroke_item import AnimatedStrokeItem


def test_path_traversal_and_null_byte_injection_neutralized(qapp, monkeypatch, tmp_path):
    """Attacks text renderer & item loader with path traversal, null bytes, and reserved names."""
    monkeypatch.setattr(image_renderer, "get_app_data_dir", lambda: str(tmp_path))
    expected_cache_dir = os.path.abspath(os.path.join(str(tmp_path), "assets", "write_to_image"))
    sec = SecurityEngine.get_instance()

    attack_ids = [
        "../../Windows/System32/pwn",
        "..\\..\\evil\\payload",
        "safe_prefix/../../escape",
        "id\0.png",
        "CON",
        "PRN.txt",
        "../outside",
    ]
    for evil_id in attack_ids:
        out_path = render_text_to_image("Security Test", "Arial", 24, "#000000", evil_id)
        assert out_path
        abs_out = os.path.abspath(out_path)
        assert sec.is_safe_path(abs_out, base_dir=expected_cache_dir) is True
        assert os.path.commonpath([expected_cache_dir, abs_out]) == expected_cache_dir
        assert os.path.exists(abs_out)

    # Null-byte path in WriteToImageModel must be ignored safely without crash
    bad_model = WriteToImageModel(id="../../pwn", name="Evil", text="Test", image_path="evil\0.png")
    restored = WriteToImageGraphicsItem.from_dict({
        "id": bad_model.id,
        "text": bad_model.text,
        "image_path": "C:/safe/path\0.png",
    })
    assert restored.model.image_path == ""


def test_qimage_memory_exhaustion_dos_protection(qapp, monkeypatch, tmp_path):
    """Ensures absurd font_size/scale/dimensions never exceed the 8192x8192 QImage RAM cap."""
    monkeypatch.setattr(image_renderer, "get_app_data_dir", lambda: str(tmp_path))

    # Absurd font size & long multi-line payload
    long_text = "\n".join(["WWWWWWWWWWWWWWWWWWWW"] * 12)
    out_path = render_text_to_image(long_text, "Arial", font_size=500000, color="#111111", id_str="dos_test")
    assert os.path.exists(out_path)

    img = QImage(out_path)
    assert not img.isNull()
    assert 1 <= img.width() <= MAX_TEXT_IMAGE_DIM
    assert 1 <= img.height() <= MAX_TEXT_IMAGE_DIM

    # Absurd serialization payload values clamped cleanly
    restored = WriteToImageGraphicsItem.from_dict({
        "id": "dos_item",
        "text": "Scale Test",
        "font_size": 500000,
        "scale": 1e6,
        "width": 1e9,
        "height": 1e9,
        "anim_duration": 1e8,
    })
    assert restored.model.font_size <= 400
    assert restored.scale() <= 50.0
    assert restored.model.width <= MAX_TEXT_IMAGE_DIM
    assert restored.model.height <= MAX_TEXT_IMAGE_DIM
    assert restored.anim_duration <= 300.0


def test_motion_nan_inf_and_type_confusion_resilience():
    """Fuzzes MotionSolver & MotionEngine directly with NaN, Inf, negative duration, and wrong types."""
    artboard = QRectF(0, 0, 1920, 1080)
    rect = QRectF(0, 0, 200, 120)
    target = QPointF(600, 400)

    corrupt_cases = [
        (float("nan"), -100.0, "spring_snap", None, 12345, float("inf")),
        (float("inf"), float("nan"), None, 999, float("nan"), -50.0),
        (float("-inf"), 0.0, "pendulum_swing", "invalid_dir", "spring", float("nan")),
        ("bad_time", "bad_dur", "kinetic_float", "bottom", ["bad"], "bad_scale"),
        (0.5, -9999.0, "hand_drag", "left\0", "elastic", True),
    ]
    for t_val, dur_val, style_val, dir_val, ease_val, scale_val in corrupt_cases:
        sol = MotionSolver.solve_frame(
            time_in_item=t_val,
            motion_duration=dur_val,
            motion_style=style_val,
            direction=dir_val,
            easing=ease_val,
            target_pos=target,
            item_rect=rect,
            item_scale=scale_val,
            artboard_rect=artboard,
        )
        assert math.isfinite(sol["item_pos"].x())
        assert math.isfinite(sol["item_pos"].y())
        assert math.isfinite(sol["item_scale_mult"])
        assert math.isfinite(sol["item_opacity"])
        assert math.isfinite(sol["item_rotation_offset"])

    path = QPainterPath()
    path.addRect(0, 0, 120, 80)
    stroke = AnimatedStrokeItem(path)
    stroke.setPos(500, 300)
    stroke.entrance_mode = "motion"
    stroke.motion_settings = {
        "style": "spring_snap",
        "direction": ["wrong_type"],
        "duration": -100,
        "easing": float("nan"),
        "sfx": None,
    }
    sol_engine = MotionEngine.apply_motion_frame(
        stroke,
        None,
        time_sec=float("inf"),
        start_time=float("nan"),
        action_duration=-50.0,
        artboard_rect=artboard,
    )
    assert math.isfinite(sol_engine["item_pos"].x())
    assert math.isfinite(stroke.pos().x())
    assert math.isfinite(stroke.scale())
    assert math.isfinite(stroke.rotation())
    assert math.isfinite(stroke.opacity())


def test_zip_slip_and_malformed_project_payload_blocked(tmp_path):
    """Validates SecurityEngine blocks Zip-Slip archives carrying poisoned payloads."""
    sec = SecurityEngine.get_instance()

    evil_zip = str(tmp_path / "poisoned_project.drawmotion")
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("project.json", '{"version": "2.0", "items": [{"type": "WriteToImageGraphicsItem", "font_size": 999999}]}')
        zf.writestr("../../Windows/System32/evil_write.png", b"\x89PNG\r\n\x1a\nmalicious")

    assert sec.is_safe_project_archive(evil_zip) is False

    abs_zip = str(tmp_path / "abs_drive_project.drawmotion")
    with zipfile.ZipFile(abs_zip, "w") as zf:
        zf.writestr("C:\\Windows\\evil.png", b"payload")
    assert sec.is_safe_project_archive(abs_zip) is False


def test_dual_engine_export_pipeline_and_performance(qtbot, monkeypatch, tmp_path):
    """
    Simulates real frame-by-frame export stepping (`reset_for_export` + `step_manual`)
    combining Writing Engine (`WriteToImageGraphicsItem`) and Motion Engine (`spring_snap`),
    verifying overlay invisibility, exact Zero-Drift completion, and latency bounds.
    """
    monkeypatch.setattr(image_renderer, "get_app_data_dir", lambda: str(tmp_path))
    ws = CanvasWorkspace()
    qtbot.addWidget(ws)

    # 1. Writing Engine item
    png_path = render_text_to_image("Export Audit Text", "Arial", 28, "#000000", "export_wti")
    text_model = WriteToImageModel(
        id="export_wti",
        name="ExportText",
        text="Export Audit Text",
        font_size=28,
        image_path=png_path,
        algorithm_style="realistic_hybrid",
        writing_algorithm="realistic_hybrid",
    )
    text_item = WriteToImageGraphicsItem(text_model, canvas_workspace=ws)
    text_item.setParentItem(ws.artboards[0])
    text_item.setPos(180, 140)
    text_item.anim_duration = 0.6
    text_item.entrance_mode = "draw"
    ws.user_items.append(text_item)

    # 2. Motion Engine item (selected so overlay is initially visible before export)
    shape_path = QPainterPath()
    shape_path.addRect(0, 0, 180, 110)
    motion_item = AnimatedStrokeItem(shape_path)
    motion_item.setParentItem(ws.artboards[0])
    motion_item.setPos(850, 420)
    motion_item.setRotation(7.5)
    motion_item.anim_duration = 0.7
    motion_item.entrance_mode = "motion"
    motion_item.motion_settings = {
        "style": "spring_snap",
        "direction": "right",
        "duration": 0.7,
        "easing": "spring",
        "sfx": "pop",
    }
    ws.user_items.append(motion_item)

    motion_item.setSelected(True)
    ws.refresh_motion_overlay()
    assert ws.motion_overlay.isVisible()

    ws.animator_engine.sync_queue(ws.user_items)
    t_start = time.perf_counter()
    assert ws.animator_engine.reset_for_export() is True
    assert not ws.motion_overlay.isVisible()

    # Step manually across frames (~30ms step for snappy CI audit while testing multi-frame loop)
    frame_img = QImage(640, 360, QImage.Format.Format_ARGB32_Premultiplied)
    steps = 0
    while steps < 250:
        steps += 1
        assert not ws.motion_overlay.isVisible()
        frame_img.fill(Qt.GlobalColor.white)
        p = QPainter(frame_img)
        ws.scene.render(p, target=QRectF(frame_img.rect()), source=ws.artboards[0].sceneBoundingRect())
        p.end()
        if not ws.animator_engine.step_manual(33):
            break

    elapsed = time.perf_counter() - t_start
    assert elapsed < 10.0  # Generous bound verifying zero CPU/GPU stall

    # Finalize/stop and assert exact Zero-Drift on both items
    ws.animator_engine.stop()
    assert text_item.progress == 1.0
    assert motion_item.pos() == QPointF(850.0, 420.0)
    assert abs(motion_item.rotation() - 7.5) < 1e-6

    ws.animator_engine.shutdown()
