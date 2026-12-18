# Research — Revisão do Protocolo de Referência

**Feature**: [spec.md](spec.md) · **Data**: 2026-09-13

Fatos citados abaixo foram medidos na preparação real `data/processed/cicids2017-v1`
(split global da feature 001) e no probe `results/temporal-probe`. O Test real não foi lido:
as composições de Test são inferidas do cronograma público do CICIDS2017 e das contagens de
Train e Validation.

## R-01 — Split por blocos de tempo em vez de cortes globais

- **Fato medido**: sob `global_temporal_fraction_v1`, Train tinha 268.709 positivos em
  1.977.866 flows (Patator, DoS, Heartbleed, Web, Infiltration parcial); Validation tinha
  2.352 positivos em 428.253 flows (14 Infiltration, 1.966 Bot, 372 PortScan); Test
  continha o restante de PortScan e todo o DDoS, famílias ausentes do Train.
- **Decision**: `blocked_temporal_segments_v1`: dentro de cada arquivo e dia, segmentos
  contíguos de `segment_seconds` de rank seguem `pattern` ciclicamente a partir do primeiro
  rank do arquivo. Referência: 300 s e padrão `[T,T,T,T,T,V,Te]`, proporção 71/14/14.
- **Rationale**: qualquer split estritamente passado para futuro no CICIDS2017 separa
  famílias por partição, porque cada ataque é uma rajada única; o split por arquivo sofre
  do mesmo defeito porque as tardes têm poucos ataques. A partição por segmento é função só
  do rank, então nenhum grupo de simultaneidade é dividido e as janelas continuam a não
  cruzar bloco. Train precedendo Validation e Test deixa de valer globalmente; isso é uma
  relaxação declarada de R‑02 da feature 001, não da constituição.
- **Alternatives considered**: split por arquivo 70/15/15 (rejeitado: Test de cada dia
  quase sem ataques); split estratificado aleatório (rejeitado: viola sequências causais);
  faixa de guarda entre segmentos (rejeitada: quebraria a regra de cada flow em uma única
  partição; a adjacência é limitação declarada).
- **Consequência**: o split global permanece disponível como experimento secundário de
  generalização entre dias.

## R-02 — Contexto real de uma janela e causalidade intra‑minuto

- **Fato medido**: em Train, 57% das janelas de 256 flows ficam dentro de um único grupo de
  minuto; em Validation, 75%. O p50 do intervalo coberto é 0 s e o p95 é 60 s.
- **Decision**: reformular a pergunta como contexto de curto prazo na ordem global de
  flows; reportar a estatística de intervalo por índice de sequência; declarar no ADR‑006 e
  no artigo que uma janela pode conter flows iniciados até 59 s depois do alvo.
- **Alternatives considered**: disponibilidade no fim do minuto com contexto só de grupos
  anteriores (adiada: muda a construção de sequências); sequências por host (fora do
  escopo por A‑001 da feature 001; trabalho futuro).

## R-03 — Controle sem contexto e grade de L

- **Decision**: perfis com L igual a 1, 16 e 256, mesma preparação, mesmos controles; o
  custo por epoch é proporcional a L, logo os pontos extras somam menos de dez por cento.
- **Rationale**: sem GRU em L igual a 1 não há como saber se o contexto contribui; em L
  igual a 1 o MC reduz‑se à baseline, o que vira verificação de equivalência.

## R-04 — Probe de cópia atrasada

- **Fato medido**: no probe `delayed_bit_v1`, a loss de Validation ficou em ln 2 durante
  todo o treino dos dois modelos; a melhor epoch do MC foi um preditor quase degenerado e
  os pesos do gate ficaram em 0,246 a 0,255 por segmento.
