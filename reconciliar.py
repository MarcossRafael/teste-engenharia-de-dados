"""Ponto de entrada: python reconciliar.py

Lê os dois CSVs, reconstrói o estado atual a partir do log, compara com o destino
e grava o relatório de divergências e os arquivos auxiliares em saida/.
Determinístico: mesma entrada -> mesmos arquivos (inclusive ordem das linhas).
"""
import csv
import json
import shutil
from collections import Counter
from pathlib import Path

from src.carga import COLUNAS_DESTINO, COLUNAS_ORIGEM, ler_csv_como_texto
from src.comparacao import comparar, descrever
from src.financeiro import DEFINICAO_PRINCIPAL, calcular_impacto
from src.normalizacao import normalizar_destino, normalizar_origem
from src.reconstrucao import reconstruir_estado_atual

RAIZ = Path(__file__).parent
SAIDA = RAIZ / "saida"
COLUNAS_RELATORIO = ["id_pedido", "tipo_divergencia", "campo", "valor_origem", "valor_destino",
                     "confianca", "causa_provavel", "observacao"]


def gravar_csv(caminho, linhas, colunas):
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=colunas, lineterminator="\n")
        w.writeheader()
        w.writerows(linhas)


def contar_pedidos_por_tipo(divergencias):
    """Um pedido com o mesmo tipo em vários campos conta uma vez só."""
    pares = {(d["id_pedido"], d["tipo_divergencia"]) for d in divergencias}
    return dict(sorted(Counter(tipo for _, tipo in pares).items()))


def descrever_empates(estado, destino):
    """Para cada empate de horário: os retratos possíveis na origem e o que o destino tem.
    Serve para medir quanto o resultado mudaria se outro candidato fosse o 'certo'."""
    empates = {}
    for r in estado[estado["empate_no_ultimo_evento"]].to_dict("records"):
        linhas = destino[destino["id_pedido"] == r["id_pedido"]].to_dict("records")
        empates[r["id_pedido"]] = {
            "candidatos_origem": [descrever(c) for c in r["candidatos"]],
            "destino": [descrever(l) for l in linhas],
        }
    return empates


def gravar_estado_reconstruido(estado):
    """Arquivo auxiliar: o estado atual de cada pedido segundo a origem, com diagnóstico."""
    colunas = ["id_pedido", "existe_no_fim", "status", "valor_total", "id_cliente", "ultimo_evento_em",
               "operacao_final", "qtd_eventos", "qtd_duplicatas_removidas", "captura_tardia",
               "recriado_apos_exclusao", "cliente_mudou", "valor_herdado_no_fim", "empate_no_ultimo_evento"]
    linhas = []
    for r in estado.to_dict("records"):
        linha = {c: r[c] for c in colunas}
        linha["ultimo_evento_em"] = r["ultimo_evento_em"].isoformat()
        if r["empate_no_ultimo_evento"]:
            linha["status"] = " OU ".join(c["status"] for c in r["candidatos"])
            linha["valor_total"] = " OU ".join(str(c["valor_total"]) for c in r["candidatos"])
        linhas.append(linha)
    gravar_csv(SAIDA / "estado_reconstruido.csv", linhas, colunas)


