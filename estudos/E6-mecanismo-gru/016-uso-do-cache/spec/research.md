# Research — Feature 016

Nenhum ponto ficou como NEEDS CLARIFICATION (spec, Clarifications 2026‑10‑22).

## R‑01 — Pins

- **Decisão**:
  - Os pins da 007 são os de `ids_probe_budget_experiment.config`: a preparação, o resumo e os
    probes de L = 1 024 e 4 096.
  - O pin da 013 é o sha256 de `results/probe013/summary.json` (`b6aacb49…`).
  - Cada run é lida por `read_run`, que confere o selo e os artefatos, e o checkpoint por
    `load_checkpoint(expected_sha256=best_ref.sha256, expected_record=record)`.
  - O comando `reference` confere os pins da 007 e o da 013 e lista as 12 runs.
- **Por quê**: o objeto da 016 é exatamente o que a 013 selou.

## R‑02 — Escopo das runs

- **Decisão**: em `results/probe013/probe013-L<L>/`, a última tentativa de cada run lógica
  (`latest_attempts` da 007) com `model == "gru_mc"`. Ela tem de estar em `completed` e ter
  `best_ref`. São seis seeds por L, e falta de qualquer uma recusa a pontuação. A configuração
  efetiva tem de ter `model.mc_architecture_version = "gru_mc_state_key_gate_v2"` e
  `model.segment_size = 64`. Conferido nos registros importados: as 12 runs estão `completed`, com
  `best_ref` e sem retomada.
- **Por quê**: as 12 runs aprenderam (013, H‑O), então todas entram, sem seleção.

## R‑03 — Decomposição do `forward`

- **Decisão**: duas funções sobre um `GRUMemoryCachingClassifier` carregado, sem mudar a classe:
  - `cache_states(model, x)` faz `outputs, _ = model.gru(x)` e devolve
    `outputs.index_select(1, endpoints)`, `[B, N, H]`, com os fins de segmento do modelo;
  - `readout(model, x, states, return_weights)` faz as chaves `segment_projection(states)`, a
    consulta `query_projection(x[:, -1, :])`, os escores divididos por √G, o softmax, o contexto e o
    `classifier`.

  `readout(model, x, cache_states(model, x))` tem de ser igual a `model(x)` bit a bit, em CPU e no
  modo `eval`. Se o modelo mudar de arquitetura, a 016 recusa.
- **Por quê**: as trocas precisam de acesso aos estados entre as duas metades, e repetir as
  operações na mesma ordem dá identidade exata, verificável por teste.

## R‑04 — Trocas com o par

- **Decisão**:
  - **Pares no batch**: a Validation é lida em ordem de janela (negativa `2p`, positiva `2p + 1`),
    com batch par. O par de cada linha `i` é `i ^ 1`.
  - **Conferências por batch**: os alvos alternam 0, 1, e `x[i, -1] == x[i ^ 1, -1]` (o último flow
    é idêntico no par, então a consulta também é).
  - **Condições**:
    - `original`: os estados de cada janela;
    - `swap_final`: o estado do último segmento vem do par, e os outros são os da janela;
    - `swap_cache`: os estados dos segmentos 0 a N − 2 vêm do par, e o último é o da janela.
  - Em todas, as chaves vêm dos estados já trocados (gate v2), e a consulta não muda.
  - **Conferência por construção**: `swap_all` (todos os estados do par) tem de reproduzir os logits
    originais do par. A maior diferença absoluta fica no registro e tem de ser ≤ 1e‑6.
- **Por quê**: as trocas cruzadas da spec, com estados reais, e uma conferência que pega qualquer
  erro de indexação.

## R‑05 — Reprodução (FR‑1606)

- **Decisão**: a PR‑AUC da condição `original` sobre toda a Validation, comparada com a
  `validation.pr_auc` da epoch `best_ref.epoch` no `history.jsonl` da run da 013. Se a diferença
  absoluta passar de 1e‑4, a run fica `not_reproduced`, sem Δ, e o resto segue.
- **Por quê**: garante que o checkpoint, o probe e a decomposição são os da 013 antes de qualquer
  leitura.

## R‑06 — Registros

- **Decisão**: por run, em `results/probe016/intervention016-L<L>/<run_id>/`:
  - `logits.npy` (float32 `[W, 3]`, colunas na ordem das condições);
  - `intervention.json`, selado, com o run e o checkpoint da 013, a identidade do probe, as
    métricas por condição, a reprodução, a conferência `swap_all`, os pesos médios do gate por
    condição e classe, o commit e o ambiente.

  O gate é lido em toda a Validation, não só em 512 janelas. As métricas por condição são PR‑AUC,
  ROC‑AUC, a acurácia pareada e a média dos logits por classe. Pontuar de novo uma run já selada só
  confere: se os logits mudarem, a pontuação recusa.
- **Por quê**: o bootstrap roda sobre os logits, em qualquer máquina, sem GPU.

## R‑07 — Resumo

- **Decisão**: `summary`, a partir dos 12 registros:
  - **Bootstrap pareado**: 2 000 reamostragens de índices de par com reposição, por
    `numpy.random.default_rng(16016)`, as mesmas para as duas intervenções e para todas as runs. Em
    cada reamostragem entram as duas janelas de cada par sorteado.
  - **Δ**: PR‑AUC(original) − PR‑AUC(intervenção), com o IC percentil de 2,5% a 97,5%.
  - **Muda**: Δ ≥ 0,01 e o limite inferior do IC > 0.
  - **Classe** (R, C, A ou Q), pelo par (Δ_F muda, Δ_C muda). O resultado por L é a classe de pelo
    menos 4 de 6 seeds, ou `misto`.
  - **Secundárias**: a acurácia pareada, os pesos do gate e as médias de logit por condição. Uma
    run `not_reproduced` fica fora das classes e é contada à parte.
- **Por quê**: a regra da spec, determinística.

## R‑08 — Notebook

- **Decisão**: `notebooks/probe016/run_probe016.ipynb`, a partir do da 015:
  1. bundle, ambiente e L4 obrigatória;
  2. restauração da preparação da 005;
  3. `reference` e o `build-probe` do commit `85d4300` para L = 1 024 e 4 096, decidido pelos arrays
     no scratch (corrige o defeito da seção 4 da 015). Não há `install-probe`: o `load_probe` da
     007 lê as identidades já instaladas em `results/probe013/` e confere cada array;
  4. `score` das 12 runs;
  5. `summary` e o export de `results/probe016/`.

  Os checkpoints vêm de `checkpoints/probe013/` no Drive, e os registros da 013 de
  `results/probe013/` no Drive.
