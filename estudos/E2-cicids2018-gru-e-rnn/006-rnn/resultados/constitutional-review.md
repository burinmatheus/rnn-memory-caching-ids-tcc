# Revisão constitucional (gate 5) — feature 006

**Constituição**: 1.2.0.
- "Fluxo de Desenvolvimento e Conformidade", item 5: antes de usar resultados no artigo, uma
  revisão MUST confirmar split imutável, preprocessing train-only, sequências causais,
  configuração reproduzível, métricas obrigatórias e identificação do ambiente.
- Princípio III: as condições (a)–(e) do experimento secundário RNN vs RNN+MC (emenda 1.2.0).

**Estado**: verificação preparada em 2026‑10‑05 pelo agente de código, contra os registros
importados em `results/rnn006/` (T531) e a análise de T532 (`analysis.md`). **Aceita pelo
pesquisador em 2026‑10‑27** (seção final).

**Escopo**:
- os três experimentos finais (`cicids2018-rnn-embargo-L1`,
  `cicids2018-rnn-global-embargo-L256` e `cicids2018-rnn-entity-L256`) e seus 18 runs;
- as 18 avaliações de Test, as comparações e a comparação entre construções;
- a detecção precoce, a inspeção do gate e `results/rnn006/analysis.md`.

## Os seis itens

| Item | Veredito | Ressalva |
| --- | --- | --- |
| 1. Split imutável | confirmado | identidade conferida no runtime sem registro versionado; reconstrução independente (SC‑402 parte 2, T460 da 005) não registrada, herdada |
| 2. Preprocessing train-only | confirmado | — |
| 3. Sequências causais | confirmado | condição (d) da emenda 1.1.0 declarada e testada, mas a fração não foi medida (herdada da 005) |
| 4. Configuração reproduzível | confirmado | a avaliação roda sem o modo determinístico estrito, como na 004 e na 005 |
| 5. Métricas obrigatórias | confirmado | — |
| 6. Identificação do ambiente | confirmado | — |

Nenhum requisito MUST foi violado nesses seis itens. As ressalvas estão detalhadas abaixo, e as
que pedem decisão estão na seção final.

### 1. Split imutável

- **Uma única preparação, a da 005.** Os 18 `run.json` e os três `frozen-protocol.json` têm
  `preparation_hash 71c99adf…` e `preparation_id 0ea574e4…`. Os protocolos têm também
  `inventory_hash 4e47b726…` e `label_map_hash e5f29ae0…`, os mesmos do registro de identidade
  portátil (`results/validation/cicids2018-improved-blocked-embargo-reconstruction.json`,
  identidade `9385b74d…`). Fora os campos do modelo e da execução, cada protocolo é igual ao da
  005 da mesma construção (`analysis.md` §1).
- **Dentro de cada experimento**, os seis runs têm um único `comparison_fingerprint`, um único
  `configuration_hash` e um único par de `sequence_hashes`. O par é o mesmo da 005 na mesma
  construção.
- **Ordem temporal.** Em cada experimento, o `frozen-protocol.json` foi criado depois do último
  run selecionado e de 4 a 5 s antes do único `access_intent` de `test-access.jsonl`. O padrão
  `[train ×5, gap, validation, gap, test, gap]`, os 300 s e o embargo (421 segmentos `gap`,
  18 433 892 flows) estão no protocolo congelado.
- **Conferência no runtime.** A seção 3 do notebook da 006 roda
  `preparation-identity --expect` contra o registro de referência e para em qualquer diferença.
  O resultado aparece só na saída do notebook e não é gravado no repositório.
- **Ressalva (herdada da 005, T460).** A SC‑402 pede que uma **reconstrução** reproduza a
  identidade, e isso não foi registrado. A 006 restaurou o mesmo tar e não mudou nada na
  preparação, então herda a ressalva sem agravá‑la.

### 2. Preprocessing train-only

- **A preparação é a da 005.** A 006 nunca prepara: usa a preparação da 005, com o
  preprocessing ajustado só no Train (`preprocessing_hash 8dcaabe8…` no registro de
  identidade).
- **Código de dados inalterado.** Os módulos de dados são importados de `ids_experiment` sem
  modificação (FR‑502), e o `COPIES.json` não lista nenhum módulo de dados.
  `git diff 0afc345 HEAD -- src/ids_experiment/data` sai vazio: o código que preparou a 005 é o
  mesmo no commit da 006.
- **Testes.** A suíte completa rodou em 2026‑10‑05 no HEAD (T535; resultado em `tasks.md`).
  Ela inclui `tests/unit/test_preprocessing.py` (`test_validation_and_test_cannot_modify_training_statistics`,
  `test_round_trip_never_fits_again`) e `tests/integration/test_label_independence.py`, com a
  fixture CSE‑CIC‑IDS2018.
- **Armazém de contexto.** É só transformado, e `context/labels.npy` guarda −1 nas linhas de
  Test (MR‑402). Os relatórios de Test da 006 leram `test/labels.npy` só depois do `evaluate`
  (`labels_read`).

