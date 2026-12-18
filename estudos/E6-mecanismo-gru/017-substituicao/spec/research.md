# Research — Feature 017

Nenhum ponto ficou como NEEDS CLARIFICATION (spec, Clarifications 2026‑10‑23).

## R‑01 — Pins

- **Decisão**: os da 016. Os pins da 007 vêm de `ids_probe_budget_experiment.config`, o resumo da
  013 é `b6aacb49…`, e as identidades do probe em L = 1 024 e 4 096 instaladas em
  `results/probe013/` são conferidas. O `reference` da 016 é reaproveitado e lista as 24 runs.

## R‑02 — Escopo

- **Decisão**: em `results/probe013/probe013-L<L>/`, a última tentativa de cada run lógica, para
  `gru` e `gru_mc`, nas seis seeds. Cada uma precisa de `best_ref`; o estado pode ser `completed`
  ou `failed`, para aceitar a GRU seed 42 em L = 4 096. As runs `gru_mc` precisam do gate v2 com
  segmentos de 64 flows, como na 016.
- **Por quê**: a spec inclui as 24 runs, sem seleção.

## R‑03 — Estados

- **Decisão**: `outputs, _ = model.gru(x)`, com o modelo em `eval` e `inference_mode`. O estado
  final é `outputs[:, -1]` e o do segmento 0 é `outputs[:, 63]`, os dois em float32 `[B, 128]`.
  - Na GRU, `outputs[:, -1]` é o `hidden[-1]` que o classificador lê (uma camada); um teste confere
    que `classifier(outputs[:, -1])` reproduz o `forward`.
  - Na GRU+MC, `outputs[:, -1]` é o último estado do cache (`cache_states(...)[:, -1]` da 016), e
    `outputs[:, 63]` é o primeiro.
  - O Train e a Validation são lidos em ordem de janela pelo `ProbeBatches` da 007, com o batch de
    avaliação.

## R‑04 — Reprodução

- **Decisão**: na mesma passada, os logits do `forward` do modelo na Validation dão a sua PR‑AUC,
  comparada com a `validation.pr_auc` da epoch `best_ref.epoch` no `history.jsonl` da run. Com
  diferença > 1e‑4, a run fica `not_reproduced` e fora da regra, reportada à parte.

## R‑05 — Sonda

- **Decisão**:
  - **Padronização**: média e desvio do Train por dimensão, com o desvio limitado a ≥ 1e‑8, em
    float64.
  - **Sonda**: `LogisticRegression(C=1.0, solver="lbfgs", max_iter=2000, tol=1e-6)` do
    scikit‑learn, ajustada em todas as janelas do Train (32 768).
  - **Medida**: `predict_proba` na Validation (8 192 janelas), PR‑AUC por `average_precision_score`.
  - O registro guarda as iterações e se a sonda convergiu (`n_iter_ < max_iter`).
- **Por quê**: o lbfgs é determinístico, e C = 1 com padronização é o padrão sem ajuste a dados que
  ninguém escolheu depois dos números.

## R‑06 — Registros

- **Decisão**: por run, em `results/probe017/stateprobe017-L<L>/<run_id>/`:
  - `scores.npy` (float64 `[W, 2]`, as probabilidades da sonda na Validation em ordem de janela,
    com as colunas `final` e `segment_0`);
  - `probe.json`, selado, com o run e o checkpoint da 013, a identidade do probe, a reprodução, por
    sonda (a média e o desvio, os coeficientes, o intercepto, as iterações, a convergência e a
    PR‑AUC de Validation), o commit e o ambiente.

  Os estados ficam só no scratch. Rodar de novo uma run já selada só confere: escores diferentes
  são recusados.

## R‑07 — Resumo

- **Decisão**: `summary`, a partir dos 24 registros:
  - **Bootstrap**: 2 000 reamostragens de índices de par com reposição, por
    `numpy.random.default_rng(17017)`, as mesmas para todos os modelos e seeds. Em cada uma entram
    as duas janelas de cada par sorteado.
  - **Δ por seed**: PR‑AUC(sonda final, GRU) − PR‑AUC(sonda final, GRU+MC), com o IC percentil de
    2,5% a 97,5%.
  - **Resultado por L**:
    - H‑SUB: Δ ≥ 0,01 e limite inferior > 0 em ≥ 4 de 6 seeds;
    - H‑INV: Δ ≤ −0,01 e limite superior < 0 em ≥ 4 de 6 seeds;
    - senão H‑EQ.

    Uma seed com uma das duas runs `not_reproduced` não conta para nenhum lado.
  - **Secundárias**: o mesmo Δ para a sonda do segmento 0, sem regra, e a PR‑AUC de cada modelo.

## R‑08 — Notebook

- **Decisão**: `notebooks/probe017/run_probe017.ipynb`, a partir do da 016. As seções 1 a 4 são
  iguais, com `RESULTS` em `results/probe017/`. A seção 5 roda o `probe` dos dois L, e a 6 faz o
  `summary` e o export. Nenhuma variável de laço se chama `run`.
