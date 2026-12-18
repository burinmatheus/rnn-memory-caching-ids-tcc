# Análise — feature 007 (pré-registrada)

**Feature**: [specs/007-planted-dependency-probe](../../specs/007-planted-dependency-probe/spec.md)
· **Constituição**: 1.2.0 (princípio III, experimento secundário mecanístico; spec
§Clarifications, opção (a)) · **Pré-registrado em**: 2026-10-05, antes de qualquer viabilidade,
smoke, treino ou avaliação da 007.

Esta é a **estrutura pré-registrada** (T632): a ordem das seções, o que cada uma reporta, a
fonte de cada número e os critérios de leitura ficam fixados aqui, antes de qualquer número da
007. O conteúdo é preenchido em T634, depois da grade, só a partir dos registros importados em
`results/probe007/` (T633). Nenhum resultado desta feature entra no artigo antes da revisão
constitucional (gate 5, T635).

**Preenchida em 2026‑10‑06 (T634)**, depois da grade final, só a partir dos registros
importados em `results/probe007/` (T633): `feasibility.json`, `budget.json`,
`scope-decision.json`, `preparation-identity.json`, `probe-identity-L<L>.json`,
`summary.json`, os `comparison.json` e os snapshots que eles referenciam, os
`inspection/*/inspection.json` e, de cada run, `run.json`, `states.jsonl`, `history.jsonl` e
`evaluations/*/metrics.json`. As features 003 e 006 aparecem só na leitura qualitativa (§10).

**Experimentos finais** (Colab L4, `uv sync --locked`, determinismo estrito): os 48 runs, os
quatro `freeze`, as avaliações, as comparações, as inspeções e o `summary` rodaram no commit
`85d4300` (`code_hash 9711339f…`, árvore limpa). São quatro experimentos, `probe007-L64`,
`probe007-L256`, `probe007-L1024` e `probe007-L4096`. Cada um tem GRU, GRU+MC, RNN e RNN+MC ×
seeds 42/43/44, com 30 epochs fixas, `freeze`, uma abertura do Test do probe e `compare`. Os 48
runs terminaram `completed`, cada um com uma única tentativa (nenhuma retomada) e nenhuma falha
numérica.

A importação (T633, 2026‑10‑06) conferiu:
- 109 `record_hash`: 48 `run.json`, 48 relatórios de avaliação, 4 experimentos, 4 identidades
  do probe, 4 comparações e o `summary.json`;
- 4 `protocol_hash` e 52 ponteiros (48 de métricas e 4 de comparação);
- os 240 artefatos dos runs, os 48 `predictions.npy` contra os seus descritores e o CSV de
  cada comparação.

O `summary.json` é reproduzido exatamente a partir dos registros importados, e nenhum arquivo
de `results/` de 001–006 mudou.

**Desvios declarados** (detalhes em §1 e §9):
1. `evaluation.batch_size` passou de 1 024 para 128 nos quatro perfis antes da grade, depois
   de falta de memória na L4 em L = 4 096 (spec §Clarifications, 2026‑10‑06).
2. O sorteio de família dos gatilhos não foi uniforme, como previa a R‑04, por um defeito do
   gerador encontrado depois da grade. O pesquisador decidiu manter os resultados e declarar o
   desvio (spec §Clarifications, 2026‑10‑06).
3. A primeira tentativa de `evaluate` falhou antes de abrir o Test do probe; a avaliação rodou
   no mesmo commit, com uma variável de ambiente (§9, observação 5).

**Tarefa construída**: o rótulo depende só de um gatilho plantado na primeira posição de uma
janela de fundo benigno real. O "Test" daqui é o Test do probe, construído; o Test real da 2018
nunca é lido pela 007.

**Exposição declarada**: o Test do CSE‑CIC‑IDS2018 já foi aberto na 005 e na 006, e o desenho
da 007 foi motivado pelo resultado nulo da 006 (o flow alvo sozinho basta). A 007 não lê esse
Test; o fundo vem só de linhas reais de Train.

**Predições registradas** (spec, Hypothesis handling): H‑A verdadeira; H‑B verdadeira (003);
H‑C estende, sem previsão sobre a substituição das portas; H‑D sem predição forte.

## §0 Viabilidade e orçamento

Fontes: `feasibility.json`, `budget.json`, decisões registradas na spec (§Clarifications) e
`scope-decision.json`.

- **Candidatos por partição do probe e L** (`feasibility.json`, T627, commit `31c006f`; só
  linhas benignas da Train real, agrupadas por arquivo de captura e host de destino):

  | Partição do probe | Linhas de fundo | Listas (arquivo, host) | Maior lista | Candidatos L = 64 | 256 | 1 024 | 4 096 | Pares pedidos |
  | --- | --- | --- | --- | --- | --- | --- | --- | --- |
  | train | 17 838 558 | 71 989 | 1 309 902 | 16 643 069 | 15 298 845 | 12 172 929 | 9 018 135 | 16 384 |
  | validation | 6 277 095 | 22 528 | 1 252 215 | 5 887 238 | 5 440 777 | 4 389 356 | 2 970 510 | 4 096 |
  | test | 6 186 735 | 24 381 | 1 262 621 | 5 789 758 | 5 340 124 | 4 306 817 | 2 829 999 | 8 192 |

  O menor caso (Test em L = 4 096) tem 2 829 999 candidatos para 8 192 pares. O gate da T627
  passou sem decisão.
- **Hosts, lista mais longa e fração do maior host**: a maior lista tem 1,26–1,31 milhão de
  flows em cada partição. A fração do maior host entre as janelas sorteadas cresce com L (§1).
- **Smoke de orçamento** (`budget.json`, T628, commit `85d4300`, batch de avaliação 128; 2
  epochs de 32 batches de Train e a Validation inteira, seed 42):

  | L | Modelo | Train (ms/batch) | Validation (ms/batch) | Fora das epochs (min/run) |
  | --- | --- | --- | --- | --- |
  | 64 | GRU | 21,6 | 2,0 | 1,04 |
  | 64 | GRU+MC | 50,2 | 2,5 | 0,77 |
  | 64 | RNN | 12,2 | 1,7 | 0,70 |
  | 64 | RNN+MC | 40,0 | 2,1 | 0,70 |
  | 256 | GRU | 26,0 | 3,8 | 0,96 |
  | 256 | GRU+MC | 54,2 | 4,4 | 0,70 |
  | 256 | RNN | 14,9 | 2,2 | 0,70 |
  | 256 | RNN+MC | 42,9 | 2,8 | 0,69 |
  | 1 024 | GRU | 53,7 | 13,2 | 0,94 |
  | 1 024 | GRU+MC | 83,4 | 13,6 | 0,74 |
  | 1 024 | RNN | 31,1 | 6,4 | 0,70 |
  | 1 024 | RNN+MC | 58,5 | 7,0 | 0,69 |
  | 4 096 | GRU | 165,9 | 50,0 | 1,01 |
  | 4 096 | GRU+MC | 195,8 | 50,5 | 0,70 |
  | 4 096 | RNN | 94,8 | 23,1 | 0,70 |
  | 4 096 | RNN+MC | 122,8 | 23,7 | 0,69 |

  Limite superior estimado: 0,97 h (L = 64), 1,06 h (L = 256), 1,69 h (L = 1 024) e 4,16 h
  (L = 4 096); 7,88 h no total, contra o teto de 24 h. Com 256 batches de Train, 64 de
  Validation e 128 de Test por epoch ou passada.
- **Decisão de escopo**: grade completa, sem redução (spec §Clarifications, 2026‑10‑06;
  `scope-decision.json` lista os quatro experimentos). A primeira tentativa do smoke, com batch de
  avaliação 1 024, falhou por falta de memória em L = 4 096 e foi descartada (§9, observação 1).

