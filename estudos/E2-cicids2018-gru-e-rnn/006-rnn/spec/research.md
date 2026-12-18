# Research — Feature 006 (RNN simples vs. RNN+MC no CSE‑CIC‑IDS2018 corrigido)

**Data**: 2026-10-02 · **Spec**: [spec.md](spec.md) · **Plano**: [plan.md](plan.md)

Todas as decisões abaixo respeitam a restrição do pesquisador (FR‑501): nenhum arquivo
existente é alterado. O levantamento foi feito no commit `8d6fa52`.

## R‑01 — Fronteira do pacote apartado: o que copiar e o que importar

- **Fatos**:
  - O grafo de imports de `src/ids_experiment` (extraído com `ast`) mostra o par
    `gru`/`gru_mc` fixo nestes pontos:
    - `config.py`: `models` precisa ser `["gru", "gru_mc"]`, com validação dos parâmetros do
      MC;
    - `cli.py`: `train --model {gru,gru_mc}`;
    - `models/factory.py`;
    - os quatro consumidores de `build_model`: `training/trainer.py`,
      `evaluation/evaluator.py`, `evaluation/benchmark.py` e `evaluation/inspection.py`
      (`model != "gru_mc"`);
    - `experiments/compare.py`, com 15 laços e chaves `gru`/`gru_mc`;
    - `evaluation/early_detection.py` (`mc_minus_gru`);
    - `experiments/early_detection_records.py`;
    - `experiments/tracking*.py`.
  - Os demais módulos usam de `config` só auxiliares que não dependem do modelo
    (`sequence_options`, `SEQUENCE_KEYS`, `SEQUENCE_HISTORIES`) ou recebem a configuração
    como dicionário já validado. É o caso de `data/*`, `experiments/records.py`,
    `experiments/protocol.py` (itera `experiment["models"]`), `experiments/environment.py`,
    `experiments/construction.py` (itera os modelos das linhas de comparação),
    `evaluation/sequence_report.py` (aceita dicionário), `evaluation/metrics.py` e
    `training/checkpoint.py`.
- **Decisão (opção B, decisão do pesquisador)**: o pacote novo `src/ids_rnn_experiment/`
  contém:

  | No pacote da 006 | Origem | Mudança |
  | --- | --- | --- |
  | `config.py` | cópia de `ids_experiment/config.py` | `models = ["rnn", "rnn_mc"]`; `model.cell = "rnn_tanh"`; arquitetura `rnn_mc_state_key_gate_v2`; `tracking.mode = "disabled"` |
  | `models/rnn.py`, `models/rnn_memory_caching.py` | novos | RNN tanh e RNN+MC (R‑02) |
  | `models/factory.py` | cópia de `ids_experiment/models/factory.py` | constrói `rnn` e `rnn_mc` com backbone compartilhado |
  | `training/trainer.py` | cópia | imports do pacote novo; sem publicação de tracking |
  | `evaluation/evaluator.py`, `benchmark.py`, `inspection.py` | cópias | imports do pacote novo; `rnn_mc` na inspeção; sem tracking |
  | `experiments/compare.py` | cópia | pares `rnn`/`rnn_mc`; chave `difference_mc_minus_rnn` |
  | `evaluation/early_detection.py`, `experiments/early_detection_records.py` | cópias | pares `rnn`/`rnn_mc`; chave `mc_minus_rnn` |
  | `cli.py`, `__main__.py` | cópia parcial | só os comandos da 006 (contracts/cli.md) |

  Tudo o mais é importado de `ids_experiment` **sem modificação**: dados, janelas,
  preprocessing, armazém de contexto, `records`, `protocol`, `environment`, `construction`,
  `sequence_report`, `metrics`, `checkpoint`, `identity` e `errors`.
- **Rationale**: copiar só o que está acoplado mantém a 006 apartada na orquestração (a ordem
  dos módulos do protocolo é dela) e evita duplicar ~6 000 linhas de dados e preparação, que
  são usadas aqui só para leitura e já estão auditadas. Na cópia, o protocolo de treino e
  avaliação (seleção, limiar, freeze, Test único) é o mesmo código, provado pelo teste de
  equivalência (R‑06).
- **Alternativas rejeitadas**:
  - **Opção A** (substituir `build_model` em tempo de execução): recusada pelo pesquisador. Os
    registros ficariam com rótulos `gru`/`gru_mc` para modelos RNN.
  - **Copiar o pipeline inteiro**: duplicaria `data/*` sem nenhuma diferença e criaria uma
    segunda preparação "oficial" que nunca roda.

