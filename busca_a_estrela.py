"""Implementação do algoritmo A* para o Trabalho 1 de IA.

Este módulo fornece as classes auxiliares e a função `encontrar_caminho`, que aplicam
o A* sobre a malha do mapa, respeitando movimentos direcionais (sem contar diagonais)
e os custos de terreno. Os resultados incluem o caminho encontrado, custos, estados 
visitados e a fronteira, suportando tanto o planejamento quanto a visualização animada.
"""
from __future__ import annotations

import heapq
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from dados_mapa import DadosMapa, Vetor2


@dataclass(frozen=True)
class PassoExploracao:
    atual: Vetor2
    fronteira: Tuple[Vetor2, ...]


@dataclass(frozen=True)
class ResultadoCaminho:
    caminho: Tuple[Vetor2, ...]
    custo: float
    visitados: Tuple[Vetor2, ...]
    fronteira: Tuple[Vetor2, ...]
    custos: Dict[Vetor2, float]
    passos_exploracao: Tuple[PassoExploracao, ...]

    def inverter(self, mapa: DadosMapa) -> "ResultadoCaminho":
        caminho_inverso = tuple(reversed(self.caminho))
        custos_inversos: Dict[Vetor2, float] = {}
        acumulado = 0.0
        if caminho_inverso:
            custos_inversos[caminho_inverso[0]] = 0.0
            for passo in caminho_inverso[1:]:
                acumulado += mapa.obter_custo(passo)
                custos_inversos[passo] = acumulado

        visitados_inverso = tuple(reversed(self.visitados))
        fronteira_inverso = tuple(reversed(self.fronteira))

        return ResultadoCaminho(
            caminho=caminho_inverso,
            custo=self.custo,
            visitados=visitados_inverso,
            fronteira=fronteira_inverso,
            custos=custos_inversos,
            passos_exploracao=(),
        )


def encontrar_caminho(
    mapa: DadosMapa,
    inicio: Vetor2,
    objetivo: Vetor2,
    limites: Optional[Tuple[int, int, int, int]] = None,
) -> Optional[ResultadoCaminho]:
    if limites:
        xmin, ymin, xmax, ymax = limites
    else:
        xmin = ymin = 0
        xmax, ymax = mapa.colunas - 1, mapa.linhas - 1

    if not (xmin <= inicio[0] <= xmax and ymin <= inicio[1] <= ymax):
        return None
    if not (xmin <= objetivo[0] <= xmax and ymin <= objetivo[1] <= ymax):
        return None

    contador = 0
    fila: List[Tuple[float, int, Vetor2]] = []
    min_custo = mapa.custo_minimo_terreno
    heapq.heappush(fila, (_prioridade(inicio, objetivo, 0.0, min_custo), contador, inicio))

    pais: Dict[Vetor2, Optional[Vetor2]] = {inicio: None}
    custos: Dict[Vetor2, float] = {inicio: 0.0}
    visitados_ordem: List[Vetor2] = []
    visitados_set: set[Vetor2] = set()
    passos: List[PassoExploracao] = []

    while fila:
        _, _, atual = heapq.heappop(fila)
        if atual in visitados_set:
            continue

        visitados_ordem.append(atual)
        visitados_set.add(atual)

        fronteira_no_momento = tuple(
            sorted(
                {
                    no
                    for _, __, no in fila
                    if no not in visitados_set and xmin <= no[0] <= xmax and ymin <= no[1] <= ymax
                }
            )
        )
        passos.append(PassoExploracao(atual=atual, fronteira=fronteira_no_momento))

        if atual == objetivo:
            caminho = _reconstruir_caminho(pais, objetivo)
            fronteira_restante = tuple(
                sorted(
                    {
                        no
                        for _, __, no in fila
                        if no not in visitados_set and xmin <= no[0] <= xmax and ymin <= no[1] <= ymax
                    }
                )
            )
            return ResultadoCaminho(
                caminho=tuple(caminho),
                custo=custos[objetivo],
                visitados=tuple(visitados_ordem),
                fronteira=fronteira_restante,
                custos=dict(custos),
                passos_exploracao=tuple(passos),
            )

        for vizinho in mapa.obter_vizinhos(atual):
            if not (xmin <= vizinho[0] <= xmax and ymin <= vizinho[1] <= ymax):
                continue
            custo_terreno = mapa.obter_custo(vizinho)
            novo_custo = custos[atual] + custo_terreno
            melhor = custos.get(vizinho)
            if melhor is not None and novo_custo >= melhor:
                continue

            custos[vizinho] = novo_custo
            pais[vizinho] = atual
            contador += 1
            prioridade = _prioridade(vizinho, objetivo, novo_custo, min_custo)
            heapq.heappush(fila, (prioridade, contador, vizinho))

    return None


def _prioridade(no: Vetor2, objetivo: Vetor2, custo_g: float, custo_minimo: float) -> float:
    return custo_g + _heuristica(no, objetivo) * custo_minimo


def _heuristica(a: Vetor2, b: Vetor2) -> float:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _reconstruir_caminho(pais: Dict[Vetor2, Optional[Vetor2]], objetivo: Vetor2) -> List[Vetor2]:
    atual = objetivo
    caminho: List[Vetor2] = [atual]
    while True:
        pai = pais.get(atual)
        if pai is None:
            break
        atual = pai
        caminho.append(atual)
    caminho.reverse()
    return caminho