## §1 Construção e identidade do probe

Fontes: `preparation-identity.json` e `probe-identity-L<L>.json`.

- **Preparação**: a restaurada no Colab é idêntica à da 005 (identidade portátil
  `9385b74d…`, conferida com `preparation-identity --expect` e gravada no commit `85d4300`;
  `preparation_hash 71c99adf…`).
- **Regra, seed e pares**: `capture_day_index_mod5_v1`, com `generation_seed` 7007 e 16 384 /
  4 096 / 8 192 pares (train / validation / test do probe), iguais em todo L. Pela regra, o
  probe tem seis dias de captura em train (02‑14, 02‑15, 02‑16, 02‑22, 02‑23 e 02‑28), dois em
  validation (02‑20 e 03‑01) e dois em test (02‑21 e 03‑02). Os três usam só linhas da Train
  real desses dias.
- **Composição do fundo por partição e L**:

  | L | `record_hash` | Hosts distintos (train · validation · test) | Fração do maior host (train · validation · test) |
  | --- | --- | --- | --- |
  | 64 | `cbd2690744e7…` | 1 225 · 778 · 953 | 45,3 % · 41,0 % · 41,0 % |
  | 256 | `051903fa90af…` | 905 · 648 · 771 | 49,8 % · 45,2 % · 44,4 % |
  | 1 024 | `3aa820e9a74c…` | 607 · 474 · 556 | 62,7 % · 55,7 % · 54,8 % |
  | 4 096 | `0fa38bb27ae0…` | 73 · 59 · 72 | 84,6 % · 83,6 % · 82,6 % |

  Os alvos são sorteados uniformemente entre as janelas candidatas, e só listas com pelo menos
  L flows contribuem. Por isso, conforme L cresce, as janelas vêm de menos hosts, e um host
  passa a dominar: 45 % das janelas de train em L = 64 e 85 % em L = 4 096. L e a diversidade
  do fundo variam juntos (§9, observação 3).
- **Famílias dos gatilhos** (desvio da R‑04): as seis famílias elegíveis são `bot`,
  `brute_force`, `ddos`, `dos_fast`, `dos_slow` e `portscan`. O desenho previa 1/6 de cada. A
  composição real, nas 12 combinações de L e partição, foi:

  | Família | Fração dos gatilhos |
  | --- | --- |
  | `dos_fast` | 48,6–50,6 % |
  | `bot` | 22,1–24,1 % |
  | `ddos` | 15,6–17,1 % |
  | `brute_force` | 9,6–10,9 % |
  | `portscan` | 0,7–1,0 % |
  | `dos_slow` | 0,05–0,11 % |

  - **Causa**: no commit `85d4300`, o pool de gatilhos era ordenado pelo código da família no
    registro da preparação, que não é alfabético. As faixas do sorteio seguiam a ordem
    alfabética, então a família sorteada caía na faixa de outra.
  - **O que continua valendo**: os invariantes de contracts/probe-data.md (gatilhos reais de
    Train, não `Attempted`, de famílias elegíveis; pools disjuntos por partição; pares iguais
    exceto a posição 0; os mesmos pares para os quatro modelos).
  - **A composição é quase igual entre partições e entre L.** O pesquisador decidiu manter os
    resultados e declarar o desvio. O gerador foi corrigido depois, com teste de regressão, e
    este probe só se reproduz no commit `85d4300`.

## §2 Aprendizado por (modelo, L, seed) e L\* por modelo

Fonte: `summary.json` e `history.jsonl` de cada run. Critério: um run aprende se o PR‑AUC de
Validation passa de 0,9 em alguma epoch; L\* é o maior L com ≥ 2 de 3 seeds aprendendo.

| Modelo | L = 64 | L = 256 | L = 1 024 | L = 4 096 | L\* |
| --- | --- | --- | --- | --- | --- |
| GRU | **3/3** · 8/21, 10/23, 7/23 | **3/3** · 17/29, 13/22, 20/30 | **1/3** · —/30, —/9, 9/28 | **1/3** · 25/30, —/29, —/6 | 256 |
| GRU+MC | **3/3** · 7/29, 10/23, 6/22 | **3/3** · 11/27, 14/29, 10/30 | **3/3** · 10/24, 15/22, 15/28 | **3/3** · 23/30, 18/28, 21/30 | 4 096 |
| RNN | **2/3** · 7/21, —/3, 23/26 | **0/3** · —/22, —/18, —/28 | **2/3** · —/5, 26/28, 30/30 | **0/3** · —/29, —/28, —/13 | 1 024 |
| RNN+MC | **1/3** · 11/17, —/26, —/14 | **0/3** · —/14, —/6, —/21 | **1/3** · —/4, 5/5, —/22 | **0/3** · —/13, —/20, —/8 | nenhum |

Cada célula: seeds que aprenderam e, por seed (42/43/44), a epoch de aprendizado ou "—" e a
melhor epoch. Melhor PR‑AUC de Validation por seed:

| Modelo | L = 64 | L = 256 | L = 1 024 | L = 4 096 |
| --- | --- | --- | --- | --- |
| GRU | 1,0000 · 1,0000 · 1,0000 | 0,9994 · 1,0000 · 0,9994 | 0,7718 · 0,5012 · 0,9999 | 0,9995 · 0,5008 · 0,5010 |
| GRU+MC | 1,0000 · 1,0000 · 1,0000 | 0,9995 · 0,9999 · 0,9999 | 0,9999 · 0,9997 · 0,9997 | 0,9998 · 0,9990 · 0,9998 |
| RNN | 0,9824 · 0,5104 · 0,9116 | 0,6107 · 0,8777 · 0,8656 | 0,5060 · 0,9253 · 0,9148 | 0,7455 · 0,5211 · 0,5070 |
| RNN+MC | 0,9881 · 0,8558 · 0,8481 | 0,8319 · 0,8626 · 0,5118 | 0,5046 · 0,9088 · 0,8282 | 0,5290 · 0,7976 · 0,5539 |

- **GRU+MC** é o único modelo que aprende nos 12 pares (L, seed). Em L = 4 096, aprende nas
  epochs 23, 18 e 21 de 30.
- **GRU** aprende nas três seeds em L = 64 e L = 256, numa seed em L = 1 024 (seed 44, epoch 9)
  e numa em L = 4 096 (seed 42, epoch 25). Nas seeds que não aprendem, o melhor PR‑AUC de
  Validation fica entre 0,50 e 0,77, e a loss de Train termina entre 0,68 e 0,69, perto de
  ln 2.
- **RNN** aprende em 2/3 em L = 64, em nenhuma em L = 256, em 2/3 em L = 1 024 e em nenhuma em
  L = 4 096. A sequência não é monótona em L. Fora de L = 64 seed 42 (0,982), as RNNs que
  aprendem passam do limiar por pouco e tarde: 0,912 (L = 64, epoch 23), 0,925 e 0,915
  (L = 1 024, epochs 26 e 30).
- **RNN+MC** aprende em uma seed em L = 64 (epoch 11, 0,988) e em uma em L = 1 024 (epoch 5,
  0,909, caindo para ~0,61 nas epochs seguintes). Não chega a 2/3 em nenhum L.
- **L\***: GRU 256; GRU+MC 4 096; RNN 1 024; RNN+MC nenhum. A definição pré‑registrada toma o
  maior L com ≥ 2/3 e não exige que os L menores também passem.

## §3 Hipóteses H‑A a H‑D e evidência positiva

Fonte: `summary.json` (`hypotheses`, `positive_evidence`).

