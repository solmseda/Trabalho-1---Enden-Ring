"""Infraestrutura genérica para executar o algoritmo Simulated Annealing.

Fornece o protocolo `SimulatedAnnealingProblem`, a função `simulated_annealing`
que aplica o pseudocódigo do algoritmo e um gerador de escalonamento geométrico.
É reutilizado pelo planejador para distribuir runas, mas pode ser aplicado a
outros problemas de otimização combinatória.
"""
from __future__ import annotations

import math
import random
from typing import Callable, Generic, Optional, Protocol, Tuple, TypeVar

StateT = TypeVar("StateT")


class SimulatedAnnealingProblem(Protocol[StateT]):
    def initial_state(self, rng: random.Random) -> StateT:
        ...

    def value(self, state: StateT) -> float:
        ...

    def random_successor(self, state: StateT, rng: random.Random) -> StateT:
        ...


Schedule = Callable[[int], float]


def simulated_annealing(
    problem: SimulatedAnnealingProblem[StateT],
    schedule: Schedule,
    rng: Optional[random.Random] = None,
    max_steps: Optional[int] = None,
) -> Tuple[StateT, float]:
    rng = rng or random.Random()
    estado = problem.initial_state(rng)
    valor = problem.value(estado)
    passo = 0

    while True:
        temperatura = schedule(passo)
        if temperatura <= 0.0:
            return estado, valor
        sucessor = problem.random_successor(estado, rng)
        valor_sucessor = problem.value(sucessor)
        delta = valor_sucessor - valor
        if delta > 0.0 or rng.random() < math.exp(delta / temperatura):
            estado, valor = sucessor, valor_sucessor

        passo += 1
        if max_steps is not None and passo >= max_steps:
            return estado, valor


def geometric_schedule(
    temperatura_inicial: float,
    fator_resfriamento: float,
    temperatura_minima: float,
    max_passos: Optional[int] = None,
) -> Schedule:
    def _schedule(passo: int) -> float:
        if max_passos is not None and passo >= max_passos:
            return 0.0
        temperatura = temperatura_inicial * (fator_resfriamento**passo)
        if temperatura < temperatura_minima:
            return 0.0
        return temperatura

    return _schedule
