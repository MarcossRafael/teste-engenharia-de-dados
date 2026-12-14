"""Comparação do estado reconstruído (origem) com a tabela analítica (destino).

Cada pedido da união dos dois arquivos cai em exatamente UMA situação:
  OK                       -> destino igual à origem
  OK_EXCLUIDO_E_AUSENTE    -> excluído na origem e corretamente fora do destino
  AMBIGUO                  -> origem não tem resposta única e o destino é compatível
                              com uma das respostas possíveis (não reportado como erro)
  DIVERGENTE               -> gera uma ou mais linhas no relatório

Uma linha do relatório = uma divergência em um campo. Um pedido com status e valor
errados gera 2 linhas; assim cada linha tem um único valor_origem/valor_destino.
"""
from decimal import Decimal

CAMPOS_COMPARADOS = ["status", "valor_total", "id_cliente"]

# Diferença de até 1 centavo é tratada como arredondamento, não como divergência.
# O pedido vai para a situação OK_DIFERENCA_DE_CENTAVO (contado à parte, não escondido).
TOLERANCIA_VALOR = Decimal("0.01")


def descrever(registro):
    """Texto curto de um retrato do pedido, para as colunas valor_origem/valor_destino."""
    return f"{registro['status']} | {registro['valor_total']} | cliente {registro['id_cliente']}"


def campos_iguais(a, b):
    """Quantos dos campos comparados coincidem entre dois retratos do pedido."""
    return sum(a[c] == b[c] for c in CAMPOS_COMPARADOS)


def escolher_par_mais_parecido(linhas_destino, candidatos):
    """Com várias linhas no destino e/ou vários candidatos na origem (empate), compara
    o par mais parecido. Assim não acuso erro de campo numa linha duplicada quando a
    outra cópia está certa. Em igualdade fica o primeiro par (entrada já ordenada)."""
    melhor = None
    for linha in linhas_destino:
        for cand in candidatos:
            pontos = campos_iguais(linha, cand)
            if melhor is None or pontos > melhor[0]:
                melhor = (pontos, linha, cand)
    return melhor[1], melhor[2]


def causa_provavel(campo, linha_destino, candidato, estado):
    """Hipótese de causa, para o negócio saber por onde começar a correção.
    O horário do destino não é tratado como divergência em si; aqui ele é evidência."""
    if campo == "valor_total" and estado["valor_herdado_no_fim"] and linha_destino["valor_total"] == 0:
        return "VALOR_NAO_INFORMADO_GRAVADO_COMO_ZERO"
    retrato = {c: linha_destino[c] for c in CAMPOS_COMPARADOS}
    if any(campos_iguais(retrato, antigo) == len(CAMPOS_COMPARADOS) for antigo in estado["estados_anteriores"]):
        return "DESTINO_PAROU_EM_EVENTO_ANTERIOR"
    if linha_destino["atualizado_em"] < estado["ultimo_evento_em"]:
        return "DESTINO_DESATUALIZADO"
    return "INDETERMINADA"


def nova_divergencia(id_pedido, tipo, campo, valor_origem, valor_destino, confianca, causa, observacao=""):
    return {
        "id_pedido": id_pedido,
        "tipo_divergencia": tipo,
        "campo": campo,
        "valor_origem": valor_origem,
        "valor_destino": valor_destino,
        "confianca": confianca,
        "causa_provavel": causa,
        "observacao": observacao,
    }