- **H‑A** (L\*_RNN < L\*_GRU): **falsa** pela definição, com L\*_RNN = 1 024 e L\*_GRU = 256.
  A predição (verdadeira) não se confirma.
  - O L\* da RNN vem de duas seeds que passam de 0,9 por pouco e tarde em L = 1 024, enquanto
    nenhuma seed aprende em L = 256.
  - A GRU aprende nas três seeds até L = 256, sempre acima de 0,999.
  - A medida pré‑registrada não captura essa diferença de estabilidade, e a análise não a
    reinterpreta.
- **H‑B** (L\*_GRU+MC > L\*_GRU, ou menos epochs nas três seeds no maior L comum):
  **verdadeira**, com L\*_GRU+MC = 4 096 e L\*_GRU = 256. A regra de empate não se aplica
  (`H-B_tie_rule_fewer_epochs: null`). A predição se confirma.
- **H‑C** (L\*_RNN+MC > L\*_RNN; substituição só se, além disso, L\*_RNN+MC ≥ L\*_GRU):
  **falsa**. A RNN+MC não tem L\* (no máximo 1/3 em L = 64 e L = 1 024), e a RNN tem
  L\* = 1 024. O cache não estende a RNN, e a leitura "o cache substitui as portas" não se
  aplica.
- **H‑D** (peso do segmento do gatilho ≥ 0,5 nas positivas, ou perto de 1/N): **perto de
  1/N, sem recuperação seletiva** (§6).
  - **Runs avaliados**: os dez runs com MC que aprendem com N > 1 (os nove GRU+MC de
    L = 256, 1 024 e 4 096, e o RNN+MC de L = 1 024 seed 43).
  - **Peso do segmento do gatilho nas positivas**: nunca chega a 0,5. Fica entre 0,9 e
    1,2 × 1/N em seis desses runs e entre 1,3 e 2,0 × 1/N em três. Num run (GRU+MC, L = 4 096,
    seed 44), chega a 11 × 1/N (0,173 contra 0,0156), mas as negativas também recebem 0,131
    nesse segmento.
  - **Leitura**: é compatível com o atalho de gradiente da 003, não com recuperação seletiva.
  - **L = 64**: o campo `selective: true` do `summary.json` é trivial, porque N = 1 e o único
    segmento recebe peso 1. Esse L não entra na H‑D.
- **Evidência positiva pré‑registrada** (MC aprende em ≥ 2/3, a base não aprende em ≥ 2/3 e o
  PR‑AUC do Test do probe do MC é maior que o da base nas três seeds):

  | Par | L | MC aprende (≥ 2/3) | Base não aprende (≥ 2/3) | PR‑AUC do Test do probe, MC vs base (42 · 43 · 44) | Cumprido |
  | --- | --- | --- | --- | --- | --- |
  | GRU+MC − GRU | 64 | sim (3/3) | não (0/3) | 0,99988 vs 0,99971 · 0,99975 vs 0,99971 · 0,99973 vs 0,99968 | não |
  | GRU+MC − GRU | 256 | sim (3/3) | não (0/3) | 0,99987 vs 0,99970 · 0,99989 vs 0,99976 · 0,99987 vs 0,99951 | não |
  | GRU+MC − GRU | 1 024 | sim (3/3) | sim (2/3) | 0,99974 vs 0,79578 · 0,99908 vs 0,50045 · 0,99959 vs 0,99966 | não |
  | GRU+MC − GRU | 4 096 | sim (3/3) | sim (2/3) | 0,99864 vs 0,99918 · 0,99872 vs 0,50102 · 0,99899 vs 0,50048 | não |
  | RNN+MC − RNN | 64 | não (1/3) | não (1/3) | 0,98841 vs 0,98242 · 0,85761 vs 0,51076 · 0,84802 vs 0,91383 | não |
  | RNN+MC − RNN | 256 | não (0/3) | sim (3/3) | 0,83198 vs 0,61380 · 0,86065 vs 0,87303 · 0,51313 vs 0,86250 | não |
  | RNN+MC − RNN | 1 024 | não (1/3) | não (1/3) | 0,50594 vs 0,50577 · 0,90522 vs 0,92110 · 0,82437 vs 0,90908 | não |
  | RNN+MC − RNN | 4 096 | não (0/3) | sim (3/3) | 0,53085 vs 0,76000 · 0,78718 vs 0,52117 · 0,55315 vs 0,50693 | não |

  O critério não se cumpre em nenhum par nem L.
  - **GRU+MC em L = 1 024 e L = 4 096**: cumpre as duas primeiras condições. Falha a terceira
    exatamente na seed em que a GRU também aprendeu, por menos de 0,001: −0,00007 em
    L = 1 024 seed 44 e −0,00054 em L = 4 096 seed 42. Nas outras seeds, a diferença é de +0,20
    a +0,50.
  - **Pelo pré‑registro**, a evidência positiva não é declarada.

## §4 Métricas do Test do probe por L e modelo

Fonte: `comparisons/<id>/comparison.json` de cada experimento (uma abertura do Test do probe por
experimento, em `test-access.jsonl`). Limiar: o ótimo de F1 da Validation de cada run, congelado
no protocolo. São 16 384 janelas por run (8 192 pares).

Média ± desvio (ddof 1) sobre as três seeds:

| L | Modelo | PR‑AUC | ROC‑AUC | Precision | Recall | F1 | FPR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 64 | GRU | 0,9997 ± 0,0000 | 0,9996 ± 0,0001 | 0,9973 ± 0,0013 | 0,9982 ± 0,0005 | 0,9977 ± 0,0007 | 0,0027 ± 0,0013 |
| 64 | GRU+MC | 0,9998 ± 0,0001 | 0,9997 ± 0,0001 | 0,9978 ± 0,0005 | 0,9986 ± 0,0003 | 0,9982 ± 0,0003 | 0,0022 ± 0,0005 |
| 64 | RNN | 0,8023 ± 0,2548 | 0,7995 ± 0,2561 | 0,7017 ± 0,1905 | 0,9835 ± 0,0179 | 0,8076 ± 0,1289 | 0,5014 ± 0,4477 |
| 64 | RNN+MC | 0,8980 ± 0,0784 | 0,8871 ± 0,0862 | 0,7583 ± 0,1738 | 0,9517 ± 0,0487 | 0,8366 ± 0,1044 | 0,3450 ± 0,2741 |
| 256 | GRU | 0,9997 ± 0,0001 | 0,9995 ± 0,0002 | 0,9993 ± 0,0003 | 0,9963 ± 0,0016 | 0,9978 ± 0,0008 | 0,0007 ± 0,0003 |
| 256 | GRU+MC | 0,9999 ± 0,0000 | 0,9998 ± 0,0000 | 0,9993 ± 0,0007 | 0,9986 ± 0,0004 | 0,9990 ± 0,0002 | 0,0007 ± 0,0007 |
| 256 | RNN | 0,7831 ± 0,1467 | 0,7698 ± 0,1355 | 0,6207 ± 0,1102 | 0,9401 ± 0,0977 | 0,7391 ± 0,0635 | 0,6237 ± 0,3418 |
| 256 | RNN+MC | 0,7353 ± 0,1929 | 0,7183 ± 0,1832 | 0,6074 ± 0,0921 | 0,9473 ± 0,0846 | 0,7343 ± 0,0595 | 0,6486 ± 0,3037 |
| 1 024 | GRU | 0,7653 ± 0,2510 | 0,7567 ± 0,2499 | 0,6983 ± 0,2649 | 0,9836 ± 0,0247 | 0,7993 ± 0,1750 | 0,5495 ± 0,5066 |
| 1 024 | GRU+MC | 0,9995 ± 0,0003 | 0,9993 ± 0,0005 | 0,9987 ± 0,0006 | 0,9964 ± 0,0001 | 0,9975 ± 0,0003 | 0,0013 ± 0,0006 |
| 1 024 | RNN | 0,7786 ± 0,2364 | 0,7707 ± 0,2325 | 0,6722 ± 0,1522 | 0,9276 ± 0,0926 | 0,7667 ± 0,0873 | 0,5264 ± 0,4159 |
| 1 024 | RNN+MC | 0,7452 ± 0,2111 | 0,7278 ± 0,2016 | 0,6079 ± 0,0980 | 0,9473 ± 0,0846 | 0,7355 ± 0,0747 | 0,6457 ± 0,3079 |
| 4 096 | GRU | 0,6669 ± 0,2878 | 0,6663 ± 0,2879 | 0,6663 ± 0,2880 | 0,9985 ± 0,0018 | 0,7769 ± 0,1911 | 0,6668 ± 0,5764 |
| 4 096 | GRU+MC | 0,9988 ± 0,0002 | 0,9985 ± 0,0005 | 0,9901 ± 0,0095 | 0,9976 ± 0,0020 | 0,9938 ± 0,0040 | 0,0100 ± 0,0097 |
| 4 096 | RNN | 0,5960 ± 0,1422 | 0,5677 ± 0,1068 | 0,5017 ± 0,0031 | 0,9934 ± 0,0103 | 0,6667 ± 0,0004 | 0,9866 ± 0,0222 |
| 4 096 | RNN+MC | 0,6237 ± 0,1420 | 0,5917 ± 0,1073 | 0,5004 ± 0,0003 | 0,9978 ± 0,0028 | 0,6665 ± 0,0003 | 0,9962 ± 0,0041 |

