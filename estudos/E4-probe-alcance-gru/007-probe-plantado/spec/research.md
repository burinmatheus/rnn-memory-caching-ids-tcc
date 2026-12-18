# Research — Feature 007 (probe de dependência longa plantada)

Decisões da Phase 0. Cada uma segue o formato Decisão / Rationale / Alternativas. Nenhuma foi
tomada com base em dados do Test real da 2018, nem em contagens por dia ou por host do probe.
As únicas contagens consultadas foram as de Train/Validation do registro de reconstrução
(`composition_train_validation_only`).

## R‑01 — Pacote novo e enxuto, importando as peças testadas

- **Decisão**: o código da 007 fica em `src/ids_probe_experiment/`, com módulos **novos** (sem
  cópias), e importa sem modificação:

  | Peça | De onde | Uso |
  | --- | --- | --- |
  | `build_model` para `gru`/`gru_mc` | `ids_experiment.models.factory` | construção com backbone compartilhado e gate com seed própria; recebe um dicionário `{model, seed, model_name}` |
  | `build_model` para `rnn`/`rnn_mc` | `ids_rnn_experiment.models.factory` | idem, para a célula sem portas |
  | `run_epoch`, `Selection`, `TrainingError`, `synchronize` | `ids_experiment.training.trainer` | o laço de uma epoch (loss, corte de norma, métricas, norma do gradiente) e a seleção pela Validation |
  | `save_checkpoint`, `load_checkpoint`, `checkpoint_hashes` | `ids_experiment.training.checkpoint` | checkpoints por sha256 |
  | `write_json`, `append_jsonl`, `read_json`, `read_jsonl`, `hash_json`, `file_hash`, `experiment_lock`, `read_run`, `transition_run`, `record_epoch`, `_sealed`, `_read_sealed` | `ids_experiment.experiments.records` | registros selados e a máquina de estados dos runs |
  | `seed_everything`, `collect_environment`, `resolve_device`, `capture_rng_state`, `restore_rng_state` | `ids_experiment.experiments.environment` | determinismo e ambiente |
  | `from_logits`, `ranking_metrics` | `ids_experiment.evaluation.metrics` | métricas no limiar e sem limiar |
  | `load_context_store` | `ids_experiment.data.context` | features, partições, ranks e listas por host da preparação da 005 |
  | `run_benchmark` | `ids_rnn_experiment.evaluation.benchmark` | custo sem tracking; na CUDA, o worker de RSS da CPU (que usa a factory da 006) não roda |

  São módulos novos o perfil, o gerador do probe, o loader, o laço externo de treino, o registro
  dos runs, o protocolo, o avaliador, a comparação, a inspeção do gate, o resumo de L\* e o CLI.
- **Rationale**: o trainer, o evaluator e a comparação da 005/006 leem janelas por índices da
  preparação e fixam um par de modelos. O probe tem pares materializados e quatro modelos.
  Reusar as primitivas (o mesmo `run_epoch` e as mesmas factories) garante que a 007 treina
  exatamente como a 005/006 no nível que importa: o passo de otimização e a inicialização.
- **Alternativas**:
  - copiar e generalizar os módulos da 005/006: rejeitada, porque seriam ~4 000 linhas de cópia
    acopladas a um formato de dados que não serve;
  - fabricar uma "preparação" sintética lida pelo pipeline existente: rejeitada, porque um par
    casado não cabe num único fluxo de host e a maquinaria de admissão e identidade não se
    aplica;
  - modificar o pipeline existente: proibida pela FR‑601.

## R‑02 — Partições do probe: dias de captura, só linhas de Train reais

- **Decisão**: a regra é fixada aqui, antes de qualquer contagem por dia.
  - **Fundos**: vêm só de linhas da partição de **Train real**.
  - **Divisão por dia**: os dez arquivos são ordenados por data (índice i = 0…9).
    - i mod 5 = 3 → **Validation do probe** (2018‑02‑20 e 2018‑03‑01);
    - i mod 5 = 4 → **Test do probe** (2018‑02‑21 e 2018‑03‑02);
    - demais → **Train do probe** (2018‑02‑14, 02‑15, 02‑16, 02‑22, 02‑23 e 02‑28).
  - **O que nunca é lido**: as linhas de Validation, `gap` e Test reais.