def classificar_pedido(id_pedido, estado, linhas_destino):
    """Devolve (situacao, lista_de_divergencias, observacao) para UM pedido.
    estado: dict da reconstrução, ou None se o pedido não aparece na origem.
    linhas_destino: lista de dicts (0, 1 ou mais linhas do destino)."""
    # 1) Só existe no destino.
    if estado is None:
        div = nova_divergencia(
            id_pedido, "SEM_HISTORICO_NA_ORIGEM", "pedido", "", descrever(linhas_destino[0]), "BAIXA",
            "INDETERMINADA", "pode ser pedido anterior ao início da captura do log",
        )
        return "DIVERGENTE", [div], ""

    # 2) Excluído na origem.
    if not estado["existe_no_fim"]:
        if not linhas_destino:
            return "OK_EXCLUIDO_E_AUSENTE", [], ""
        div = nova_divergencia(
            id_pedido, "EXCLUIDO_MAS_PRESENTE_NO_DESTINO", "pedido",
            f"EXCLUIDO em {estado['ultimo_evento_em']:%Y-%m-%d %H:%M} UTC",
            " || ".join(descrever(l) for l in linhas_destino), "ALTA", "EXCLUSAO_NAO_PROPAGADA",
        )
        return "DIVERGENTE", [div], ""

    confianca = "BAIXA" if (estado["empate_no_ultimo_evento"] or estado["recriado_apos_exclusao"]) else "ALTA"
    candidatos = [c for c in estado["candidatos"] if c["operacao"] != "D"]

    # 3) Existe na origem e falta no destino.
    if not linhas_destino:
        div = nova_divergencia(
            id_pedido, "AUSENTE_NO_DESTINO", "pedido", " OU ".join(descrever(c) for c in candidatos), "",
            confianca, "EVENTO_NAO_APLICADO",
        )
        return "DIVERGENTE", [div], ""

    divergencias = []

    # 4) Mais de uma linha para o mesmo pedido no destino (o relatório soma o pedido 2x).
    if len(linhas_destino) > 1:
        identicas = len({descrever(l) for l in linhas_destino}) == 1
        divergencias.append(nova_divergencia(
            id_pedido, "DUPLICADO_NO_DESTINO", "linha", " OU ".join(descrever(c) for c in candidatos),
            " || ".join(descrever(l) for l in linhas_destino), "ALTA",
            "LINHA_GRAVADA_EM_DUPLICIDADE" if identicas else "LINHAS_CONFLITANTES_PARA_O_MESMO_PEDIDO",
            f"{len(linhas_destino)} linhas no destino",
        ))

    # 5) Compara campo a campo o par (linha do destino, candidato da origem) mais parecido.
    linha, candidato = escolher_par_mais_parecido(linhas_destino, candidatos)
    diferenca_de_centavo = False
    for campo in CAMPOS_COMPARADOS:
        if linha[campo] == candidato[campo]:
            continue
        obs = "empate de horário no último evento da origem" if estado["empate_no_ultimo_evento"] else ""
        if campo == "valor_total":
            diferenca = linha[campo] - candidato[campo]
            if abs(diferenca) <= TOLERANCIA_VALOR:
                diferenca_de_centavo = True
                continue
            obs = (obs + "; " if obs else "") + f"destino - origem = {diferenca}"
        if campo == "id_cliente":
            obs = (obs + "; " if obs else "") + f"destino - origem = {int(linha[campo]) - int(candidato[campo]):+d}"
        tipo = {"status": "STATUS_DIVERGENTE", "valor_total": "VALOR_DIVERGENTE",
                "id_cliente": "CLIENTE_DIVERGENTE"}[campo]
        divergencias.append(nova_divergencia(
            id_pedido, tipo, campo, str(candidato[campo]), str(linha[campo]), confianca,
            causa_provavel(campo, linha, candidato, estado), obs,
        ))

    if divergencias:
        return "DIVERGENTE", divergencias, ""
    if diferenca_de_centavo:
        return "OK_DIFERENCA_DE_CENTAVO", [], f"valor difere em até {TOLERANCIA_VALOR} (arredondamento)"
    if estado["empate_no_ultimo_evento"]:
        # Destino bate com um dos eventos empatados: não dá para provar que está errado.
        return "AMBIGUO", [], "empate de horário no último evento; destino compatível com um dos candidatos"
    # Horário diferente com conteúdo igual NÃO é divergência (os sistemas medem coisas
    # diferentes); só deixo anotado, porque é evidência sobre o processo de carga.
    if linha["atualizado_em"] < estado["ultimo_evento_em"]:
        return "OK", [], "conteúdo igual; horário do destino é de um evento anterior com o mesmo conteúdo"
    if linha["atualizado_em"] > estado["ultimo_evento_em"]:
        return "OK", [], "conteúdo igual; horário do destino é posterior a todo o log da origem"
    return "OK", [], ""


def comparar(estado_df, destino_df):
    """Classifica todos os pedidos da união. Devolve (divergencias, situacao_por_pedido)."""
    estados = {r["id_pedido"]: r for r in estado_df.to_dict("records")}
    destino_ordenado = destino_df.sort_values(["id_pedido", "linha_arquivo"])
    linhas_por_pedido = {}
    for r in destino_ordenado.to_dict("records"):
        linhas_por_pedido.setdefault(r["id_pedido"], []).append(r)

    todas_divergencias, situacoes = [], []
    for id_pedido in sorted(set(estados) | set(linhas_por_pedido)):
        situacao, divs, obs = classificar_pedido(id_pedido, estados.get(id_pedido), linhas_por_pedido.get(id_pedido, []))
        todas_divergencias.extend(divs)
        situacoes.append({"id_pedido": id_pedido, "situacao": situacao, "observacao": obs})
    return todas_divergencias, situacoes
