# Revisão constitucional (gate 5) — feature 011

**Constituição**: 1.2.0. **Estado**: preparada em 2026‑10‑15 pelo agente de código a partir dos
registros selados importados para `results/ctu011/` (`ctu011-export.tar.xz`, sha256
`898b5651…`). Há 79 registros com selo íntegro e 18 ponteiros que conferem com o registro
apontado. **Aceita pelo pesquisador em 2026‑10‑16.**

**Escopo**: a RNN sem cache em duas receitas (`lr3e-4`, `lr1e-4`), em 6 experimentos e 18 runs
`final`, com `freeze`, uma abertura do Test por experimento, a comparação com os registros selados
da 010 e o resumo. Mais o smoke de orçamento (3 runs `development`, fora dos resultados).

## Os seis itens

| Item | Veredito | Ressalva |
| --- | --- | --- |
| 1. Split imutável | confirmado | admissão da 009 reutilizada sem mudança (partition `6a320205…`, labels `58ed095d…`), conferida no notebook contra os registros da 009 |
| 2. Preprocessing train-only | confirmado | `Preprocessor` da 009 (`908350c7…`) |
| 3. Sequências causais | confirmado | visão `cc_only` da 010, reconstruída com o mesmo hash (`024b6b88…`) e conferida por `reference` e em cada `train` e `freeze` |
| 4. Configuração reproduzível | confirmado | as 18 runs em `242ff72` (`dirty: false`), com o lock `3bf222ca…` da 010. Os perfis diferem do `grid010` só nos campos de R‑02, conferidos na carga |
| 5. Métricas obrigatórias | confirmado | Precision, Recall, F1, FPR, matriz, PR‑AUC e ROC‑AUC por run avaliada, no Test e no conjunto do gate de Validation |
| 6. Identificação do ambiente | confirmado | NVIDIA L4, commit, `uv.lock` e `code_hash` em cada run |

## Conferências da importação

- **Referência da 010**: decisão `b5b3852d…` aprovada, visão `8f4bcbc5…` e resumo `61f6df15…`,
  conferidos antes de qualquer treino. O Test da 010 não foi reaberto.
- **Test**: um `access_intent` por experimento, todos depois do `freeze` e com
  `prior_test_access: false`. As 18 runs foram avaliadas.
- **Falhas**: nenhuma nas duas receitas. A RNN da 010 tinha 2 falhas `non_finite` em 9 runs.
- **Resumo**: o record `29bf3323…` dá o resultado **H‑S**, com L\* = 4 096 nas duas receitas
  válidas, igual ao L\*_MC da 010. Os números da análise batem com os registros.

## Pontos que pedem o julgamento do pesquisador

1. **O resultado pré‑registrado é H‑S.** Ele muda a leitura da 010: a conclusão "o cache estende
   L\*" passa a ser atribuída à otimização da RNN de comparação, que divergia com lr 1e‑3.
2. **"Estabilidade" quer dizer ausência de divergência, e não menos oscilação.** As quedas entre
   epochs ficaram parecidas com as da 010 (até 0,17–0,18).
3. **Observação feita depois dos números (§6 da análise)**: em L = 256, a RNN+MC ainda aprende onde
   a RNN estabilizada não aprende. Contra `lr3e-4`, a MC é melhor no Test nas 3 seeds. O critério
   da 011 é o L\*, e isso não muda o resultado; fica como pista para outra feature, se o
   pesquisador quiser seguir.
4. **As receitas são diferentes** (limitação 3): a MC não foi retreinada com a taxa menor.
5. **O padrão não é monotônico**: a RNN aprende mais em L longo que em L curto. A explicação
   provável é que, em Train, o C&C está a até 256 posições em só 24 % dos positivos.

## Aceite do pesquisador

- [X] Itens 1–6 aceitos.
- [X] Pontos 1–5 aceitos (2026‑10‑16), com estas decisões:
  1. O resultado é H‑S, e a leitura da 010 muda: a vantagem da RNN+MC vinha da divergência da RNN
     de comparação com lr 1e‑3, e não do alcance da memória.
  2. "Estabilidade" fica registrada como ausência de divergência, e não como menos oscilação.
  3. A observação em L = 256 não muda o resultado. Ela é a pergunta da próxima feature: por que a
     RNN+MC aprende em L = 256 com o C&C fora da janela na maior parte do Train.
  4. A diferença de receitas fica como limitação.
  5. O padrão que não é monotônico, e a sua explicação pelo alcance do C&C em Train, ficam
     registrados.
