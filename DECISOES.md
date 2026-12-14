# Decisões, ambiguidades, premissas e limitações

Todos os números deste documento saem de `python reconciliar.py` (arquivo `saida/resumo_numerico.json`) ou de `python notas/explorar.py`. Os trechos marcados com **[REVISAR]** são aqueles em que a justificativa precisa estar nas minhas próprias palavras.

## Resultado em uma tabela (fechamento)

Cada pedido da união dos dois arquivos (150) cai em exatamente uma situação. O código confere essa soma com um `assert`.

| Situação | Pedidos | Vai para o relatório? |
|---|---|---|
| OK | 105 | não |
| OK_EXCLUIDO_E_AUSENTE (excluído na origem e corretamente fora do destino) | 12 | não |
| OK_DIFERENCA_DE_CENTAVO (até R$ 0,01) | 3 | não |
| AMBIGUO (empate de horário; destino compatível com um dos candidatos) | 3 | não |
| DIVERGENTE | 27 | sim (28 linhas) |
| **Total** | **150** | |

---

## 1. Decisões tomadas

### 1.1 O estado atual é o último evento no tempo, não o último no arquivo
- **Problema:** os eventos chegaram fora de ordem pela fila.
- **Escolha:** ordeno por `atualizado_em`, e o último evento de cada pedido é o estado atual. Os eventos trazem o retrato completo do pedido (status, valor e cliente), então não preciso "somar" alterações: basta pegar o último retrato.
- **Descartado:** usar a ordem do arquivo. Ela é a ordem de chegada, não a ordem dos fatos. Um teste demonstra isso (`test_eventos_fora_de_ordem_...`).
- **Detalhe:** o número da linha do arquivo entra como último critério de ordenação **só para a execução ser determinística**. Ele nunca decide qual evento vale: empates com conteúdo diferente são tratados como ambíguos (ver 2.1).

### 1.2 Fuso horário: o destino está em UTC
- **Evidência:** convertendo a origem (-03:00) para UTC, 122 das 137 linhas do destino ficam com **exatamente** o mesmo horário do último evento da origem. Em horário local, a diferença seria sempre de +3h.
- **Escolha:** trato as datas do destino (que vêm sem fuso) como UTC e converto tudo para UTC.
- **Impacto:** sem isso, as 137 linhas teriam horário "diferente". Como eu não uso horário como divergência (1.6), o efeito seria na causa provável, não na contagem. Mesmo assim, é a interpretação correta.

### 1.3 Status: caixa e espaços são formato, não erro
- O destino tem `pago`, ` NOVO`, `ENVIADO ` etc. **18 linhas** foram alteradas pela normalização.
- **Escolha:** um dicionário explícito com os 5 status canônicos, aplicado aos dois lados depois de `strip().upper()`. Um valor fora do dicionário **gera erro**, nunca é descartado em silêncio.

### 1.4 Dinheiro em `Decimal`, com tolerância de R$ 0,01
- Uso `Decimal` com 2 casas (float acumularia erro de representação nas somas).
- **Tolerância:** diferença de até **R$ 0,01** é tratada como arredondamento e vai para a situação `OK_DIFERENCA_DE_CENTAVO` (3 pedidos: 10031, 10045, 10141). Eles são contados à parte, não escondidos.
- **Acima de R$ 0,01 é divergência:** o pedido 10020 (R$ 0,03) foi reportado.
- **[REVISAR]** Este é um caso discutível: os dois sistemas gravam com 2 casas, então não existe "arredondamento de formato". Escolhi tolerar 1 centavo porque é o tipo de diferença gerada por cálculos intermediários com float no processo de carga, e porque reportar R$ 0,01 tira credibilidade do relatório. Com tolerância zero, seriam 30 pedidos divergentes em vez de 27.

