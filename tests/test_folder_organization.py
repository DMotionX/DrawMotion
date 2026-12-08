import os
import tempfile
import shutil
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from components.left_panel.panel import FolderSelectionDialog, LeftPanel
from utils.paths import get_app_data_dir

def test_folder_selection_dialog(qtbot):
    # Setup temporary directories in user library
    lib_path = os.path.join(get_app_data_dir(), "assets", "library")
    test_sub1 = os.path.join(lib_path, "test_folder_alpha")
    test_sub2 = os.path.join(lib_path, "test_folder_beta")
    os.makedirs(test_sub1, exist_ok=True)
    os.makedirs(test_sub2, exist_ok=True)

    dummy_file = os.path.join(lib_path, "test_move_asset.png")
    with open(dummy_file, "w") as f:
        f.write("dummy")

    try:
        dialog = FolderSelectionDialog(file_path=dummy_file)
        qtbot.addWidget(dialog)

        # 1. Dialog population and styling
        assert dialog.windowFlags() & Qt.WindowType.FramelessWindowHint
        assert "🔍" not in dialog.search_input.placeholderText()
        assert len(dialog.search_input.actions()) > 0
        assert not dialog.search_input.actions()[0].icon().isNull()
        assert dialog.folder_list.count() >= 3  # Root, alpha, beta
        folder_names = [dialog.folder_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(dialog.folder_list.count())]
        assert "/ (Root)" in folder_names
        assert any("test_folder_alpha" in str(f) for f in folder_names)
        # Ensure items have vector icon and no emoji in text
        for i in range(dialog.folder_list.count()):
            item = dialog.folder_list.item(i)
            assert "📁" not in item.text()
            assert not item.icon().isNull()

        # 2. Search filtering
        dialog.search_input.setText("alpha")
        for i in range(dialog.folder_list.count()):
            item = dialog.folder_list.item(i)
            f_data = str(item.data(Qt.ItemDataRole.UserRole))
            if "alpha" in f_data:
                assert not item.isHidden()
            else:
                assert item.isHidden()

        # Clear search
        dialog.search_input.setText("")
        for i in range(dialog.folder_list.count()):
            assert not dialog.folder_list.item(i).isHidden()

        # 3. Selection and Move Click
        assert not dialog.move_btn.isEnabled()
        for i in range(dialog.folder_list.count()):
            item = dialog.folder_list.item(i)
            if "test_folder_alpha" in str(item.data(Qt.ItemDataRole.UserRole)):
                dialog.folder_list.setCurrentItem(item)
                break

        assert dialog.move_btn.isEnabled()
        dialog._on_move_clicked()
        assert dialog.selected_folder is not None
        assert "test_folder_alpha" in dialog.selected_folder

        # 4. Physical moving via LeftPanel
        panel = LeftPanel()
        qtbot.addWidget(panel)
        panel._move_asset_to_folder(dummy_file, "test_folder_alpha")

        dest_expected = os.path.join(test_sub1, "test_move_asset.png")
        assert os.path.exists(dest_expected)
        assert not os.path.exists(dummy_file)

    finally:
        shutil.rmtree(test_sub1, ignore_errors=True)
        shutil.rmtree(test_sub2, ignore_errors=True)
        if os.path.exists(dummy_file):
            try:
                os.remove(dummy_file)
            except Exception:
                pass
