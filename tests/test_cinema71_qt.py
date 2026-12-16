"""Regression coverage for modeless pads and the real shared liquid scrollbar."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class Cinema71Tests(unittest.TestCase):
    def run_code(self, code):
        result=subprocess.run([sys.executable,'-c',code],
            cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),
            capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_pads_are_independent_and_preserve_draft(self):
        self.run_code(r'''
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication
from ui.remote_input import TextKeyboard, NumberPad
from main import RibbonTV
from core.adb import AdbResult
app=QApplication([])
app.setStyleSheet(Path('theme.qss').read_text(encoding='utf8'))
with patch.object(QTimer,'singleShot'):
    w=RibbonTV()
    w.poll.stop()
    w.adb='fake-adb'
    w.devices.blockSignals(True)
    w.devices.addItem('TV simulada','offline-tv')
    w.devices.blockSignals(False)
    r=w.home_remote
    r.set_target(w.adb,'offline-tv')
    w.show()
    app.processEvents()
    assert w.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert w.chrome.max_button.icon() and not w.chrome.max_button.icon().isNull()
    k=r.open_aux(TextKeyboard)
    n=r.open_aux(NumberPad)
    assert k.isVisible() and n.isVisible() and r.aux_open
    assert not k.isModal() and not n.isModal()
    assert not k.parent() and not n.parent()
    assert k.windowModality()==Qt.WindowModality.NonModal
    assert QApplication.activeModalWidget() is None
    assert r.open_aux(TextKeyboard) is k and r.open_aux(NumberPad) is n
    assert len(r.aux_dialogs)==2
    k.editor.setText('Texto guardado')
    k.pin_button.click()
    assert k.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    k.pin_button.click()
    assert not (k.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
    # Main navigation, detaching and reattaching the control no longer require closing pads.
    w.navigate('connection')
    assert w.current_section=='connection'
    w.navigate('apps')
    assert w.current_section=='apps'
    w.navigate('remote')
    assert w.floating_remote is not None
    w.floating_remote.close()
    assert w.floating_remote is None
    w.navigate('home')
    assert k.editor.text()=='Texto guardado'
    assert k.isVisible() and n.isVisible()
    # Prevent accidental target changes while composing.
    r.set_target(w.adb,'other-tv')
    assert r.serial=='offline-tv'
    with patch.object(w.runner,'start'):
        w.refresh()
        assert w.operation=='snapshot'
        w.end_operation()
    # Explicit send, no other commands while waiting for its result.
    with patch.object(r.runner,'start',return_value=True) as send:
        k.submit()
        assert k.pending and r.busy
        assert not n.digit_buttons[1].isEnabled()
        assert not k.close()
        assert not w.close()
        assert send.call_count==1
        r.on_finished(AdbResult())
        assert not k.pending and k.editor.text()==''
        assert n.digit_buttons[1].isEnabled()
    assert w.close()
    assert not r.aux_open
''')

    def test_liquid_marker_range_click_drag_and_orientation(self):
        self.run_code(r'''
from pathlib import Path
from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import QApplication, QScrollBar
from PySide6.QtTest import QTest
from ui.liquid_scroll import install_liquid_scrollbars, uninstall_liquid_scrollbars, marker
app=QApplication([])
app.setStyleSheet(Path('theme.qss').read_text(encoding='utf8'))
install_liquid_scrollbars()
for direction in (Qt.Orientation.Vertical,Qt.Orientation.Horizontal):
    b=QScrollBar(direction)
    b.resize(18,240) if direction==Qt.Orientation.Vertical else b.resize(240,18)
    b.setRange(0,1000)
    b.show()
    app.processEvents()
    assert not b.grab().isNull()
    start,_=marker(b)
    b.setValue(1000)
    end,_=marker(b)
    assert end!=start
    def point(axis): return QPoint(9,axis) if direction==Qt.Orientation.Vertical else QPoint(axis,9)
    QTest.mouseClick(b,Qt.MouseButton.LeftButton,pos=point(120))
    assert 475 <= b.value() <= 525, b.value()
    QTest.mousePress(b,Qt.MouseButton.LeftButton,pos=point(120))
    assert b.isSliderDown()
    QTest.mouseRelease(b,Qt.MouseButton.LeftButton,pos=point(234))
    assert not b.isSliderDown()
    assert b.value()>980
    b.setInvertedAppearance(True)
    QTest.mouseClick(b,Qt.MouseButton.LeftButton,pos=point(6))
    assert b.value()>980
    b.close()
uninstall_liquid_scrollbars()
''')