- **Decision**: `delayed_copy_v1`: x0 é um fluxo de bits em mais ou menos 2; o rótulo de
  cada flow t maior ou igual a D é o bit de t menos D, com D igual a L menos 1; todo flow é
  alvo; grade de L em 32, 64, 128 e 256 com S igual a L sobre 4. Critérios pré‑registrados
  em [spec.md](spec.md) SC‑203 e US‑017.
- **Rationale**: no probe antigo o sinal era 0 ou 1 numa única posição entre ruído
  gaussiano com 2.867 janelas de treino; as keys do gate v1, médias de 64 vetores
  gaussianos, eram zero por construção. O gate uniforme não foi aprendido, era inevitável.

## R-05 — Seleção por PR‑AUC e limiar de Validation

- **Decision**: `training.selection.metric = pr_auc`; toda passagem de Validation calcula
  PR‑AUC, ROC‑AUC e o limiar de probabilidade que maximiza F1; o run guarda o limiar da
  melhor epoch em `selection_summary`; o freeze o copia para o protocolo; a avaliação
  reporta métricas no limiar de referência 0,5 e no limiar de Validation, mais PR‑AUC e
  ROC‑AUC do Test.
- **Rationale**: a seleção por F1 no limiar 0,5 escolheu um preditor degenerado no probe.
  A constituição IX admite PR‑AUC e ROC‑AUC; A‑006 da feature 001 admite limiar escolhido
  em Validation.
- **Implementação**: `average_precision_score`, `roc_auc_score` e `precision_recall_curve`
  do scikit‑learn, já dependência; empate no F1 ótimo mantém o menor limiar.

## R-06 — Custo: redação e parâmetros

- **Decision**: substituir "processamento online" por "custo relativo de inferência por
  janela, sem streaming"; reportar a contagem de parâmetros já registrada por run.
- **Fato**: com stride 1 e recomputação completa, os dois modelos custam o mesmo por flow;
  o MC acrescentou cerca de 6% de tempo e 3% de memória no probe. GRU com H 128 e F 69 tem
  cerca de 76,8 mil parâmetros; o gate v1 acrescenta cerca de 8,8 mil; o gate v2 acrescenta
  cerca de 12,6 mil.

## R-07 — Gate v2

- **Decision**: `gru_mc_state_key_gate_v2`: keys por projeção H para G, sem bias, dos
  estados cacheados; query, softmax, endpoints e cabeça inalterados. Inicialização do gate
  no mesmo fork de RNG; backbone comum idêntico ao da baseline e à v1.
- **Rationale**: na v1 os estados cacheados nunca entram no cálculo de relevância. A v2 é
  a forma padrão de consultar memórias e muda uma coisa só. A independência dos pesos do
  gate em relação a `hidden_size` deixa de valer na v2 e está documentada.

## R-08 — Stride de treino

- **Decision**: `sequence.train_stride = 8` na referência; Validation e Test em stride 1.
- **Rationale**: janelas vizinhas em stride 1 compartilham 255 de 256 flows; stride 8
  mantém 96,9% de sobreposição e reduz os batches por epoch de 15.442 para cerca de 1.930.
  O peso de classe continua calculado nas janelas de Train efetivamente usadas.

## R-09 — Famílias como diagnóstico

- **Decision**: registro `FAMILIES` no schema; `families.npy` por partição; recall por
  família e FPR por arquivo na avaliação e na comparação, no limiar de referência e no de
  Validation. Nada de seleção ou limiar depende disso.
- **Rationale**: a constituição IX exige análise explícita de Recall e FPR; o desbalanceamento
  entre famílias torna o recall global pouco informativo.

## R-10 — Governança e limpeza

- **Decision**: commit do estado validado antes das mudanças (feito pelo pesquisador em
  2026-09-13); remoção de `src/models` e `main.py`; tracking congelado; README com a
  pergunta reformulada e o status corrigido.
- **Pendências externas**: smoke no Colab com CUDA e determinismo estrito (T092), probe
  graduado, grade de L, treinos de referência, freeze, avaliação e comparação.
