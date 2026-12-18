# Revisão constitucional (gate 5) — feature 010

**Constituição**: 1.2.0. **Estado**: preparada em 2026‑10‑15 pelo agente de código a partir dos
registros selados importados para `results/ctu010/design3/` (`ctu010-export.tar.xz`, sha256
`1cb70afd…`). Há 95 registros com selo íntegro e 19 ponteiros que conferem com o registro
apontado. **Aceita pelo pesquisador em 2026‑10‑15.**

**Escopo**: o desenho 3 (`cc_only`): as visões, o teto (3 runs), a ablação (9 runs), o gate, a
grade (18 runs, uma abertura do Test por L) e o resumo. O desenho 1 parou antes de qualquer treino.
O desenho 2 reprovou no gate e só entra como registro.

## Os seis itens

| Item | Veredito | Ressalva |
| --- | --- | --- |
| 1. Split imutável | confirmado | admissão da 009 reutilizada sem mudança: partition `6a320205…`, labels `58ed095d…`, em todas as runs |
| 2. Preprocessing train-only | confirmado | `Preprocessor` da 009 (`908350c7…`), ajustado só em Train |
| 3. Sequências causais | confirmado | as visões só usam entradas anteriores ao alvo, no mesmo bloco, e as duas têm `test_read: false`; testes em `tests/ctu010/` |
| 4. Configuração reproduzível | confirmado com ressalva | teto e ablação em `e0d23c8`, grade em `e17c474`, ambos limpos (`dirty: false`). Entre os dois só mudaram os perfis da grade e a spec. Os três perfis fixam a decisão `b5b3852d…`, que é o sha256 de `gate-decision.json`. O lock `3bf222ca…` é o mesmo em todas as runs |
| 5. Métricas obrigatórias | confirmado | Precision, Recall, F1, FPR, matriz, PR‑AUC e ROC‑AUC por run avaliada, no Test e no conjunto do gate de Validation |
| 6. Identificação do ambiente | confirmado | NVIDIA L4, commit, `uv.lock` e `code_hash` em cada run |

## Conferências da importação

- **Visões**: `view-cc_only.json` tem sha256 `8f4bcbc5…` e `view-cc_only_ablation.json` tem
  `9c434d66…`. São os sha256 que a evidence `346b3baa…` fixa.
- **Gate**: a evidência deu `passes`, e a decisão `approved` foi registrada em 2026‑10‑10 00:32 UTC
  (spec §Clarifications 2026‑10‑09, desenho 3).
- **Test**: houve uma avaliação por experimento da grade, todas depois da decisão e com
  `prior_test_access: false`. Foram avaliadas 16 runs; as 2 que falharam não foram ao Test.
- **Falhas**: as duas são da RNN sem cache e têm motivo `non_finite`, gradiente não finito no
  clipping:
  - `grid010-L1024-rnn-44`, na epoch 29;
  - `grid010-L4096-rnn-42`, na epoch 27.
- **Resumo**: o record `61f6df15…` dá L\*_RNN nulo, L\*_MC = 4 096, H‑B′ verdadeira e evidência
  positiva em L = 256. Os números da análise batem com os registros.

## Pontos que pedem o julgamento do pesquisador

1. **Dois redesenhos depois de ver resultados de Validation.** O desenho 2 veio depois dos
   diagnósticos do desenho 1, e o desenho 3 depois da ablação do desenho 2. Nenhum rótulo de Test
   foi lido nesse caminho. O Test do CTU‑13 já tinha sido lido pela 009, com outra tarefa.
2. **H‑V foi emendada antes de qualquer número**, de ≤ 0,60 absoluto para relativa a L = 1.
3. **As falhas contam como "não aprende".** A run de L = 1 024 chegou a 0,9906 antes de falhar.
   Mesmo contando-a, H‑B′ continua verdadeira (L\* de 1 024 contra 4 096). A evidência em L = 256
   não depende das falhas. Ver a limitação 7 da análise.
4. **O Test é misto.** A MC ganha nas três seeds em L = 256, perde nas duas pareadas em L = 1 024
   e, em L = 4 096, empata numa e ganha muito na outra. Validation tem 4 hosts normais.
5. **A janela é construída** (só o C&C e o alvo são reais), e parte da vantagem pode ser
   estabilidade de otimização (limitação 8 da análise).

## Aceite do pesquisador

- [X] Itens 1–6 aceitos.
- [X] Pontos 1–5 aceitos (2026‑10‑15), com estas decisões:
  1. A escolha dos desenhos 2 e 3 guiada pela Validation é aceita e fica declarada (limitações 3,
     5 e 6 da análise).
  2. A emenda de H‑V (relativa a L = 1) é aceita.
  3. A regra fica: uma run que falhou não aprende. O caso da seed 44 em L = 1 024 (0,9906 antes
     da falha) é citado, e H‑B′ se mantém mesmo contando essa run.
  4. A conclusão é: evidência positiva em L = 256 e Test inconclusivo em L longo. Não se afirma
     que o cache melhora a detecção.
  5. A janela construída e a estabilidade de otimização ficam como ressalvas. O controle com a
     RNN de treino estabilizado fica como candidato a uma próxima feature.
