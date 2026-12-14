# Resumo: por que o relatório de pedidos não bate com o sistema

**Tamanho do problema.** Dos **150 pedidos** do sistema, **27 (18%) estão errados** no relatório.

| Problema | Pedidos |
|---|---|
| Pedido aparece **duas vezes** no relatório | 4 |
| Pedido existe no sistema, mas **não aparece** no relatório | 5 |
| Pedido foi **excluído** no sistema, mas **continua** no relatório | 5 |
| **Valor** errado (em 3 deles, o relatório mostra R$ 0,00) | 7 |
| **Situação** errada (ex.: relatório diz "enviado", sistema diz "cancelado") | 4 |
| Pedido atribuído ao **cliente errado** | 3 |

Um pedido tem dois problemas ao mesmo tempo, por isso a tabela soma 28.

**Impacto em dinheiro** (todos os pedidos, exceto os cancelados): o faturamento real é **R$ 237.962,07** e o relatório mostra **R$ 239.613,06**, ou seja, **R$ 1.650,99 a mais**. Essa diferença pequena engana: erros para mais e para menos se cancelam. Somando cada erro separadamente, **R$ 43.018,72 estão no lugar errado** (cerca de 18% do faturamento).

**O que resolver primeiro.** O **processo que atualiza o relatório**: às vezes ele grava o pedido duas vezes, às vezes não grava, às vezes não remove um excluído e às vezes fica numa versão antiga. Essa única causa explica **20 dos 27 pedidos** e **86% do valor em erro**. Os outros dois problemas são menores: valores em branco que viram R$ 0,00 (3 pedidos) e cliente trocado (3 pedidos).

**Pontos de atenção.** Em 3 pedidos, o sistema registrou duas alterações no mesmo minuto e não há como saber qual vale; como o relatório concorda com uma delas, não contei como erro. O valor do faturamento depende da regra adotada (com ou sem cancelados, por exemplo), e **essa regra precisa ser confirmada pela área comercial**.
