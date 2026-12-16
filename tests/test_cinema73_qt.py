"""Cinema 7.3: remote reattachment, glass selectors, truthful chart hover."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'PySide6 no instalado')
class Cinema73Tests(unittest.TestCase):
    def run_qt(self, code):
        result = subprocess.run([sys.executable, '-c', code],
            cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_long_remote_and_selectors(self):
        self.run_qt(r"""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtCore import QTimer, QSettings
from PySide6.QtWidgets import QApplication, QPushButton
from main import RibbonTV
app = QApplication([])
app.setStyleSheet(Path('theme.qss').read_text(encoding='utf8'))
with TemporaryDirectory() as tmp, patch.object(QTimer,'singleShot'), patch(
        'ui.floating_remote.QSettings', side_effect=lambda *a: QSettings(
            str(Path(tmp)/'settings.ini'), QSettings.Format.IniFormat)):
    w=RibbonTV()
    w.poll.stop()
    w.adb='fake-adb'
    w.devices.blockSignals(True)
    w.devices.addItem('TV simulada','offline-tv')
    w.devices.blockSignals(False)
    w.home_remote.set_target(w.adb,'offline-tv')
    w.resize(1480,900)
    w.show()
    for _ in range(8): app.processEvents()
    remote=w.home_remote
    buttons=remote.findChildren(QPushButton)
    before=[b.minimumHeight() for b in buttons]
    spacing=remote.layout().spacing()
    w.open_floating_remote()
    for _ in range(8): app.processEvents()
    f=w.floating_remote
    assert f.remote is remote
    assert f.height()>=550, f.height()
    assert f.acoplar_button.text()=='Acoplar'
    assert f.acoplar_button.isEnabled()
    assert remote.layout().spacing()>spacing
    assert f.scroll.verticalScrollBar().maximum()==0
    f.acoplar_button.click()
    for _ in range(8): app.processEvents()
    assert w.floating_remote is None
    assert w.home_remote is remote
    assert remote.layout().spacing()==spacing
    assert [b.minimumHeight() for b in buttons]==before
    w.navigate('connection')
    for _ in range(8): app.processEvents()
    for combo in (w.devices,w.discovery_results,w.saved_devices):
        assert combo.objectName()=='connectionGlassCombo'
        assert combo.view().objectName()=='glassComboPopup'
    assert w.devices.findData('offline-tv')>=0
    assert w.address.objectName()=='connectionGlassInput'
    w.address.setText('192.168.0.10:5555')
    assert w.address.text()=='192.168.0.10:5555'
    assert w.close()
""")

    def test_smooth_chart_retains_original_readings_and_gaps(self):
        self.run_qt(r"""
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF
from core.metric_history import MetricHistory
from ui.metric_chart import HistoryChart, nearest_reading, smooth_path
app=QApplication([])
h=MetricHistory()
h.append(None,78.2,42,10)
h.append(23.7,79.2,42.1,13)
h.gap(16)
h.append(92.1,71.7,42.1,40)
original=tuple(h.samples)
assert nearest_reading(h,13.3,0,40).cpu==23.7
assert nearest_reading(h,10,0,40).cpu is None
assert nearest_reading(h,16,0,40) is None
assert nearest_reading(h,25,0,40) is None
assert nearest_reading(h,40,0,40).ram==71.7
assert len(h.segments('cpu',60,40))==2
path=smooth_path([QPointF(0,10),QPointF(30,90),QPointF(60,20)])
assert path.currentPosition()==QPointF(60,20)
for step in range(101):
    y=path.pointAtPercent(step/100).y()
    assert 10<=y<=90
clock=[40.]
chart=HistoryChart(h,clock=lambda:clock[0])
chart.resize(440,150)
chart.show()
app.processEvents()
chart.redraw()
app.processEvents()
r=chart.plot_rect()
chart.hover=QPointF(r.right(),r.center().y())
assert not chart.grab().isNull()
assert tuple(h.samples)==original
clock[0]=43.
new=h.append(45.6,72.1,42.2,43)
chart.redraw()
assert chart.last_sample==new
assert chart.pulse>0
assert tuple(h.samples)==original+(new,)
chart.set_duration(300)
assert chart.duration==300
chart.hide()
assert chart.hover is None
""")
