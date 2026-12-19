"""Evaluate synthetic focus observations only. No device, transport or callbacks."""
from dataclasses import dataclass
from enum import Enum


class Verdict(Enum):
    UNTESTED = 'Sin comprobar'
    COMPATIBLE = 'Compatible'
    CONFIRMED = 'Verificado en simulación'
    INCONCLUSIVE = 'Inconcluso'
    UNAVAILABLE = 'No disponible'


@dataclass(frozen=True)
class Observation:
    # Position in a fixed, simulated row of three tiles.
    position: int | None
    screen: str = 'Projectivy'
    protected: bool = False
    rejected: bool = False

    @property
    def usable(self):
        return (self.screen == 'Projectivy' and not self.protected
                and type(self.position) is int and 0 <= self.position < 3)


@dataclass(frozen=True)
class Scenario:
    name: str
    initial: Observation
    right: Observation | None = None
    left: Observation | None = None
    compatible: bool = True


@dataclass(frozen=True)
class Step:
    direction: str
    verdict: Verdict
    detail: str


def simulate(scenario: Scenario) -> tuple[Step, ...]:
    """Assess each direction independently. Only a confirmed move permits a return."""
    initial = scenario.initial
    if not scenario.compatible or not initial.usable or initial.rejected or initial.position == 2:
        return (Step('Inicio', Verdict.UNTESTED, 'No hay un punto de partida seguro para avanzar.'),)
    if scenario.right is None:
        return (Step('Inicio', Verdict.COMPATIBLE, 'Solo se conocen los requisitos del mando.'),)

    steps = []
    for direction, sample, expected in (
        ('Derecha', scenario.right, initial.position + 1),
        ('Izquierda', scenario.left, initial.position),
    ):
        if sample is None:
            steps.append(Step(direction, Verdict.UNTESTED, 'Retorno sin comprobar.'))
        elif sample.rejected:
            steps.append(Step(direction, Verdict.UNAVAILABLE, 'Android rechazó la solicitud simulada.'))
        elif sample.screen != initial.screen:
            steps.append(Step(direction, Verdict.INCONCLUSIVE, 'Cambió la pantalla activa.'))
        elif not sample.usable:
            steps.append(Step(direction, Verdict.INCONCLUSIVE, 'No se pudo observar la selección.'))
        elif sample.position != expected:
            steps.append(Step(direction, Verdict.INCONCLUSIVE, 'La selección no llegó al elemento esperado.'))
        else:
            detail = ('La selección avanzó un elemento.' if direction == 'Derecha'
                      else 'La selección volvió al origen.')
            steps.append(Step(direction, Verdict.CONFIRMED, detail))
            continue
        break
    return tuple(steps)


_ORIGIN = Observation(0)
_NEXT = Observation(1)
SCENARIOS = (
    Scenario('Avance y retorno correctos', _ORIGIN, _NEXT, _ORIGIN),
    Scenario('Selección sin cambios', _ORIGIN, _ORIGIN),
    Scenario('Cambio de aplicación', _ORIGIN, Observation(1, screen='TV')),
    Scenario('Contenido protegido', _ORIGIN, Observation(None, protected=True)),
    Scenario('Tiempo de espera agotado', _ORIGIN, Observation(None)),
    Scenario('Solicitud rechazada', _ORIGIN, Observation(None, rejected=True)),
    Scenario('Retorno fallido', _ORIGIN, _NEXT, _NEXT),
    Scenario('Solo diagnóstico pasivo', _ORIGIN),
    Scenario('Sin selección inicial', Observation(None)),
)