### 3. Sequências causais

- **Janelas idênticas às da 005.** Os `sequence_hashes` e os `sequence-{train,validation}.json`
  são iguais aos da 005. Os relatórios de Test também são iguais, exceto em `test_access`. A
  janela é feita dos L flows anteriores da mesma chave no mesmo arquivo, em ordem de rank UTC
  em microssegundos, e nos dois relatórios `share_within_one_simultaneity_group` = 0.
- **Modelos causais.** A RNN é unidirecional (`nn.RNN`, `bidirectional=False`). Os endpoints do
  cache nunca passam do fim da janela, e o último endpoint é o próprio alvo (contracts/models.md
  da 006). `tests/rnn006/unit/test_rnn_models.py` cobre as formas, a ausência de estado entre
  forwards e a soma 1 dos pesos.
- **Testes.** A suíte completa (T535) inclui `test_temporal_split`, `test_sequences`,
  `test_entity_sequences`, `test_sequence_report`, `test_sequence_loaders`,
  `test_cicids2018_protocol` e a cadeia da 006 na fixture (`tests/rnn006/integration`).
- **Ressalva (herdada da 005).** A condição (d) da emenda 1.1.0 está declarada e testada: linhas
  de Test entram como contexto sem rótulo em janelas de Train/Validation. A fração dessas
  linhas não foi medida (`results/cicids2018-entity/analysis.md` §5). A 006 usa as mesmas
  janelas, então essa fração é a mesma, também não medida.

### 4. Configuração reproduzível

- **Perfis.** Os perfis versionados `configs/rnn006/final/*.json` estão inalterados desde
  `ebe970f`. As cópias de runtime (`results/rnn006/notebook-runtime/*-runtime.json`) diferem
  deles só em `runtime.results_root` e `runtime.checkpoints_root`.
- **`run.json`.** Cada um registra a configuração efetiva: modelo, célula, hidden, camadas,
  dropout, segmento, gate, versão do MC, batch, learning rate, epochs, early stopping e seed.
  Registra também os 81 nomes de features, `initialization_hash`, `sampler_seed` e o sha256
  de cada checkpoint.
- **`states.jsonl`.** Registra `parameter_count`, `common_backbone_hash`,
  `gate_initialization_seed`, o class weight e o posicionamento do contexto.
- **Treino determinístico.** Os 18 runs treinaram em modo determinístico estrito
  (`deterministic_algorithms = true`, `cudnn_benchmark = false`).
- **Ressalva.** As 18 avaliações registram `deterministic_algorithms = false`, como as da 004 e
  da 005. As métricas vêm das predições persistidas (`predictions.npy`, versionadas em
  `results/rnn006/`), então são reproduzíveis a partir do repositório. Os checkpoints ficam no
  Drive (`checkpoints/rnn006/`), identificados por sha256 no protocolo congelado.

### 5. Métricas obrigatórias

- **Por avaliação.** Cada `evaluations/*/metrics.json` tem Precision, Recall, F1, FPR e a matriz
  de confusão, no limiar 0,5 e no limiar de Validation, além de PR‑AUC e ROC‑AUC (`ranking`).
  `metric_unavailable_reasons`, `extended_unavailable_reasons` e `attempted_unavailable_reason`
  estão vazios nos 18 runs, e `scientifically_valid = true` nas 18 avaliações.
- **Na análise.** Recall e FPR têm análise explícita (`analysis.md` §2 e §3), por família e por
  grupo (§4). A §2 traz também F1, a matriz de confusão e FP + FN de cada run, como pede a
  US‑034, então a ressalva da 005 sobre essas tabelas não se repete.
- **Princípio X.** Atendido: throughput, memória CUDA e latência p50/p95/p99 estão na §7, sem
  alegação de tempo real.

### 6. Identificação do ambiente

- **Treinos e avaliações.** Os 18 treinos e as 18 avaliações registram o mesmo ambiente:
  - NVIDIA L4, CUDA 13.0, torch 2.13.0+cu130, Python 3.12.3, Linux 6.6.122+;
  - `lock_hash 3bf222ca…`, `code_hash aad5cb78…`;
  - commit `ebe970f`, `dirty = false`.
- **Registros derivados.** As comparações, a comparação entre construções e a detecção precoce
  registram o próprio ambiente, no mesmo commit e com o mesmo `code_hash`. As duas últimas
  rodaram na CPU do runtime.

## Princípio III: condições do experimento secundário

