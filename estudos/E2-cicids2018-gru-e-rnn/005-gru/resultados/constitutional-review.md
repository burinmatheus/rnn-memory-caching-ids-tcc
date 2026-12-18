# Revisão constitucional (gate 5) — feature 005

**Constituição**: 1.1.0, "Fluxo de Desenvolvimento e Conformidade", item 5: antes de usar
resultados no artigo, uma revisão MUST confirmar split imutável, preprocessing train-only,
sequências causais, configuração reproduzível, métricas obrigatórias e identificação do
ambiente.

**Estado**: verificação preparada em 2026‑10‑01 pelo agente de código, contra os registros
versionados (commit `933918b` mais a análise de T462). **Aceita pelo pesquisador em
2026‑10‑27** (seção final).

**Escopo**: os três experimentos finais (`cicids2018-embargo-L1`,
`cicids2018-global-embargo-L256`, `cicids2018-entity-L256`), seus 18 runs, as 18 avaliações
de Test, as comparações, a comparação entre construções, a detecção precoce e
`results/cicids2018-entity/analysis.md`.

## Os seis itens

| Item | Veredito | Ressalva |
| --- | --- | --- |
| 1. Split imutável | confirmado | reconstrução independente (SC‑402 parte 2) não registrada |
| 2. Preprocessing train-only | confirmado | — |
| 3. Sequências causais | confirmado | relatório completo da auditoria temporal não versionado |
| 4. Configuração reproduzível | confirmado | a avaliação roda sem o modo determinístico estrito |
| 5. Métricas obrigatórias | confirmado | F1 e matrizes de confusão só nos registros, não nas tabelas |
| 6. Identificação do ambiente | confirmado | — |

Nenhum requisito MUST foi violado nesses seis itens. As ressalvas estão detalhadas abaixo, e
as que pedem decisão estão na seção final.

### 1. Split imutável

- Uma única preparação para tudo: `preparation_hash 71c99adf…` nos 18 `run.json` e nos três
  `frozen-protocol.json`; `preparation_id 0ea574e4…`, o mesmo do registro de identidade
  portátil (`results/validation/cicids2018-improved-blocked-embargo-reconstruction.json`,
  identidade `9385b74d…`, `partition_hashes` por partição).
- Dentro de cada experimento, um único `comparison_fingerprint`, um único
  `configuration_hash` e um único par de `sequence_hashes` (Train/Validation) nos seis runs.
- Ordem temporal do protocolo: em cada experimento, o `frozen-protocol.json` foi criado
  depois da última epoch de treino e antes do primeiro evento de `test-access.jsonl` (um
  `access_intent`). O padrão `[train ×5, gap, validation, gap, test, gap]`, os 300 s e o
  embargo (421 segmentos `gap`, 18 433 892 flows) estão no protocolo congelado.
- A seção 6 do notebook compara a identidade portátil ao fim de toda execução, seja
  restauração do tar ou preparação (`preparation-identity --expect`), e interrompe a sessão se
  houver diferença. O registro de referência existe desde T453, antes da grade. O resultado de
  cada sessão aparece só na saída do notebook e não é gravado no repositório.
- **Ressalva (T460)**: a SC‑402 pede que **uma reconstrução** reproduza a identidade. Isso
  não foi registrado (`second_run: null`). Restaurar o tar recupera os mesmos bytes, então
  prova a integridade do arquivo e a portabilidade do cálculo da identidade, não o
  determinismo da preparação. O CLI também não grava `second_run`: `--expect` só compara.
  `append_second_run` existe em `data/identity.py`, mas nenhum comando o chama.

### 2. Preprocessing train-only

- O perfil final declara imputação pela mediana do Train, escala padrão e remoção de
  colunas constantes ou ausentes **no Train** (`effective_configuration.preprocessing`). Os
  três experimentos compartilham `preprocessing_hash 8dcaabe8…`.
- O código de dados não mudou desde o commit que treinou (`git diff 0afc345 HEAD -- src/`
  só toca `evaluation/evaluator.py`, na recuperação de run preso, e
  `experiments/early_detection_records.py`). Os testes de hoje valem, portanto, para o código
  que preparou e treinou.
