"""Cada teste é um caso sintético mínimo que demonstra UMA decisão do pipeline."""
from decimal import Decimal

import pandas as pd
import pytest

from src.comparacao import comparar
from src.normalizacao import (normalizar_data_destino, normalizar_data_origem, normalizar_destino,
                              normalizar_origem, normalizar_status, normalizar_valor)
from src.reconstrucao import reconstruir_estado_atual

CAB_ORIGEM = ["id_pedido", "id_cliente", "status", "valor_total", "atualizado_em", "operacao"]
CAB_DESTINO = ["id_pedido", "id_cliente", "status", "valor_total", "atualizado_em"]


def origem(*linhas):
    df = pd.DataFrame(linhas, columns=CAB_ORIGEM)
    df["linha_arquivo"] = range(2, len(df) + 2)
    return normalizar_origem(df)[0]


def destino(*linhas):
    df = pd.DataFrame(linhas, columns=CAB_DESTINO)
    df["linha_arquivo"] = range(2, len(df) + 2)
    return normalizar_destino(df)[0]


def estado_de(eventos):
    return reconstruir_estado_atual(eventos)[0].set_index("id_pedido")


def classificar(eventos, dest):
    divergencias, situacoes = comparar(reconstruir_estado_atual(eventos)[0], dest)
    return divergencias, {s["id_pedido"]: s["situacao"] for s in situacoes}


# ---------- Normalização: diferença de formato não é divergência ----------

def test_status_com_caixa_e_espaco_vira_canonico():
    assert normalizar_status(" pago") == "PAGO"
    assert normalizar_status("ENVIADO ") == "ENVIADO"


def test_status_desconhecido_gera_erro_e_nao_e_descartado():
    with pytest.raises(ValueError):
        normalizar_status("ESTORNADO")


def test_valor_vazio_vira_none_e_nao_zero():
    assert normalizar_valor("") is None
    assert normalizar_valor("10.5") == Decimal("10.50")


def test_fuso_origem_menos_3h_igual_destino_utc():
    assert normalizar_data_origem("2026-05-12T21:37:00-03:00") == normalizar_data_destino("2026-05-13 00:37:00")


def test_caixa_e_fuso_diferentes_nao_geram_divergencia():
    ev = origem(["1", "10", "PAGO", "100.00", "2026-05-01T10:00:00-03:00", "I"])
    dest = destino(["1", "10", " pago", "100.00", "2026-05-01 13:00:00"])
    divergencias, situacao = classificar(ev, dest)
    assert divergencias == [] and situacao["1"] == "OK"


# ---------- Reconstrução ----------

def test_eventos_fora_de_ordem_usam_o_horario_e_nao_a_posicao_no_arquivo():
    ev = origem(
        ["1", "10", "ENTREGUE", "100.00", "2026-05-03T10:00:00-03:00", "U"],  # chegou primeiro
        ["1", "10", "NOVO", "100.00", "2026-05-01T10:00:00-03:00", "I"],
        ["1", "10", "PAGO", "100.00", "2026-05-02T10:00:00-03:00", "U"],      # chegou por último
    )
    assert estado_de(ev).loc["1", "status"] == "ENTREGUE"


def test_duplicata_exata_e_removida():
    linha = ["1", "10", "NOVO", "100.00", "2026-05-01T10:00:00-03:00", "I"]
    estado, duplicatas = reconstruir_estado_atual(origem(linha, linha))
    assert len(duplicatas) == 1 and estado.loc[0, "qtd_eventos"] == 1


def test_empate_de_horario_guarda_os_dois_candidatos():
    ev = origem(
        ["1", "10", "PAGO", "100.00", "2026-05-01T10:00:00-03:00", "U"],
        ["1", "10", "ENVIADO", "90.00", "2026-05-01T10:00:00-03:00", "U"],
    )
    estado = estado_de(ev)
    assert estado.loc["1", "empate_no_ultimo_evento"]
    assert len(estado.loc["1", "candidatos"]) == 2 and estado.loc["1", "status"] is None


def test_empate_compativel_com_destino_e_ambiguo_e_nao_divergente():
    ev = origem(
        ["1", "10", "PAGO", "100.00", "2026-05-01T10:00:00-03:00", "U"],
        ["1", "10", "ENVIADO", "90.00", "2026-05-01T10:00:00-03:00", "U"],
    )
    divergencias, situacao = classificar(ev, destino(["1", "10", "ENVIADO", "90.00", "2026-05-01 13:00:00"]))
    assert divergencias == [] and situacao["1"] == "AMBIGUO"


def test_pedido_sem_insert_captura_tardia_e_reconstruido_normalmente():
    ev = origem(["1", "10", "PAGO", "100.00", "2026-05-01T10:00:00-03:00", "U"])
    estado = estado_de(ev)
    assert estado.loc["1", "captura_tardia"] and estado.loc["1", "status"] == "PAGO"


def test_ultimo_evento_d_significa_pedido_excluido():
    ev = origem(
        ["1", "10", "NOVO", "100.00", "2026-05-01T10:00:00-03:00", "I"],
        ["1", "10", "NOVO", "100.00", "2026-05-02T10:00:00-03:00", "D"],
    )
    assert not estado_de(ev).loc["1", "existe_no_fim"]


