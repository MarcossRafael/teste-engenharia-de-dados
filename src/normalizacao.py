"""Normalização: coloca origem e destino na mesma "língua" antes de comparar.

Os dois sistemas foram feitos por equipes diferentes. Diferença só de formato
(caixa, espaços, fuso horário) não é divergência de negócio. Cada regra conta
quantas linhas afetou, para provar quantos falsos positivos foram evitados.
"""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

# Vocabulário canônico explícito. Valor fora daqui é erro (nunca descarte silencioso).
STATUS_CANONICO = {
    "NOVO": "NOVO",
    "PAGO": "PAGO",
    "ENVIADO": "ENVIADO",
    "ENTREGUE": "ENTREGUE",
    "CANCELADO": "CANCELADO",
}

OPERACOES_VALIDAS = {"I", "U", "D"}


def normalizar_id(texto):
    """IDs ficam como texto de dígitos: são identificadores, não números para somar."""
    limpo = texto.strip()
    if not limpo.isdigit():
        raise ValueError(f"id inválido: {texto!r}")
    return limpo


def normalizar_status(texto):
    """Ignora caixa e espaços nas pontas; o destino tem 'pago', ' NOVO', 'ENVIADO '."""
    chave = texto.strip().upper()
    if chave not in STATUS_CANONICO:
        raise ValueError(f"status não mapeado: {texto!r}")
    return STATUS_CANONICO[chave]


def normalizar_valor(texto):
    """Decimal com 2 casas (dinheiro não vai para float). Vazio vira None, não zero:
    'não informado' e 'zero' são coisas diferentes."""
    limpo = texto.strip()
    if limpo == "":
        return None
    try:
        return Decimal(limpo).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError(f"valor inválido: {texto!r}")


def normalizar_data_origem(texto):
    """A origem grava ISO com fuso (-03:00). Convertemos para UTC."""
    data = datetime.fromisoformat(texto.strip())
    if data.tzinfo is None:
        raise ValueError(f"data da origem sem fuso: {texto!r}")
    return data.astimezone(timezone.utc)


def normalizar_data_destino(texto):
    """O destino grava sem fuso. A exploração mostrou que, para o mesmo evento, o
    destino fica exatamente 3h à frente da origem (-03:00) -> o destino está em UTC."""
    data = datetime.fromisoformat(texto.strip())
    if data.tzinfo is not None:
        return data.astimezone(timezone.utc)
    return data.replace(tzinfo=timezone.utc)


def _contar_mudancas_de_texto(bruto, normalizado):
    """Quantas linhas tiveram o texto alterado pela normalização."""
    return int(sum(str(a) != str(b) for a, b in zip(bruto, normalizado)))


def normalizar_origem(df):
    """Aplica as regras ao log de eventos e devolve (df_normalizado, log_de_regras)."""
    out = df.copy()
    out["id_pedido"] = df["id_pedido"].map(normalizar_id)
    out["id_cliente"] = df["id_cliente"].map(normalizar_id)
    out["status"] = df["status"].map(normalizar_status)
    out["valor_total"] = df["valor_total"].map(normalizar_valor)
    out["atualizado_em"] = df["atualizado_em"].map(normalizar_data_origem)
    out["operacao"] = df["operacao"].str.strip().str.upper()
    invalidas = set(out["operacao"]) - OPERACOES_VALIDAS
    if invalidas:
        raise ValueError(f"operações desconhecidas na origem: {sorted(invalidas)}")

    log = {
        "origem_status_com_caixa_ou_espaco": _contar_mudancas_de_texto(df["status"], out["status"]),
        "origem_valor_vazio": int(out["valor_total"].isna().sum()),
    }
    return out, log


def normalizar_destino(df):
    """Aplica as mesmas regras à tabela analítica e devolve (df_normalizado, log_de_regras)."""
    out = df.copy()
    out["id_pedido"] = df["id_pedido"].map(normalizar_id)
    out["id_cliente"] = df["id_cliente"].map(normalizar_id)
    out["status"] = df["status"].map(normalizar_status)
    out["valor_total"] = df["valor_total"].map(normalizar_valor)
    out["atualizado_em"] = df["atualizado_em"].map(normalizar_data_destino)

    log = {
        "destino_status_com_caixa_ou_espaco": _contar_mudancas_de_texto(df["status"], out["status"]),
        "destino_datas_sem_fuso_tratadas_como_utc": int(
            sum(datetime.fromisoformat(t.strip()).tzinfo is None for t in df["atualizado_em"])
        ),
        "destino_valor_vazio": int(out["valor_total"].isna().sum()),
    }
    return out, log