## R‑02 — Os modelos

- **Decisão**:
  - `RNNClassifier`: `nn.RNN(F, 128, num_layers=1, nonlinearity="tanh", batch_first=True)`,
    com a mesma cabeça da GRU (`LayerNorm(H)`, `Dropout(0,1)`, `Linear(H, 1)`) sobre o
    último estado e `h0 = 0` a cada forward.
  - `RNNMemoryCachingClassifier`: cópia de `GRUMemoryCachingClassifier` (v2) com a célula
    recorrente trocada por `nn.RNN` tanh; segmentos, endpoints, keys de estado, query do
    último flow, softmax e cabeça idênticos.
  - Versão de arquitetura própria: `rnn_mc_state_key_gate_v2`.
  - A factory da 006 constrói o backbone (recorrência + cabeça) com a seed comum, copia esse
    backbone para a RNN+MC e reinicializa as projeções do gate com a seed própria num
    `fork_rng` isolado, como na factory original.
- **Contagens (F = 81)**: RNN 27 393; RNN+MC 40 769 (+13 376 do gate: 81×64 + 128×64).
  Calculadas em 2026‑10‑02 com `torch`; as da GRU (81 409) e da GRU+MC (94 785) conferem com
  os modelos reais.
- **Rationale**: copiar a classe do MC, em vez de herdar dela, mantém o pacote apartado. O
  teste de R‑06 prova que a agregação é numericamente a mesma: a cópia com a célula GRU
  injetada reproduz a original.
- **Alternativa rejeitada**: herdar de `GRUMemoryCachingClassifier` e trocar o atributo `gru`
  por uma RNN funcionaria, mas deixaria pesos chamados `gru.*` numa RNN e acoplaria a 006 à
  classe da 005.

## R‑03 — Configuração e identidade científica

- **Decisão**: perfis em `configs/rnn006/final/` com os campos da 005, mudando só:
  - `models = ["rnn", "rnn_mc"]`;
  - `model.cell = "rnn_tanh"`;
  - `model.mc_architecture_version = "rnn_mc_state_key_gate_v2"`;
  - `tracking.mode = "disabled"`;
  - `runtime.results_root = results/rnn006`.

  O fingerprint de comparação (`records.comparison_configuration`, importado sem mudança)
  remove `model_name`, `segment_size`, `gate_size` e `mc_architecture_version`, mas mantém
  `model.cell`. Assim, RNN e RNN+MC compartilham o fingerprint dentro da 006, e nenhum
  fingerprint da 006 coincide com um da 005.
- **Rationale**: `model.cell` torna a arquitetura efetiva parte da identidade científica
  (FR‑503) sem mudar o código que calcula o fingerprint.
- **Fato verificado**: `create_run` e `protocol` leem `config["tracking"]["mode"]` e o
  repassam a `collect_environment`, que não valida o valor. Por isso `"disabled"` é aceito e
  fica registrado.

## R‑04 — Sem tracking nem MLflow

- **Decisão**: as cópias de `trainer`, `evaluator` e `benchmark` removem toda publicação de
  tracking (`publish_records`, `sync_tracking`, `rebuild_events`, perfis de tracking).
  `experiments/tracking*.py` não é importado pela 006.
- **Rationale**: o tracking fixa as linhas `gru`/`gru_mc` (`tracking_records.py:225`), e o
  MLflow está fora do escopo da spec. Registros locais selados bastam para a análise.
- **Atualização (2026‑10‑05, spec §Clarifications)**: o pesquisador pediu a publicação no
  MLflow depois da grade. Durante o treino, a decisão acima continua valendo: nenhum run da 006
  publicou nada. A publicação posterior é uma projeção dos registros selados, pelo mecanismo da
  005, com duas cópias novas:
  - `experiments/tracking_records.py`. Muda só a lista de modelos aceitos no CSV da comparação
    (`rnn`/`rnn_mc`), e `TrackingConflict` é importada da origem. A classe precisa ser a mesma
    que o `mlflow_transport` (importado sem mudança) levanta, senão um conflito remoto viraria
    "pendente";
  - `experiments/tracking.py`. Muda só a origem dos imports da projeção.

  O CLI da 006 ganha `tracking-status` e `tracking-sync`, com os argumentos da 005. O servidor,
  o transporte e o perfil (`scripts/start_mlflow.py`, `mlflow_transport.py`,
  `configs/tracking/local.json`) são usados sem mudança.

## R‑05 — Onde ficam as coisas (só arquivos novos)

