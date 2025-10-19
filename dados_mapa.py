"""Carregamento e manipulação do mapa principal do trabalho.

Responsável por ler a matriz 137x320 a partir de arquivo texto, identificar
eventos, início e destino, normalizar símbolos de terreno e oferecer utilitários
para navegação (custos, vizinhos, limites). Essas informações alimentam o A*
e a visualização.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, List, Sequence, Tuple

Vetor2 = Tuple[int, int]


@dataclass(frozen=True)
class InfoTerreno:
    simbolo: str
    custo: float
    descricao: str


class DadosMapa:
    MarcadoresEventos: Sequence[str] = (
        "1",
        "2",
        "3",
        "4",
        "5",
        "6",
        "7",
        "8",
        "9",
        "0",
        "B",
        "C",
        "E",
        "G",
        "H",
        "J",
    )

    TabelaTerreno: Dict[str, InfoTerreno] = {
        "M": InfoTerreno("M", 50.0, "Montanha"),
        "A": InfoTerreno("A", 20.0, "Água"),
        "N": InfoTerreno("N", 15.0, "Neve"),
        "L": InfoTerreno("L", 15.0, "Lava"),
        "F": InfoTerreno("F", 10.0, "Floresta"),
        "D": InfoTerreno("D", 8.0, "Deserto"),
        "R": InfoTerreno("R", 5.0, "Rochoso"),
        ".": InfoTerreno(".", 1.0, "Terreno livre"),
        "#": InfoTerreno("#", float("inf"), "Blocado"),
    }

    AliasesTerreno: Dict[str, str] = {
        "f": "F",
        "I": ".",
        "Z": ".",
    }

    def __init__(self, caminho_recurso: str | Path) -> None:
        caminho = Path(caminho_recurso).expanduser()
        if not caminho.is_file():
            raise FileNotFoundError(f"Arquivo de mapa não encontrado: {caminho}")

        linhas_originais: List[List[str]] = []
        linhas_terreno: List[List[str]] = []
        posicoes_eventos: Dict[str, Vetor2] = {}
        inicio: Vetor2 | None = None
        destino: Vetor2 | None = None

        with caminho.open("r", encoding="utf-8") as arquivo:
            for y, linha_bruta in enumerate(arquivo):
                linha = linha_bruta.rstrip("\n")
                if not linha:
                    continue

                linha_original = list(linha)
                linha_terreno: List[str] = []

                for x, simbolo in enumerate(linha_original):
                    simbolo_terreno: str
                    if simbolo in self.MarcadoresEventos:
                        posicoes_eventos[simbolo] = (x, y)
                        simbolo_terreno = "."
                    elif simbolo == "I":
                        inicio = (x, y)
                        simbolo_terreno = "."
                    elif simbolo == "Z":
                        destino = (x, y)
                        simbolo_terreno = "."
                    else:
                        simbolo_terreno = self.AliasesTerreno.get(simbolo, simbolo)

                    if simbolo_terreno not in self.TabelaTerreno:
                        simbolo_terreno = "."

                    linha_terreno.append(simbolo_terreno)

                linhas_originais.append(linha_original)
                linhas_terreno.append(linha_terreno)

        if inicio is None:
            raise ValueError("Símbolo 'I' (início) não encontrado no mapa.")
        if destino is None:
            raise ValueError("Símbolo 'Z' (destino) não encontrado no mapa.")

        faltantes = [marcador for marcador in self.MarcadoresEventos if marcador not in posicoes_eventos]
        if faltantes:
            raise ValueError(f"Eventos ausentes no mapa: {', '.join(faltantes)}")

        self._inicio = inicio
        self._destino = destino
        self._posicoes_eventos = posicoes_eventos
        self._grade_original = linhas_originais
        self._grade_terreno = linhas_terreno
        self._custo_minimo_terreno = min(
            (info.custo for info in self.TabelaTerreno.values() if math.isfinite(info.custo) and info.custo > 0),
            default=1.0,
        )

    @property
    def inicio(self) -> Vetor2:
        return self._inicio

    @property
    def destino(self) -> Vetor2:
        return self._destino

    @property
    def linhas(self) -> int:
        return len(self._grade_original)

    @property
    def colunas(self) -> int:
        return len(self._grade_original[0]) if self._grade_original else 0

    @property
    def grade_original(self) -> List[List[str]]:
        return self._grade_original

    @property
    def grade_terreno(self) -> List[List[str]]:
        return self._grade_terreno

    @property
    def posicoes_eventos(self) -> Dict[str, Vetor2]:
        return self._posicoes_eventos

    @property
    def custo_minimo_terreno(self) -> float:
        return self._custo_minimo_terreno

    def esta_dentro(self, posicao: Vetor2) -> bool:
        x, y = posicao
        return 0 <= x < self.colunas and 0 <= y < self.linhas

    def eh_transponivel(self, posicao: Vetor2) -> bool:
        return self.obter_custo(posicao) < float("inf")

    def obter_custo(self, posicao: Vetor2) -> float:
        if not self.esta_dentro(posicao):
            return float("inf")
        x, y = posicao
        simbolo = self._grade_terreno[y][x]
        simbolo = self.AliasesTerreno.get(simbolo, simbolo)
        return self.TabelaTerreno.get(simbolo, self.TabelaTerreno["."]).custo

    def obter_vizinhos(self, posicao: Vetor2) -> Iterator[Vetor2]:
        x, y = posicao
        candidatos = ((x, y - 1), (x, y + 1), (x - 1, y), (x + 1, y))
        for candidato in candidatos:
            if self.esta_dentro(candidato) and self.eh_transponivel(candidato):
                yield candidato
