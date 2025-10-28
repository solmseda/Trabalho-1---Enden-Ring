"""Interface gráfica em Pygame para exibir o mapa, logs e animações da busca.

Gerencia o desenho do grid, estados visitados, fronteira, caminho ótimo, além de
botões de interação e uma área de logs. Recebe o plano do agente, anima a busca,
mostra o custo acumulado e integra-se com o planejador via callbacks de status.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from queue import SimpleQueue
from typing import Callable, Deque, Dict, Iterable, List, Sequence, Tuple

import pygame

from dados_mapa import DadosMapa, Vetor2
from planejador_agente import ResumoPlano

Cor = Tuple[int, int, int]
CorComAlpha = Tuple[int, int, int, int]

CORES_TERRENO: Dict[str, Cor] = {
    "M": (139, 69, 19),
    "A": (65, 105, 225),
    "N": (224, 248, 255),
    "F": (34, 139, 34),
    "D": (210, 180, 140),
    "R": (128, 128, 128),
    ".": (245, 245, 245),
    "#": (0, 0, 0),
}

COR_EVENTO: Cor = (255, 214, 0)
COR_INICIO: Cor = (255, 222, 0)
COR_DESTINO: Cor = (219, 17, 58)
COR_VISITADOS: CorComAlpha = (64, 105, 225, 64)
COR_FRONTEIRA: CorComAlpha = (255, 214, 0, 102)
COR_CAMINHO: CorComAlpha = (219, 17, 58, 115)
COR_CAMINHO_COMPLETO: CorComAlpha = (219, 17, 58, 38)
COR_AGENTE: Cor = (255, 140, 0)
COR_BOTAO: Cor = (52, 73, 94)
COR_BOTAO_DESABILITADO: Cor = (90, 90, 90)
COR_BOTAO_BORDA: Cor = (236, 240, 241)
COR_TEXTO_BOTAO: Cor = (245, 245, 245)


@dataclass(frozen=True)
class QuadroExploracao:
    reset: bool
    atual: Vetor2 | None = None
    fronteira: Tuple[Vetor2, ...] = ()


@dataclass
class BotaoUI:
    identificador: str
    rotulo: str
    retangulo: pygame.Rect
    acao: Callable[[], None]
    habilitado: bool = True
    visivel: bool = True


class VisualizadorMapa:
    def __init__(self, mapa: DadosMapa, plano: ResumoPlano | None = None, duracao_passo: float = 0.2) -> None:
        self._mapa = mapa
        self._duracao_passo = duracao_passo

        tamanho_celula = max(1, min(8, 1280 // max(1, mapa.colunas)))
        self._tamanho_celula = tamanho_celula
        self._margem = 40

        self._superficie_mapa = self._criar_superficie_mapa()
        largura_mapa = self._superficie_mapa.get_width()
        altura_mapa = self._superficie_mapa.get_height()
        self._largura_janela = max(largura_mapa + self._margem * 2, 1280)
        self._altura_resumo_painel = 150
        altura_resumo = self._altura_resumo_painel 
        self._altura_janela = max(altura_mapa + self._margem * 2 + altura_resumo, 720)
        
        self._painel_y_inicio = self._altura_janela - self._altura_resumo_painel 

        deslocamento_x = (self._largura_janela - largura_mapa) // 2
        deslocamento_y = self._margem
        self._retangulo_mapa = self._superficie_mapa.get_rect(topleft=(deslocamento_x, deslocamento_y))

        self._fonte = pygame.font.SysFont("consolas", 18)
        self._fonte_pequena = pygame.font.SysFont("consolas", 14)

        self._linhas_resumo: List[str] = []
        self._texto_status: str = ""

        self._plano: ResumoPlano | None = None
        self._quadros: List[QuadroExploracao] = []
        self._indice_quadro = -1
        self._acumulador_tempo = 0.0
        self._animando_busca = False
        self._animando_caminho = False
        self._resultado_final = False

        self._visitados_animados: set[Vetor2] = set()
        self._fronteira_animada: set[Vetor2] = set()
        self._posicao_atual: Vetor2 | None = None
        self._indice_caminho = -1

        self._cache_celula: Dict[CorComAlpha, pygame.Surface] = {}

        self._botoes: List[BotaoUI] = []
        self._layout_botoes: Tuple[int, int, int] = (220, 44, 16)

        self._logs: Deque[str] = deque(maxlen=20)
        self._logs_pendentes: SimpleQueue[str] = SimpleQueue()

        self._scroll_texto_y = 0  
        self._altura_conteudo_texto = 0  
        
        if plano is not None:
            self.definir_plano(plano)

    @property
    def tamanho_janela(self) -> Tuple[int, int]:
        return self._largura_janela, self._altura_janela

    def definir_resumo(self, linhas: Sequence[str]) -> None:
        self._linhas_resumo = list(linhas)

    def definir_status(self, texto: str) -> None:
        self._texto_status = texto

    def definir_plano(self, plano: ResumoPlano) -> None:
        self._plano = plano
        self._quadros = self._preparar_quadros(plano)
        self._indice_quadro = -1
        self._acumulador_tempo = 0.0
        self._animando_busca = False
        self._animando_caminho = False
        self._resultado_final = False
        self._visitados_animados.clear()
        self._fronteira_animada.clear()
        self._posicao_atual = None
        self._indice_caminho = -1

    def possui_plano(self) -> bool:
        return self._plano is not None

    def atualizar_layout_botoes(self) -> None:
        self._reorganizar_botoes()

    @property
    def animacao_em_andamento(self) -> bool:
        return self._animando_busca or self._animando_caminho

    def enfileirar_log(self, mensagem: str) -> None:
        self._logs_pendentes.put(mensagem)

    def processar_logs_pendentes(self) -> None:
        while not self._logs_pendentes.empty():
            mensagem = self._logs_pendentes.get()
            self._logs.append(mensagem)

    def configurar_botoes(
        self,
        botoes: Sequence[Tuple[str, str, Callable[[], None]]],
        largura: int = 220,
        altura: int = 30,
        espacamento: int = 16,
    ) -> Dict[str, BotaoUI]:
        self._layout_botoes = (largura, altura, espacamento)
        self._botoes = []
        for identificador, rotulo, acao in botoes:
            ret = pygame.Rect(0, 0, largura, altura)
            self._botoes.append(
                BotaoUI(identificador=identificador, rotulo=rotulo, retangulo=ret, acao=acao)
            )
        self._reorganizar_botoes()
        return {botao.identificador: botao for botao in self._botoes}

    def processar_clique(self, posicao: Tuple[int, int]) -> None:
        for botao in self._botoes:
            if botao.visivel and botao.habilitado and botao.retangulo.collidepoint(posicao):
                botao.acao()
                break
                
    def parar_animacao(self) -> bool:
        if not self.animacao_em_andamento:
            return False
        self._animando_busca = False
        self._animando_caminho = False
        self._texto_status = "Animação interrompida."
        return True

    def iniciar_busca_animada(self) -> bool:
        if self._plano is None:
            self._texto_status = "Calcule o plano antes de animar."
            return False
        if not self._quadros:
            self.mostrar_resultado_final()
            return True
        self._animando_busca = True
        self._animando_caminho = False
        self._resultado_final = False
        self._visitados_animados.clear()
        self._fronteira_animada.clear()
        self._posicao_atual = None
        self._indice_caminho = -1
        self._indice_quadro = -1
        self._acumulador_tempo = 0.0
        self._texto_status = "Animando passos da busca A*..."
        return True

    def animar_caminho_otimo(self) -> bool:
        if self._plano is None or not self._plano.caminho_completo:
            self._texto_status = "Calcule o plano para visualizar o trajeto."
            return False
        self._animando_busca = False
        self._animando_caminho = True
        self._resultado_final = False
        self._acumulador_tempo = 0.0
        self._indice_caminho = 0
        self._texto_status = "Animando trajeto ótimo encontrado."
        return True

    def mostrar_resultado_final(self) -> bool:
        if self._plano is None:
            self._texto_status = "Calcule o plano para visualizar o caminho."
            return False
        self._animando_busca = False
        self._animando_caminho = False
        self._resultado_final = True
        self._indice_quadro = len(self._quadros)
        self._visitados_animados = set(self._plano.visitados)
        self._fronteira_animada = set(self._plano.fronteira)
        if self._plano.caminho_completo:
            self._posicao_atual = self._plano.caminho_completo[-1]
            self._indice_caminho = len(self._plano.caminho_completo) - 1
        else:
            self._posicao_atual = None
            self._indice_caminho = -1
        self._texto_status = "Resultado final exibido."
        return True

    def atualizar(self, delta_tempo: float) -> None:
        if self._plano is None:
            return

        if self._animando_busca:
            self._acumulador_tempo += delta_tempo
            if self._acumulador_tempo >= self._duracao_passo:
                self._acumulador_tempo -= self._duracao_passo
                if not self._avancar_quadro():
                    self._animando_busca = False
                    if self._plano and self._plano.caminho_completo:
                        self._animando_caminho = True
                        self._indice_caminho = 0
                        self._acumulador_tempo = 0.0
                        self._texto_status = "Busca concluída. Animando trajeto ótimo."
                    else:
                        self._resultado_final = True
                        self._texto_status = "Busca concluída."
        elif self._animando_caminho and self._plano:
            self._acumulador_tempo += delta_tempo
            if self._acumulador_tempo >= self._duracao_passo:
                self._acumulador_tempo -= self._duracao_passo
                if self._indice_caminho < len(self._plano.caminho_completo) - 1:
                    self._indice_caminho += 1
                else:
                    self._animando_caminho = False
                    self._resultado_final = True
                    self._texto_status = "Trajeto completo exibido."

    def desenhar(self, superficie: pygame.Surface) -> None:
        self.processar_logs_pendentes()
        superficie.fill((18, 18, 18))
        superficie.blit(self._superficie_mapa, self._retangulo_mapa)

        visitados: Iterable[Vetor2] = ()
        fronteira: Iterable[Vetor2] = ()

        if self._plano is not None:
            visitados = self._plano.visitados if not self._animando_busca else tuple(self._visitados_animados)
            fronteira = self._plano.fronteira if not self._animando_busca else tuple(self._fronteira_animada)

            if self._plano.caminho_completo:
                self._desenhar_celulas(superficie, self._plano.caminho_completo, COR_CAMINHO_COMPLETO)

            if self._indice_caminho >= 0:
                caminho_parcial = self._plano.caminho_completo[: self._indice_caminho + 1]
                self._desenhar_celulas(superficie, caminho_parcial, COR_CAMINHO)

        self._desenhar_celulas(superficie, visitados, COR_VISITADOS)
        self._desenhar_celulas(superficie, fronteira, COR_FRONTEIRA)

        posicao_agente = self._posicao_atual
        if (
            self._plano is not None
            and posicao_agente is None
            and self._indice_caminho >= 0
            and self._plano.caminho_completo
        ):
            posicao_agente = self._plano.caminho_completo[self._indice_caminho]

        if posicao_agente:
            self._desenhar_agente(superficie, posicao_agente)

        base_botoes = self._desenhar_botoes(superficie)

        clip_rect = pygame.Rect(0, base_botoes, self._largura_janela, self._altura_janela - base_botoes)
        superficie.set_clip(clip_rect) 

        y_texto = base_botoes + 12 + self._scroll_texto_y
        if self._texto_status:
            status = self._fonte.render(self._texto_status, True, (235, 235, 235))
            ret_status = status.get_rect()
            ret_status.topleft = (self._margem, y_texto)
            superficie.blit(status, ret_status)
            y_texto += status.get_height() + 6

        custo_caminho = self._custo_caminho_atual()
        if custo_caminho is not None:
            texto_custo = self._fonte.render(
                f"Custo acumulado do trajeto: {custo_caminho:.2f}", True, (235, 235, 235)
            )
            superficie.blit(texto_custo, (self._margem, y_texto))
            y_texto += texto_custo.get_height() + 12
        else:
            y_texto += 12

        if self._logs:
            titulo_logs = self._fonte.render("Logs:", True, (235, 235, 235))
            superficie.blit(titulo_logs, (self._margem, y_texto))
            y_texto += titulo_logs.get_height() + 6
            for mensagem in reversed(self._logs):
                render = self._fonte_pequena.render(mensagem, True, (210, 210, 210))
                superficie.blit(render, (self._margem + 8, y_texto))
                y_texto += render.get_height() + 4
            y_texto += 12
        else:
            y_texto += 8

        y_texto += 20
        for linha in self._linhas_resumo:
            render = self._fonte_pequena.render(linha, True, (210, 210, 210))
            superficie.blit(render, (self._margem, y_texto)) 
            y_texto += render.get_height() + 4 

        superficie.set_clip(None) 

        altura_total = (y_texto - self._scroll_texto_y) - (base_botoes + 12) 
        self._altura_conteudo_texto = altura_total 

    def _avancar_quadro(self) -> bool:
        self._indice_quadro += 1
        if self._indice_quadro >= len(self._quadros):
            return False

        quadro = self._quadros[self._indice_quadro]
        if quadro.reset:
            self._visitados_animados.clear()
            self._fronteira_animada.clear()
            self._posicao_atual = None
            return True

        assert quadro.atual is not None
        self._visitados_animados.add(quadro.atual)
        self._fronteira_animada = set(quadro.fronteira)
        self._posicao_atual = quadro.atual
        return True

    def _criar_superficie_mapa(self) -> pygame.Surface:
        largura = self._mapa.colunas * self._tamanho_celula
        altura = self._mapa.linhas * self._tamanho_celula
        superficie = pygame.Surface((largura, altura))

        for y in range(self._mapa.linhas):
            for x in range(self._mapa.colunas):
                simbolo_original = self._mapa.grade_original[y][x]
                simbolo_terreno = self._mapa.grade_terreno[y][x]
                cor = CORES_TERRENO.get(simbolo_terreno, CORES_TERRENO["."])

                if simbolo_original in self._mapa.posicoes_eventos:
                    cor = COR_EVENTO
                elif simbolo_original == "I":
                    cor = COR_INICIO
                elif simbolo_original == "Z":
                    cor = COR_DESTINO

                ret = pygame.Rect(
                    x * self._tamanho_celula,
                    y * self._tamanho_celula,
                    self._tamanho_celula,
                    self._tamanho_celula,
                )
                superficie.fill(cor, ret)

        return superficie

    def _preparar_quadros(self, plano: ResumoPlano | None) -> List[QuadroExploracao]:
        if plano is None:
            return []
        quadros: List[QuadroExploracao] = []
        primeiro_segmento = True
        for segmento in plano.segmentos:
            passos = segmento.resultado.passos_exploracao
            if not passos:
                continue
            if not primeiro_segmento:
                quadros.append(QuadroExploracao(reset=True))
            primeiro_segmento = False
            for passo in passos:
                quadros.append(
                    QuadroExploracao(
                        reset=False,
                        atual=passo.atual,
                        fronteira=tuple(passo.fronteira),
                    )
                )
        return quadros

    def _desenhar_celulas(self, superficie: pygame.Surface, posicoes: Iterable[Vetor2], cor: CorComAlpha) -> None:
        overlay = self._cache_celula.get(cor)
        if overlay is None:
            overlay = pygame.Surface((self._tamanho_celula, self._tamanho_celula), pygame.SRCALPHA)
            overlay.fill(cor)
            self._cache_celula[cor] = overlay

        for x, y in posicoes:
            ret = overlay.get_rect()
            ret.topleft = (
                self._retangulo_mapa.left + x * self._tamanho_celula,
                self._retangulo_mapa.top + y * self._tamanho_celula,
            )
            superficie.blit(overlay, ret)

    def _desenhar_agente(self, superficie: pygame.Surface, posicao: Vetor2) -> None:
        centro_x = self._retangulo_mapa.left + posicao[0] * self._tamanho_celula + self._tamanho_celula // 2
        centro_y = self._retangulo_mapa.top + posicao[1] * self._tamanho_celula + self._tamanho_celula // 2
        raio = max(2, self._tamanho_celula // 2)
        pygame.draw.circle(superficie, COR_AGENTE, (centro_x, centro_y), raio)

    def _reorganizar_botoes(self) -> None:
        if not self._botoes:
            return
        largura, altura, espacamento = self._layout_botoes
        base_x = self._margem
        base_y = self._painel_y_inicio  

        visiveis = [botao for botao in self._botoes if botao.visivel]
        for indice, botao in enumerate(visiveis):
            x = base_x + indice * (largura + espacamento)
            botao.retangulo = pygame.Rect(x, base_y, largura, altura)

    def _desenhar_botoes(self, superficie: pygame.Surface) -> int:
        visiveis = [botao for botao in self._botoes if botao.visivel]
        if not visiveis:
            return self._painel_y_inicio 
        
        ultimo_y = self._painel_y_inicio

        for botao in visiveis:
            cor = COR_BOTAO if botao.habilitado else COR_BOTAO_DESABILITADO
            pygame.draw.rect(superficie, cor, botao.retangulo, border_radius=6)
            pygame.draw.rect(superficie, COR_BOTAO_BORDA, botao.retangulo, width=2, border_radius=6)

            texto = self._fonte.render(botao.rotulo, True, COR_TEXTO_BOTAO)
            ret_texto = texto.get_rect(center=botao.retangulo.center)
            superficie.blit(texto, ret_texto)

            ultimo_y = max(ultimo_y, botao.retangulo.bottom)

        return ultimo_y
    
    def processar_scroll(self, evento: pygame.event.Event) -> None:
        """Processa eventos de MOUSEWHEEL para rolar o painel de texto."""
        posicao_mouse = pygame.mouse.get_pos()
        if posicao_mouse[1] > self._painel_y_inicio:
            self._scroll_texto_y += evento.y * 25  

            self._scroll_texto_y = min(0, self._scroll_texto_y)

            altura_visivel_painel = self._altura_janela - self._painel_y_inicio
            
            limite_inferior = min(0, altura_visivel_painel - self._altura_conteudo_texto - self._margem)
            
            self._scroll_texto_y = max(limite_inferior, self._scroll_texto_y)

    def _custo_caminho_atual(self) -> float | None:
        if self._plano is None or not self._plano.custos_cumulativos:
            return None

        if 0 <= self._indice_caminho < len(self._plano.custos_cumulativos):
            return self._plano.custos_cumulativos[self._indice_caminho]

        if self._resultado_final:
            return self._plano.custos_cumulativos[-1]

        return None