### 1.5 Duplicatas exatas na origem são removidas
- **5 eventos** idênticos (todas as colunas iguais). A fila é "pelo menos uma vez", então o mesmo evento chegar duas vezes é esperado e inofensivo.
- Isso também explica 3 dos 6 pedidos que pareciam ter dois `I` (10061, 10076, 10096): eram o mesmo evento repetido.

### 1.6 Horário diferente não é divergência
- `atualizado_em` mede coisas possivelmente diferentes em cada sistema. Eu o uso **como evidência de causa** (ex.: `DESTINO_PAROU_EM_EVENTO_ANTERIOR`), nunca como tipo de divergência.
- 4 pedidos têm horário diferente e conteúdo igual. Ficaram OK, com uma observação em `saida/situacao_por_pedido.csv`: 10023 (o destino parou num evento anterior, mas o evento seguinte não mudou nada) e 10053, 10060, 10129 (o horário do destino é **posterior** a todo o log; ver 2.6).

### 1.7 Taxonomia de divergências (uma linha por campo)

| `tipo_divergencia` | Regra | Pedidos |
|---|---|---|
| `AUSENTE_NO_DESTINO` | ativo na origem, inexistente no destino | 5 |
| `EXCLUIDO_MAS_PRESENTE_NO_DESTINO` | último evento é `D`, mas o pedido está no destino | 5 |
| `DUPLICADO_NO_DESTINO` | mais de uma linha para o mesmo pedido no destino | 4 |
| `VALOR_DIVERGENTE` | valor difere em mais de R$ 0,01 | 7 |
| `STATUS_DIVERGENTE` | status difere após a normalização | 4 |
| `CLIENTE_DIVERGENTE` | `id_cliente` difere | 3 |
| `SEM_HISTORICO_NA_ORIGEM` | só no destino (existe no código, 0 casos nos dados) | 0 |

- **Uma linha por campo:** o pedido 10050 tem status e valor errados e gera 2 linhas. Por isso o relatório tem 28 linhas para 27 pedidos. Escolhi assim para que cada linha tenha um único `valor_origem`/`valor_destino` comparável.
- **Duplicado no destino:** quando uma das cópias está certa (10032, 10079, 10127), reporto só a duplicidade, não um erro de status. Comparo o par mais parecido (`escolher_par_mais_parecido`) para não gerar um falso positivo de campo. A duplicidade em si é erro, porque o relatório soma o pedido duas vezes.
- **Colunas extras:** `campo`, `confianca`, `causa_provavel` e `observacao`. A `causa_provavel` ajuda o negócio a corrigir: `EVENTO_NAO_APLICADO`, `EXCLUSAO_NAO_PROPAGADA`, `DESTINO_PAROU_EM_EVENTO_ANTERIOR`, `VALOR_NAO_INFORMADO_GRAVADO_COMO_ZERO`, `LINHA_GRAVADA_EM_DUPLICIDADE`, `LINHAS_CONFLITANTES_PARA_O_MESMO_PEDIDO` e `INDETERMINADA`.
- **Confiança:** é BAIXA quando a resposta depende de uma decisão ambígua (empate no último evento ou pedido recriado após exclusão). Nos dados atuais, as 28 linhas ficaram com confiança ALTA, porque os casos ambíguos se mostraram compatíveis com o destino e não viraram divergência.

### 1.8 Faturamento principal = todos os pedidos existentes, exceto os cancelados
- O enunciado não define "faturamento". Calculo três definições (`src/financeiro.py`):

| Definição | Real | Relatório | Real − Relatório |
|---|---|---|---|
| todos os status | R$ 296.688,91 | R$ 308.232,91 | −R$ 11.544,00 |
| **exceto cancelados (principal)** | **R$ 237.962,07** | **R$ 239.613,06** | **−R$ 1.650,99** |
| só pagos, enviados e entregues | R$ 189.565,02 | R$ 179.049,38 | +R$ 10.515,64 |