- **Rationale**:
  - dias disjuntos dão flows e tráfego disjuntos entre as partições do probe;
  - só linhas de Train real garante que nada do Test real entra, nem como contexto;
  - a Train real tem 5 de cada 10 segmentos de 300 s, então dá históricos por host ~5× mais
    longos que a Validation real, o que importa para L = 4 096.
- **Alternativas**:
  - Validation e Test do probe a partir da Validation real: rejeitada, porque os históricos
    seriam curtos demais para L grande;
  - divisão aleatória por host: rejeitada, porque os mesmos hosts aparecem em vários dias e a
    divisão por dia é mais limpa.

## R‑03 — Fundo: histórico benigno do host de destino, em ordem de rank

- **Decisão**:
  - **Listas**: para cada par (arquivo, host de destino), a lista das linhas de Train real
    benignas (rótulo 0), em ordem de posição admitida (rank UTC em µs), vem de
    `ContextStore.key_lists("destination_host")` filtrada pela máscara de Train real benigno.
  - **Janela**: são L entradas consecutivas de uma lista. O alvo é a última.
  - **Alvos candidatos**: toda entrada com índice ≥ L − 1 na sua lista.
- **Rationale**: é a mesma chave e a mesma ordem da construção por destino da 005 e da 006.
  Remover ataques evita gatilhos espúrios. Remover Validation, `gap` e Test reais respeita a
  FR‑602.
- **Consequência declarada (limitação 4)**: a janela salta os trechos removidos, então o
  intervalo de tempo coberto não é o do fluxo real contínuo.
- **Alternativas**: manter os ataques no fundo, rejeitada porque viram gatilhos sem rótulo;
  usar a chave `source_host`, rejeitada para manter a construção primária da 005.

## R‑04 — Gatilhos: ataques reais não `Attempted`, estratificados por família

- **Decisão**:
  - **Linhas**: são candidatas as linhas de Train real com rótulo de ataque e `attempted = 0`, de
    famílias com pelo menos 1 000 dessas linhas na Train real. Pelo registro de Train/Validation,
    o esperado é `bot`, `brute_force`, `ddos`, `dos_fast`, `dos_slow` e `portscan`. `infiltration`
    (145 flows) e `web_attack` (238) ficam de fora por suporte. A lista exata é calculada na
    geração e registrada.
  - **Pools disjuntos**: o bucket do sha256 do `flow_id` divide as linhas em três pools,
    independentes do dia: 70 % Train, 15 % Validation e 15 % Test do probe.
  - **Sorteio**: cada positivo sorteia uma família uniforme e depois uma linha uniforme do pool
    dessa família na sua partição.
- **Rationale**:
  - a composição de famílias fica igual nas três partições, então a detecção do gatilho não muda
    de distribuição entre Train e Test, e o que varia com L é só a distância;
  - o sorteio por família evita que `ddos` e `dos_fast` dominem.
- **Alternativas**:
  - gatilhos do mesmo dia do fundo: rejeitada. Pelo calendário público do dataset, cada dia tem
    as suas famílias (por exemplo, `bot` em 2018‑03‑02), então os dias de Test teriam famílias
    diferentes das do Train, o que confundiria memória com generalização do gatilho;
  - uma família só: rejeitada, porque o resultado dependeria de uma assinatura particular.

## R‑05 — Amostragem dos pares, igual em todo L

- **Decisão**:
  - **Pares por partição, em todo L**: 16 384 no Train do probe (32 768 janelas, 256 batches de
    128 por epoch), 4 096 na Validation e 8 192 no Test.
  - **Sorteio**: os alvos são sorteados sem reposição, uniformes sobre os candidatos de cada
    partição, com a seed de geração **7007**, distinta das seeds de treino.
  - **Conjunto fixo**: o conjunto de treino é o mesmo em todas as epochs.
  - **Registro**: a composição de cada conjunto fica gravada (número de hosts, fração do maior
    host, dias e famílias dos gatilhos).