Por seed, com a matriz de confusão no limiar de Validation:

| L | Modelo | Seed | PR‑AUC | ROC‑AUC | Limiar de Validation | Precision | Recall | F1 | FPR | TN · FP · FN · TP |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 64 | GRU | 42 | 0,9997 | 0,9996 | 0,0330 | 0,9959 | 0,9982 | 0,9970 | 0,0042 | 8 158 · 34 · 15 · 8 177 |
| 64 | GRU | 43 | 0,9997 | 0,9996 | 0,7988 | 0,9980 | 0,9977 | 0,9979 | 0,0020 | 8 176 · 16 · 19 · 8 173 |
| 64 | GRU | 44 | 0,9997 | 0,9997 | 0,7817 | 0,9980 | 0,9987 | 0,9984 | 0,0020 | 8 176 · 16 · 11 · 8 181 |
| 64 | GRU+MC | 42 | 0,9999 | 0,9998 | 0,5322 | 0,9980 | 0,9989 | 0,9985 | 0,0020 | 8 176 · 16 · 9 · 8 183 |
| 64 | GRU+MC | 43 | 0,9998 | 0,9996 | 0,7174 | 0,9980 | 0,9984 | 0,9982 | 0,0020 | 8 176 · 16 · 13 · 8 179 |
| 64 | GRU+MC | 44 | 0,9997 | 0,9996 | 0,5543 | 0,9972 | 0,9985 | 0,9979 | 0,0028 | 8 169 · 23 · 12 · 8 180 |
| 64 | RNN | 42 | 0,9824 | 0,9812 | 0,3262 | 0,8787 | 0,9644 | 0,9195 | 0,1332 | 7 101 · 1 091 · 292 · 7 900 |
| 64 | RNN | 43 | 0,5108 | 0,5066 | 0,4478 | 0,5000 | 0,9998 | 0,6666 | 0,9998 | 2 · 8 190 · 2 · 8 190 |
| 64 | RNN | 44 | 0,9138 | 0,9106 | 0,3191 | 0,7266 | 0,9863 | 0,8367 | 0,3712 | 5 151 · 3 041 · 112 · 8 080 |
| 64 | RNN+MC | 42 | 0,9884 | 0,9863 | 0,1782 | 0,9567 | 0,9574 | 0,9570 | 0,0433 | 7 837 · 355 · 349 · 7 843 |
| 64 | RNN+MC | 43 | 0,8576 | 0,8445 | 0,2828 | 0,6855 | 0,9004 | 0,7784 | 0,4131 | 4 808 · 3 384 · 816 · 7 376 |
| 64 | RNN+MC | 44 | 0,8480 | 0,8305 | 0,0471 | 0,6328 | 0,9972 | 0,7743 | 0,5786 | 3 452 · 4 740 · 23 · 8 169 |
| 256 | GRU | 42 | 0,9997 | 0,9996 | 0,4443 | 0,9994 | 0,9979 | 0,9987 | 0,0006 | 8 187 · 5 · 17 · 8 175 |
| 256 | GRU | 43 | 0,9998 | 0,9997 | 0,6086 | 0,9990 | 0,9963 | 0,9977 | 0,0010 | 8 184 · 8 · 30 · 8 162 |
| 256 | GRU | 44 | 0,9995 | 0,9993 | 0,9800 | 0,9995 | 0,9946 | 0,9971 | 0,0005 | 8 188 · 4 · 44 · 8 148 |
| 256 | GRU+MC | 42 | 0,9999 | 0,9998 | 0,3323 | 0,9994 | 0,9988 | 0,9991 | 0,0006 | 8 187 · 5 · 10 · 8 182 |
| 256 | GRU+MC | 43 | 0,9999 | 0,9998 | 0,3489 | 0,9987 | 0,9989 | 0,9988 | 0,0013 | 8 181 · 11 · 9 · 8 183 |
| 256 | GRU+MC | 44 | 0,9999 | 0,9998 | 0,2455 | 1,0000 | 0,9982 | 0,9991 | 0,0000 | 8 192 · 0 · 15 · 8 177 |
| 256 | RNN | 42 | 0,6138 | 0,6134 | 0,4336 | 0,5001 | 0,9983 | 0,6663 | 0,9980 | 16 · 8 176 · 14 · 8 178 |
| 256 | RNN | 43 | 0,8730 | 0,8503 | 0,3186 | 0,7160 | 0,8274 | 0,7677 | 0,3282 | 5 503 · 2 689 · 1 414 · 6 778 |
| 256 | RNN | 44 | 0,8625 | 0,8458 | 0,0298 | 0,6461 | 0,9948 | 0,7834 | 0,5448 | 3 729 · 4 463 · 43 · 8 149 |
| 256 | RNN+MC | 42 | 0,8320 | 0,8026 | 0,3429 | 0,6726 | 0,8497 | 0,7508 | 0,4137 | 4 803 · 3 389 · 1 231 · 6 961 |
| 256 | RNN+MC | 43 | 0,8607 | 0,8442 | 0,2072 | 0,6475 | 0,9928 | 0,7838 | 0,5404 | 3 765 · 4 427 · 59 · 8 133 |
| 256 | RNN+MC | 44 | 0,5131 | 0,5082 | 0,3780 | 0,5020 | 0,9995 | 0,6683 | 0,9916 | 69 · 8 123 · 4 · 8 188 |
| 1 024 | GRU | 42 | 0,7958 | 0,7703 | 0,4534 | 0,5957 | 0,9552 | 0,7338 | 0,6482 | 2 882 · 5 310 · 367 · 7 825 |
| 1 024 | GRU | 43 | 0,5004 | 0,5002 | 0,4613 | 0,5000 | 0,9995 | 0,6666 | 0,9995 | 4 · 8 188 · 4 · 8 188 |
| 1 024 | GRU | 44 | 0,9997 | 0,9995 | 0,5280 | 0,9991 | 0,9961 | 0,9976 | 0,0009 | 8 185 · 7 · 32 · 8 160 |
| 1 024 | GRU+MC | 42 | 0,9997 | 0,9996 | 0,7534 | 0,9983 | 0,9965 | 0,9974 | 0,0017 | 8 178 · 14 · 29 · 8 163 |
| 1 024 | GRU+MC | 43 | 0,9991 | 0,9987 | 0,4130 | 0,9984 | 0,9963 | 0,9974 | 0,0016 | 8 179 · 13 · 30 · 8 162 |
| 1 024 | GRU+MC | 44 | 0,9996 | 0,9995 | 0,3352 | 0,9994 | 0,9963 | 0,9979 | 0,0006 | 8 187 · 5 · 30 · 8 162 |
| 1 024 | RNN | 42 | 0,5058 | 0,5025 | 0,4304 | 0,5000 | 1,0000 | 0,6667 | 0,9999 | 1 · 8 191 · 0 · 8 192 |
| 1 024 | RNN | 43 | 0,9211 | 0,9147 | 0,4362 | 0,7279 | 0,9596 | 0,8278 | 0,3588 | 5 253 · 2 939 · 331 · 7 861 |
| 1 024 | RNN | 44 | 0,9091 | 0,8949 | 0,4255 | 0,7888 | 0,8232 | 0,8056 | 0,2205 | 6 386 · 1 806 · 1 448 · 6 744 |
| 1 024 | RNN+MC | 42 | 0,5059 | 0,5036 | 0,4567 | 0,5000 | 1,0000 | 0,6667 | 1,0000 | 0 · 8 192 · 0 · 8 192 |
| 1 024 | RNN+MC | 43 | 0,9052 | 0,8944 | 0,1549 | 0,6914 | 0,9921 | 0,8149 | 0,4429 | 4 564 · 3 628 · 65 · 8 127 |
| 1 024 | RNN+MC | 44 | 0,8244 | 0,7854 | 0,2798 | 0,6322 | 0,8497 | 0,7250 | 0,4943 | 4 143 · 4 049 · 1 231 · 6 961 |
| 4 096 | GRU | 42 | 0,9992 | 0,9987 | 0,0567 | 0,9988 | 0,9965 | 0,9976 | 0,0012 | 8 182 · 10 · 29 · 8 163 |
| 4 096 | GRU | 43 | 0,5010 | 0,5001 | 0,4926 | 0,5000 | 0,9991 | 0,6665 | 0,9991 | 7 · 8 185 · 7 · 8 185 |
| 4 096 | GRU | 44 | 0,5005 | 0,5000 | 0,4597 | 0,5000 | 1,0000 | 0,6667 | 1,0000 | 0 · 8 192 · 0 · 8 192 |
| 4 096 | GRU+MC | 42 | 0,9986 | 0,9987 | 0,1388 | 0,9907 | 0,9989 | 0,9948 | 0,0094 | 8 115 · 77 · 9 · 8 183 |
| 4 096 | GRU+MC | 43 | 0,9987 | 0,9980 | 0,8854 | 0,9994 | 0,9952 | 0,9973 | 0,0006 | 8 187 · 5 · 39 · 8 153 |
| 4 096 | GRU+MC | 44 | 0,9990 | 0,9990 | 0,0223 | 0,9803 | 0,9987 | 0,9894 | 0,0200 | 8 028 · 164 · 11 · 8 181 |
| 4 096 | RNN | 42 | 0,7600 | 0,6910 | 0,4029 | 0,5053 | 0,9814 | 0,6671 | 0,9609 | 320 · 7 872 · 152 · 8 040 |
| 4 096 | RNN | 43 | 0,5212 | 0,5106 | 0,4768 | 0,5000 | 0,9999 | 0,6666 | 1,0000 | 0 · 8 192 · 1 · 8 191 |
| 4 096 | RNN | 44 | 0,5069 | 0,5016 | 0,4746 | 0,5000 | 0,9988 | 0,6664 | 0,9988 | 10 · 8 182 · 10 · 8 182 |
| 4 096 | RNN+MC | 42 | 0,5308 | 0,5259 | 0,3953 | 0,5008 | 0,9946 | 0,6661 | 0,9916 | 69 · 8 123 · 44 · 8 148 |
| 4 096 | RNN+MC | 43 | 0,7872 | 0,7155 | 0,1241 | 0,5003 | 0,9988 | 0,6667 | 0,9974 | 21 · 8 171 · 10 · 8 182 |
| 4 096 | RNN+MC | 44 | 0,5532 | 0,5336 | 0,3608 | 0,5001 | 0,9999 | 0,6667 | 0,9995 | 4 · 8 188 · 1 · 8 191 |