- **[REVISAR]** Por que "exceto cancelados": um pedido cancelado não gera receita, e um pedido NOVO é uma venda feita, mesmo ainda não paga (é a visão comercial de "pedidos fechados"). O sinal da diferença **muda conforme a definição**. Por isso o resumo pede que o negócio confirme a regra.
- O relatório soma **todas as linhas do destino**, incluindo as duplicadas, porque é isso que um relatório construído sobre a tabela faria.
- **Erro bruto:** a diferença líquida esconde erros que se compensam. Na definição principal, o erro bruto (soma do valor absoluto por pedido) é R$ 43.018,72. Desse total, R$ 37.182,68 vêm de causas do processo de carga (ausente, excluído não propagado, duplicado, destino parado em evento antigo).
- **Decomposição:** a diferença por tipo de divergência soma exatamente a diferença total (`assert` no código). Quando um pedido tem dois tipos, o valor vai para um só, segundo uma prioridade fixa (`PRIORIDADE_DE_TIPO`). As diferenças de centavo toleradas aparecem numa parcela separada (−R$ 0,01).

---

## 2. Casos sem resposta única

### 2.1 Empate de horário no último evento (3 pedidos)
Os pedidos 10054, 10105 e 10149 têm dois eventos diferentes no **mesmo minuto** como último evento:

| Pedido | Candidatos na origem | Destino |
|---|---|---|
| 10054 | PAGO 4096.05 **ou** ENVIADO 3792.64 | PAGO 4096.05 |
| 10105 | ENVIADO 6615.23 **ou** PAGO 6125.21 | ENVIADO 6615.23 |
| 10149 | PAGO 3378.80 **ou** CANCELADO 3649.10 | CANCELADO 3649.10 |

- **Opções consideradas:** (a) ordem do arquivo; (b) "ordem natural" do status; (c) maior valor; (d) declarar indeterminado.
- **Descartei (a)** porque o arquivo está na ordem de chegada, que o enunciado diz não ser cronológica. **Descartei (b)** porque o próprio log mostra transições fora de qualquer ciclo (ex.: 10029 vai CANCELADO → ENTREGUE → ENVIADO), então não existe "ordem natural" confiável. **Descartei (c)** por não ter base de negócio.
- **Escolha (d):** guardo os dois candidatos. Se o destino bate com um deles, não posso provar que está errado: a situação é `AMBIGUO` e o pedido não entra no relatório. Se não batesse com nenhum, seria divergência com confiança BAIXA.
- **Observação:** o destino escolheu, nos três casos, sem regra consistente com a ordem do arquivo (em 10054 e 10105 ficou com o evento que chegou antes; em 10149, com o que chegou depois).
- **Impacto de escolher diferente** (definição principal, trocando para o outro candidato): 10054 → −R$ 303,41; 10105 → −R$ 490,02; 10149 → +R$ 3.378,80 (passaria de cancelado para pago). Seriam até 3 pedidos divergentes a mais.
- **[REVISAR]**

### 2.2 Valor em branco num evento de alteração (3 pedidos)
Os pedidos 10064, 10098 e 10119 têm o último evento `U` com `valor_total` vazio, e o destino gravou **R$ 0,00**.
- **Opções:** (a) vazio = zero (o destino estaria certo); (b) vazio = "o valor não mudou" (herdar o último valor conhecido); (c) vazio = desconhecido (não comparar).
- **Escolha (b):** nos três casos o evento muda só o status. Uma alteração de status que zera o valor de um pedido PAGO ou ENTREGUE não faz sentido de negócio. É o comportamento típico de uma captura que envia só os campos alterados.
- **Resultado:** 3 divergências `VALOR_DIVERGENTE` com causa `VALOR_NAO_INFORMADO_GRAVADO_COMO_ZERO`, somando **R$ 5.836,01** de faturamento que o relatório deixa de mostrar.
- **Impacto de escolher (a):** 3 divergências a menos e um faturamento real R$ 5.836,01 menor. Com (c), seriam 3 casos marcados como indeterminados.
- **[REVISAR]**

