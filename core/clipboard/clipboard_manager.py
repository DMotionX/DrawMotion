import copy
import uuid
from PySide6.QtCore import QObject, Signal

class ClipboardManager(QObject):
    clipboard_changed = Signal()
    
    def __init__(self, workspace):
        super().__init__()
        self.workspace = workspace
        self.clipboard_data = None
        self.clipboard_type = None

    def has_content(self):
        return self.clipboard_data is not None
        
    def copy(self, item):
        if not item: return
        self._paste_count = 0
        if hasattr(item, 'to_dict'):
            self.clipboard_data = item.to_dict()
            self.clipboard_type = item.__class__.__name__
            self.clipboard_changed.emit()
            
    def cut(self, item):
        if not item: return
        self._paste_count = 0
        self.copy(item)
        
        from core.commands import RemoveItemCommand
        cmd = RemoveItemCommand(self.workspace.scene, item, self.workspace.user_items, f"Cut {self.clipboard_type}")
        self.workspace.undo_stack.push(cmd)
        
        self.workspace.distribute_global_time(respect_board_duration=False)
        self.workspace.items_changed.emit(self.workspace.get_current_scene_items())

    def duplicate(self, item, target_board=None):
        if not item: return
        self.copy(item)
        self.paste(target_board)
        
    def paste(self, target_board=None):
        if not self.has_content(): return
        
        from graphics.artboard_item import SceneArtboardItem
        if not target_board or not isinstance(target_board, SceneArtboardItem):
            if not self.workspace.artboards: return
            target_board = self.workspace.artboards[self.workspace.current_scene_index]
            
        data = copy.deepcopy(self.clipboard_data)
        
        # New unique ID
        import time
        new_id = f"item_{int(time.time()*1000)}_{uuid.uuid4().hex[:8]}"
        data['id'] = new_id
        
        # Incremental offset to prevent stacking on consecutive pastes
        self._paste_count = getattr(self, '_paste_count', 0) + 1
        offset = 20 * self._paste_count
        
        if 'x' in data and 'y' in data:
            data['x'] += offset
            data['y'] += offset
        elif 'transform' in data and isinstance(data['transform'], dict):
            data['transform']['x'] = data['transform'].get('x', 0) + offset
            data['transform']['y'] = data['transform'].get('y', 0) + offset
        elif 'pos_x' in data:
            data['pos_x'] += offset
            data['pos_y'] += offset
            
        # Reconstruct based on type
        item_type = self.clipboard_type
        item = None
        
        try:
            if item_type == "AnimatedImageItem":
                from graphics.animated_image_item import AnimatedImageItem
                item = AnimatedImageItem.from_dict(data)
            elif item_type == "EditableTextNode":
                self.logger.warning("EditableTextNode was deprecated and removed. Skipping clipboard paste.")
            elif item_type == "AnimatedStrokeItem":
                from graphics.animated_stroke_item import AnimatedStrokeItem
                item = AnimatedStrokeItem.from_dict(data)
            elif item_type == "SVGCanvasItem":
                from asset_library.engine.svg_canvas_item import SVGCanvasItem
                item = SVGCanvasItem.from_dict(data)
            elif item_type in ("WriteToImageGraphicsItem", "WriteToAnimatedImageItem"):
                from components.write_to_image.graphics_item import WriteToImageGraphicsItem
                item = WriteToImageGraphicsItem.from_dict(data)
                item.canvas_workspace = self.workspace
            elif item_type == "MindMapNodeItem":
                from components.mind_map_builder.models import MindMapNodeModel
                from components.mind_map_builder.node_item import MindMapNodeItem
                flat_data = {k: v for k, v in data.items() if k not in ['transform', 'appearance', 'timing', 'type']}
                if 'transform' in data:
                    flat_data['pos_x'] = data['transform'].get('x', 0)
                    flat_data['pos_y'] = data['transform'].get('y', 0)
                    flat_data['scale_w'] = data['transform'].get('scale_w', 1.0)
                    flat_data['scale_h'] = data['transform'].get('scale_h', 1.0)
                    flat_data['rotation'] = data['transform'].get('rotation', 0.0)
                model = MindMapNodeModel(**flat_data)
                item = MindMapNodeItem(model, self.workspace)
        except Exception as e:
            print(f"Error during paste deserialization: {e}")
            return
            
        if not item: return
        setattr(item, 'id', new_id)
        
        # Apply auto placement
        item.anim_delay = self.workspace._calculate_auto_placement_delay(target_board)
        item.setParentItem(target_board)
        
        # Wire up plan calculation and signals
        if hasattr(item, 'plan_started') and hasattr(item, 'plan_ready'):
            if hasattr(self.workspace, '_on_item_plan_started'):
                item.plan_started.connect(self.workspace._on_item_plan_started)
            if hasattr(self.workspace, '_on_item_plan_ready'):
                item.plan_ready.connect(self.workspace._on_item_plan_ready)
                
        if hasattr(item, 'build_plan_async'):
            item.build_plan_async()
        elif hasattr(item, 'update_plan'):
            item.update_plan()
            
        from core.commands import AddItemCommand
        cmd = AddItemCommand(self.workspace.scene, item, self.workspace.user_items, f"Paste {item_type}")
        self.workspace.undo_stack.push(cmd)
        
        # Focus on target artboard if pasting to another scene
        if target_board in self.workspace.artboards:
            target_idx = self.workspace.artboards.index(target_board)
            if target_idx != self.workspace.current_scene_index:
                self.workspace.focus_on_artboard(target_idx)
                
        self.workspace.distribute_global_time(respect_board_duration=False)
        self.workspace.items_changed.emit(self.workspace.get_current_scene_items())
        
        self.workspace.scene.clearSelection()
        item.setSelected(True)
