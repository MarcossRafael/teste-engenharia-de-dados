"""Reconstrução do estado atual de cada pedido a partir do log de eventos.

Ideia central: cada evento traz o retrato completo do pedido naquele momento
(status, valor, cliente). Então o estado atual = o último evento no tempo.
A ordem do arquivo é a ordem de chegada da fila, não a ordem dos fatos:
por isso ordenamos por atualizado_em e nunca pela posição da linha.
"""
import pandas as pd

COLUNAS_DE_CONTEUDO = ["id_pedido", "id_cliente", "status", "valor_total", "atualizado_em", "operacao"]


def remover_duplicatas_exatas(eventos):
    """A fila entrega 'pelo menos uma vez': o mesmo evento pode chegar 2x.
    Duplicata = todas as colunas de conteúdo iguais (o nº da linha não conta).
    Mantém a primeira ocorrência no arquivo, só para a saída ser determinística."""
    duplicada = eventos.duplicated(subset=COLUNAS_DE_CONTEUDO, keep="first")
    return eventos[~duplicada].copy(), eventos[duplicada].copy()


def ordenar_cronologicamente(eventos):
    """Ordena por pedido e momento do evento. A linha do arquivo entra só como
    último critério para a execução ser determinística; empates de horário com
    conteúdo diferente são tratados como ambíguos (ver estado_do_pedido)."""
    return eventos.sort_values(["id_pedido", "atualizado_em", "linha_arquivo"]).reset_index(drop=True)


def herdar_valor_vazio(eventos_do_pedido):
    """3 alterações chegaram sem valor_total. Interpreto como 'valor não mudou'
    (a alteração foi só de status) e herdo o último valor conhecido do pedido.
    Marco a linha para que isso fique visível no diagnóstico."""
    eventos = eventos_do_pedido.copy()
    eventos["valor_herdado"] = eventos["valor_total"].isna()
    eventos["valor_total"] = eventos["valor_total"].ffill()
    return eventos


def estado_do_pedido(eventos_do_pedido):
    """Recebe os eventos de UM pedido, já sem duplicatas e em ordem cronológica,
    e devolve o estado atual + colunas de diagnóstico."""
    eventos = herdar_valor_vazio(eventos_do_pedido)
    ultimo_momento = eventos["atualizado_em"].iloc[-1]
    finais = eventos[eventos["atualizado_em"] == ultimo_momento]
    anteriores = eventos[eventos["atualizado_em"] < ultimo_momento]

    # Se dois eventos diferentes têm exatamente o mesmo horário, não há como saber
    # qual aconteceu por último. Guardo todos como candidatos em vez de escolher um.
    candidatos = [
        {"status": r.status, "valor_total": r.valor_total, "id_cliente": r.id_cliente, "operacao": r.operacao}
        for r in finais.itertuples()
    ]
    empate = len(candidatos) > 1

    operacoes = list(eventos["operacao"])
    houve_d_seguido_de_i = any(
        operacoes[i] == "D" and "I" in operacoes[i + 1:] for i in range(len(operacoes))
    )
    excluido_no_fim = all(c["operacao"] == "D" for c in candidatos)

    unico = candidatos[0] if not empate else {"status": None, "valor_total": None, "id_cliente": None}
    return {
        "id_pedido": eventos["id_pedido"].iloc[0],
        "existe_no_fim": not excluido_no_fim,
        "status": unico["status"],
        "valor_total": unico["valor_total"],
        "id_cliente": unico["id_cliente"],
        "ultimo_evento_em": ultimo_momento,
        "operacao_final": "/".join(sorted({c["operacao"] for c in candidatos})),
        "qtd_eventos": len(eventos),
        "teve_insert": "I" in operacoes,
        "captura_tardia": operacoes[0] != "I",
        "recriado_apos_exclusao": houve_d_seguido_de_i,
        "foi_excluido_alguma_vez": "D" in operacoes,
        "cliente_mudou": eventos["id_cliente"].nunique() > 1,
        "valor_herdado_no_fim": bool(finais["valor_herdado"].any()),
        "empate_no_ultimo_evento": empate,
        "candidatos": candidatos,
        # Retratos anteriores do pedido: usados para explicar a causa de uma divergência
        # (ex.: o destino parou num evento antigo).
        "estados_anteriores": [
            {"status": r.status, "valor_total": r.valor_total, "id_cliente": r.id_cliente, "operacao": r.operacao}
            for r in anteriores.itertuples()
        ],
    }


def reconstruir_estado_atual(eventos_normalizados):
    """Pipeline da reconstrução. Devolve (estado_por_pedido, duplicatas_removidas)."""
    sem_duplicatas, duplicatas = remover_duplicatas_exatas(eventos_normalizados)
    ordenados = ordenar_cronologicamente(sem_duplicatas)
    estados = [estado_do_pedido(grupo) for _, grupo in ordenados.groupby("id_pedido", sort=True)]
    estado = pd.DataFrame(estados)
    contagem_dup = duplicatas.groupby("id_pedido").size()
    estado["qtd_duplicatas_removidas"] = estado["id_pedido"].map(contagem_dup).fillna(0).astype(int)
    return estado, duplicatas
