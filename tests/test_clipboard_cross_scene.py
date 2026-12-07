import os
import pytest
from PySide6.QtGui import QPixmap, QImage, QColor
from components.canvas.workspace import CanvasWorkspace
from graphics.animated_image_item import AnimatedImageItem

def test_clipboard_in_scene_and_cross_scene(qtbot):
    workspace = CanvasWorkspace()
    workspace.artboards.clear()
    
    # Create two scenes
    workspace.add_new_scene()
    workspace.add_new_scene()
    
    board0 = workspace.artboards[0]
    board1 = workspace.artboards[1]
    
    # Create an image on scene 0
    qimg = QImage(64, 64, QImage.Format.Format_ARGB32)
    qimg.fill(QColor("green"))
    pix = QPixmap.fromImage(qimg)
    
    item0 = AnimatedImageItem(pix)
    item0.setPos(100, 150)
    item0.setParentItem(board0)
    workspace.user_items.append(item0)
    workspace.scene.addItem(item0)
    
    clipboard = workspace.clipboard
    
    # 1. Copy item
    clipboard.copy(item0)
    assert clipboard.has_content()
    
    # 2. Paste into same scene (Paste 1 -> +20px offset)
    clipboard.paste(target_board=board0)
    p1 = workspace.user_items[-1]
    assert p1 is not item0
    assert p1.parentItem() == board0
    assert abs(p1.pos().x() - 120) < 0.01
    assert abs(p1.pos().y() - 170) < 0.01
    
    # 3. Paste again into same scene (Paste 2 -> +40px offset)
    clipboard.paste(target_board=board0)
    p2 = workspace.user_items[-1]
    assert p2 is not p1
    assert abs(p2.pos().x() - 140) < 0.01
    assert abs(p2.pos().y() - 190) < 0.01
    
    # 4. Paste into another scene (Scene 1)
    clipboard.paste(target_board=board1)
    p_cross = workspace.user_items[-1]
    assert p_cross.parentItem() == board1
    assert workspace.current_scene_index == 1
    
    # 5. Undo support
    count_before = len(workspace.user_items)
    workspace.undo_stack.undo()
    assert len(workspace.user_items) == count_before - 1
    
    # Cleanup background threads
    for it in workspace.user_items:
        if hasattr(it, 'cleanup'):
            it.cleanup()

