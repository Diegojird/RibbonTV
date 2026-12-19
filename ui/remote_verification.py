"""Local demo of directional verification, independent of the connected TV."""
from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from core.remote_verification import SCENARIOS, Verdict, simulate


class RemoteVerificationDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('RibbonTV | Simulación del mando')
        self.resize(510, 360)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)
        title = QLabel('Verificación de navegación')
        title.setObjectName('cardTitle')
        layout.addWidget(title)
        note = QLabel('Simulación local con datos ficticios. No envía pulsaciones ni cambia el diagnóstico de la TV.')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.scenario = QComboBox()
        self.scenario.setAccessibleName('Escenario simulado')
        self.scenario.addItems([case.name for case in SCENARIOS])
        layout.addWidget(self.scenario)
        self.results = []
        for direction in ('Derecha', 'Izquierda'):
            label = QLabel()
            label.setWordWrap(True)
            self.results.append(label)
            layout.addWidget(label)
        layout.addStretch()
        actions = QHBoxLayout()
        self.run_button = QPushButton('Simular recorrido')
        self.run_button.clicked.connect(self.run_simulation)
        actions.addWidget(self.run_button)
        close = QPushButton('Cerrar')
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        layout.addLayout(actions)
        self.scenario.currentIndexChanged.connect(self.reset_results)
        self.reset_results()

    def reset_results(self):
        for label, direction in zip(self.results, ('Derecha', 'Izquierda')):
            label.setText(direction + ' · Sin comprobar')
            label.setStyleSheet('')

    def run_simulation(self):
        self.reset_results()
        steps = simulate(SCENARIOS[self.scenario.currentIndex()])
        for label, step in zip(self.results, steps):
            label.setText(f'{step.direction} · {step.verdict.value}\n{step.detail}')
            color = {Verdict.CONFIRMED: '#4ade80', Verdict.UNAVAILABLE: '#f87171'}.get(step.verdict, '#fbbf24')
            label.setStyleSheet(f'color: {color};')
        if len(steps) == 1:
            self.results[1].setText('No se simuló el retorno.')