### 2.3 Pedido excluído e recriado com o mesmo número (3 pedidos)
Os pedidos 10011, 10029 e 10126 têm `I` → … → `D` → `I` → `U`.
- **Opções:** (a) o `I` depois do `D` reativa o pedido; (b) a exclusão é definitiva e o `I` posterior é inválido.
- **Escolha (a):** o log é o registro do que o sistema fez. Se ele gravou uma criação depois da exclusão, o pedido voltou a existir. O destino concorda nos três casos.
- **Impacto de escolher (b):** 3 pedidos virariam `EXCLUIDO_MAS_PRESENTE_NO_DESTINO`, com R$ 4.709,09 a menos no faturamento real (os 3 estão como PAGO: 158,67 + 2.165,18 + 2.385,24).
- A confiança desses pedidos é BAIXA por construção. Como bateram com o destino, não aparecem no relatório.

### 2.4 Pedidos sem evento de criação: captura tardia (4 pedidos)
Os pedidos 10013, 10059, 10081 e 10103 começam com `U`. A captura começou depois de o sistema já estar no ar (o enunciado avisa).
- **Escolha:** reconstruo normalmente. Cada evento é um retrato completo, então o último `U` basta para saber o estado atual. Os 4 batem com o destino.
- **Descartado:** excluir esses pedidos por "histórico incompleto". Isso criaria 4 falsos positivos (`AUSENTE` às avessas).
- **Risco:** se um pedido foi criado **e** excluído antes da captura começar, ele nunca aparece no log. Não há como detectar isso com estes dados.

### 2.5 Duplicados no destino com conteúdos diferentes (3 pedidos)
Os pedidos 10032, 10079 e 10127 têm 2 linhas no destino com o mesmo horário e status diferentes. Em todos, **uma** das linhas bate com a origem.
- **Escolha:** reporto `DUPLICADO_NO_DESTINO` (o relatório soma o pedido duas vezes) e **não** reporto erro de status. Seria contar o mesmo problema duas vezes, e a cópia certa existe.
- **Alternativa:** comparar a "última linha do arquivo". Descartei, porque o destino não tem ordem confiável (mesmo horário).

### 2.6 Destino com horário posterior a todo o log (3 pedidos)
Os pedidos 10053, 10060 e 10129 têm, no destino, um horário **posterior** a qualquer evento da origem (até 888 horas depois), com conteúdo igual ao último evento.
- **Hipóteses:** (a) o destino grava a hora em que processou o evento, e não a hora do evento; (b) o destino recebeu um evento que o log perdeu ("o log reflete o que o sistema conseguiu registrar").
- **Escolha:** como o conteúdo é igual, não há divergência de negócio. Fica OK, com uma observação.
- **Por que importa:** reforça que o `atualizado_em` dos dois sistemas não mede a mesma coisa, e que o log pode estar incompleto.

### 2.7 Cliente trocado com deslocamento constante (3 pedidos)
Nos pedidos 10001, 10003 e 10140, o `id_cliente` do destino é **sempre o da origem + 23**, e os IDs do destino existem como clientes reais.
- **Escolha:** `CLIENTE_DIVERGENTE` com confiança ALTA. Não há evento da origem com esse cliente para esses pedidos. A diferença calculada vai na coluna `observacao`.
- O padrão constante sugere um erro sistemático (de mapeamento ou de chave), e não um erro aleatório. A causa fica `INDETERMINADA` porque não tenho como confirmá-la com os dados.
- Os 4 pedidos com troca de cliente **dentro** do histórico (10004, 10027, 10114, 10128) não são divergência: o destino acompanha o último evento.

### 2.8 O que é "faturamento"
Ver 1.8. A diferença líquida vai de −R$ 11.544,00 a +R$ 10.515,64 conforme a definição.

---

