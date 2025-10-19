"""Planejamento global do agente: ordem dos eventos, trajetos e uso de runas.

Este módulo centraliza a construção do plano completo: otimiza a ordem dos eventos
via busca A*, monta o trajeto global entre eles, delega o planejamento das runas
ao Simulated Annealing e agrega o resumo com custos e métricas.
"""
from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from busca_a_estrela import ResultadoCaminho, encontrar_caminho
from dados_mapa import DadosMapa, Vetor2
from eventos import EventoMundo
from simulated_annealing import geometric_schedule, simulated_annealing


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
        self._log_callback: Optional[Callable[[str], None]] = None

    def definir_callback_log(self, callback: Optional[Callable[[str], None]]) -> None:
        self._log_callback = callback

    def _log(self, mensagem: str) -> None:
        if self._log_callback:
            self._log_callback(mensagem)

    def construir_plano(self) -> ResumoPlano:
        inicio_planejamento = time.perf_counter()
        for runa in self._runas:
            runa.resetar()

        self._log("Executando A* para determinar a melhor ordem dos eventos...")
        inicio_aestrela_ordem = time.perf_counter()
        ordem_eventos = self._resolver_ordem_eventos()
        duracao_aestrela_ordem = time.perf_counter() - inicio_aestrela_ordem
        self._log(f"A* para ordem dos eventos concluído em {duracao_aestrela_ordem:.2f}s.")

        self._log("Executando Simulated Annealing para distribuir as runas...")
        inicio_sa = time.perf_counter()
        execucoes, custo_eventos = self._planejar_runas(ordem_eventos)
        duracao_sa = time.perf_counter() - inicio_sa
        self._log(f"Simulated Annealing concluído em {duracao_sa:.2f}s.")

        self._log("Calculando o trajeto global com A*...")
        inicio_trajeto = time.perf_counter()
        (
            segmentos,
            caminho_completo,
            custos_cumulativos,
            custo_trajeto,
            visitados,
            fronteira,
        ) = self._montar_segmentos(ordem_eventos)
        duracao_trajeto = time.perf_counter() - inicio_trajeto
        self._log(f"Caminho global calculado em {duracao_trajeto:.2f}s.")

        uso_runas = [0] * len(self._runas)
        for execucao in execucoes:
            for indice in execucao.indices_runas:
                self._runas[indice].usar()
                uso_runas[indice] += 1

        if self._runas and all(r.usos_restantes <= 0 for r in self._runas):
            raise ValueError("Plano inválido: nenhuma runa permaneceu intacta.")

        duracao_total = time.perf_counter() - inicio_planejamento
        self._log(f"Planejamento concluído com sucesso em {duracao_total:.2f}s.")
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
        total_eventos = len(ordem_eventos)

        if total_eventos == 0:
            return [], 0.0
        if quantidade_runas == 0:
            raise ValueError("Nenhuma runa disponível para planejamento.")

        usos_maximos = [r.usos_maximos for r in self._runas]
        poderes = [r.poder for r in self._runas]
        mascaras_validas = [mask for mask in range(1, 1 << quantidade_runas)]
        potencia_por_mascara = {
            mask: sum(poderes[i] for i in range(quantidade_runas) if mask & (1 << i)) for mask in mascaras_validas
        }

        indice_reservado = min(range(quantidade_runas), key=lambda i: poderes[i])
        limites_uso = usos_maximos[:]
        limites_uso[indice_reservado] = max(0, limites_uso[indice_reservado] - 1)
        dificuldades = [evento.info.dificuldade for evento in ordem_eventos]

        class AlocacaoRunasProblem:
            def __init__(self) -> None:
                self._quantidade_runas = quantidade_runas
                self._dificuldades = dificuldades
                self._poderes = poderes
                self._usos_maximos = usos_maximos
                self._limites_uso = limites_uso
                self._mascaras_validas = mascaras_validas
                self._potencia_por_mascara = potencia_por_mascara
                self._indice_reservado = indice_reservado
                self._total_eventos = total_eventos

            def initial_state(self, rng: random.Random) -> List[int]:
                state = [0] * self._total_eventos
                limites = self._limites_uso[:]
                indices_eventos = list(range(self._total_eventos))
                indices_eventos.sort(key=lambda idx: self._dificuldades[idx], reverse=True)

                for indice in indices_eventos:
                    candidatos = [i for i in range(self._quantidade_runas) if limites[i] > 0]
                    if not candidatos:
                        raise ValueError("Sem runas suficientes para alocar todos os eventos.")
                    escolhido = max(candidatos, key=lambda i: (self._poderes[i], rng.random()))
                    state[indice] = 1 << escolhido
                    limites[escolhido] -= 1

                if self._quantidade_runas and all(limite <= 0 for limite in limites):
                    for indice in reversed(indices_eventos):
                        if state[indice] & (1 << self._indice_reservado):
                            alternativas = [
                                i for i in range(self._quantidade_runas) if i != self._indice_reservado
                            ]
                            if alternativas:
                                escolhido = max(alternativas, key=lambda i: (self._poderes[i], rng.random()))
                                state[indice] = 1 << escolhido
                                break

                return state

            def _custo(self, state: Sequence[int]) -> float:
                usos = [0] * self._quantidade_runas
                custo_total = 0.0
                for indice_evento, mask in enumerate(state):
                    potencia = self._potencia_por_mascara.get(mask, 0.0)
                    if potencia <= 0.0:
                        return math.inf
                    for i in range(self._quantidade_runas):
                        if mask & (1 << i):
                            usos[i] += 1
                            if usos[i] > self._limites_uso[i]:
                                return math.inf
                    custo_total += self._dificuldades[indice_evento] / potencia
                if self._quantidade_runas and all(
                    usos[i] >= self._usos_maximos[i] for i in range(self._quantidade_runas)
                ):
                    return math.inf
                return custo_total

            def value(self, state: Sequence[int]) -> float:
                custo = self._custo(state)
                if math.isinf(custo):
                    return float("-inf")
                return -custo

            def random_successor(self, state: Sequence[int], rng: random.Random) -> List[int]:
                novo = list(state)
                indice_evento = rng.randrange(self._total_eventos)
                mask = novo[indice_evento]
                escolha = rng.random()
                if escolha < 0.33:
                    bit = 1 << rng.randrange(self._quantidade_runas)
                    mask ^= bit
                elif escolha < 0.66:
                    bit = 1 << rng.randrange(self._quantidade_runas)
                    mask |= bit
                else:
                    mask = rng.choice(self._mascaras_validas)
                if mask == 0:
                    mask = 1 << rng.randrange(self._quantidade_runas)
                novo[indice_evento] = mask
                return novo

            def custo(self, state: Sequence[int]) -> float:
                custo = self._custo(state)
                if math.isinf(custo):
                    raise ValueError("Estado inválido avaliado durante o pós-processamento.")
                return custo

        problema = AlocacaoRunasProblem()
        iteracoes_maximas = max(5000, total_eventos * 800)
        temperatura_inicial = 8.0
        fator_resfriamento = 0.995
        temperatura_minima = 1e-3

        melhor_estado: List[int] | None = None
        melhor_valor = float("-inf")
        melhor_custo = math.inf
        tentativas = max(6, total_eventos)

        for tentativa in range(tentativas):
            rng = random.Random((tentativa + 1) * 9721)
            schedule = geometric_schedule(temperatura_inicial, fator_resfriamento, temperatura_minima, iteracoes_maximas)
            self._log(f"Simulated Annealing - tentativa {tentativa + 1}/{tentativas}")
            try:
                estado, valor = simulated_annealing(problema, schedule, rng=rng, max_steps=iteracoes_maximas)
            except ValueError:
                continue
            if valor > melhor_valor:
                melhor_valor = valor
                melhor_estado = list(estado)
                melhor_custo = problema.custo(estado)

        if melhor_estado is None or math.isinf(melhor_custo):
            raise ValueError("Falha ao encontrar alocação de runas válida com Simulated Annealing.")

        self._log(f"Melhor custo encontrado pelo Simulated Annealing: {melhor_custo:.2f}.")
        execucoes: List[ExecucaoEventoPlanejada] = []
        for indice_evento, mask in enumerate(melhor_estado):
            indices_runas = [i for i in range(quantidade_runas) if mask & (1 << i)]
            if not indices_runas:
                raise ValueError("Solução inválida: evento sem runas alocadas.")
            potencia = potencia_por_mascara.get(mask, 0.0)
            if potencia <= 0.0:
                raise ValueError("Solução inválida: potência zero.")
            duracao = ordem_eventos[indice_evento].info.dificuldade / potencia
            execucoes.append(
                ExecucaoEventoPlanejada(
                    evento=ordem_eventos[indice_evento],
                    indices_runas=tuple(indices_runas),
                    duracao=duracao,
                )
            )

        return execucoes, melhor_custo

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