Diferenças pareadas por seed no PR‑AUC do Test do probe:

| L | Diferença | 42 | 43 | 44 | Média ± desvio |
| --- | --- | --- | --- | --- | --- |
| 64 | GRU+MC − GRU | +0,00016 | +0,00005 | +0,00005 | +0,00009 ± 0,00007 |
| 64 | RNN+MC − RNN | +0,00599 | +0,34685 | −0,06581 | +0,09568 ± 0,22046 |
| 64 | GRU − RNN | +0,01729 | +0,48895 | +0,08585 | +0,19736 ± 0,25483 |
| 256 | GRU+MC − GRU | +0,00018 | +0,00013 | +0,00036 | +0,00022 ± 0,00012 |
| 256 | RNN+MC − RNN | +0,21817 | −0,01238 | −0,34937 | −0,04786 ± 0,28543 |
| 256 | GRU − RNN | +0,38589 | +0,12673 | +0,13701 | +0,21654 ± 0,14675 |
| 1 024 | GRU+MC − GRU | +0,20396 | +0,49863 | −0,00007 | +0,23417 ± 0,25072 |
| 1 024 | RNN+MC − RNN | +0,00017 | −0,01588 | −0,08470 | −0,03347 ± 0,04509 |
| 1 024 | GRU − RNN | +0,29001 | −0,42065 | +0,09058 | −0,01335 ± 0,36655 |
| 4 096 | GRU+MC − GRU | −0,00054 | +0,49770 | +0,49850 | +0,33189 ± 0,28789 |
| 4 096 | RNN+MC − RNN | −0,22916 | +0,26601 | +0,04622 | +0,02769 ± 0,24810 |
| 4 096 | GRU − RNN | +0,23917 | −0,02015 | −0,00645 | +0,07086 ± 0,14592 |

Sem teste de significância (`significance: null` nas quatro comparações).

- **GRU e GRU+MC em L = 64 e L = 256**: PR‑AUC ≥ 0,9995 e FPR ≤ 0,0042 no limiar de
  Validation, em todas as seeds.
- **Em L = 1 024 e L = 4 096**, a GRU+MC fica em 0,9986–0,9997, com FPR ≤ 0,020. Nas seeds em
  que não aprendeu, a GRU fica no acaso ou perto dele. Em três dessas seeds, o PR‑AUC é 0,50 e
  a FPR ≈ 1: um preditor quase constante que marca tudo como ataque. Em L = 1 024 seed 42, o
  PR‑AUC é 0,80, com FPR 0,65. Daí as médias 0,7653 e 0,6669.
- **RNN e RNN+MC** variam de 0,50 a 0,99 conforme a seed. Em L = 4 096, as seis têm FPR ≥ 0,96
  e precision ≈ 0,50 no limiar de Validation, com PR‑AUC entre 0,51 e 0,79.
- **GRU+MC − GRU**: +0,00009 em L = 64, que é a própria referência de equivalência (§5), e
  +0,00022 em L = 256, positiva nas três seeds e da mesma ordem. Em L = 1 024 e 4 096 é grande e
  positiva só nas seeds em que a GRU não aprendeu.
- **RNN+MC − RNN** tem sinal misto em todo L, com médias entre −0,048 e +0,096 e desvios até
  0,285. Nos outros L, isso fica dentro da escala de equivalência da RNN medida em L = 64 (§5).

## §5 Referência de equivalência em L = 64

Em L = 64 há um segmento (N = 1), e cada MC calcula a mesma função da sua base. As diferenças
MC − base ali medem quanto modelos equivalentes divergem no treino, e servem de escala para as
diferenças nos outros L.

