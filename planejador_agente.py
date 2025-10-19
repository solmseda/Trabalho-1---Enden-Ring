from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Dict, List, Sequence, Tuple

from busca_a_estrela import ResultadoCaminho, encontrar_caminho
from eventos import EventoMundo
from dados_mapa import DadosMapa, Vetor2


@dataclass
class Runa:
    nome: str
    poder: float
    usos_maximos: int = 5
    usos_restantes: int = field(init=False)

    def __post_init__(self) -> None:
        self.resetar()

    def resetar(self) -> None:
        self.usos_restantes = self.usos_maximos

    def usar(self) -> None:
        if self.usos_restantes <= 0:
            raise ValueError(f"A runa {self.nome} foi destruída!")
        self.usos_restantes -= 1

    @property
    def usos_consumidos(self) -> int:
        return self.usos_maximos - self.usos_restantes


@dataclass(frozen=True)
class SegmentoCaminho:
    origem: Vetor2
    destino: Vetor2
    resultado: ResultadoCaminho


@dataclass(frozen=True)
class ExecucaoEventoPlanejada:
    evento: EventoMundo
    indices_runas: Tuple[int, ...]
    duracao: float


@dataclass(frozen=True)
class ResumoPlano:
    ordem_eventos: Tuple[EventoMundo, ...]
    segmentos: Tuple[SegmentoCaminho, ...]
    caminho_completo: Tuple[Vetor2, ...]
    custos_cumulativos: Tuple[float, ...]
    custo_trajeto: float
    custo_eventos: float
    execucoes_eventos: Tuple[ExecucaoEventoPlanejada, ...]
    visitados: Tuple[Vetor2, ...]
    fronteira: Tuple[Vetor2, ...]
    uso_runas: Tuple[int, ...]

    @property
    def custo_total(self) -> float:
        return self.custo_trajeto + self.custo_eventos