| Condição | Veredito | Evidência |
| --- | --- | --- |
| (a) não substitui, não reinterpreta e não reabre o experimento principal | confirmada | FR‑501: `git diff --name-status bcce942 HEAD` só tem adições, fora a emenda 1.2.0; a importação não mudou nenhum arquivo de `results/cicids2018-*`, e nenhum experimento da 005 foi reaberto, recongelado ou reavaliado |
| (b) a RNN simples é a única arquitetura acrescentada, e o MC mantém a mesma agregação | confirmada | `rnn_memory_caching.py` é cópia de `gru_memory_caching.py` só com as mudanças listadas em `COPIES.json` (teste do manifesto); com a célula trocada por uma GRU, a classe da 006 reproduz a GRU+MC v2 com saída idêntica (`test_rnn_models.py`) |
| (c) os mesmos controles de comparação justa entre RNN e RNN+MC | confirmada | mesma preparação, índice, seeds, `sampler_seed`, otimizador, loss, class weight, seleção, limiar e avaliação (um `comparison_fingerprint` por experimento); `common_backbone_hash` igual em cada seed; parâmetros declarados (27 393 e 40 769) |
| (d) experimento próprio, com a exposição declarada | confirmada | `specs/006-rnn-mc-cicids2018/`, `configs/rnn006/`, três protocolos congelados e `results/rnn006/`; a exposição do Test da 2018 está na spec (Experiment classification), no plano e na análise (cabeçalho e limitação 1) |
| (e) conclusões fora do experimento principal | confirmada | a análise (§10–§11) apresenta a 006 como experimento secundário, comparado com a 005 só qualitativamente; a análise da 005 não foi tocada |

## Princípio I (Test indisponível): pontos que pedem julgamento

Os seis itens e as cinco condições passam, mas o princípio I tem duas ocorrências declaradas que
só o pesquisador pode aceitar ou recusar:

1. **Exposição anterior ao desenho.** O Test da 2018 foi aberto e analisado na 005, e o desenho
   da 006 foi motivado por esses resultados. A constituição pede que mudanças feitas depois de
   observar o teste virem um novo experimento, e a 006 é registrada assim. Todos os controles
   são os da 005, e a única escolha nova, a célula sem portas, foi fixada na spec antes de
   qualquer treino.
2. **Aberturas do Test da 006.** Cada experimento tem uma única avaliação (`access_intent` com
   seis saídas bem‑sucedidas, sem repetição), mais as leituras declaradas depois do `evaluate`:
   `sequence-report`, `compare-constructions` e `early-detection`. Nenhuma mudou checkpoint,
   limiar, seleção ou configuração. Ao contrário da 005, não houve avaliação repetida nem
   registro refeito.

Na importação e na análise (T531–T533), o agente leu do Test só os registros gerados depois da
avaliação autorizada (métricas, descritores de predições, relatórios e episódios). Nenhum CSV de
origem foi lido, e nenhuma estatística de rótulo foi calculada fora desses registros.

## Observações sem violação

- **Explosão de gradiente.** Na construção por destino, a norma do gradiente antes do corte
  chegou a 7,2e8. O corte de norma 1 manteve o treino finito, e a explosão fica reportada, não
  corrigida (`analysis.md` §9), como manda a spec (Edge Cases).
- **Teto de epochs.** Quatro runs pararam na epoch 20 ainda melhorando a Validation
  (`analysis.md` §9), como três runs da 005.
- **Orçamento.** O limite superior medido foi de 20,97 h, dentro da faixa do plano. Não houve
  redução de escopo (`analysis.md` §0).

## Atribuição e linguagem no artigo

- **Atribuição.** A RNN+MC é uma adaptação da adaptação deste projeto (MR‑508). O texto do
  artigo precisa descrevê‑la como o Memory Caching adaptado da GRU, aplicado aos estados de uma
  RNN tanh. Não é o mecanismo do artigo de referência nem uma reprodução dele (ver
  `docs/methodology/memory-caching-adaptation.md` e `contracts/models.md` da 006).
- **Custo.** Nenhuma alegação de tempo real. O custo é comparável só dentro desta grade.
- **Alcance do resultado.** O resultado é nulo, com tendência negativa, num dataset no teto. É
  um experimento secundário, comparado com a 005 só qualitativamente, e não testa o cache onde
  a memória longa importa (`analysis.md` §11).

## Aceite do pesquisador

- [X] Itens 1–6 confirmados, com as ressalvas acima.
- [X] Condições (a)–(e) do princípio III confirmadas como estavam na 1.2.0. Pela emenda 1.3.0
      (2026‑10‑27), a condição (e) foi revogada: as conclusões da 006 passam a responder à
      pergunta central, ao lado das da GRU, e a comparação com a 005 continua qualitativa.
- [X] Exposição do Test da 2018 (aberto na 005) aceita, com a 006 registrada como experimento
      novo.
- [X] Aberturas do Test da 006 aceitas: uma avaliação por experimento e as leituras de
      relatório declaradas.
- [X] Avaliação sem modo determinístico estrito aceita, como na 004 e na 005.
- [X] Ressalvas herdadas da 005 (T460 e condição (d)) aceitas para a 006 nos mesmos termos da
      005 (declaradas como limitação).
- [X] Conferência da identidade portátil sem registro versionado aceita e declarada.

Responsável: pesquisador, por delegação do pesquisador ("resolva as pendências") · Data: 2026‑10‑27.