| Par | Seed | Melhor PR‑AUC de Validation (MC · base) | PR‑AUC do Test do probe (MC · base) | Diferença no Test | Epoch de aprendizado (MC · base) |
| --- | --- | --- | --- | --- | --- |
| GRU+MC − GRU | 42 | 1,00000 · 0,99999 | 0,99988 · 0,99971 | +0,00016 | 7 · 8 |
| GRU+MC − GRU | 43 | 1,00000 · 0,99998 | 0,99975 · 0,99971 | +0,00005 | 10 · 10 |
| GRU+MC − GRU | 44 | 1,00000 · 0,99999 | 0,99973 · 0,99968 | +0,00005 | 6 · 7 |
| RNN+MC − RNN | 42 | 0,98809 · 0,98241 | 0,98841 · 0,98242 | +0,00599 | 11 · 7 |
| RNN+MC − RNN | 43 | 0,85580 · 0,51039 | 0,85761 · 0,51076 | +0,34685 | — · — |
| RNN+MC − RNN | 44 | 0,84811 · 0,91157 | 0,84802 · 0,91383 | −0,06581 | — · 23 |

- **Mesmo ponto de partida**: o `common_backbone_hash` é igual entre cada MC e a sua base nas
  três seeds, e os dois veem os mesmos batches na mesma ordem.
- **GRU**: modelos equivalentes divergem pouco. A diferença no Test é +0,00009 ± 0,00007, e a
  epoch de aprendizado difere em no máximo 1.
- **RNN**: modelos equivalentes divergem muito, +0,09568 ± 0,22046.
  - Na seed 44, a RNN aprendeu (epoch 23) e a RNN+MC não.
  - Na seed 43, nenhuma aprendeu, mas terminaram em 0,86 e 0,51.
  - O treino da RNN neste probe é instável, a ponto de diferenças numéricas pequenas mudarem o
    resultado do run.
- **Consequência para a leitura**:
  - As diferenças RNN+MC − RNN dos outros L ficam dentro da escala da equivalência da RNN.
  - As diferenças GRU+MC − GRU de +0,20 a +0,50 em L = 1 024 e 4 096 (nas seeds em que a GRU não
    aprendeu) estão três ordens de grandeza acima da equivalência da GRU.

## §6 Inspeção do gate (diagnóstico em Validation, nunca resultado)

Fonte: `inspection/<run>/inspection.json` dos runs `gru_mc`/`rnn_mc`, nas primeiras 512 janelas
positivas e 512 negativas da Validation do probe, no checkpoint selecionado. O gatilho fica no
segmento 1.

| L | Modelo | Seed | Aprendeu | Peso do segmento do gatilho, positivas | Negativas | 1/N | Positivas com peso ≥ 0,5 | Segmento de maior peso (positivas) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 64 | GRU+MC | 42 | sim | 1,000 | 1,000 | 1,0000 | 1,000 | 1 de 1 (1,000) |
| 64 | GRU+MC | 43 | sim | 1,000 | 1,000 | 1,0000 | 1,000 | 1 de 1 (1,000) |
| 64 | GRU+MC | 44 | sim | 1,000 | 1,000 | 1,0000 | 1,000 | 1 de 1 (1,000) |
| 64 | RNN+MC | 42 | sim | 1,000 | 1,000 | 1,0000 | 1,000 | 1 de 1 (1,000) |
| 64 | RNN+MC | 43 | não | 1,000 | 1,000 | 1,0000 | 1,000 | 1 de 1 (1,000) |
| 64 | RNN+MC | 44 | não | 1,000 | 1,000 | 1,0000 | 1,000 | 1 de 1 (1,000) |
| 256 | GRU+MC | 42 | sim | 0,255 | 0,258 | 0,2500 | 0,037 | 3 de 4 (0,264) |
| 256 | GRU+MC | 43 | sim | 0,231 | 0,332 | 0,2500 | 0,072 | 4 de 4 (0,268) |
| 256 | GRU+MC | 44 | sim | 0,335 | 0,273 | 0,2500 | 0,189 | 1 de 4 (0,335) |
| 256 | RNN+MC | 42 | não | 0,250 | 0,248 | 0,2500 | 0,012 | 4 de 4 (0,258) |
| 256 | RNN+MC | 43 | não | 0,257 | 0,258 | 0,2500 | 0,074 | 1 de 4 (0,257) |
| 256 | RNN+MC | 44 | não | 0,253 | 0,253 | 0,2500 | 0,027 | 1 de 4 (0,253) |
| 1 024 | GRU+MC | 42 | sim | 0,123 | 0,079 | 0,0625 | 0,055 | 1 de 16 (0,123) |
| 1 024 | GRU+MC | 43 | sim | 0,092 | 0,067 | 0,0625 | 0,031 | 1 de 16 (0,092) |
| 1 024 | GRU+MC | 44 | sim | 0,065 | 0,134 | 0,0625 | 0,023 | 13 de 16 (0,070) |
| 1 024 | RNN+MC | 42 | não | 0,062 | 0,062 | 0,0625 | 0,000 | 5 de 16 (0,063) |
| 1 024 | RNN+MC | 43 | sim | 0,064 | 0,064 | 0,0625 | 0,000 | 16 de 16 (0,071) |
| 1 024 | RNN+MC | 44 | não | 0,043 | 0,035 | 0,0625 | 0,033 | 2 de 16 (0,141) |
| 4 096 | GRU+MC | 42 | sim | 0,019 | 0,057 | 0,0156 | 0,010 | 8 de 64 (0,021) |
| 4 096 | GRU+MC | 43 | sim | 0,017 | 0,040 | 0,0156 | 0,002 | 48 de 64 (0,019) |
| 4 096 | GRU+MC | 44 | sim | 0,173 | 0,131 | 0,0156 | 0,072 | 1 de 64 (0,173) |
| 4 096 | RNN+MC | 42 | não | 0,015 | 0,015 | 0,0156 | 0,000 | 54 de 64 (0,017) |
| 4 096 | RNN+MC | 43 | não | 0,026 | 0,005 | 0,0156 | 0,000 | 6 de 64 (0,028) |
| 4 096 | RNN+MC | 44 | não | 0,015 | 0,015 | 0,0156 | 0,000 | 64 de 64 (0,019) |

- **Em nenhum run com N > 1 o peso médio do segmento do gatilho chega a 0,5.** A fração de
  janelas positivas com peso ≥ 0,5 nesse segmento fica entre 0 e 0,19.
- **Nos dez runs com MC que aprendem com N > 1**, o peso do segmento do gatilho nas positivas
  fica entre 0,9 e 1,2 × 1/N em seis, entre 1,3 e 2,0 × 1/N em três e chega a 11 × 1/N em um
  (GRU+MC, L = 4 096, seed 44). Nesse run, as negativas também recebem 8 × 1/N, então o peso
  não separa as classes.
- **Em cinco dos nove GRU+MC que aprendem**, as negativas recebem mais peso no segmento do
  gatilho que as positivas (L = 256 seeds 42 e 43, L = 1 024 seed 44 e L = 4 096 seeds 42 e
  43).
- **Os RNN+MC que não aprendem** ficam entre 0,7 e 1,6 × 1/N.
- **Leitura (H‑D)**: o gate não faz recuperação seletiva do segmento do gatilho. O desempenho da
  GRU+MC em L = 1 024 e 4 096 é compatível com o caminho de gradiente curto que os estados
  cacheados oferecem durante o treino, como na 003, e não com recuperação seletiva na
  inferência. Este é um diagnóstico em Validation, nunca um resultado.

## §7 Custo

