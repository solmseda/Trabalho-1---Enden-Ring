"""Ponto de entrada do aplicativo com interface Pygame.

Carrega o mapa, monta o planejador e apresenta a interface gráfica que permite
executar o A*, acompanhar os logs, visualizar a animação da busca e o trajeto final.
Coordena também a execução assíncrona do planejamento e a interação com o usuário.
"""
from __future__ import annotations

import sys
from pathlib import Path
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Dict, Iterable, List, Optional, Sequence

import pygame

from eventos import BaseEventos, EventoMundo
from dados_mapa import DadosMapa
from planejador_agente import PlanejadorAgente, ResumoPlano, Runa
from visualizador_mapa import BotaoUI, VisualizadorMapa


def main(argv: Sequence[str] | None = None) -> int:
    argumentos = list(argv) if argv is not None else sys.argv[1:]
    try:
        caminho_mapa = localizar_arquivo_mapa(argumentos)
    except FileNotFoundError as exc:
        print(f"[ERRO] Falha ao localizar o mapa: {exc}")
        return 1

    try:
        mapa = DadosMapa(caminho_mapa)
    except Exception as exc:
        print(f"[ERRO] Falha ao carregar o mapa: {exc}")
        return 1

    eventos = carregar_eventos(mapa)
    runas = criar_runas_padrao()
    planejador = PlanejadorAgente(mapa, runas, eventos)

    pygame.init()
    pygame.display.set_caption("Trabalho 1 – Busca A* (Pygame)")

    visualizador = VisualizadorMapa(mapa)
    visualizador.definir_status("Pronto. Clique em 'Executar A *'.")
    visualizador.definir_resumo(["Aguardando execução do A*.", "- Utilize o botão 'Executar A *'."])
    planejador.definir_callback_log(visualizador.enfileirar_log)
    visualizador.enfileirar_log("Aplicação iniciada.")

    botoes: Dict[str, BotaoUI] = {}
    executor = ThreadPoolExecutor(max_workers=1)
    planejamento_future: Optional[Future[ResumoPlano]] = None

    def acao_executar() -> None:
        nonlocal planejamento_future
        if planejamento_future and not planejamento_future.done():
            return
        if visualizador.animacao_em_andamento:
            visualizador.definir_status("Pare a animação antes de executar novamente.")
            return
        botoes["executar"].habilitado = False
        botoes["animar"].habilitado = False

        def executar_planejamento() -> ResumoPlano:
            visualizador.enfileirar_log("Executando A*...")
            return planejador.construir_plano()

        visualizador.definir_status("Executando A*, aguarde...")
        planejamento_future = executor.submit(executar_planejamento)

    def acao_animar() -> None:
        if visualizador.iniciar_busca_animada():
            botoes["animar"].habilitado = False
            botoes["executar"].habilitado = False
            botoes["parar"].visivel = True
            botoes["parar"].habilitado = True
            visualizador.atualizar_layout_botoes()
            visualizador.enfileirar_log("Executando animação.")

    def acao_parar() -> None:
        if visualizador.parar_animacao():
            botoes["parar"].habilitado = False
            botoes["parar"].visivel = False
            visualizador.atualizar_layout_botoes()
            if visualizador.possui_plano():
                visualizador.mostrar_resultado_final()
                visualizador.definir_status("Animação interrompida. Resultado final exibido.")
                botoes["animar"].habilitado = True
                botoes["executar"].habilitado = True

    botoes = visualizador.configurar_botoes(
        [
            ("executar", "Executar A *", acao_executar),
            ("animar", "Mostrar animação", acao_animar),
            ("parar", "Parar Animação", acao_parar),
        ]
    )
    botoes["animar"].habilitado = False
    botoes["parar"].habilitado = False
    botoes["parar"].visivel = False
    visualizador.atualizar_layout_botoes()

    tela = pygame.display.set_mode(visualizador.tamanho_janela)
    relogio = pygame.time.Clock()

    executando = True
    while executando:
        delta = relogio.tick(60) / 1000.0
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                executando = False
            elif evento.type == pygame.KEYDOWN:
                if evento.key == pygame.K_ESCAPE:
                    executando = False
            elif evento.type == pygame.MOUSEBUTTONDOWN and evento.button == 1:
                visualizador.processar_clique(evento.pos)
            elif evento.type == pygame.MOUSEWHEEL:
                visualizador.processar_scroll(evento)

        visualizador.atualizar(delta)

        if planejamento_future and planejamento_future.done():
            try:
                plano = planejamento_future.result()
            except Exception as exc:
                visualizador.definir_status(f"[ERRO] Planejamento falhou: {exc}")
                visualizador.enfileirar_log(f"Erro durante o planejamento: {exc}")
            else:
                imprimir_resumo(plano, runas)
                visualizador.definir_plano(plano)
                visualizador.definir_resumo(construir_resumo_textual(plano, runas))
                visualizador.mostrar_resultado_final()
                visualizador.definir_status("Plano executado. Clique em 'Mostrar animação' para ver passo a passo.")
                visualizador.enfileirar_log("Planejamento finalizado com sucesso.")
                botoes["animar"].habilitado = True
                botoes["executar"].habilitado = True
            finally:
                planejamento_future = None

        if visualizador.animacao_em_andamento:
            if not botoes["parar"].visivel:
                botoes["parar"].visivel = True
                visualizador.atualizar_layout_botoes()
            botoes["executar"].habilitado = False
            botoes["animar"].habilitado = False
            botoes["parar"].habilitado = True
        else:
            if planejamento_future and not planejamento_future.done():
                botoes["executar"].habilitado = False
                botoes["animar"].habilitado = False
                botoes["parar"].habilitado = False
            else:
                if botoes["parar"].visivel:
                    botoes["parar"].visivel = False
                    visualizador.atualizar_layout_botoes()
                botoes["executar"].habilitado = True
                botoes["parar"].habilitado = False
                if visualizador.possui_plano():
                    botoes["animar"].habilitado = True
                else:
                    botoes["animar"].habilitado = False

        visualizador.desenhar(tela)
        pygame.display.flip()

    pygame.quit()
    executor.shutdown(wait=False)
    return 0


