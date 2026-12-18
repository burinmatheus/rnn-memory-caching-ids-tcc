# Research — Feature 013

Nenhum ponto ficou como NEEDS CLARIFICATION (spec, Clarifications 2026‑10‑16).

## R‑01 — Perfil de dois modelos

- **Decisão**: `ProbeBudgetConfig.from_dict` valida uma cópia do perfil com `models` igual aos
  quatro modelos da 007, usando o `_validate` da 007. Depois exige que o perfil real tenha
  `models == ["gru", "gru_mc"]`. O `effective` e o resto vêm da classe da 007.
- **Por quê**: as regras da 007 continuam valendo para todo o resto do perfil, sem copiar o
  validador.

## R‑02 — Perfis e conferência

- **Decisão**: `probe013-L<L>.json` é o `probe007-L<L>.json` com `models` = `["gru", "gru_mc"]`,
  `training.max_epochs` = 60, `reproducibility.seeds` = 42–47,
  `learning_criterion.seeds_required` = 4 e `runtime` na raiz da 013. Um perfil `final` que difira
  além desses campos é recusado na carga. O nome do experimento é `probe013-L(1024|4096)`.
- **Por quê**: o FR‑1303.

## R‑03 — Etapas da 007 com o perfil trocado

- **Decisão**: `stages.py` chama o `train_experiment`, o `freeze_experiment`, o
  `evaluate_experiment`, o `compare_experiment` e o `inspect_run` da 007. Durante cada chamada,
  ele troca o atributo `ProbeConfig` dos módulos `training.trainer`, `evaluation.evaluator` e
  `evaluation.inspection` por `ProbeBudgetConfig`, e restaura depois.

  Antes de treinar, ele confere:
  - a identidade da preparação e do probe contra os pins da 007 (sha256 dos registros da 007 no
    Drive);
  - a identidade do probe que o trainer constrói, que deve ser igual à da 007.
- **Emenda (2026‑10‑16, spec Clarifications)**: o probe da 007 só se reproduz com o gerador do
  commit `85d4300`. Na grade, os arrays vêm do `build-probe` desse commit (worktree separada), e
  `install-probe` instala o registro selado da 007 e confere cada array pelo hash, via o
  `load_probe` da 007. O `prepare-probe` continua existindo para os testes e para outros probes.
- **Por quê**: o `freeze` da 007 planeja as runs por `experiment["models"]`, e a comparação já
  aceita um subconjunto de modelos. Só a validação do perfil precisa mudar.

## R‑04 — Resumo e regra

- **Decisão**: `summary.summarize(root, results_007, output)` faz quatro coisas:
  - lê as runs com `latest_attempts` e, para cada uma, a epoch de aprendizado: a primeira epoch de
    `history.jsonl` com PR‑AUC de Validation > 0,9;
  - conta as seeds que aprendem até a epoch 30 e até a 60, e calcula a epoch mediana entre as que
    aprendem;
  - calcula o L\* com ≥ 4 de 6 e classifica o resultado: H‑O (L\*_GRU = 4 096 e a GRU+MC aprende
    nos dois L), H‑O parcial (a GRU aprende em 1 024 e não em 4 096), H‑M (a GRU não aprende em
    1 024 e a GRU+MC aprende nos dois) ou inconclusivo;
  - reporta, sem decidir, a evidência positiva pela regra da 007, a partir das comparações do Test
    do probe.
- **Por quê**: é a regra da spec.

## R‑05 — Reprodutibilidade das epochs 1 a 30

- **Decisão**: para as seeds 42–44, o resumo compara a PR‑AUC de Validation das epochs 1 a 30
  com a do `history.jsonl` da run da 007 do mesmo modelo, L e seed. Registra a maior diferença
  absoluta e se as 30 epochs coincidem dentro de 1e‑6. É informativo e não para nada.
- **Por quê**: sem agendamento de taxa nem parada antecipada, as 30 primeiras epochs de uma run
  de 60 deveriam ser as da 007. A comparação diz se o código e o ambiente reproduzem a 007.

## R‑06 — Smoke

- **Decisão**: um run `development` por modelo em L = 4 096, seed 42, 2 epochs e 32 batches,
  com o perfil versionado `configs/probe013/development/probe013-smoke.json`. Se a estimativa
  passar de 20 h, o pesquisador decide.

## R‑07 — Retomada

- **Decisão**: a grade roda numa thread do kernel, com o log no Drive, como na 011. O `train` da
  007 é idempotente e retoma do último checkpoint. Depois de uma queda da sessão, reexecutar a
  seção da grade continua de onde parou.