Fonte: `benchmark` dos `metrics.json` e `cost` das comparações (mesma L4 por L;
`cost.comparable = true` nas quatro). Batch de 128 janelas, três passadas sobre as 16 384
janelas do Test do probe, média das três seeds:

| L | Modelo | Parâmetros | Throughput (janelas/s) | Latência p50 (ms/batch) | p95 | p99 | Pico de memória alocada (GiB) | Treino por run (h) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 64 | GRU | 81 409 | 94 947 | 0,95 | 0,98 | — | 9,82 | 0,013 |
| 64 | GRU+MC | 94 785 | 67 858 | 1,49 | 1,55 | — | 9,82 | 0,017 |
| 64 | RNN | 27 393 | 124 374 | 0,64 | 0,66 | — | 9,78 | 0,011 |
| 64 | RNN+MC | 40 769 | 87 670 | 1,06 | 1,10 | — | 9,78 | 0,015 |
| 256 | GRU | 81 409 | 39 502 | 2,83 | 2,88 | — | 10,05 | 0,028 |
| 256 | GRU+MC | 94 785 | 33 647 | 3,39 | 3,47 | — | 10,05 | 0,033 |
| 256 | RNN | 27 393 | 79 885 | 1,19 | 1,23 | — | 9,90 | 0,018 |
| 256 | RNN+MC | 40 769 | 59 039 | 1,76 | 1,82 | — | 9,90 | 0,023 |
| 1 024 | GRU | 81 409 | 10 199 | 11,72 | 11,84 | — | 11,00 | 0,094 |
| 1 024 | GRU+MC | 94 785 | 9 798 | 12,24 | 12,40 | — | 11,00 | 0,098 |
| 1 024 | RNN | 27 393 | 21 882 | 5,00 | 5,04 | — | 10,37 | 0,055 |
| 1 024 | RNN+MC | 40 769 | 20 035 | 5,55 | 5,62 | — | 10,37 | 0,059 |
| 4 096 | GRU | 81 409 | 2 595 | 46,42 | 47,48 | — | 14,78 | 0,354 |
| 4 096 | GRU+MC | 94 785 | 2 564 | 47,15 | 47,95 | — | 14,78 | 0,360 |
| 4 096 | RNN | 27 393 | 5 692 | 19,77 | 20,06 | — | 12,28 | 0,201 |
| 4 096 | RNN+MC | 40 769 | 5 549 | 20,39 | 20,66 | — | 12,28 | 0,206 |

- **Parâmetros**: o MC acrescenta 16,4 % na GRU e 48,8 % na RNN.
- **Throughput**: o custo relativo do MC cai com L.
  - Na GRU: −28,5 % (L = 64), −14,8 % (256), −3,9 % (1 024) e −1,2 % (4 096).
  - Na RNN: −29,5 %, −26,1 %, −8,4 % e −2,5 %.
- **p99 indisponível** (`insufficient_batches`): o perfil exige 1 000 batches para o p99, e as
  três passadas somam 384.
- **Memória**: o pico inclui os arrays do probe residentes na GPU (`context_placement =
  device`, ~9,7 GiB, os mesmos para os quatro modelos). As diferenças dentro de um L vêm das
  ativações: em L = 4 096, 14,78 GiB nas GRUs e 12,28 GiB nas RNNs.
- **Horas de L4**: 4,76 h de treino somadas nos 48 runs (de `training` a `selected`). Por L:
  0,17 h (L = 64), 0,30 h (L = 256), 0,92 h (L = 1 024) e 3,37 h (L = 4 096). A estimativa de
  §0 era de 7,88 h, um limite superior. Cada avaliação levou de 0,2 a 3,8 min entre a abertura
  do Test do probe e o último resultado.

## §8 Diagnósticos de treino

Fontes: `history.jsonl` e `states.jsonl`.

| L | Modelo | Maior norma antes do corte (42 · 43 · 44) | Loss de Train na epoch 30 (42 · 43 · 44) |
| --- | --- | --- | --- |
| 64 | GRU | 38,9 · 108 · 13,9 | 0,0014 · 0,0016 · 0,0015 |
| 64 | GRU+MC | 30,4 · 34,5 · 10,5 | 0,0016 · 0,0020 · 0,0026 |
| 64 | RNN | 50,3 · 2,15 · 5,78 | 0,2943 · 0,6939 · 0,6837 |
| 64 | RNN+MC | 86,4 · 5,88 · 17,2 | 0,2291 · 0,5083 · 0,5475 |
| 256 | GRU | 1,44e3 · 42,9 · 4,3 | 0,0039 · 0,0041 · 0,0149 |
| 256 | GRU+MC | 216 · 61,8 · 76,9 | 0,0016 · 0,0014 · 0,0016 |
| 256 | RNN | 17,1 · 2,93 · 2 | 0,6617 · 0,6262 · 0,6854 |
| 256 | RNN+MC | 8,27 · 48 · 4,41 | 0,5898 · 0,5045 · 0,6940 |
| 1 024 | GRU | 11,4 · 1,68 · 29,8 | 0,6824 · 0,6936 · 0,0015 |
| 1 024 | GRU+MC | 54 · 16,2 · 101 | 0,0031 · 0,0062 · 0,0033 |
| 1 024 | RNN | 3,05 · 92,1 · 168 | 0,6936 · 0,6390 · 0,4883 |
| 1 024 | RNN+MC | 3,45 · 12,3 · 114 | 0,6937 · 0,6619 · 0,6229 |
| 4 096 | GRU | 7,23 · 2,3 · 2,25 | 0,0133 · 0,6934 · 0,6934 |
| 4 096 | GRU+MC | 4,78 · 34,1 · 13,8 | 0,0044 · 0,0291 · 0,0030 |
| 4 096 | RNN | 3,8 · 2,29 · 2,89 | 0,5878 · 0,6936 · 0,6934 |
| 4 096 | RNN+MC | 11,3 · 3,76e4 · 3,29 | 0,6939 · 0,6944 · 0,6889 |

- **Norma do gradiente antes do corte (corte em 1)**: a maior é de um RNN+MC (3,76e4 em
  L = 4 096, seed 43), seguida de uma GRU (1,44e3 em L = 256, seed 42). O corte manteve todos
  os runs finitos.
- **Loss de Train na epoch 30**: ≤ 0,03 nos 12 runs GRU+MC. Fica perto de ln 2 ≈ 0,693 nas GRUs
  que não aprenderam e entre 0,23 e 0,69 nas RNNs e RNN+MCs.
- **Falhas numéricas e retomadas**: nenhuma. Os 48 runs treinaram as 30 epochs numa única
  tentativa, e o protocolo de cada experimento não tem runs `failed`.

## §9 Limitações e observações da execução

As limitações 1–6 da spec, declaradas sem mudança:

1. A tarefa é construída: mostra o que o mecanismo consegue reter, não que ataques reais tenham
   essa estrutura.
2. L\* depende do orçamento fixo de epochs ("aprendeu sob este orçamento").
3. O MC tem mais parâmetros que a sua base, sem controle de capacidade.
4. O fundo só tem flows benignos de Train/Validation reais, então o histórico do host não é o
   fluxo real contínuo (o Test, os `gap` e os ataques foram removidos).
5. Há um só tipo de dependência (gatilho na primeira posição, distância fixa, sem iscas), e a
   distância e o comprimento da janela crescem juntos (L = d).
6. As linhas reais já foram vistas pela 005/006, mas sob outra tarefa. O Test real não é usado.

Observações da execução:

1. **Batch de avaliação.** O primeiro smoke de L = 4 096 (GRU) falhou com `OutOfMemoryError`.
   A avaliação com 1 024 janelas pedia 33,3 GiB numa L4 de 22 GiB. Por decisão do pesquisador
   (spec §Clarifications, 2026‑10‑06), `evaluation.batch_size` passou a 128 nos quatro perfis e
   no smoke, antes de qualquer run final. Os smokes feitos com 1 024 foram descartados e ficam
   em `notebook-runtime/*-eval1024-discarded`, só como registro de desenvolvimento.