- Testes rodados em 2026‑10‑01 no HEAD (`82 passed, 1 skipped`; o pulado é a variante de
  `attempted.npy` que só existe no schema 2018 e roda na outra parametrização):
  `tests/unit/test_preprocessing.py` (inclui
  `test_validation_and_test_cannot_modify_training_statistics` e
  `test_round_trip_never_fits_again`) e `tests/integration/test_label_independence.py` (fixture
  construída e fixture CSE‑CIC‑IDS2018: rótulos de Test, `gap`, Validation e `Attempted` não
  mudam índice, treino, class weight nem seleção).
- O armazém de contexto é só transformado, e `context/labels.npy` guarda −1 nas linhas de Test
  (MR‑402).

### 3. Sequências causais

- Janela = os L flows anteriores da mesma chave no mesmo arquivo (dia), em ordem de rank UTC
  em microssegundos (`temporal-evidence.json`: método `cicids2018_utc_start_timestamp_v1`,
  `semantics: flow_start`, `tie_policy: same_instant_is_simultaneous`,
  `status: confirmed_first_session`).
- O `prepare` final recusa uma admissão que não seja `verified` (`data/preparation.py:638`).
  A preparação usada pelos 18 runs prova, portanto, que a auditoria de 100 % dos flows terminou
  `verified` (FR‑403).
- Nos relatórios de Test das duas construções, nenhuma janela cabe num único grupo de
  simultaneidade (`share_within_one_simultaneity_group` = 0).
- Testes rodados em 2026‑10‑01 no HEAD: `test_temporal_split`, `test_sequences`,
  `test_entity_sequences`, `test_sequence_report`, `test_sequence_loaders` e
  `test_cicids2018_protocol`.
- **Ressalva**: o relatório completo da auditoria (T451, `cicids2018-audit.json`) não está
  versionado no repositório, e a evidência acima é indireta. A condição (d) da emenda 1.1.0
  (linhas de Test como contexto sem rótulo em janelas de Train/Validation) está declarada e
  testada, mas a fração não foi medida (`analysis.md` §5).

### 4. Configuração reproduzível

- Perfis versionados `configs/final/cicids2018-*.json`, inalterados desde `0afc345`. As cópias
  de runtime (`results/notebook-runtime/colab-cicids2018-entity/*-runtime.json`) diferem
  deles só em `runtime.results_root`, `runtime.checkpoints_root` e `tracking.mode`.
- Cada `run.json` registra os campos do princípio V: modelo, dataset, features (81 nomes),
  L, `segment_size` do MC, hidden, camadas, batch, learning rate, epochs, early stopping, seed,
  versões, dispositivo, data/hora e métricas. Também registra `initialization_hash`,
  `sampler_seed` e o sha256 de cada checkpoint.
- O treino rodou em modo determinístico estrito (`seed_everything`: `deterministic_algorithms
  = true`, `cudnn.benchmark = false`, `CUBLAS_WORKSPACE_CONFIG`) nos 18 runs.
- **Ressalva**: a avaliação é só inferência, sem gerador aleatório, e não chama
  `seed_everything`. As 18 avaliações registram `deterministic_algorithms = false`, como as
  da 004. As métricas vêm das predições persistidas (`predictions.npy`, versionadas), então
  são reproduzíveis a partir do repositório. Uma reavaliação dos checkpoints poderia diferir
  no arredondamento de ponto flutuante; isso não foi medido. Os checkpoints ficam no Drive,
  identificados por sha256 no protocolo congelado.

### 5. Métricas obrigatórias

- Cada `evaluations/*/metrics.json` tem Precision, Recall, F1, FPR e a matriz de confusão,
  no limiar 0,5 e no limiar de Validation, além de PR‑AUC e ROC‑AUC (`ranking`).
  `metric_unavailable_reasons`, `extended_unavailable_reasons` e
  `attempted_unavailable_reason` estão vazios nos 18 runs, e `scientifically_valid = true`
  nas 18 avaliações.