def carregar_eventos(mapa: DadosMapa) -> List[EventoMundo]:
    eventos: List[EventoMundo] = []
    for info in BaseEventos.Eventos:
        posicao = mapa.posicoes_eventos.get(info.marcador)
        if posicao is None:
            raise ValueError(f"Evento {info.marcador} não encontrado no mapa.")
        eventos.append(EventoMundo(info=info, posicao=posicao))
    return eventos


def criar_runas_padrao() -> List[Runa]:
    return [
        Runa("Runa Maior de Godrick", 1.6),
        Runa("Runa Maior de Radahn", 1.4),
        Runa("Runa Maior de Morgott", 1.3),
        Runa("Runa Maior de Malenia", 1.2),
        Runa("Runa Maior de Rykard", 1.0),
    ]


def imprimir_resumo(plano: ResumoPlano, runas: Sequence[Runa]) -> None:
    print("==== Resumo do Plano Encontrado ====")
    print(f"Custo deslocamento: {plano.custo_trajeto:.2f}")
    print(f"Custo eventos: {plano.custo_eventos:.2f}")
    print(f"Custo total: {plano.custo_total:.2f}\n")
    print("Ordem dos eventos e runas utilizadas:")
    for execucao in plano.execucoes_eventos:
        runas_usadas = ", ".join(runas[i].nome for i in execucao.indices_runas)
        marcador = execucao.evento.info.marcador
        nome = execucao.evento.info.nome
        print(f" - {marcador} | {nome}: [{runas_usadas}] -> tempo {execucao.duracao:.2f}")

    print("\nUso das runas:")
    for indice, runa in enumerate(runas):
        usados = plano.uso_runas[indice] if indice < len(plano.uso_runas) else 0
        print(f" - {runa.nome}: usados {usados} / {runa.usos_maximos}")

    print(f"\nTotal de passos no caminho: {len(plano.caminho_completo)}\n")


def construir_resumo_textual(plano: ResumoPlano, runas: Sequence[Runa]) -> List[str]:
    linhas = [
        "Trabalho 1 – Busca A* (Pygame)",
        f"Custo total: {plano.custo_total:.2f} (rota: {plano.custo_trajeto:.2f}, eventos: {plano.custo_eventos:.2f})",
        f"Passos no caminho: {len(plano.caminho_completo)}",
        "",
        "Uso das runas:",
    ]

    for indice, runa in enumerate(runas):
        usados = plano.uso_runas[indice] if indice < len(plano.uso_runas) else 0
        linhas.append(f"- {runa.nome}: {usados} / {runa.usos_maximos}")

    linhas.append("")
    linhas.append("Próximos eventos:")
    for execucao in plano.execucoes_eventos[:5]:
        runas_usadas = ", ".join(runas[i].nome for i in execucao.indices_runas)
        linhas.append(f"- {execucao.evento.info.marcador}: {execucao.duracao:.1f} min [{runas_usadas}]")

    if len(plano.execucoes_eventos) > 5:
        linhas.append("...")

    linhas.append("")
    linhas.append("Mapa: azul = visitados, dourado = fronteira, vermelho = caminho, círculo laranja = agente.")
    return linhas


def localizar_arquivo_mapa(argumentos: Iterable[str]) -> Path:
    argumentos = list(argumentos)
    if argumentos:
        caminho = Path(argumentos[0]).expanduser()
        if caminho.is_file():
            return caminho
        raise FileNotFoundError(caminho)

    base = Path(__file__).resolve().parent
    candidatos = [
        base / "mapa_t1_instancia.txt",
        base / "Assets" / "mapa_t1_instancia.txt",
        base.parent / "Assets" / "mapa_t1_instancia.txt",
    ]

    for candidato in candidatos:
        if candidato.is_file():
            return candidato

    raise FileNotFoundError("Nenhum arquivo de mapa encontrado nos caminhos padrão.")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