def test_insert_depois_de_d_reativa_o_pedido():
    ev = origem(
        ["1", "10", "NOVO", "100.00", "2026-05-01T10:00:00-03:00", "I"],
        ["1", "10", "NOVO", "100.00", "2026-05-02T10:00:00-03:00", "D"],
        ["1", "10", "NOVO", "50.00", "2026-05-03T10:00:00-03:00", "I"],
    )
    estado = estado_de(ev)
    assert estado.loc["1", "existe_no_fim"] and estado.loc["1", "recriado_apos_exclusao"]
    assert estado.loc["1", "valor_total"] == Decimal("50.00")


def test_valor_vazio_herda_o_ultimo_valor_conhecido():
    ev = origem(
        ["1", "10", "NOVO", "100.00", "2026-05-01T10:00:00-03:00", "I"],
        ["1", "10", "PAGO", "", "2026-05-02T10:00:00-03:00", "U"],
    )
    estado = estado_de(ev)
    assert estado.loc["1", "valor_total"] == Decimal("100.00") and estado.loc["1", "valor_herdado_no_fim"]


# ---------- Classificação ----------

EV_PAGO = ["1", "10", "PAGO", "100.00", "2026-05-01T10:00:00-03:00", "I"]


def tipos(divergencias):
    return sorted(d["tipo_divergencia"] for d in divergencias)


def test_ausente_no_destino():
    divergencias, _ = classificar(origem(EV_PAGO), destino(["2", "10", "PAGO", "1.00", "2026-05-01 13:00:00"]))
    assert "AUSENTE_NO_DESTINO" in tipos(divergencias)


def test_excluido_mas_presente_no_destino():
    ev = origem(EV_PAGO, ["1", "10", "PAGO", "100.00", "2026-05-02T10:00:00-03:00", "D"])
    divergencias, _ = classificar(ev, destino(["1", "10", "PAGO", "100.00", "2026-05-01 13:00:00"]))
    assert tipos(divergencias) == ["EXCLUIDO_MAS_PRESENTE_NO_DESTINO"]


def test_excluido_e_ausente_esta_correto():
    ev = origem(EV_PAGO, ["1", "10", "PAGO", "100.00", "2026-05-02T10:00:00-03:00", "D"])
    divergencias, situacao = classificar(ev, destino(["2", "10", "PAGO", "1.00", "2026-05-01 13:00:00"]).iloc[0:0])
    assert divergencias == [] and situacao["1"] == "OK_EXCLUIDO_E_AUSENTE"


def test_sem_historico_na_origem():
    dest = destino(["1", "10", "PAGO", "100.00", "2026-05-01 13:00:00"],
                   ["9", "10", "PAGO", "100.00", "2026-05-01 13:00:00"])
    divergencias, _ = classificar(origem(EV_PAGO), dest)
    assert [d["tipo_divergencia"] for d in divergencias if d["id_pedido"] == "9"] == ["SEM_HISTORICO_NA_ORIGEM"]


def test_status_valor_e_cliente_divergentes_geram_uma_linha_por_campo():
    divergencias, _ = classificar(origem(EV_PAGO), destino(["1", "11", "NOVO", "90.00", "2026-05-01 13:00:00"]))
    assert tipos(divergencias) == ["CLIENTE_DIVERGENTE", "STATUS_DIVERGENTE", "VALOR_DIVERGENTE"]


def test_diferenca_de_um_centavo_e_tolerada():
    divergencias, situacao = classificar(origem(EV_PAGO), destino(["1", "10", "PAGO", "100.01", "2026-05-01 13:00:00"]))
    assert divergencias == [] and situacao["1"] == "OK_DIFERENCA_DE_CENTAVO"


def test_diferenca_acima_de_um_centavo_e_divergencia():
    divergencias, _ = classificar(origem(EV_PAGO), destino(["1", "10", "PAGO", "100.03", "2026-05-01 13:00:00"]))
    assert tipos(divergencias) == ["VALOR_DIVERGENTE"]


def test_linha_duplicada_no_destino_com_uma_copia_certa_gera_so_duplicidade():
    dest = destino(["1", "10", "NOVO", "100.00", "2026-05-01 13:00:00"],
                   ["1", "10", "PAGO", "100.00", "2026-05-01 13:00:00"])
    divergencias, _ = classificar(origem(EV_PAGO), dest)
    assert tipos(divergencias) == ["DUPLICADO_NO_DESTINO"]


def test_destino_parado_em_evento_antigo_tem_causa_identificada():
    ev = origem(["1", "10", "NOVO", "100.00", "2026-05-01T10:00:00-03:00", "I"],
                ["1", "10", "PAGO", "100.00", "2026-05-02T10:00:00-03:00", "U"])
    divergencias, _ = classificar(ev, destino(["1", "10", "NOVO", "100.00", "2026-05-01 13:00:00"]))
    assert divergencias[0]["causa_provavel"] == "DESTINO_PAROU_EM_EVENTO_ANTERIOR"
