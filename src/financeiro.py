"""Impacto financeiro: faturamento real (origem reconstruída) x faturamento do relatório (destino).

O enunciado não define "faturamento". Calculo três definições para mostrar a
sensibilidade; a principal (usada no RESUMO) é DEFINICAO_PRINCIPAL.
"""
from decimal import Decimal

from src.comparacao import TOLERANCIA_VALOR, escolher_par_mais_parecido

DEFINICOES_FATURAMENTO = {
    "todos_os_status": {"NOVO", "PAGO", "ENVIADO", "ENTREGUE", "CANCELADO"},
    "exceto_cancelados": {"NOVO", "PAGO", "ENVIADO", "ENTREGUE"},
    "so_pagos_enviados_entregues": {"PAGO", "ENVIADO", "ENTREGUE"},
}
DEFINICAO_PRINCIPAL = "exceto_cancelados"

# Quando um pedido tem mais de um tipo de divergência, a diferença em R$ dele é
# atribuída a UM tipo só (o primeiro desta lista), para a soma das partes fechar.
PRIORIDADE_DE_TIPO = [
    "SEM_HISTORICO_NA_ORIGEM",
    "EXCLUIDO_MAS_PRESENTE_NO_DESTINO",
    "AUSENTE_NO_DESTINO",
    "DUPLICADO_NO_DESTINO",
    "VALOR_DIVERGENTE",
    "STATUS_DIVERGENTE",
    "CLIENTE_DIVERGENTE",
]
ZERO = Decimal("0.00")


def retrato_real(estado, linhas_destino):
    """Retrato da origem usado no cálculo. Em empate de horário uso o candidato mais
    parecido com o destino: não atribuo diferença em R$ a um caso que não sei resolver."""
    if estado is None or not estado["existe_no_fim"]:
        return None
    candidatos = [c for c in estado["candidatos"] if c["operacao"] != "D"]
    if len(candidatos) == 1 or not linhas_destino:
        return candidatos[0]
    return escolher_par_mais_parecido(linhas_destino, candidatos)[1]


def valor_que_conta(retrato, status_faturaveis):
    if retrato is None or retrato["status"] not in status_faturaveis:
        return ZERO
    return retrato["valor_total"]


def calcular_impacto(estado_df, destino_df, divergencias):
    """Devolve (dict por definição de faturamento, lista de impacto por pedido na definição
    principal). Cada definição tem total real, total do relatório,
    diferença, decomposição por tipo e por confiança. Confere que as partes somam o total."""
    estados = {r["id_pedido"]: r for r in estado_df.to_dict("records")}
    linhas_por_pedido = {}
    for r in destino_df.sort_values(["id_pedido", "linha_arquivo"]).to_dict("records"):
        linhas_por_pedido.setdefault(r["id_pedido"], []).append(r)

    tipos_por_pedido, baixa_confianca = {}, set()
    for d in divergencias:
        tipos_por_pedido.setdefault(d["id_pedido"], set()).add(d["tipo_divergencia"])
        if d["confianca"] == "BAIXA":
            baixa_confianca.add(d["id_pedido"])

    resultado, impacto_por_pedido = {}, []
    for nome, faturaveis in DEFINICOES_FATURAMENTO.items():
        real = relatorio = ZERO
        por_tipo = {t: ZERO for t in PRIORIDADE_DE_TIPO}
        bruto_por_tipo = {t: ZERO for t in PRIORIDADE_DE_TIPO}
        sem_divergencia_registrada = dentro_da_tolerancia = ZERO
        por_confianca = {"ALTA": ZERO, "BAIXA": ZERO}
        for id_pedido in sorted(set(estados) | set(linhas_por_pedido)):
            linhas = linhas_por_pedido.get(id_pedido, [])
            v_real = valor_que_conta(retrato_real(estados.get(id_pedido), linhas), faturaveis)
            v_rel = sum((valor_que_conta(l, faturaveis) for l in linhas), ZERO)
            real += v_real
            relatorio += v_rel
            diferenca = v_real - v_rel
            if diferenca == 0:
                continue
            tipos = tipos_por_pedido.get(id_pedido)
            if not tipos and abs(diferenca) <= TOLERANCIA_VALOR:
                # Diferença de centavo tolerada: aparece separada, para a conta fechar.
                dentro_da_tolerancia += diferenca
                continue
            if not tipos:
                # Não deveria acontecer: diferença em R$ sem divergência registrada.
                sem_divergencia_registrada += diferenca
                continue
            tipo = next(t for t in PRIORIDADE_DE_TIPO if t in tipos)
            if nome == DEFINICAO_PRINCIPAL:
                impacto_por_pedido.append({
                    "id_pedido": id_pedido, "tipo_atribuido": tipo, "valor_real": v_real,
                    "valor_relatorio": v_rel, "diferenca_real_menos_relatorio": diferenca,
                })
            por_tipo[tipo] += diferenca
            # Erros para mais e para menos se compensam no total; o bruto mostra o tamanho real.
            bruto_por_tipo[tipo] += abs(diferenca)
            por_confianca["BAIXA" if id_pedido in baixa_confianca else "ALTA"] += diferenca

        diferenca_total = real - relatorio
        soma_partes = sum(por_tipo.values(), ZERO) + dentro_da_tolerancia + sem_divergencia_registrada
        assert soma_partes == diferenca_total, f"decomposição não fecha em {nome}"
        assert sem_divergencia_registrada == 0, f"diferença sem divergência registrada em {nome}"
        resultado[nome] = {
            "faturamento_real": real,
            "faturamento_relatorio": relatorio,
            "diferenca_real_menos_relatorio": diferenca_total,
            "por_tipo": {t: v for t, v in por_tipo.items() if v != 0},
            "erro_bruto_por_tipo": {t: v for t, v in bruto_por_tipo.items() if v != 0},
            "erro_bruto_total": sum(bruto_por_tipo.values(), ZERO),
            "diferencas_de_centavo_toleradas": dentro_da_tolerancia,
            "por_confianca": por_confianca,
        }
    return resultado, impacto_por_pedido
