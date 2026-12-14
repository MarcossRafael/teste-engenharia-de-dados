"""Leitura dos arquivos de entrada.

Tudo é lido como texto (dtype=str) e sem conversão automática de vazios para NaN:
assim nenhum formato (zeros à esquerda, datas, valores vazios) é alterado sem que
eu perceba. A conversão de tipos acontece de forma explícita em normalizacao.py.
"""
import pandas as pd

COLUNAS_ORIGEM = ["id_pedido", "id_cliente", "status", "valor_total", "atualizado_em", "operacao"]
COLUNAS_DESTINO = ["id_pedido", "id_cliente", "status", "valor_total", "atualizado_em"]


def ler_csv_como_texto(caminho, colunas_esperadas):
    """Lê o CSV sem inferência de tipos e guarda o número da linha original.

    O número da linha serve só para rastreabilidade (achar a linha no arquivo) e
    para deixar a saída determinística; ele NUNCA é usado como ordem cronológica.
    """
    df = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    faltando = set(colunas_esperadas) - set(df.columns)
    if faltando:
        raise ValueError(f"{caminho}: colunas ausentes {sorted(faltando)}")
    df = df[colunas_esperadas].copy()
    df["linha_arquivo"] = range(2, len(df) + 2)  # linha 1 é o cabeçalho
    return df
