# Exploração dos dados

Todos os números abaixo saem de `python notas/explorar.py` (sem lógica de negócio).

## Visão geral

| | Origem (log) | Destino (tabela) |
|---|---|---|
| Linhas | 474 eventos | 137 linhas |
| Pedidos distintos | 150 | 133 |
| `id_pedido` | 5 dígitos, sem prefixo ou espaços | idem |
| `id_cliente` | 3 dígitos | idem |
| `valor_total` | ponto decimal, 2 casas, min 86.37 / máx 6615.23; **3 vazios** | ponto decimal, 2 casas; **3 zeros** (0.00), nenhum vazio |
| `atualizado_em` | ISO com fuso: `2026-05-12T21:37:00-03:00` | sem fuso: `2026-05-13 00:37:00` |
| `status` | 5 valores, todos em maiúsculas e limpos | os mesmos 5 valores, mas com **minúsculas** (`pago`, `enviado`, `entregue`, `cancelado`) e **espaços nas pontas** (14 linhas) |

Os conjuntos de IDs se encaixam: todo pedido do destino existe na origem. 17 pedidos existem só na origem.

## Diferenças de formato (não são divergências de negócio)

1. **Fuso horário.** Convertendo a origem para UTC, 122 das 137 linhas do destino têm exatamente o mesmo horário do último evento da origem (diferença de 0h). Em horário local (-03:00), a diferença seria de +3h constantes. **Conclusão: o destino grava em UTC, sem indicar o fuso.**
2. **Status com caixa ou espaços** no destino (18 linhas alteradas pela normalização).
3. **Valor vazio na origem** (3 eventos `U`) e **0.00 no destino** para esses mesmos pedidos. Vazio não é zero.

## Achados na origem

- `operacao`: I=152, U=302, D=20. Não há valores fora de I/U/D.
- **5 duplicatas exatas** (a fila entrega pelo menos uma vez).
- **3 empates de horário com conteúdo diferente**: 10054, 10105, 10149. Nos três, o empate está no **último** evento do pedido.
- **4 pedidos sem `I`** (o primeiro evento é `U`): 10013, 10059, 10081, 10103. É captura tardia.
- **3 pedidos com `I` depois de `D`**: 10011, 10029, 10126. O pedido foi excluído e recriado com o mesmo ID. Outros 3 pedidos (10061, 10076, 10096) tinham dois `I`, mas eram só duplicatas exatas.
- **17 pedidos terminam em `D`.**
- **4 pedidos com troca de cliente** no histórico: 10004, 10027, 10114, 10128.
- Eventos `D` trazem status e valor preenchidos (o retrato do pedido no momento da exclusão).
- Transições de status não seguem um ciclo linear (ex.: 10029 vai CANCELADO → ENTREGUE → ENVIADO). Por isso **não dá para usar a "ordem natural" do status** para desempatar.

## Achados no destino

- **4 pedidos com 2 linhas**: 10002 (cópias idênticas), 10032, 10079 e 10127 (status diferentes, mesmo horário).
- 15 linhas com horário diferente do último evento da origem: são candidatas a destino desatualizado.

## Cruzando

- Os 3 casos de valor vazio na origem (10064, 10098, 10119) aparecem como `0.00` no destino.
- Nos empates, o destino ficou às vezes com o evento que chegou **antes** no arquivo (10054, 10105) e às vezes com o que chegou **depois** (10149). Não há regra consistente.
- Captura tardia, recriação e troca de cliente: o destino bate com o último evento em todos os casos. **Reportar esses pedidos seria falso positivo.**
- 3 pedidos com `id_cliente` diferente: o destino tem **sempre origem + 23** (10001, 10003, 10140). Os IDs do destino existem como clientes reais. É um erro sistemático de atribuição de cliente.
- 4 diferenças de centavos: 3 de R$ 0,01 e uma de R$ 0,03 (10020).