- **Rationale**:
  - a mesma quantidade de dados em todo L isola o efeito do comprimento;
  - um conjunto fixo segue a convenção de epochs da 003;
  - o rótulo independe do fundo (par casado), então decorar o fundo não ajuda.
- **Alternativas**:
  - amostrar por host com teto: adiada, porque o efeito de hosts dominantes fica registrado e é
    lido na análise;
  - pares novos a cada epoch: rejeitada, porque mudaria o significado de epoch e de L\*.

## R‑06 — Representação e carga: índices, não janelas materializadas

- **Decisão**: cada conjunto do probe (por L) grava só índices:
  - `starts[int64]`: o início da janela no array de fundo da partição;
  - `trigger_rows[int64]`: a linha do gatilho no array de gatilhos;
  - o identificador do par.

  O array de fundo de cada partição é a concatenação das listas da R‑03, com as features da
  preparação (float32, F = 81), montado no runtime a partir do `ContextStore`. Os gatilhos
  ficam num array à parte. O batch é montado no dispositivo:
  `background[starts[:, None] + arange(L)]`, e nos positivos a posição 0 é trocada pelo gatilho.

  A colocação segue o `context_placement` da 005: `auto` põe na GPU se couber e senão em RAM
  pinada. Os arrays não são versionados (são reconstruíveis). Só a identidade (hashes dos
  índices e das features usadas) e a composição vão para `results/`.
- **Rationale**: materializar dá 16 384 × 2 × 4 096 × 81 × 4 B ≈ 43 GB só para o Train de
  L = 4 096. Com índices, o custo de memória é o do fundo: ~18 M linhas benignas de Train real
  nos seis dias de Train ≈ 5,9 GB.
- **Alternativas**: materializar as janelas, rejeitada pelo tamanho; ler do `features.npy` por
  mmap a cada batch, rejeitada porque a 005 mediu 5,2 s por batch com mmap contra 8 ms em
  memória.

## R‑07 — Treino: o mesmo passo da 005/006, orçamento fixo

- **Decisão**: o laço externo novo chama o `run_epoch` importado.
  - **Otimização**: AdamW (lr 1e‑3, betas 0,9/0,999, eps 1e‑8, weight decay 0,01), perda
    `bce_with_logits` e class weight negativos/positivos = 1,0 (equilibrado por construção,
    registrado). Corte de norma 1, batch 128 e batch de avaliação 128 (era 1 024; a GRU em L = 4 096 não cabe
    numa L4 com 1 024 janelas; spec §Clarifications, 2026‑10‑06).
  - **Orçamento**: **30 epochs fixas**, com `Selection(enabled=False, metric="pr_auc")`, ou seja,
    sem early stopping. A melhor epoch sai do PR‑AUC de Validation, e o limiar é o ótimo de F1
    em Validation nessa epoch.
  - **Ordem dos batches**: uma permutação por epoch, de um gerador semeado com `sampler_seed =
    seed`. É a mesma para os quatro modelos de uma seed.
  - **Determinismo**: estrito (`seed_everything`).
  - **"Aprendeu"**: `learned_epoch` é a primeira epoch com PR‑AUC de Validation > 0,9, ou nulo.
  - **Falhas**: perda, logit ou gradiente não finito encerra o run como `failed`, com o motivo e
    a epoch (`TrainingError`, ou o `RuntimeError` do corte com `error_if_nonfinite`).
- **Rationale**:
  - o orçamento fixo remove a confusão da 003, em que a GRU parou por paciência antes de
    aprender;
  - 30 epochs × 32 768 janelas ≈ 0,98 M apresentações, a ordem de grandeza com que a GRU da 003
    aprendeu L = 128 (~1,1 M);
  - L\* fica declarado como "sob este orçamento" (limitação 2).
- **Alternativas**: early stopping, rejeitada pela confusão; orçamento maior em L grande,
  rejeitada porque deixa de ser igual entre os L.

## R‑08 — Um processo por experimento, runs independentes

