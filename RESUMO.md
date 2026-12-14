# Resumo: por que o relatório de pedidos não bate com o sistema

**Tamanho do problema.** Comparei os **150 pedidos** do sistema com o relatório. **27 pedidos (18%) estão errados** no relatório. Os outros 123 estão corretos ou têm diferenças que não são erro de verdade (explico abaixo).

**Que tipos de erro existem**

| Problema | Pedidos |
|---|---|
| Pedido aparece **duas vezes** no relatório | 4 |
| Pedido existe no sistema, mas **não aparece** no relatório | 5 |
| Pedido foi **excluído** no sistema, mas **continua** no relatório | 5 |
| **Valor** errado (em 3 deles o relatório mostra R$ 0,00) | 7 |
| **Situação** errada (ex.: relatório diz "enviado", sistema diz "cancelado") | 4 |
| Pedido atribuído ao **cliente errado** | 3 |

Um dos pedidos tem valor e situação errados ao mesmo tempo, por isso a tabela soma 28.

**Impacto em dinheiro** (contando todos os pedidos, exceto os cancelados)

- Faturamento real: **R$ 237.962,07**
- Faturamento no relatório: **R$ 239.613,06**
- O relatório mostra **R$ 1.650,99 a mais** do que o real.

Essa diferença pequena engana. Erros para mais (pedidos em dobro, pedidos excluídos) e erros para menos (pedidos faltando, valores zerados) se cancelam. Somando cada erro sem compensação, **R$ 43.018,72 estão no lugar errado**, cerca de 18% do faturamento. Ou seja: o total pode parecer quase certo enquanto os números por cliente, por situação e por pedido estão errados.

**O que resolver primeiro.** O **processo que atualiza o relatório**. Ele não aplica todas as mudanças do sistema do jeito certo: às vezes grava o pedido duas vezes, às vezes não grava, às vezes não remove um pedido excluído e às vezes para numa versão antiga. Essa única causa explica **20 dos 27 pedidos errados** e **R$ 37.182,68 dos R$ 43.018,72** em erros (86%). Os outros dois problemas são menores e independentes: valores que chegam em branco e viram R$ 0,00 (3 pedidos, R$ 5.836,01) e cliente trocado (3 pedidos, sempre com o mesmo padrão).

**O que é confiável e o que é estimativa.** As 27 divergências estão comprovadas pelo histórico do sistema. Em 3 pedidos, o próprio sistema registrou duas alterações exatamente no mesmo minuto, e não há como saber qual veio por último. Nesses casos o relatório concorda com uma das duas versões, então não os contei como erro. O valor do faturamento depende do que se considera "faturado": contando também os cancelados, o relatório mostra R$ 11.544,00 a mais; contando só pedidos pagos, enviados ou entregues, mostra R$ 10.515,64 a menos. **Precisamos definir juntos qual é a regra oficial.**
