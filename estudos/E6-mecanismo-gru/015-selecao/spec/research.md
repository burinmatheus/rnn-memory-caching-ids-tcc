# Research — Feature 015

Nenhum ponto ficou como NEEDS CLARIFICATION (spec, Clarifications 2026‑10‑19).

## R‑01 — Perfil

- **Decisão**: o perfil `probe015-K<K>.json` é o `probe007-L256` com os campos de orçamento da
  013 (`models` = `["gru", "gru_mc"]`, 60 epochs, seeds 42–47, 4 seeds exigidas) mais um bloco de
  topo `interleave`:
  `{"k": K, "distance": 256, "seed": 15015, "distractor_positive_rate": 0.5,
  "distractor_policy": "other_pair_avoid_same_host"}`. O bloco `probe` continua o da 007 em
  L = 256, que localiza e confere a base.
- `ProbeInterleaveConfig` valida uma cópia sem o bloco `interleave` e com os quatro modelos pelo
  `_validate` da 007. Depois exige `models == ["gru", "gru_mc"]`, `distance == probe.length` e,
  num perfil final, `k ∈ {1, 4, 16}`, a seed 15015 e a taxa 0,5. Um perfil final só pode diferir do
  `probe007-L256` nesses campos de orçamento, no bloco `interleave` e nos caminhos de runtime.
- **Por quê**: a base da 007 continua conferida pelo mesmo bloco `probe`, e as regras da 007 valem
  para o resto.

## R‑02 — Pins

- **Decisão**: os pins da 014 para a preparação, o resumo e o probe de L = 256. O nome do
  experimento é `probe015-K(1|4|16)`.

## R‑03 — Construção

- **Decisão**: `interleave.build(config, scratch, results_root, prepared)`, por partição:
  1. **Hosts**: o host de cada par vem da preparação: a posição do alvo do par
     (`background_index[starts + 255]`) e as listas `destination_host` da `ContextStore`.
  2. **Distratores**: para cada par, K − 1 outros pares distintos da mesma partição, sorteados sem
     reposição. Os de outro host têm preferência; só quando faltam entra outro par do mesmo host,
     nunca o próprio par. A fração do mesmo host fica registrada.
  3. **Classe dos distratores**: cada um é positivo com probabilidade 0,5, independente do rótulo.
     Como positivo e negativo de um par usam os mesmos distratores, a distribuição é idêntica nas
     duas classes.
  4. **Ordem**: um multiconjunto com 255 vezes o fluxo 0 (alvo) e 256 vezes cada fluxo 1..K − 1,
     embaralhado por linha (`Generator.permuted`), seguido do fluxo 0 na última posição. Assim a
     ordem de cada host se preserva e o alvo fica por último.
  - O gerador é `numpy.random.default_rng([seed, K, índice da partição])`.
  - Os arrays vão para `scratch/probe015-K<K>/<partição>/` (`distractors.npy` int64 [P, K − 1],
    `distractor_positive.npy` bool [P, K − 1], `streams.npy` uint8 [P, K·256]).
  - A identidade selada `interleave-identity-K<K>.json` vai para a raiz da 015. Ela tem os hashes
    dos arrays, a identidade da base, a seed, as frações por partição, os `feature_names` (os da 007
    mais `is_target_host`) e a `preparation` da base.
  - Reconstruir com os mesmos arrays reaproveita a identidade.
- **Por quê**: os invariantes de US‑063 valem por construção, e os arrays ocupam no máximo 67 MB
  (Train, K = 16).

## R‑04 — Batches no dispositivo

- **Decisão**: a janela `w` é o par `w // 2` (negativo par, positivo ímpar), como na 007. Para um
  batch:
  - o fluxo de cada posição vem de `streams`;
  - o deslocamento dentro do fluxo é a soma acumulada de um one‑hot `[B, L, K]`;
  - o par de origem de cada fluxo é o próprio par (fluxo 0) ou um distrator;
  - a linha é `starts[par de origem] + deslocamento`;
  - o primeiro flow de um fluxo positivo vira o gatilho do par de origem;
  - a última coluna é o marcador (fluxo 0).
  Saem `features [B, K·256, F + 1]` e os alvos, como no `ProbeBatches`.
- **Por quê**: a 007 já monta as janelas no dispositivo, e aqui só se acrescenta a indexação.

## R‑05 — Etapas

- **Decisão**: como na 013 e na 014, com mais trocas. Nos módulos `training.trainer`,
  `evaluation.evaluator` e `evaluation.inspection` da 007, durante cada chamada:
  - `ProbeConfig` vira `ProbeInterleaveConfig`;
  - `load_probe` vira o carregador intercalado (a base da 007, conferida, mais os arrays
    intercalados, conferidos pela identidade);
  - `ProbeTensors` e `ProbeBatches` viram os intercalados.
  A identidade intercalada faz o papel da identidade do probe nos registros das runs. O `train`
  recusa sem a base instalada ou sem a identidade intercalada do K.

## R‑06 — Inspeção do gate

- **Decisão**: `inspection.inspect_run` pontua as primeiras 512 janelas positivas e as primeiras 512
  negativas da Validation, em ordem de índice. Por janela, a partir de `streams`, ela calcula:
  - o segmento do gatilho do alvo (a posição do primeiro flow do fluxo 0, dividida por 64);
  - os segmentos com gatilhos de distratores (o primeiro flow de cada distrator positivo).
  Ela grava a média do peso no segmento do alvo, nos segmentos de distratores que não contêm o do
  alvo, no último segmento, o uniforme 1/N e a fração de janelas em que os dois coincidem.
- **H‑G seletivo** (spec): nas positivas, peso médio no segmento do alvo ≥ 0,5 e maior que nos
  segmentos de distratores.

## R‑07 — Resumo

- **Decisão**: o resumo da 014 com K no lugar de L:
  - a epoch de aprendizado (uma run `failed` não aprende, e a contagem pela história fica ao lado);
  - a estabilidade, as contagens até a epoch 30 e até a 60 e a epoch mediana;
  - o K\* com ≥ 4 de 6;
  - o resultado: inconclusivo (nenhum dos dois aprende em K = 1), H‑S, H‑T ou H‑N, com "nenhum"
    contando como 0;
  - a leitura H‑G por run e a evidência positiva pela regra da 007.

## R‑08 — Smoke e retomada

- **Decisão**: um run `development` por modelo em K = 16, seed 42, 2 epochs e 32 batches. A
  estimativa soma os três K pelas taxas de K = 16, com fator 2: K = 4 e K = 1 custam no máximo um
  terço por batch, e o limite conta cada um como metade. Acima de 20 h, o pesquisador decide. A
  grade roda numa thread com o log no Drive, como na 014.