def main():
    SAIDA.mkdir(exist_ok=True)

    # 1. Carga (tudo como texto)
    origem_bruta = ler_csv_como_texto(RAIZ / "pedidos_origem.csv", COLUNAS_ORIGEM)
    destino_bruto = ler_csv_como_texto(RAIZ / "pedidos_destino.csv", COLUNAS_DESTINO)

    # 2. Normalização (mesmas regras dos dois lados)
    origem, log_origem = normalizar_origem(origem_bruta)
    destino, log_destino = normalizar_destino(destino_bruto)

    # 3. Reconstrução do estado atual
    estado, duplicatas = reconstruir_estado_atual(origem)

    # 4. Comparação e classificação
    divergencias, situacoes = comparar(estado, destino)
    divergencias.sort(key=lambda d: (d["id_pedido"], d["tipo_divergencia"], d["campo"]))
    gravar_csv(SAIDA / "relatorio_divergencias.csv", divergencias, COLUNAS_RELATORIO)
    shutil.copyfile(SAIDA / "relatorio_divergencias.csv", RAIZ / "relatorio_divergencias.csv")
    gravar_csv(SAIDA / "situacao_por_pedido.csv", situacoes, ["id_pedido", "situacao", "observacao"])
    gravar_estado_reconstruido(estado)

    # 5. Impacto financeiro
    impacto, impacto_por_pedido = calcular_impacto(estado, destino, divergencias)
    causa_por_pedido_e_tipo = {(d["id_pedido"], d["tipo_divergencia"]): d["causa_provavel"] for d in divergencias}
    erro_bruto_por_causa = Counter()
    for linha in impacto_por_pedido:
        linha["causa_provavel"] = causa_por_pedido_e_tipo[(linha["id_pedido"], linha["tipo_atribuido"])]
        erro_bruto_por_causa[linha["causa_provavel"]] += abs(linha["diferenca_real_menos_relatorio"])
    gravar_csv(SAIDA / "impacto_por_pedido.csv", impacto_por_pedido,
               ["id_pedido", "tipo_atribuido", "causa_provavel", "valor_real", "valor_relatorio",
                "diferenca_real_menos_relatorio"])

    # 6. Fechamento contábil: todo pedido da união em exatamente uma situação
    total_pedidos = len(set(estado["id_pedido"]) | set(destino["id_pedido"]))
    por_situacao = Counter(s["situacao"] for s in situacoes)
    assert sum(por_situacao.values()) == total_pedidos == len(situacoes), "fechamento não bate"

    # Falsos positivos evitados: quantos pedidos teriam "divergência" se eu comparasse sem normalizar.
    neutralizados = {
        **log_origem, **log_destino,
        "origem_eventos_duplicados_removidos": len(duplicatas),
        "pedidos_com_captura_tardia_sem_insert": int(estado["captura_tardia"].sum()),
        "pedidos_recriados_apos_exclusao": int(estado["recriado_apos_exclusao"].sum()),
        "pedidos_com_troca_de_cliente_no_historico": int(estado["cliente_mudou"].sum()),
        "pedidos_com_empate_no_ultimo_evento": int(estado["empate_no_ultimo_evento"].sum()),
    }

    resumo = {
        "eventos_na_origem": len(origem_bruta),
        "linhas_no_destino": len(destino_bruto),
        "pedidos_na_origem": int(estado["id_pedido"].nunique()),
        "pedidos_no_destino": int(destino["id_pedido"].nunique()),
        "pedidos_na_uniao": total_pedidos,
        "fechamento_por_situacao": dict(sorted(por_situacao.items())),
        "pedidos_divergentes": por_situacao.get("DIVERGENTE", 0),
        "linhas_no_relatorio": len(divergencias),
        "divergencias_por_tipo": dict(sorted(Counter(d["tipo_divergencia"] for d in divergencias).items())),
        "pedidos_por_tipo": contar_pedidos_por_tipo(divergencias),
        "divergencias_por_confianca": dict(sorted(Counter(d["confianca"] for d in divergencias).items())),
        "divergencias_por_causa": dict(sorted(Counter(d["causa_provavel"] for d in divergencias).items())),
        "regras_de_normalizacao_e_tratamento": neutralizados,
        "empates_no_ultimo_evento": descrever_empates(estado, destino),
        "definicao_principal_de_faturamento": DEFINICAO_PRINCIPAL,
        "impacto_financeiro": impacto,
        "erro_bruto_por_causa_na_definicao_principal": dict(erro_bruto_por_causa.most_common()),
    }
    with open(SAIDA / "resumo_numerico.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(resumo, f, ensure_ascii=False, indent=2, default=str)

    print(json.dumps(resumo, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
