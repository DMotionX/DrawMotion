import pytest
from PySide6.QtGui import QPixmap, QImage, QColor
from components.canvas.workspace import CanvasWorkspace
from graphics.animated_image_item import AnimatedImageItem

def test_dynamic_algorithm_update_without_scene_switch(qtbot):
    workspace = CanvasWorkspace()
    workspace.artboards.clear()
    workspace.add_new_scene()
    board = workspace.artboards[0]

    qimg = QImage(64, 64, QImage.Format.Format_ARGB32)
    qimg.fill(QColor("purple"))
    pix = QPixmap.fromImage(qimg)

    item = AnimatedImageItem(pix)
    item.drawing_style = "Solid Reveal"
    item.setParentItem(board)
    workspace.user_items.append(item)

    # 1. First compile
    engine = workspace.animator_engine
    engine.sync_queue([item])
    assert len(engine.schedule) >= 1
    draw_action = [a for a in engine.schedule if a.get('type') == 'draw'][0]
    assert draw_action.get('drawing_style') == "Solid Reveal"

    # Simulate playing and stopping
    engine.seek_only(8.0)
    engine.stop()

    # 2. Change algorithm without switching scenes
    item.set_drawing_style("Clean Outline")
    assert item.drawing_style == "Clean Outline"

    # Verify that sync_queue detects the change and recompiles without force_recompile!
    was_recompiled = engine.sync_queue([item])
    assert was_recompiled is True, "sync_queue must detect drawing_style change as dirty!"
    
    new_draw_action = [a for a in engine.schedule if a.get('type') == 'draw'][0]
    assert new_draw_action.get('drawing_style') == "Clean Outline"

    # 3. Verify workspace plan_ready hook
    item._timed_segments = [{"type": "stroke", "points": [], "width": 5.0, "start_time": 0.0, "duration": 8.0, "end_time": 8.0}]
    workspace._on_item_plan_ready()
    # Schedule should be recompiled with the updated segment count
    updated_action = [a for a in engine.schedule if a.get('type') == 'draw'][0]
    assert updated_action.get('segment_count') == 1

    # Cleanup
    item.cleanup()

