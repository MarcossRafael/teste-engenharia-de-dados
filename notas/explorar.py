"""Exploração dos dados (Fase 1). Rode: python notas/explorar.py
Gera os números usados em notas/EXPLORACAO.md. Não tem lógica de negócio."""
import re
from collections import Counter
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
o = pd.read_csv(RAIZ / "pedidos_origem.csv", dtype=str, keep_default_na=False)
d = pd.read_csv(RAIZ / "pedidos_destino.csv", dtype=str, keep_default_na=False)


def formato(s):
    return re.sub(r"\d", "9", s)


for nome, df in [("ORIGEM", o), ("DESTINO", d)]:
    print(f"\n===== {nome}: {len(df)} linhas, colunas {list(df.columns)}")
    for c in df.columns:
        vazios = (df[c].str.strip() == "").sum()
        espacos = (df[c] != df[c].str.strip()).sum()
        print(f"  {c}: vazios={vazios} com_espaco_nas_pontas={espacos} formatos={dict(Counter(map(formato, df[c])).most_common(3))}")
    print("  status distintos:", dict(Counter(df["status"])))
    v = pd.to_numeric(df["valor_total"].replace("", None))
    print(f"  valor_total: min={v.min()} mediana={v.median()} max={v.max()} negativos={(v < 0).sum()} zeros={(v == 0).sum()}")
    print("  atualizado_em: de", df["atualizado_em"].min(), "até", df["atualizado_em"].max())

print("\n===== SÓ ORIGEM")
print("operacao:", dict(Counter(o["operacao"])))
print("duplicatas exatas:", o.duplicated().sum())
od = o.drop_duplicates()
quase = od.groupby(["id_pedido", "atualizado_em"]).size()
print("mesmo pedido + mesmo horário com conteúdo diferente:", list(quase[quase > 1].index))
od = od.assign(t=pd.to_datetime(od["atualizado_em"], utc=True)).sort_values(["id_pedido", "t"])
primeiro = od.groupby("id_pedido")["operacao"].first()
print("primeiro evento não é I (captura tardia):", list(primeiro[primeiro != "I"].index))
qtd_i = od[od["operacao"] == "I"].groupby("id_pedido").size()
print("pedidos com mais de um I (após remover duplicatas):", list(qtd_i[qtd_i > 1].index))
apos_d = [k for k, g in od.groupby("id_pedido") if "D" in list(g["operacao"])[:-1]]
print("pedidos com evento depois de um D:", apos_d)
ultimo = od.groupby("id_pedido")["operacao"].last()
print("pedidos cujo último evento é D:", list(ultimo[ultimo == "D"].index))
cli = od.groupby("id_pedido")["id_cliente"].nunique()
print("pedidos com troca de cliente:", list(cli[cli > 1].index))
print("eventos D com status/valor vazios:", ((o["operacao"] == "D") & ((o["status"] == "") | (o["valor_total"] == ""))).sum())

print("\n===== SÓ DESTINO")
dup = d[d["id_pedido"].duplicated(keep=False)].sort_values("id_pedido")
print("id_pedido duplicado no destino:\n", dup.to_string(index=False))

print("\n===== CRUZANDO")
so, sd = set(o["id_pedido"]), set(d["id_pedido"])
print(f"pedidos origem={len(so)} destino={len(sd)} só_origem={sorted(so - sd)} só_destino={sorted(sd - so)}")
ultimo_t = od.groupby("id_pedido")["t"].max().dt.tz_localize(None)  # último evento, em UTC
dt = pd.to_datetime(d["atualizado_em"])
horas = (dt.values - ultimo_t.loc[d["id_pedido"]].values) / pd.Timedelta(hours=1)
print("destino - último evento da origem convertido para UTC (horas):", dict(Counter(map(float, horas)).most_common(5)))
print("  -> 0h na grande maioria: o destino grava em UTC; a origem, em -03:00")
