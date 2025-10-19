"""Definições dos eventos do mundo de Elden Ring para o planejamento.

Este módulo reúne a estrutura de dados e a lista estática `BaseEventos.Eventos`
com marcador, nome, dificuldade e localização de cada evento obrigatório.
As informações são usadas para posicionar os pontos no mapa e calcular a
duração das batalhas durante o planejamento.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence, Tuple

Vetor2 = Tuple[int, int]


@dataclass(frozen=True)
class InfoEvento:
    marcador: str
    nome: str
    dificuldade: int
    local: str


@dataclass(frozen=True)
class EventoMundo:
    info: InfoEvento
    posicao: Vetor2


class BaseEventos:
    Eventos: Sequence[InfoEvento] = (
        InfoEvento("1", "Despertar do Maculado", 55, "Capela da Graça, Limgrave"),
        InfoEvento("2", "Margit, o Agouro Caído", 60, "Castelo Stormveil"),
        InfoEvento("3", "Godrick, o Enxertado", 65, "Castelo Stormveil"),
        InfoEvento("4", "Rennala, Rainha da Lua Cheia", 70, "Academia de Raya Lucaria"),
        InfoEvento("5", "Contrato de Ranni", 75, "Torre de Ranni"),
        InfoEvento("6", "Festival da Guerra de Radahn", 90, "Castelo Redmane"),
        InfoEvento("7", "Derrota de Radahn", 95, "Deserto de Caelid"),
        InfoEvento("8", "Exploração de Nokron", 120, "Subterrâneo - Nokron"),
        InfoEvento("9", "Entrada em Altus Plateau", 125, "Elevador de Dectus"),
        InfoEvento("0", "Morgott, Rei Agouro", 130, "Capital Real Leyndell"),
        InfoEvento("B", "Volcano Manor e Rykard", 135, "Monte Gelmir"),
        InfoEvento("C", "Forja dos Gigantes", 150, "Montanhas dos Gigantes"),
        InfoEvento("E", "Mohg, Senhor do Sangue", 155, "Palácio de Mohgwyn"),
        InfoEvento("G", "Maliketh, a Lâmina Negra", 160, "Crumbling Farum Azula"),
        InfoEvento("H", "Godfrey / Hoarah Loux", 170, "Capital Ashen"),
        InfoEvento("J", "Radagon e a Besta Primal", 180, "Coração da Árvore-Mundo"),
    )