- **Decisão**:
  - código em `src/ids_rnn_experiment/`;
  - perfis em `configs/rnn006/{development,final}/`;
  - testes em `tests/rnn006/{unit,integration}/`;
  - notebook em `notebooks/rnn006/run_cicids2018_rnn.ipynb`;
  - resultados em `results/rnn006/<experimento>/`;
  - documentação em `specs/006-rnn-mc-cicids2018/`.
- **Fatos verificados**:
  - A instalação editável põe `src/` no caminho de import
    (`__editable__.rnn_memory_caching_ids-0.1.0.pth`), então o pacote novo é importável sem
    mudar o `pyproject.toml`.
  - O `code_hash` (`environment._code_hash`) cobre `src/`, `scripts/` e `configs/`, então o
    código e os perfis da 006 entram na identidade de cada run.
  - `pytest` coleta `tests/` (o `testpaths` existente), incluindo `tests/rnn006/`.

## R‑06 — Prova de que as cópias preservam o protocolo

- **Decisão**: dois testes de integração na fixture CSE‑CIC‑IDS2018 (`tests/fixtures/cicids2018`,
  só leitura).
  1. **GRU injetada**: o mesmo perfil e a mesma seed treinados pelo pipeline existente
     (`gru`) e pelo trainer da 006, com a factory substituída **só no teste** pela factory
     original. Histórico por epoch, melhor epoch, limiar de Validation e pesos selecionados
     MUST ser idênticos.
  2. **MC copiado**: a `RNNMemoryCachingClassifier` com a célula GRU injetada e os mesmos
     pesos produz a mesma saída que a `GRUMemoryCachingClassifier` original.
- **Manifesto de cópias**: `src/ids_rnn_experiment/COPIES.json` registra, para cada módulo
  copiado, o caminho e o sha256 da origem no commit da cópia, além das mudanças permitidas.
  Cada arquivo copiado tem um cabeçalho com origem, commit e mudanças. Um teste confere que
  os sha256 de origem ainda batem; se não baterem, é deriva da 005, e é informativo.

## R‑07 — Dados, Test e exposição

- **Decisão**: a preparação é a da 005 (`cicids2018-improved-blocked-embargo-v1`), restaurada
  do tar no Drive e verificada por `preparation-identity --expect`, importado sem mudança.
  Antes do primeiro `evaluate`, o notebook garante os CSVs de origem no disco (extraídos do
  zip do Drive e verificados contra o inventário), como a seção 10 da 005, porque o tar não
  tem os rótulos de Test.
- **Exposição**: o Test da 2018 foi aberto na 005. A 006 o abre uma vez por experimento novo,
  e isso fica registrado em `results/rnn006/<experimento>/test-access.jsonl`. Nada da 005 é
  reaberto.

## R‑08 — Custo e orçamento

- **Fatos (005, L4, contexto na GPU)**: treino de 16,0/16,7 ms por batch (GRU,
  destino/global) e 25,0 ms (GRU+MC); Validation de ~25,8 ms por batch de 1 024 nas
  construções L = 256; L = 1 com 9,4/20,2 ms de treino e ~2 ms de Validation; custo fixo de
  9–16 min por run; ~1 h para restaurar o tar.
- **Estimativa (limite superior, 20 epochs)**: RNN L = 256, ~1,7 h por run; RNN+MC L = 256,
  ~2 h; L = 1, ~0,7 h. Os 18 runs somam até ~24 h, ~14 h com a parada típica da 005, mais
  avaliação, relatórios e restaurações.
- **Decisão**: um smoke na L4 por construção e modelo (perfil de desenvolvimento, uma seed,
  2 epochs de 200 batches de treino e a Validation inteira) mede as taxas antes da grade. A
  extrapolação fica em `results/rnn006/budget.json`. Uma redução de escopo, se houver, é
  decidida e registrada antes de qualquer run final.

## R‑09 — Spec Kit sob a restrição

- **Decisão**: `create-new-feature.sh` e `setup-plan.sh` não rodam, porque gravam em
  `.specify/feature.json`. O hook `agent-context` não roda, porque reescreve o `CLAUDE.md`. Os
  templates são copiados à mão para o diretório da feature, e o diretório é informado
  explicitamente a cada passo.
- **Exceção autorizada (2026‑10‑02)**: a emenda constitucional 1.2.0 altera
  `.specify/memory/constitution.md` (princípios III e XIV). É a única mudança num arquivo
  existente, aprovada pelo pesquisador para resolver o gate de escopo.
