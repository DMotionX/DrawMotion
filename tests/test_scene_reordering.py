import pytest
from PySide6.QtGui import QPixmap, QImage, QColor
from components.canvas.workspace import CanvasWorkspace
from graphics.animated_image_item import AnimatedImageItem
from components.left_panel.panel import LeftPanel

def test_scene_reordering_and_undo(qtbot):
    workspace = CanvasWorkspace()
    workspace.artboards.clear()
    
    # 1. Create 3 scenes
    workspace.add_new_scene() # Scene 1
    workspace.add_new_scene() # Scene 2
    workspace.add_new_scene() # Scene 3
    
    assert len(workspace.artboards) == 3
    board0 = workspace.artboards[0]
    board1 = workspace.artboards[1]
    board2 = workspace.artboards[2]
    
    # Add an item to Scene 1 and Scene 2
    qimg = QImage(50, 50, QImage.Format.Format_ARGB32)
    qimg.fill(QColor("red"))
    pix = QPixmap.fromImage(qimg)
    
    item0 = AnimatedImageItem(pix)
    item0.setPos(50, 50)
    item0.setParentItem(board0)
    workspace.user_items.append(item0)
    
    item1 = AnimatedImageItem(pix)
    item1.setPos(80, 80)
    item1.setParentItem(board1)
    workspace.user_items.append(item1)
    
    workspace.distribute_global_time(respect_board_duration=True)
    
    # Check initial ordering
    assert workspace.artboards[0] is board0
    assert workspace.artboards[1] is board1
    assert workspace.artboards[2] is board2
    assert board0.scene_index == 1
    assert board1.scene_index == 2
    assert board2.scene_index == 3
    
    # Check initial positions
    assert board0.pos().x() == 0
    assert board1.pos().x() == board0.rect().width() + 400
    
    reordered_signals = []
    workspace.scene_reordered.connect(lambda f, t: reordered_signals.append((f, t)))
    
    # 2. Reorder: Move Scene 0 to index 2 (Board 0 goes to the end)
    workspace.reorder_scenes(0, 2)
    
    assert len(reordered_signals) == 1
    assert reordered_signals[0] == (0, 2)
    
    # New order: board1, board2, board0
    assert workspace.artboards[0] is board1
    assert workspace.artboards[1] is board2
    assert workspace.artboards[2] is board0
    
    # Renumbering
    assert board1.scene_index == 1
    assert board2.scene_index == 2
    assert board0.scene_index == 3
    
    # Canvas positioning: board1 at 0, board2 at offset, board0 at last offset
    assert board1.pos().x() == 0
    assert board2.pos().x() == board1.rect().width() + 400
    assert board0.pos().x() == board2.pos().x() + board2.rect().width() + 400
    
    # Integrity check: child items remain safely parented and unchanged in local coordinates
    assert item1.parentItem() is board1
    assert item1.pos().x() == 80
    assert item0.parentItem() is board0
    assert item0.pos().x() == 50
    
    # 3. Test Undo (Ctrl+Z)
    workspace.undo_stack.undo()
    
    assert workspace.artboards[0] is board0
    assert workspace.artboards[1] is board1
    assert workspace.artboards[2] is board2
    assert board0.scene_index == 1
    assert board1.scene_index == 2
    assert board2.scene_index == 3
    assert board0.pos().x() == 0
    assert board1.pos().x() == board0.rect().width() + 400
    
    # 4. Test Redo
    workspace.undo_stack.redo()
    assert workspace.artboards[0] is board1
    assert workspace.artboards[1] is board2
    assert workspace.artboards[2] is board0
    
    # Cleanup background workers
    for it in workspace.user_items:
        if hasattr(it, 'cleanup'):
            it.cleanup()

def test_left_panel_scene_cards_reorder(qtbot):
    left_panel = LeftPanel()
    left_panel._ensure_tab_loaded(1)
    
    left_panel.add_scene_item(0)
    left_panel.add_scene_item(1)
    left_panel.add_scene_item(2)
    
    assert len(left_panel._scene_cards) == 3
    card0 = left_panel._scene_cards[0][1]
    card1 = left_panel._scene_cards[1][1]
    
    # Reorder 0 -> 1
    left_panel.reorder_scene_items(0, 1)
    
    assert left_panel._scene_cards[0][1] is card1
    assert left_panel._scene_cards[1][1] is card0

