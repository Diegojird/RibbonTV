from PySide6.QtCore import QThread, Signal
from core.registry import adapters, scan

class DiscoveryWorker(QThread):
    outcome=Signal(object,str)
    def run(self):
        try:
            self.outcome.emit(scan(adapters()),'')
        except Exception as exc:
            self.outcome.emit([],str(exc))