- **Decisão**: `train --experiment-id probe007-L<L>` treina os 12 runs (4 modelos × 3 seeds) em
  sequência, num único processo, com os arrays carregados uma vez.
  - **Idempotência**: runs `selected` ou `completed` são pulados. Um run deixado em `training` por
    um runtime perdido é retomado do último checkpoint (com RNG e otimizador), como na 005/006.
  - **Registros**: cada run tem o seu próprio registro, a sua máquina de estados (a
    `transition_run` importada) e os seus checkpoints.
- **Rationale**: na 005 e na 006, carregar as entradas custou de 8 a 16 min por run. Com 48 runs,
  isso seriam ~8 h de L4 sem treino.
- **Alternativa**: um processo por run, como na 005/006, rejeitada pelo custo de carga.

## R‑09 — Protocolo, Test do probe e comparação

- **Decisão**:
  - **`freeze`**: grava o protocolo selado. Ele contém a identidade do conjunto, o sha256 de cada
    checkpoint best, os limiares de Validation, o `code_hash`, o hash da configuração e o
    `test_kind = "probe_constructed"`.
  - **`evaluate`**: abre o Test do probe uma vez por experimento. Grava um `access_intent` em
    `test-access.jsonl` e uma saída por run, com predições persistidas. As métricas são as do
    limiar 0,5, as do limiar de Validation (Precision, Recall, F1, FPR, matriz de confusão) e as
    sem limiar (PR‑AUC, ROC‑AUC), mais o benchmark (R‑01).
  - **`compare`**: por experimento, as linhas por run, `learned_epoch`, as diferenças MC − base
    pareadas por seed nos dois pares e GRU − RNN, e os agregados.
  - **`summary`**: lê os quatro experimentos e calcula L\* por modelo e os insumos de H‑A a H‑D.
    Não abre Test nenhum.
- **Rationale**: é o mesmo princípio da 005/006 (protocolo antes do Test, uma abertura,
  predições persistidas), com registros próprios e quatro modelos.
- **Alternativa**: experimento único com os quatro L, rejeitada porque cada L tem dados próprios
  e um Test próprio.

## R‑10 — Inspeção do gate

- **Decisão**: para cada run com MC, `inspect` lê as primeiras 512 janelas positivas e as
  primeiras 512 negativas da Validation do probe, em ordem de índice. Ele grava:
  - o peso médio por segmento, separado por classe;
  - o peso do segmento 1, que contém o gatilho;
  - o uniforme 1/N, com N = L/64;
  - a fração de janelas com peso ≥ 0,5 no segmento 1.

  Usa `forward(..., return_cache_weights=True)`, presente nas duas classes MC.
- **Rationale**: o critério H‑D precisa do segmento do gatilho, e separar por classe distingue
  recuperação seletiva (positivos) de um gate que ignora o conteúdo.

## R‑11 — Orçamento: estimativa e gate

- **Fatos**: smokes da 005/006 na L4, L = 256, contexto na GPU, batch de 128, em ms por batch de
  treino: GRU 16,0, GRU+MC 25,0, RNN 10,1 e RNN+MC 18,3. A recorrência é sequencial, então o
  custo cresce ~linear em L.
- **Estimativa** (256 batches × 30 epochs por run, 3 seeds):

  | L | GRU | GRU+MC | RNN | RNN+MC | total (3 seeds) |
  | --- | --- | --- | --- | --- | --- |
  | 64 | 0,5 min | 0,8 | 0,3 | 0,6 | 0,1 h |
  | 256 | 2,0 | 3,2 | 1,3 | 2,3 | 0,4 h |
  | 1 024 | 8,2 | 12,8 | 5,2 | 9,4 | 1,8 h |
  | 4 096 | 32,8 | 51,2 | 20,7 | 37,5 | 7,1 h |

  Somam ~9,4 h de treino. A Validation por epoch (8 192 janelas) acrescenta ~5 %. Com
  `evaluate`, inspeção, a montagem dos arrays por processo e a restauração do tar (~1 h por
  runtime), o esperado é de ~12 a 15 h de L4.
