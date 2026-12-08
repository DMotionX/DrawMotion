"""Tests for Step B-5: Isolated Canvas Motion Trajectory Overlay."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QGraphicsItem, QStyleOptionGraphicsItem

from components.canvas.motion_overlay import MotionTrajectoryOverlay
from components.canvas.workspace import CanvasWorkspace
from core.scheduler import SmartScheduler
from graphics.animated_stroke_item import AnimatedStrokeItem


def test_overlay_renders_cleanly_and_is_non_interactive():
    overlay = MotionTrajectoryOverlay()
    assert not (overlay.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
    assert not (overlay.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable)
    assert not overlay.isVisible()

    path = QPainterPath()
    path.addRect(0, 0, 180, 100)
    item = AnimatedStrokeItem(path)
    item.setPos(600, 350)
    item.entrance_mode = "motion"
    item.motion_settings = {"style": "spring_snap", "direction": "left", "duration": 1.5, "easing": "spring", "sfx": "pop"}

    overlay.sync_to_item(item)
    assert overlay.isVisible()
    assert not overlay._path.isEmpty()
    assert not overlay._arrow_poly.isEmpty()

    img = QImage(900, 600, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    overlay.paint(painter, QStyleOptionGraphicsItem(), None)
    painter.end()

    # Centered style uses ring guide without crash
    item.motion_settings["style"] = "elastic_pop"
    overlay.sync_to_item(item)
    assert overlay.isVisible()
    assert not overlay._path.isEmpty()


def test_workspace_overlay_selection_isolation_and_playback_export_hide(qtbot):
    ws = CanvasWorkspace()
    qtbot.addWidget(ws)

    assert ws.motion_overlay not in ws.user_items
    assert not ws.motion_overlay.isVisible()

    path = QPainterPath()
    path.addRect(0, 0, 160, 90)
    item = AnimatedStrokeItem(path)
    item.setPos(500, 300)
    item.setParentItem(ws.artboards[0])
    ws.user_items.append(item)

    # 1. Draw mode leaves overlay strictly hidden
    item.entrance_mode = "draw"
    item.setSelected(True)
    assert not ws.motion_overlay.isVisible()

    # 2. Switching to motion mode shows trajectory guide immediately without polluting user_items/scheduler
    item.entrance_mode = "motion"
    item.motion_settings = {"style": "slide", "direction": "left", "duration": 1.5, "easing": "smooth", "sfx": "none"}
    ws.refresh_motion_overlay()
    assert ws.motion_overlay.isVisible()
    assert ws.motion_overlay not in ws.user_items

    schedule = SmartScheduler().compile(ws.user_items)
    scheduled_items = [a.get("item") for a in schedule if a.get("item") is not None]
    assert ws.motion_overlay not in scheduled_items

    # 3. Changing direction updates the rendered trajectory vector
    left_bounds = ws.motion_overlay.boundingRect()
    item.motion_settings["direction"] = "right"
    ws.refresh_motion_overlay()
    right_bounds = ws.motion_overlay.boundingRect()
    assert right_bounds != left_bounds

    # 4. Playback hides overlay immediately, stopping restores it for selected motion item
    ws._on_playback_state_changed(True)
    assert not ws.motion_overlay.isVisible()

    ws._on_playback_state_changed(False)
    assert ws.motion_overlay.isVisible()

    # 5. Export mode hides overlay cleanly so exports remain artifact-free
    ws.animator_engine.sync_queue(ws.user_items)
    ws.animator_engine.reset_for_export()
    assert ws.animator_engine.is_exporting is True
    assert not ws.motion_overlay.isVisible()

    # Cleanup
    ws.animator_engine.shutdown()
