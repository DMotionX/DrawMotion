"""Tests for focused current-version Release Notes dialog and UpdateSettings wiring."""

from unittest.mock import patch
from PySide6.QtWidgets import QLabel

import components.settings.components.update_settings as update_settings_mod
from components.settings.components.update_settings import UpdateSettings
from core.update_engine.ui import FastUpdateDialog


def test_extract_current_release_notes_only_includes_active_version():
    sample = (
        "# DrawMotion Changelog\n\n"
        "## [1.8.0] - 2026-12-07\n\n"
        "### Physics Motion & Crisp Handwriting\n"
        "* Added Spring & Snap and uint16 reveal.\n\n"
        "---\n\n"
        "## [1.7.14] - 2026-10-31\n\n"
        "### Legacy Release\n"
        "* Old note that must not appear in v1.8.0 highlights.\n"
    )
    extracted = UpdateSettings._extract_current_release_notes(sample, "1.8.0")
    assert "Added Spring & Snap and uint16 reveal." in extracted
    assert "1.7.14" not in extracted
    assert "Old note that must not appear" not in extracted


def test_fast_update_dialog_release_notes_vs_update_mode(qtbot):
    notes_dlg = FastUpdateDialog(
        {
            "version": "1.8.0",
            "changelog": "### Highlights\n* Crisp 16-bit handwriting\n* Spring & Snap motion",
            "url": "",
            "is_release_notes": True,
        }
    )
    qtbot.addWidget(notes_dlg)

    assert notes_dlg.windowTitle() == "DrawMotion - Release Notes (v1.8.0)"
    assert notes_dlg.update_btn.isVisible() is False
    assert notes_dlg.browser_btn.isVisible() is False
    assert notes_dlg.skip_btn.text() == "Close"
    labels = [lbl.text() for lbl in notes_dlg.findChildren(QLabel)]
    assert any("Release Highlights" in t and "v1.8.0" in t for t in labels)

    update_dlg = FastUpdateDialog(
        {
            "version": "1.9.0",
            "changelog": "### New Update\n* Feature X",
            "url": "https://example.com/setup.exe",
        }
    )
    qtbot.addWidget(update_dlg)

    assert update_dlg.windowTitle() == "DrawMotion - Update Available"
    assert update_dlg.update_btn.isVisibleTo(update_dlg) is True
    assert update_dlg.browser_btn.isVisibleTo(update_dlg) is True
    assert update_dlg.skip_btn.text() == "Not Now"


def test_update_settings_shows_current_version_notes_and_modern_fallback(qtbot, tmp_path):
    widget = UpdateSettings()
    qtbot.addWidget(widget)

    captured_payloads = []

    class _FakeDialog:
        def __init__(self, info, parent=None):
            captured_payloads.append(info)

        def exec(self):
            return 0

    # 1. Reading real CHANGELOG.md via resource_path isolates only current version
    with patch.object(update_settings_mod, "FastUpdateDialog", _FakeDialog):
        widget._show_whats_new()

    assert len(captured_payloads) == 1
    live_info = captured_payloads[0]
    assert live_info["is_release_notes"] is True
    assert "## [1.7.14]" not in live_info["changelog"]
    assert "## [1.8.0]" not in live_info["changelog"]
    assert "## [1.8.1]" not in live_info["changelog"]
    assert "## [1.8.2]" not in live_info["changelog"]
    assert "Spring & Snap" in live_info["changelog"]
    assert "Automatic User Data Recovery" in live_info["changelog"]

    # 2. Even if CHANGELOG.md is missing, fallback shows modern highlights + recovery fix
    missing_file = str(tmp_path / "does_not_exist.md")
    with patch.object(update_settings_mod, "resource_path", return_value=missing_file), \
         patch("components.settings.components.update_settings.os.path.exists", return_value=False), \
         patch.object(update_settings_mod, "FastUpdateDialog", _FakeDialog):
        widget._show_whats_new()

    fallback_info = captured_payloads[1]
    assert fallback_info["is_release_notes"] is True
    assert "High-speed parallel update engine" not in fallback_info["changelog"]
    assert "Damped Spring (Physics)" in fallback_info["changelog"]
    assert "Automatic Data Recovery" in fallback_info["changelog"]