- **Decisão**: um smoke de desenvolvimento na L4 mede as taxas reais por L e modelo e grava
  `results/probe007/budget.json`. É um run por (L, modelo), com 2 epochs de 32 batches e a
  Validation inteira.
  - O teto de partida é **24 h**.
  - Se o limite superior passar disso, o pesquisador decide a redução antes de qualquer run final
    e a registra na spec. A ordem sugerida é tirar L = 4 096 primeiro.
  - Pares por epoch e epochs só mudam por essa decisão, iguais para todos os L.

## R‑12 — Viabilidade dos fundos (desenvolvimento, antes do orçamento)

- **Decisão**: um comando `feasibility` (desenvolvimento) conta, por partição do probe e por L,
  os alvos candidatos, os hosts e a fração do maior host. Usa só os rótulos de Train real.
- **Regra**: se alguma partição tiver menos candidatos que os pares pedidos (R‑05) num L, a
  decisão (reduzir os pares em todos os L ou tirar aquele L) é registrada antes do treino final.
- **Rationale**: a regra das partições (R‑02) foi fixada sem olhar os dados por dia, e essa
  checagem é o seu teste de viabilidade.

## R‑13 — Identidade da preparação gravada

- **Decisão**: o notebook grava a saída de `preparation-identity --expect` em
  `results/probe007/preparation-identity.json` (o comando da 005, sem mudança).
- **Rationale**: fecha a lacuna de registro da 006, em que a conferência foi feita mas não ficou
  versionada.

## R‑14 — Equivalência com a 005/006 no nível do passo de treino

- **Decisão**: no lugar de "GRU pela 007 idêntica à GRU pelo pipeline da 005" (os formatos de
  dados diferem), a equivalência é provada em três testes:
  1. uma epoch do laço da 007 dá pesos e métricas idênticos aos de chamar o `run_epoch`
     importado diretamente, com o mesmo modelo, os mesmos batches e o mesmo otimizador;
  2. as factories importadas dão os parâmetros e o backbone compartilhado esperados;
  3. com N = 1 (L = 64), cada MC calcula a mesma função da sua base.

  A spec foi ajustada (US‑036 e Required Verification).
- **Rationale**: o passo de otimização e a inicialização são exatamente os da 005/006. O que
  muda é só a origem dos batches, e ela é testada à parte (contrato do gerador).

## R‑15 — Publicação no MLflow

- **Decisão**: depois da análise, os registros são publicados pelo mecanismo da 005/006. Isso
  exige uma cópia das cópias de tracking da 006 que aceite as quatro linhas de modelo no CSV da
  comparação, e registros da 007 no formato que a projeção lê: `run.json`, `states.jsonl`,
  `history.jsonl`, `evaluations/*/metrics.json` e `comparisons/<id>/comparison.{json,csv}`.
- **Prioridade**: P3, depois da análise.

## R‑16 — Escopo constitucional do par RNN/RNN+MC

- **Fatos**:
  - a emenda 1.2.0 (princípio III) admite que "um experimento secundário mecanístico" compare a
    RNN simples com a RNN+MC, sob as condições (a)–(e), e foi aprovada para a 006;
  - o par principal GRU/GRU+MC num teste sintético de dependência temporal está no escopo
    original (princípio XV);
  - a 007 cumpre (a)–(e): não reabre 001–006, a RNN é a única arquitetura acrescentada,
    mantém os controles justos, é registrada como experimento próprio e só compara
    qualitativamente.
- **Pendência**: confirmar se a emenda 1.2.0 cobre o par RNN numa segunda feature. Há três
  saídas, e a decisão é do pesquisador, registrada na spec antes das tarefas:
  - (a) o pesquisador declara que "um experimento secundário" admite outra instância sob
    (a)–(e), e isso fica registrado nas Clarifications;
  - (b) uma emenda curta 1.2.1 explicita isso, que é a única exceção admissível à FR‑601;
  - (c) a 007 roda só o par GRU/GRU+MC.
- **Decisão (pesquisador, 2026‑10‑05)**: opção (a), registrada nas Clarifications da spec. O par
  RNN/RNN+MC fica na 007, sem emenda.