2. **Famílias dos gatilhos** (desvio da R‑04, §1). A composição não foi uniforme por família,
   por um defeito do gerador encontrado na importação. Os resultados foram mantidos, com o
   desvio declarado, por decisão do pesquisador. O gerador foi corrigido depois, com teste de
   regressão (`tests/probe007/unit/test_probe_trigger_families.py`). Este probe só se reproduz
   no commit `85d4300`.
3. **Composição do fundo varia com L** (§1). Os hosts distintos em train caem de 1 225 para 73,
   e a fração do maior host sobe de 45 % para 85 %. As comparações entre modelos dentro de um L
   usam os mesmos pares. Já o L\* mistura distância e composição do fundo.
4. **Fonte do fundo.** A limitação 4 da spec cita "Train/Validation reais", mas pelo desenho
   (R‑02, invariante 7 de contracts/probe-data.md) o fundo usou só linhas da Train real.
   Nenhuma linha da Validation real entrou no probe.
5. **Primeira tentativa de `evaluate`.** Ela falhou com `DEVICE_UNAVAILABLE`, porque o
   avaliador do commit `85d4300` inicializava a CUDA (`collect_environment`) antes de configurar
   o cuBLAS determinístico (`seed_everything`).
   - **O Test não foi aberto**: a falha veio antes do `access_intent`. Antes de repetir,
     conferimos que nenhum experimento tinha `test-access.jsonl` nem avaliação.
   - **A avaliação rodou no mesmo commit**, com `CUBLAS_WORKSPACE_CONFIG=:4096:8` definido no
     ambiente do notebook. É o valor que `seed_everything` grava no treino.
   - **O avaliador foi corrigido depois** (semente antes do ambiente), com teste de regressão
     (`tests/probe007/unit/test_probe_evaluator.py`).
6. **Execução do notebook.** As seções 1–9 do notebook versionado foram executadas sem mudança,
   célula a célula, num notebook de trabalho no Colab, conduzido pelo servidor MCP do Colab. As
   células acrescentadas foram só de diagnóstico ou operação:
   - o resumo dos runs;
   - a medição de memória da avaliação em L = 4 096;
   - a renomeação dos smokes descartados;
   - a gravação de `scope-decision.json` com a decisão do pesquisador;
   - a variável de ambiente da observação 5;
   - o `drive.flush_and_unmount()` antes de encerrar o runtime.
7. **A RNN não é monótona em L** (2/3, 0/3, 2/3, 0/3), e as suas passagens do limiar são
   marginais. O L\* da RNN, e portanto a H‑A, depende de duas seeds em L = 1 024.
8. **O `summary.json` marca o gate de L = 64 como `selective: true`.** É trivial, porque N = 1.
9. **O download do Drive acrescentou `.json` ao nome de um arquivo de desenvolvimento**
   (`smoke-wall-seconds.json-eval1024-discarded`). O nome original foi restaurado na importação.

## §10 Comparação qualitativa com a 003 e a 006

Só qualitativa; nenhum número é comparado entre features.

- **003 (cópia atrasada sintética, `results/probe-copy/analysis.md`).**
  - **O que concorda**:
    - O cache estende a distância que a GRU aprende sob orçamento fixo. Lá a GRU falhou no
      maior L, e a GRU+MC aprendeu em todos.
    - O gate fica perto do uniforme, e a leitura de atalho de gradiente se repete.
  - **Diferenças de desenho**:
    - A 003 usou fundo gaussiano, uma seed, early stopping com paciência 5, L ≤ 256, segmento
      L/4 e CPU.
    - A 007 usou fundo benigno real, três seeds, 30 epochs fixas, L até 4 096, segmento 64 e
      L4.
  - **Sem o confundimento da paciência**, a GRU aprende L = 256 nas três seeds e passa a falhar
    em L = 1 024 e 4 096, em duas de três seeds. A fronteira se moveu, mas o quadro qualitativo
    se manteve.
- **006 (RNN vs RNN+MC na 2018 real, `results/rnn006/analysis.md`).**
  - **O cache não ajuda a RNN sem portas**: lá, com a tarefa no teto, o efeito ia de nulo a
    ligeiramente negativo. Aqui, com uma tarefa que exige memória, a RNN+MC não chega a 2/3 em
    nenhum L.
  - **Mas a leitura muda**. Na 006, a pergunta não tinha o que testar, porque o flow alvo
    bastava. Na 007, ela é testada, mas o treino da RNN é instável a ponto de modelos
    equivalentes divergirem até 0,35 de PR‑AUC (§5). O resultado é "sem ajuda detectável", não
    um prejuízo consistente.
  - **Gradiente**: a explosão antes do corte nas recorrências sem portas, vista na 006,
    reaparece aqui no maior valor da grade (RNN+MC, 3,76e4).

## §11 Conclusão

Compatível com o sinal observado, inclusive nulo, e declarando que a tarefa é construída. A
superioridade de qualquer modelo não é critério de conclusão.

- **Medida primária (L\*)**: GRU 256; GRU+MC 4 096; RNN 1 024; RNN+MC nenhum.
- **H‑B se confirma.** Sob o orçamento fixo de 30 epochs, o Memory Caching estende a distância
  que a GRU aprende, de 256 para 4 096 flows.
  - A GRU+MC aprende nos 12 pares (L, seed), com PR‑AUC do Test do probe ≥ 0,9986.
  - A GRU aprende em só uma de três seeds em L = 1 024 e 4 096, e fica no acaso nas outras.
- **A evidência positiva pré‑registrada não se cumpre.** Em L = 1 024 e 4 096, a única seed em
  que a GRU também aprendeu tem PR‑AUC do Test do probe igual ou ligeiramente maior que o da
  GRU+MC (−0,00007 e −0,00054). O critério exige o MC maior nas três seeds, e o efeito é
  relatado pela H‑B, não como evidência positiva.
- **H‑A não se confirma** pela definição (L\*_RNN = 1 024 > L\*_GRU = 256). A RNN aprende de
  forma não monótona e marginal, e a medida pré‑registrada não captura a diferença de
  estabilidade entre as células.
- **H‑C é falsa.** O cache não estende a RNN sem portas, e não há base para a leitura de que o
  cache substitui as portas.
- **H‑D: o gate não é seletivo.** O peso do segmento do gatilho nunca chega a 0,5 e fica perto
  de 1/N, como na 003. O ganho da GRU+MC é compatível com o caminho de gradiente curto durante o
  treino, não com recuperação seletiva na inferência.
- **Escala de ruído**: modelos equivalentes divergem ~0,0001 na GRU e até 0,35 na RNN (L = 64).
  As diferenças da RNN ficam dentro desse ruído; as da GRU, não.
- **Custo**: +16,4 % de parâmetros na GRU e +48,8 % na RNN. O throughput cai de 28,5 %
  (L = 64) a 1,2 % (L = 4 096) na GRU, e de 29,5 % a 2,5 % na RNN.
- **Leitura geral**:
  - Num probe construído sobre tráfego benigno real, o cache torna a dependência de 4 095
    flows aprendível para a GRU sob o mesmo orçamento, sem recuperação seletiva visível.
  - Ele não resolve a ausência de portas da RNN.
  - O resultado vale para esta tarefa construída, com os desvios declarados (§1, §9): a
    composição dos gatilhos, o fundo dominado por um host em L grande e a avaliação com batch
    128. Não mostra que ataques reais tenham essa estrutura.
- **Pendência antes do uso no artigo**: a revisão constitucional (gate 5, T635) e o aceite do
  pesquisador.