- Recall e FPR têm análise explícita (`analysis.md` §2 e §3), por família e por grupo (§4).
- O princípio X está atendido: throughput, memória CUDA e latência p50/p95/p99 (§7), sem
  alegação de tempo real.
- **Ressalva**: F1 e as matrizes de confusão não aparecem nas tabelas da análise; a §2 resume
  as matrizes em FP + FN. Os valores estão nos registros.

### 6. Identificação do ambiente

- Os 18 treinos e as 18 avaliações registram o mesmo ambiente: NVIDIA L4, CUDA 13.0, torch
  2.13.0+cu130, Python 3.12.3, Linux 6.6.122, `lock_hash 3bf222ca…`, `code_hash 7111dd35…`,
  commit `0afc345`, `dirty = false`.
- As comparações, a comparação entre construções e a detecção precoce também registram o
  próprio ambiente. A detecção precoce foi regenerada no commit `a23e5ed`, que contém a
  correção de `b4942fe`.

## Princípio I (Test indisponível): pontos que pedem julgamento

Os seis itens acima passam, mas o princípio I tem três ocorrências declaradas que só o
pesquisador pode aceitar ou recusar:

1. **Exposição antes do treino** (`analysis.md` §1.1): o agente contou, com `grep` sobre os
   CSVs completos (que incluem Test), as linhas de `infiltration` e de `Infiltration - NMAP
   Portscan`. As contagens não foram versionadas nem usadas, e a decisão tomada removeu uma
   afirmação em vez de escolher uma configuração.
2. **Aberturas do Test além da avaliação única** (limitação 10): a dupla avaliação do global
   (OOM no benchmark, sem registro gravado na primeira; métricas só da segunda), as
   tentativas de detecção precoce e os `sequence-report` repetidos. Todas vieram depois do
   `freeze` e nenhuma mudou checkpoint, limiar, seleção ou configuração.
3. **Correção da detecção precoce depois de ver registros derivados do Test** (limitação
   10). A constituição exige que "mudanças metodológicas feitas após observar o teste" virem
   novo experimento. A leitura proposta é que esta **não** é uma mudança metodológica: os
   dois defeitos contrariavam a definição pré‑registrada (R‑09: intervalos em segundos, só
   episódios de Test), e a correção a restaura sem tocar em modelos, limiares ou seleção. O
   que o Test mostrou foi o sintoma (episódios de um alvo só), não uma direção de resultado.
   O denominador da fração detectada (limitação 12) **não** foi alterado, justamente para não
   mudar uma definição depois do Test.

## Atribuição e linguagem no artigo

- A análise descreve o mecanismo como "Memory Caching, tal como adaptado" (§10). O texto do
  artigo precisa seguir `docs/methodology/memory-caching-adaptation.md`: adaptação a uma GRU
  para NIDS, não reprodução do trabalho original.
- Nenhuma alegação de tempo real; o custo está medido e é comparável só dentro desta grade
  (limitação 7).
- O resultado do MC é nulo com tendência negativa, num dataset no teto (limitação 11). Ele
  não pode ser apresentado como replicação formal da 004 (limitação 5, §9).

## Aceite do pesquisador

- [X] Itens 1–6 confirmados, com as ressalvas acima.
- [X] Exposição de §1.1 aceita: as contagens não foram versionadas nem usadas, e a decisão
      removeu uma afirmação em vez de escolher uma configuração.
- [X] Aberturas extras do Test (limitação 10) aceitas.
- [X] Correção da detecção precoce classificada como correção de implementação, não como
      mudança metodológica.
- [X] Avaliação sem modo determinístico estrito aceita (como na 004).
- [X] SC‑402 parte 2 (T460): declarada como limitação (a reconstrução da preparação numa segunda
      sessão não foi feita; a identidade portátil foi conferida nos runtimes que treinaram).
- [X] Condição (d), fração não medida: declarada como limitação.

Responsável: pesquisador, por delegação do pesquisador ("resolva as pendências") · Data: 2026‑10‑27. Sob a constituição 1.3.0, a GRU
continua uma das duas células da comparação principal.
