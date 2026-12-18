# Data Model — Feature 006

**Spec**: [spec.md](spec.md) · **Pesquisa**: [research.md](research.md)

Todos os artefatos abaixo são novos e ficam em `results/rnn006/`, `configs/rnn006/` ou
`src/ids_rnn_experiment/`. Os formatos de registro (run, protocolo, avaliação, comparação,
detecção precoce) são os da 005, porque `records`, `protocol` e `environment` são importados
sem mudança. Só as diferenças estão descritas aqui.

| Entidade | Campos (diferenças em relação à 005) | Regras de validação |
| --- | --- | --- |
| **Perfil da 006** (`configs/rnn006/final/<construção>.json`) | Campos da 005 com `models = ["rnn", "rnn_mc"]`, `model.cell = "rnn_tanh"`, `model.mc_architecture_version = "rnn_mc_state_key_gate_v2"`, `tracking.mode = "disabled"` e `runtime.results_root = "results/rnn006"` | A validação (cópia de `config.py`) recusa qualquer outro par de modelos, célula, arquitetura ou modo de tracking. Os demais campos têm de ser iguais aos do perfil da 005 da mesma construção, exceto os de runtime (conferido em teste) |
| **Variante de modelo** | `model_name` ∈ {`rnn`, `rnn_mc`}; `cell = rnn_tanh`; `hidden_size = 128`; `num_layers = 1`; `dropout = 0,1`; para `rnn_mc`: `segment_size = 64`, `gate_size = 64`, `mc_architecture_version`; `parameter_count` | RNN 27 393 e RNN+MC 40 769 parâmetros com F = 81 (conferido em teste) |
| **Run** (`results/rnn006/<exp>/<run_id>/run.json`) | O registro da 005, escrito pelo `records.create_run` original. A arquitetura efetiva fica em `effective_configuration` (`model.cell`, `model_name` e `model.mc_architecture_version`). `parameter_count`, `initialization_hash` e `common_backbone_hash` ficam no histórico, gravados pelo trainer copiado como na 005. Falha numérica: estado `failed`, com `reason = "NonFiniteLossError"` e `in_progress_epoch` | Mesmo `common_backbone_hash` entre `rnn` e `rnn_mc` de mesma seed |
| **Experimento** (`results/rnn006/<exp>/experiment.json`) | `models = ["rnn", "rnn_mc"]`; ids `cicids2018-rnn-embargo-L1`, `cicids2018-rnn-global-embargo-L256` e `cicids2018-rnn-entity-L256` | Um protocolo congelado; uma única abertura de Test em `test-access.jsonl` |
| **Comparação da 006** (`comparisons/<id>/comparison.json`) | Formato da 005 com `models = ["rnn", "rnn_mc"]`, agregados por `rnn`/`rnn_mc` e `difference_mc_minus_rnn`; `paired_differences_mc_minus_rnn` por seed | Gerada pela cópia de `compare.py`; selada com `record_hash` |
| **Comparação entre construções** | Formato da 005, gerado pelo `construction.py` original (importado) sobre as comparações da 006 | A entidade A é a global, a B é a por destino; conjunto comum de alvos por `flow_id` |
| **Detecção precoce da 006** (`early-detection/<id>.json`) | Formato da 005 com `aggregate.mc_minus_rnn` no lugar de `mc_minus_gru` | Mesma definição (R‑09 da 005), incluindo o denominador da limitação 12 da 005 |
| **Inspeção do gate** | Peso médio por segmento em Validation, uniforme 1/N e número de janelas, para os runs `rnn_mc` | Só para `rnn_mc` em L = 256 (N = 4) |
| **Manifesto de cópias** (`src/ids_rnn_experiment/COPIES.json`) | Por módulo copiado: `source`, `source_sha256`, `source_commit` e `changes` (lista declarada) | Teste: o sha256 de cada origem bate com o arquivo atual da 005 (se não bater, é deriva da 005, informativa) |
| **Orçamento** (`results/rnn006/budget.json`) | Taxas do smoke na L4 por construção e modelo (ms por batch de treino e de Validation, custo fixo por run) e extrapolação da grade | Gravado antes de qualquer run final |
| **Análise da 006** (`results/rnn006/analysis.md`) | Seções da 005 com D1–D4, referência de ruído, inspeção do gate, limitações e conclusão | Cada número vem de um registro de `results/rnn006/` (a 005 só aparece como citação qualitativa) |

## Estados de um run

Os estados são os da 005, porque `records` (`RUN_TRANSITIONS`) é importado sem mudança.

- O caminho normal é `created` → `training` → `selected` → `evaluating` → `completed`.
- `interrupted` e `failed` são terminais. Um runtime perdido vira `interrupted`, e o `resume`
  cria uma nova tentativa com `parent_run_id`.
- A 006 usa `failed` para logit, perda ou gradiente não finitos (`reason = "NonFiniteLossError"`, com `in_progress_epoch`), sem retomada automática.
