# Reconciliação de pedidos: origem (log de eventos) x destino (tabela analítica)

Reconstrói o estado atual de cada pedido a partir do log de eventos, compara com a tabela analítica e gera o relatório de divergências.

- **Resultado para o negócio:** [RESUMO.md](RESUMO.md)
- **Decisões, casos ambíguos, premissas e limitações:** [DECISOES.md](DECISOES.md)
- **Relatório:** [relatorio_divergencias.csv](relatorio_divergencias.csv)

## Como rodar

Requer Python 3.10 ou superior.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    |    Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt

python reconciliar.py     # gera saida/ e relatorio_divergencias.csv
python -m pytest          # roda os testes
python notas/explorar.py  # (opcional) números da exploração dos dados
```

A execução é determinística: a mesma entrada gera os mesmos arquivos, na mesma ordem.

## Saídas

| Arquivo | Conteúdo |
|---|---|
| `relatorio_divergencias.csv` (cópia em `saida/`) | uma linha por divergência por campo: `id_pedido, tipo_divergencia, campo, valor_origem, valor_destino, confianca, causa_provavel, observacao` |
| `saida/situacao_por_pedido.csv` | a situação de **todos** os pedidos (OK, divergente, ambíguo...), que é o fechamento |
| `saida/estado_reconstruido.csv` | o estado atual de cada pedido segundo o log, com colunas de diagnóstico |
| `saida/impacto_por_pedido.csv` | a diferença em R$ de cada pedido (definição principal de faturamento) |
| `saida/resumo_numerico.json` | todos os números citados nos documentos |

## Estrutura

```
reconciliar.py          ponto de entrada; orquestra as etapas
src/carga.py            leitura dos CSVs como texto
src/normalizacao.py     id, status, valor (Decimal) e data (UTC) nos dois lados
src/reconstrucao.py     estado atual a partir do log (dedup, ordem, empates, exclusões)
src/comparacao.py       classificação de cada pedido e geração das divergências
src/financeiro.py       faturamento real x relatório, decomposição por tipo
tests/                  um caso sintético pequeno por regra
notas/                  exploração dos dados
```

## Fluxo

1. **Carga:** tudo como texto, sem inferência de tipos.
2. **Normalização:** as mesmas regras dos dois lados. Diferença só de formato (caixa, espaços, fuso) não é divergência.
3. **Reconstrução:** remove duplicatas exatas, ordena por horário (nunca pela posição no arquivo), herda o valor quando ele vem em branco e pega o último evento. Empate de horário é guardado como ambíguo.
4. **Comparação:** a união dos pedidos dos dois lados; cada pedido cai em exatamente uma situação (fechamento verificado por `assert`).
5. **Financeiro:** três definições de faturamento; a soma das partes é conferida contra a diferença total.
