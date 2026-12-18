# Data model — Feature 007

As entidades da 007 vivem em `results/probe007/` (versionado) e no scratch do runtime (arrays
reconstruíveis, fora do Git). Os registros selados usam o mesmo esquema da 005: um campo
`record_hash` ou `protocol_hash` sobre o JSON canônico, e `schema_version` 1.

| Entidade | Campos | Regras |
| --- | --- | --- |
| **Perfil da 007** (`configs/probe007/final/probe007-L<L>.json`) | `experiment_kind`; `probe` (L, pares por partição, seed de geração, regra de dias, regra de gatilhos); `models` = [`gru`, `gru_mc`, `rnn`, `rnn_mc`]; `model` (hidden, camadas, dropout, segmento, gate, versões do MC por célula); `training` (otimizador, lr, betas, eps, weight decay, loss, corte, batch, epochs fixas, seleção por `pr_auc` sem early stopping); `evaluation` (batch 128, benchmark; 1 024 até 2026‑10‑06, ver spec §Clarifications); `reproducibility` (seeds 42–44, determinismo estrito); `runtime` (raízes de resultados e checkpoints, `context_placement`) | Os quatro perfis diferem só em `probe.length` (contracts/configuration.md). Um perfil `development` nunca vira `final` |
| **Lista de fundo** | arquivo de captura, host de destino (hash salgado), posições da preparação (linhas de Train real benignas, em ordem de rank) | Só linhas de Train real com rótulo 0; nunca cruza arquivo (R‑03) |
| **Array de fundo (por partição do probe)** | features float32 `[n, 81]` na ordem das listas concatenadas; tabela de offsets das listas | Fica no scratch do runtime, fora do Git. O sha256 das posições usadas e das features vai para a identidade |
| **Pool de gatilhos (por partição)** | posição na preparação, família, bucket do sha256 do `flow_id` | Linhas de Train real de ataque com `attempted = 0`, das famílias com ≥ 1 000 linhas; pools disjuntos (R‑04) |
| **Conjunto do probe (por L e partição)** | `starts[int64]`, `trigger_rows[int64]`, ids dos pares; composição (hosts, fração do maior host, dias, famílias); identidade (hashes dos índices, das features usadas, da regra e da seed) | Pares = 16 384 / 4 096 / 8 192 em todo L; cada par dá duas janelas (negativa, positiva) |
| **Registro de identidade do probe** (`results/probe007/probe-identity-L<L>.json`) | identidade da preparação (`9385b74d…`, `preparation_hash`), regra, seed, contagens e composição por partição, hashes | Selado; o `freeze` copia a identidade para o protocolo |
| **Run** (`results/probe007/probe007-L<L>/<run_id>/run.json`) | `run_id`, `experiment_id`, modelo, seed, `sampler_seed`, configuração efetiva, `initialization_hash`, `common_backbone_hash`, `parameter_count`, artefatos (hashes), estado, `best_ref`, `last_ref`, `selection_summary`, `learned_epoch`, ambiente | Os campos que `read_run`, `transition_run` e `record_epoch` (importados) exigem; estados e transições os da 005 |
| **Histórico** (`history.jsonl`) | por epoch: métricas de treino e de Validation (inclui PR‑AUC, limiar ótimo de F1, `max_gradient_norm_before_clip`), seleção, segundos | Contíguo a partir da epoch 1, no máximo `max_epochs` |
| **Experimento** (`experiment.json`) | `experiment_id` (`probe007-L<L>`), configuração e seu hash, `comparison_fingerprint`, ids dos 12 runs, identidade do probe | Selado; um por L |
| **Protocolo congelado** (`frozen-protocol.json`) | checkpoints best (sha256, epoch, limiar de Validation), identidade do probe, `code_hash`, `lock_hash`, hash da configuração, `test_kind = "probe_constructed"` | Criado depois do último run terminar e antes do `access_intent` |
| **Acesso ao Test do probe** (`test-access.jsonl`) | `access_intent` (um), `access_outcome` por run, `inspection_access` declarados | Append‑only |
| **Avaliação** (`<run>/evaluations/<id>/metrics.json` + `predictions.npy`) | métricas no limiar 0,5 e no de Validation (Precision, Recall, F1, FPR, matriz), ranking (PR‑AUC, ROC‑AUC), benchmark (throughput, latência p50/p95/p99, memória), sha256 das predições | Selada; predições float32 na ordem dos pares |
| **Comparação** (`comparisons/<id>/comparison.{json,csv}` + ponteiro) | linhas por run (com `learned_epoch`), diferenças MC − base pareadas por seed (GRU e RNN), GRU − RNN, agregados, custo comparável | Selada; CSV com as colunas da 005 e as quatro linhas de modelo |
| **Inspeção do gate** (`inspection/<run>/inspection.json`) | peso médio por segmento por classe, peso do segmento 1, uniforme 1/N, fração ≥ 0,5, N | Só runs com MC; só Validation; diagnóstico |
| **Resumo** (`results/probe007/summary.json`) | `learned` por (modelo, L, seed), L\* por modelo, epochs até aprender, insumos de H‑A a H‑D, critério de evidência positiva por par | Só lê registros; não abre Test nenhum |
| **Orçamento** (`results/probe007/budget.json`) e **viabilidade** (`feasibility.json`) | taxas por (L, modelo), extrapolação; candidatos por partição e L, hosts, fração do maior host | Desenvolvimento; gravados antes de qualquer run final |
| **Análise** (`results/probe007/analysis.md`) | L\* por modelo, H‑A a H‑D, equivalência em L = 64, gate, custo, limitações 1–6, conclusão | Esqueleto pré‑registrado antes da grade; números só dos registros da 007 |

## Estados de um run

`created → training → selected → evaluating → completed`, com `training → failed` (falha
numérica, com motivo e epoch) e `training → interrupted` (runtime perdido, retomado num run
filho). É a máquina de estados da 005 (`RUN_TRANSITIONS`), importada sem mudança.