## 3. Premissas assumidas
1. Cada evento traz o retrato **completo** do pedido naquele momento (exceto o valor em branco, ver 2.2). O próprio `D` traz status e valor preenchidos.
2. "Estado atual" = estado depois do último evento presente no log (o último é de 19/07/2026, 16:17 em -03:00).
3. O destino grava em UTC (evidência em 1.2).
4. Dois eventos com todas as colunas iguais são o mesmo evento entregue duas vezes, e não duas alterações reais idênticas.
5. `id_pedido` identifica o pedido nos dois sistemas (os IDs são compatíveis: mesmo formato, e todos os do destino existem na origem).
6. Pedido excluído não deve aparecer no destino ("deveria conter exatamente o estado atual de cada pedido que existe na origem").

## 4. Problemas no enunciado e nos dados
1. **"Faturamento" não está definido** (ver 1.8). O sinal da diferença muda conforme a definição.
2. **"Estado atual" não tem data de corte.** Assumi o fim do log. Se o destino tivesse sido gerado antes, alguns "atrasos" seriam esperados.
3. **O log não tem ID de evento nem número de sequência.** Isso torna impossível desempatar eventos no mesmo minuto e diferenciar uma duplicata de entrega de duas alterações idênticas.
4. **O horário tem precisão de minuto**, o que favorece os empates.
5. O enunciado diz que o destino "deveria conter exatamente o estado atual", mas o horário do destino às vezes é posterior a todo o log (2.6). Os dois campos `atualizado_em` não significam a mesma coisa.

## 5. Limitações e o que quebraria com 1000x mais volume
- **Hoje:** tudo em memória com pandas, num laço Python por pedido (`groupby` + `estado_do_pedido`).
- **Medido:** replicando os dados 100x (47.400 eventos, 15.000 pedidos), a normalização levou 0,2 s, a **reconstrução 40,5 s** e a comparação 0,3 s. O relatório teve exatamente 100x mais linhas (2.800). Ou seja: o gargalo é o laço Python por pedido, que cresce de forma linear. Com 1000x (~474 mil eventos), a estimativa é de alguns minutos. Isso ainda roda, mas é o primeiro ponto a mudar. Com muito mais volume, a memória (tudo carregado de uma vez) também quebra.
- **Como eu faria:**
  - Rodaria em SQL/DuckDB (ou Spark) com uma window function:
    `ROW_NUMBER() OVER (PARTITION BY id_pedido ORDER BY atualizado_em DESC, <id_evento>)`. O desempate dependeria de um ID de evento ou número de sequência da fonte (que hoje não existe).
  - Particionaria por `id_pedido` (o estado de um pedido só depende dos eventos dele).
  - Faria o processamento **incremental**, com uma *watermark* (marca d'água): reprocessar só os pedidos com eventos novos, aceitando eventos atrasados até uma janela.
  - Corrigiria a carga na causa: *upsert* idempotente por `id_pedido`, aplicando o evento só se ele for mais novo que o estado gravado; *delete* propagado; chave única no destino (impede a duplicidade).
- **O que a solução não cobre:** pedidos criados e excluídos antes do início da captura; eventos perdidos pelo log; validação de regras de negócio (ex.: transições de status impossíveis), porque não existe uma regra oficial.

## 6. Uso de IA
**[REVISAR — completar com minhas palavras]**
- **Ferramenta:** Claude Code (modelo Claude Opus).
- **Onde foi usado:** exploração inicial dos dados, escrita do código (`src/`, `reconciliar.py`), testes (`tests/`) e rascunho deste documento e do `RESUMO.md`.
- **O que foi meu:** [REVISAR] as decisões dos casos ambíguos (seção 2), a definição de faturamento e a revisão de cada linha do código. [descrever com minhas palavras o que validei manualmente, ex.: o histórico dos pedidos 10054, 10064, 10079]
- **Como validei:** 22 testes com casos sintéticos (um por regra), fechamento contábil com `assert`, decomposição financeira com `assert`, execução duas vezes com saída idêntica e conferência manual do histórico completo dos pedidos reportados.