class PlanejadorAgente:
    def __init__(self, mapa: DadosMapa, runas: Sequence[Runa], eventos: Sequence[EventoMundo]) -> None:
        self._mapa = mapa
        self._runas = [Runa(r.nome, r.poder, r.usos_maximos) for r in runas]
        self._eventos = list(eventos)
        self._cache_caminhos: Dict[Tuple[Vetor2, Vetor2], ResultadoCaminho] = {}

    def construir_plano(self) -> ResumoPlano:
        for runa in self._runas:
            runa.resetar()

        ordem_eventos = self._resolver_ordem_eventos()
        execucoes, custo_eventos = self._planejar_runas(ordem_eventos)
        (
            segmentos,
            caminho_completo,
            custos_cumulativos,
            custo_trajeto,
            visitados,
            fronteira,
        ) = self._montar_segmentos(ordem_eventos)

        uso_runas = [0] * len(self._runas)
        for execucao in execucoes:
            for indice in execucao.indices_runas:
                self._runas[indice].usar()
                uso_runas[indice] += 1

        if self._runas and all(r.usos_restantes <= 0 for r in self._runas):
            raise ValueError("Plano inválido: nenhuma runa permaneceu intacta.")

        return ResumoPlano(
            ordem_eventos=tuple(ordem_eventos),
            segmentos=tuple(segmentos),
            caminho_completo=tuple(caminho_completo),
            custos_cumulativos=tuple(custos_cumulativos),
            custo_trajeto=custo_trajeto,
            custo_eventos=custo_eventos,
            execucoes_eventos=tuple(execucoes),
            visitados=tuple(visitados),
            fronteira=tuple(fronteira),
            uso_runas=tuple(uso_runas),
        )

    def _resolver_ordem_eventos(self) -> List[EventoMundo]:
        quantidade = len(self._eventos)
        if quantidade == 0:
            return []

        inicio = self._mapa.inicio
        destino = self._mapa.destino

        custo_inicio = [self._obter_caminho(inicio, evento.posicao).custo for evento in self._eventos]
        custo_destino = [self._obter_caminho(evento.posicao, destino).custo for evento in self._eventos]
        custo_entre = [[0.0 for _ in range(quantidade)] for _ in range(quantidade)]

        for i in range(quantidade):
            for j in range(quantidade):
                if i == j:
                    continue
                custo_entre[i][j] = self._obter_caminho(self._eventos[i].posicao, self._eventos[j].posicao).custo

        total_estados = 1 << quantidade
        dp = [[math.inf for _ in range(quantidade)] for _ in range(total_estados)]
        anterior: Dict[Tuple[int, int], Tuple[int, int]] = {}

        for i in range(quantidade):
            mascara = 1 << i
            dp[mascara][i] = custo_inicio[i]

        for mascara in range(total_estados):
            for ultimo in range(quantidade):
                if not (mascara & (1 << ultimo)):
                    continue
                custo_atual = dp[mascara][ultimo]
                if math.isinf(custo_atual):
                    continue
                for proximo in range(quantidade):
                    if mascara & (1 << proximo):
                        continue
                    nova_mascara = mascara | (1 << proximo)
                    candidato = custo_atual + custo_entre[ultimo][proximo]
                    if candidato < dp[nova_mascara][proximo]:
                        dp[nova_mascara][proximo] = candidato
                        anterior[(nova_mascara, proximo)] = (mascara, ultimo)

        mascara_final = total_estados - 1
        melhor = math.inf
        indice_melhor = -1

        for ultimo in range(quantidade):
            candidato = dp[mascara_final][ultimo] + custo_destino[ultimo]
            if candidato < melhor:
                melhor = candidato
                indice_melhor = ultimo

        if indice_melhor == -1:
            raise ValueError("Não foi possível determinar uma ordem para os eventos.")

        indices: List[int] = []
        mascara_atual = mascara_final
        ultimo_indice = indice_melhor

        while True:
            indices.append(ultimo_indice)
            chave = (mascara_atual, ultimo_indice)
            if chave not in anterior:
                break
            mascara_atual, ultimo_indice = anterior[chave]

        indices.reverse()
        return [self._eventos[i] for i in indices]

    def _planejar_runas(self, ordem_eventos: Sequence[EventoMundo]) -> Tuple[List[ExecucaoEventoPlanejada], float]:
        quantidade_runas = len(self._runas)
        usos_iniciais = tuple(r.usos_maximos for r in self._runas)
        total_eventos = len(ordem_eventos)
        decisoes: Dict[Tuple[int, Tuple[int, ...]], int] = {}

        @lru_cache(maxsize=None)
        def resolver(indice_evento: int, estado_usos: Tuple[int, ...]) -> float:
            if indice_evento == total_eventos:
                return 0.0 if any(u > 0 for u in estado_usos) else math.inf

            melhor_custo = math.inf
            melhor_mascara = 0

            for mascara in range(1, 1 << quantidade_runas):
                proximos_usos = list(estado_usos)
                poder_total = 0.0
                valido = True

                for i in range(quantidade_runas):
                    if mascara & (1 << i):
                        if proximos_usos[i] <= 0:
                            valido = False
                            break
                        proximos_usos[i] -= 1
                        poder_total += self._runas[i].poder

                if not valido or poder_total <= 0.0:
                    continue

                duracao = ordem_eventos[indice_evento].info.dificuldade / poder_total
                restante = resolver(indice_evento + 1, tuple(proximos_usos))
                if math.isinf(restante):
                    continue

                candidato = duracao + restante
                if candidato < melhor_custo:
                    melhor_custo = candidato
                    melhor_mascara = mascara

            if melhor_mascara:
                decisoes[(indice_evento, estado_usos)] = melhor_mascara

            return melhor_custo

        custo_otimo = resolver(0, usos_iniciais)
        if math.isinf(custo_otimo):
            raise ValueError("Não foi possível alocar as runas respeitando as restrições.")

        execucoes: List[ExecucaoEventoPlanejada] = []
        usos_atuais = list(usos_iniciais)

        for indice in range(total_eventos):
            estado = tuple(usos_atuais)
            mascara = decisoes.get((indice, estado))
            if not mascara:
                raise ValueError("Falha ao reconstruir a alocação das runas.")

            selecionadas: List[int] = []
            poder_total = 0.0

            for indice_runa in range(quantidade_runas):
                if mascara & (1 << indice_runa):
                    selecionadas.append(indice_runa)
                    usos_atuais[indice_runa] -= 1
                    poder_total += self._runas[indice_runa].poder

            duracao = ordem_eventos[indice].info.dificuldade / poder_total if poder_total > 0 else math.inf
            execucoes.append(
                ExecucaoEventoPlanejada(
                    evento=ordem_eventos[indice],
                    indices_runas=tuple(selecionadas),
                    duracao=duracao,
                )
            )

        return execucoes, custo_otimo

    def _montar_segmentos(
        self,
        ordem_eventos: Sequence[EventoMundo],
    ) -> Tuple[List[SegmentoCaminho], List[Vetor2], List[float], float, List[Vetor2], List[Vetor2]]:
        segmentos: List[SegmentoCaminho] = []
        visitados_total: List[Vetor2] = []
        fronteira_total: List[Vetor2] = []
        visitados_set: set[Vetor2] = set()
        fronteira_set: set[Vetor2] = set()
        caminho_completo: List[Vetor2] = []
        custo_trajeto = 0.0

        pontos: List[Vetor2] = [self._mapa.inicio]
        pontos.extend(evento.posicao for evento in ordem_eventos)
        pontos.append(self._mapa.destino)

        for origem, destino in zip(pontos, pontos[1:]):
            resultado = self._obter_caminho(origem, destino)
            segmentos.append(SegmentoCaminho(origem=origem, destino=destino, resultado=resultado))
            custo_trajeto += resultado.custo

            for posicao in resultado.visitados:
                if posicao not in visitados_set:
                    visitados_set.add(posicao)
                    visitados_total.append(posicao)

            for posicao in resultado.fronteira:
                if posicao not in fronteira_set:
                    fronteira_set.add(posicao)
                    fronteira_total.append(posicao)

            for indice, passo in enumerate(resultado.caminho):
                if caminho_completo and indice == 0:
                    continue
                caminho_completo.append(passo)

        custos_cumulativos: List[float] = []
        acumulado = 0.0
        if caminho_completo:
            custos_cumulativos.append(0.0)
            for posicao in caminho_completo[1:]:
                acumulado += self._mapa.obter_custo(posicao)
                custos_cumulativos.append(acumulado)

        return segmentos, caminho_completo, custos_cumulativos, custo_trajeto, visitados_total, fronteira_total

    def _obter_caminho(self, origem: Vetor2, destino: Vetor2) -> ResultadoCaminho:
        chave = (origem, destino)
        if chave in self._cache_caminhos:
            return self._cache_caminhos[chave]

        resultado = self._executar_busca(origem, destino)
        self._cache_caminhos[chave] = resultado

        chave_simetrico = (destino, origem)
        if chave_simetrico not in self._cache_caminhos:
            self._cache_caminhos[chave_simetrico] = resultado.inverter(self._mapa)

        return resultado

    def _executar_busca(self, origem: Vetor2, destino: Vetor2) -> ResultadoCaminho:
        limites = self._calcular_limites(origem, destino)
        resultado = encontrar_caminho(self._mapa, origem, destino, limites)
        if resultado is None:
            resultado = encontrar_caminho(self._mapa, origem, destino, None)
        if resultado is None:
            raise ValueError(f"Não há caminho entre {origem} e {destino}.")
        return resultado

    def _calcular_limites(self, origem: Vetor2, destino: Vetor2) -> Tuple[int, int, int, int]:
        x1, y1 = origem
        x2, y2 = destino
        min_x = min(x1, x2)
        max_x = max(x1, x2)
        min_y = min(y1, y2)
        max_y = max(y1, y2)

        alcance = max(abs(x1 - x2), abs(y1 - y2))
        margem = min(40, max(10, alcance // 2))

        min_x = max(0, min_x - margem)
        min_y = max(0, min_y - margem)
        max_x = min(self._mapa.colunas - 1, max_x + margem)
        max_y = min(self._mapa.linhas - 1, max_y + margem)

        return min_x, min_y, max_x, max_y
