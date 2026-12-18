# Análise — feature 006 (pré-registrada)

**Feature**: [specs/006-rnn-mc-cicids2018](../../specs/006-rnn-mc-cicids2018/spec.md)
· **Constituição**: 1.2.0 (princípio III, experimento secundário) · **Pré-registrado em**:
2026-10-02, antes de qualquer treino, smoke ou avaliação da 006.

Esta é a **estrutura pré-registrada** (T530): a ordem das seções, o que cada uma reporta, a
fonte de dados de cada uma e os critérios de leitura ficam fixados aqui, antes de qualquer
número da 006. O conteúdo é preenchido em T532, depois da grade, nunca antes. Nenhum
resultado desta feature entra no artigo antes da revisão constitucional (gate 5).

**Preenchida em 2026‑10‑05 (T532)**, depois da grade final, só a partir dos registros
importados em `results/rnn006/` (T531): `budget.json`, os `comparison.json` e os snapshots que
eles referenciam, `construction-comparison.json`, os `early-detection.json`, os
`reports/sequence-report-test.json`, os `inspection/*/inspection.json` e, de cada run, `run.json`,
`states.jsonl`, `history.jsonl`, `sequence-{train,validation}.json` e
`evaluations/*/metrics.json`. A 005 aparece só nas conferências de identidade (§1, §5, §6) e
na leitura qualitativa (§10).

**Experimentos finais** (Colab L4, `uv sync --locked`, determinismo estrito no treino): os 18
runs, os três `freeze`, as avaliações, as comparações e os relatórios rodaram no commit
`ebe970f`, com `code_hash aad5cb78…` e árvore limpa. São três experimentos:
`cicids2018-rnn-embargo-L1`, `cicids2018-rnn-global-embargo-L256` e
`cicids2018-rnn-entity-L256`. Cada um tem RNN e RNN+MC × seeds 42/43/44, `freeze`, uma avaliação
de Test e `compare`. Depois vieram `compare-constructions`, `sequence-report`,
`early-detection` e a inspeção do gate. Os 18 runs terminaram `completed`. Nenhum foi retomado
e nenhum teve falha numérica.

A importação (T531, 2026‑10‑05) conferiu os selos de todos os registros: 55 `record_hash`, 3
`protocol_hash` e 25 ponteiros. Conferiu também os hashes dos artefatos de cada run e os 18
`predictions.npy` contra os seus descritores. Nenhum arquivo de `results/cicids2018-*` mudou.

**Exposição declarada**: o Test do CSE‑CIC‑IDS2018 já foi aberto e analisado na 005
(`results/cicids2018-entity/analysis.md`), e o desenho da 006 foi motivado por esses
resultados. Todos os controles da 006 são os da 005; a única escolha nova (a célula sem
portas) foi fixada na spec antes de qualquer treino.

**Predição registrada**: nula (spec, Hypothesis handling). A 2018 está no teto: o L = 1 da 005
já atinge 0,99966 de PR‑AUC.

## 0. Orçamento (T526, desenvolvimento)

**Fonte de dados**: `results/rnn006/budget.json` (smoke na L4, seção 4 do notebook).

Cada smoke usa o perfil final da construção, com uma seed, duas epochs de 200 batches de treino
e a Validation inteira. São registros de desenvolvimento, em
`notebook-runtime/smoke-results/`, e nunca viram resultado. As taxas vêm do `history.jsonl` de
cada smoke; o custo fixo é o tempo de parede menos as epochs.

- Taxas por construção e modelo (L4; batch de treino 128, batch de Validation 1 024):

  | Construção | modelo | ms/batch de treino | ms/batch de Validation | min/run fora das epochs |
  | --- | --- | --- | --- | --- |
  | cicids2018-rnn-embargo-L1 | rnn | 6,7 | 1,8 | 9,9 |
  | cicids2018-rnn-embargo-L1 | rnn_mc | 16,8 | 2,2 | 8,0 |
  | cicids2018-rnn-global-embargo-L256 | rnn | 10,6 | 12,5 | 8,7 |
  | cicids2018-rnn-global-embargo-L256 | rnn_mc | 18,0 | 13,2 | 8,4 |
  | cicids2018-rnn-entity-L256 | rnn | 10,1 | 12,7 | 11,9 |
  | cicids2018-rnn-entity-L256 | rnn_mc | 18,3 | 13,4 | 14,0 |

- Limite superior extrapolado da grade de 18 runs: **20,97 h** de L4 (3 seeds × 2 modelos × 3
  construções × 20 epochs, mais o `evaluate` de cada experimento, com 4 passadas de Test).
  Decisão de escopo: **nenhuma**. O limite ficou dentro da faixa prevista no plano (R‑08,
  ~14–24 h) e abaixo do teto de 32 h adotado na 005. A grade rodou com os 18 runs
  pré‑registrados, e a spec não recebeu nenhuma entrada de Clarifications.
- Medido depois, nos registros finais: os 18 runs somaram **9,74 h** de parede entre `created` e
  `selected` (de 0,22 h a 0,92 h por run). As três avaliações levaram 48, 40 e 44 min, do
  `access_intent` à última saída em `test-access.jsonl`. A parada antecipada explica a
  distância até o limite superior.

## 1. Preparação, partições e construções

**Fonte de dados**: a identidade portátil verificada no runtime
(`preparation-identity --expect`, seção 3 do notebook) e os `sequence-{train,validation}.json`
de cada run.

- **Identidade portátil igual à da 005 (`9385b74d…`)**: verificada no runtime, mas não
  versionada. A seção 3 do notebook roda `preparation-identity --expect` contra o registro de
  reconstrução versionado e para em qualquer diferença. O resultado é impresso no runtime e
  não fica gravado em `results/rnn006/`. É uma lacuna de registro (§9).
- **A evidência persistida é indireta.** Os três protocolos congelados da 006 têm os mesmos
  valores que os protocolos da 005 da mesma construção:
  - `preparation_hash 71c99adf…`, `preparation_id 0ea574e4…`, `inventory_hash 4e47b726…`,
    `label_map_hash e5f29ae0…`, `test_recipe_hash 60deb2bf…` e `lock_hash 3bf222ca…`;
  - a mesma `coverage` e o mesmo `split` (embargo de 18 433 892 flows em 421 segmentos `gap`);
  - o mesmo `rank_unit_seconds` (1e‑6).

  Diferem só os campos do modelo e da execução: `checkpoints`, `code_hash`, fingerprints, ids
  e datas.
- **Janelas de Train e Validation por construção, iguais às da 005**: sim. Em cada construção,
  os seis runs têm os mesmos `sequence_hashes` de Train e de Validation, iguais aos da 005, e os
  `sequence-{train,validation}.json` são idênticos aos da 005.
  - Janelas de Train por epoch (`train_stride` 32): L1 1 008 842, global 1 008 762, destino
    914 065.
  - Validation: 6 337 994 (L1 e global) e 5 797 539 (destino).
  - Class weight de Train: 15,32 (L1), 15,37 (global) e 13,78 (destino).
- **Inicialização (US‑031)**: em cada seed e construção, o `common_backbone_hash` é igual entre
  RNN e RNN+MC, e os dois usam o mesmo `sampler_seed`. Cada run registra o número de
  parâmetros: 27 393 (RNN) e 40 769 (RNN+MC).

## 2. Métricas de Test por experimento (três seeds; limiar de Validation congelado por run)

**Fonte de dados**: `results/rnn006/<experimento>/comparison.json` e os snapshots que ele
referencia.

Média ± desvio amostral (ddof = 1, n = 3); a FPR leva mais casas porque fica na ordem de 1e‑5 a
1e‑4.

| Experimento | modelo | PR-AUC | ROC-AUC | Recall@lim.Val | FPR@lim.Val | Precision@lim.Val | alvos de Test |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cicids2018-rnn-embargo-L1 | rnn | 0,99953 ± 0,00003 | 0,99994 ± 0,00001 | 0,99667 ± 0,00058 | 0,0001119 ± 0,0000290 | 0,99688 ± 0,00081 | 6 137 890 (212 768 ataques) |
| cicids2018-rnn-embargo-L1 | rnn_mc | 0,99953 ± 0,00003 | 0,99993 ± 0,00002 | 0,99633 ± 0,00039 | 0,0001192 ± 0,0000139 | 0,99668 ± 0,00038 | 6 137 890 (212 768 ataques) |
| cicids2018-rnn-global-embargo-L256 | rnn | 0,99934 ± 0,00005 | 0,99990 ± 0,00001 | 0,99509 ± 0,00041 | 0,0000761 ± 0,0000216 | 0,99788 ± 0,00060 | 6 137 890 (212 768 ataques) |
| cicids2018-rnn-global-embargo-L256 | rnn_mc | 0,99793 ± 0,00047 | 0,99971 ± 0,00006 | 0,99251 ± 0,00105 | 0,0002105 ± 0,0000397 | 0,99413 ± 0,00111 | 6 137 890 (212 768 ataques) |
| cicids2018-rnn-entity-L256 | rnn | 0,99961 ± 0,00033 | 0,99998 ± 0,00001 | 0,99925 ± 0,00024 | 0,0000513 ± 0,0000134 | 0,99868 ± 0,00034 | 5 667 634 (212 426 ataques) |
| cicids2018-rnn-entity-L256 | rnn_mc | 0,99914 ± 0,00033 | 0,99997 ± 0,00001 | 0,99692 ± 0,00094 | 0,0001264 ± 0,0000476 | 0,99675 ± 0,00122 | 5 667 634 (212 426 ataques) |

Erros no limiar de Validation (FP + FN) por run, `scientifically_valid` e `cost.comparable`:
`scientifically_valid = true` nas 18 avaliações, e `cost.comparable = true` nos três
experimentos. A tabela abaixo dá os erros e as demais métricas de cada run (US‑034, cenário 1;
SC‑502), de `metrics_at_validation_threshold` e `ranking` de cada avaliação. A coluna "epochs
(melhor)" traz as epochs treinadas e a epoch selecionada.

| Experimento | modelo | seed | epochs (melhor) | limiar Val | PR-AUC | ROC-AUC | Recall | Precision | F1 | FPR | TP | FP | TN | FN | FP + FN |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| embargo-L1 | rnn | 42 | 16 (11) | 0,820 | 0,99957 | 0,99995 | 0,99601 | 0,99674 | 0,99638 | 0,0001170 | 211 919 | 693 | 5 924 429 | 849 | 1 542 |
| embargo-L1 | rnn | 43 | 20 (20) | 0,641 | 0,99952 | 0,99994 | 0,99710 | 0,99775 | 0,99742 | 0,0000807 | 212 150 | 478 | 5 924 644 | 618 | 1 096 |
| embargo-L1 | rnn | 44 | 15 (10) | 0,488 | 0,99950 | 0,99994 | 0,99692 | 0,99616 | 0,99654 | 0,0001381 | 212 112 | 818 | 5 924 304 | 656 | 1 474 |
| embargo-L1 | rnn_mc | 42 | 16 (11) | 0,818 | 0,99952 | 0,99995 | 0,99635 | 0,99664 | 0,99650 | 0,0001205 | 211 992 | 714 | 5 924 408 | 776 | 1 490 |
| embargo-L1 | rnn_mc | 43 | 17 (12) | 0,611 | 0,99956 | 0,99991 | 0,99671 | 0,99632 | 0,99651 | 0,0001323 | 212 067 | 784 | 5 924 338 | 701 | 1 485 |
| embargo-L1 | rnn_mc | 44 | 15 (10) | 0,700 | 0,99952 | 0,99993 | 0,99592 | 0,99708 | 0,99650 | 0,0001046 | 211 900 | 620 | 5 924 502 | 868 | 1 488 |
| global-embargo-L256 | rnn | 42 | 20 (18) | 0,966 | 0,99935 | 0,99990 | 0,99467 | 0,99834 | 0,99650 | 0,0000592 | 211 633 | 351 | 5 924 771 | 1 135 | 1 486 |
| global-embargo-L256 | rnn | 43 | 19 (14) | 0,932 | 0,99929 | 0,99989 | 0,99510 | 0,99809 | 0,99659 | 0,0000685 | 211 726 | 406 | 5 924 716 | 1 042 | 1 448 |
| global-embargo-L256 | rnn | 44 | 20 (15) | 0,682 | 0,99939 | 0,99992 | 0,99549 | 0,99720 | 0,99635 | 0,0001004 | 211 809 | 595 | 5 924 527 | 959 | 1 554 |
| global-embargo-L256 | rnn_mc | 42 | 20 (19) | 0,981 | 0,99760 | 0,99977 | 0,99274 | 0,99390 | 0,99332 | 0,0002187 | 211 224 | 1 296 | 5 923 826 | 1 544 | 2 840 |
| global-embargo-L256 | rnn_mc | 43 | 17 (12) | 0,969 | 0,99847 | 0,99967 | 0,99342 | 0,99533 | 0,99438 | 0,0001673 | 211 368 | 991 | 5 924 131 | 1 400 | 2 391 |
| global-embargo-L256 | rnn_mc | 44 | 13 (8) | 0,976 | 0,99773 | 0,99969 | 0,99135 | 0,99315 | 0,99225 | 0,0002454 | 210 928 | 1 454 | 5 923 668 | 1 840 | 3 294 |
| entity-L256 | rnn | 42 | 13 (8) | 0,602 | 0,99924 | 0,99998 | 0,99931 | 0,99839 | 0,99885 | 0,0000629 | 212 280 | 343 | 5 454 865 | 146 | 489 |
| entity-L256 | rnn | 43 | 18 (13) | 0,971 | 0,99973 | 0,99999 | 0,99898 | 0,99860 | 0,99879 | 0,0000544 | 212 209 | 297 | 5 454 911 | 217 | 514 |
| entity-L256 | rnn | 44 | 20 (19) | 0,852 | 0,99986 | 0,99997 | 0,99945 | 0,99906 | 0,99925 | 0,0000367 | 212 309 | 200 | 5 455 008 | 117 | 317 |
| entity-L256 | rnn_mc | 42 | 16 (11) | 0,937 | 0,99950 | 0,99997 | 0,99584 | 0,99607 | 0,99596 | 0,0001529 | 211 542 | 834 | 5 454 374 | 884 | 1 718 |
| entity-L256 | rnn_mc | 43 | 9 (4) | 0,763 | 0,99904 | 0,99996 | 0,99755 | 0,99816 | 0,99786 | 0,0000715 | 211 906 | 390 | 5 454 818 | 520 | 910 |
| entity-L256 | rnn_mc | 44 | 8 (3) | 0,982 | 0,99888 | 0,99998 | 0,99737 | 0,99603 | 0,99670 | 0,0001549 | 211 867 | 845 | 5 454 363 | 559 | 1 404 |

Erros no limiar de Validation, média ± desvio das três seeds:

| Experimento | RNN | RNN+MC |
| --- | --- | --- |
| L1 | 1 371 ± 240 | 1 488 ± 3 |
| global | 1 496 ± 54 | 2 842 ± 452 |
| destino | 440 ± 107 | 1 344 ± 407 |

**Leitura**:
- As seis configurações ficam **no teto**: o PR‑AUC é ≥ 0,9975 em todos os runs, e a RNN em
  L = 1 já atinge 0,99953.
- Nas duas construções L = 256, a RNN+MC erra mais que a RNN em todas as seeds: ~1,9 vez na
  global e ~3 vezes por destino.
- No L = 1, os dois modelos calculam a mesma função, e a diferença de erros por seed vai de −52
  a +389.
- A menor taxa de erro é a da RNN por destino.

## 3. As quatro diferenças pré-registradas (as da 005, com a RNN no lugar da GRU)

**Fonte de dados**: `comparison.json#paired_differences_mc_minus_rnn` (D1, D3, referência de
ruído), `construction-comparison.json` (D2, conjunto comum) e os `per_run` de L1 e global (D4).
Diferenças B − A pareadas por seed; média ± desvio amostral (ddof = 1, n = 3); sem teste de
significância.

As diferenças de `paired_differences_mc_minus_rnn` foram conferidas contra os `per_run`, com
diferença 0. D2 vem de `construction-be959668…`:
- o conjunto comum são os 5 667 634 alvos de Test da construção por destino (212 426 ataques),
  todos também alvos da global;
- as métricas foram recalculadas de `predictions.npy`.

D4 compara os mesmos 6 137 890 alvos: o L = 1 e a global elegem todos os flows de Test.

| Diferença | Métrica | seed 42 | seed 43 | seed 44 | média ± desvio |
| --- | --- | --- | --- | --- | --- |
| D1 — RNN+MC_ent − RNN_ent | PR-AUC | +0,00026 | −0,00069 | −0,00098 | −0,00047 ± 0,00065 |
|  | Recall@lim.Val | −0,00347 | −0,00143 | −0,00208 | −0,00233 ± 0,00105 |
|  | FPR@lim.Val | +0,0000900 | +0,0000170 | +0,0001182 | +0,0000751 ± 0,0000522 |
| D2 — RNN_ent − RNN_glob (conjunto comum) | PR-AUC | −0,00030 | +0,00023 | +0,00027 | +0,00007 ± 0,00032 |
|  | Recall@lim.Val | +0,00411 | +0,00327 | +0,00339 | +0,00359 ± 0,00046 |
|  | FPR@lim.Val | +0,0000233 | −0,0000071 | −0,0000488 | −0,0000109 ± 0,0000362 |
| D3 — RNN+MC_glob − RNN_glob | PR-AUC | −0,00175 | −0,00082 | −0,00165 | −0,00141 ± 0,00051 |
|  | Recall@lim.Val | −0,00192 | −0,00168 | −0,00414 | −0,00258 ± 0,00136 |
|  | FPR@lim.Val | +0,0001595 | +0,0000987 | +0,0001450 | +0,0001344 ± 0,0000317 |
| D4 — RNN_glob256 − RNN1 | PR-AUC | −0,00022 | −0,00023 | −0,00011 | −0,00019 ± 0,00007 |
|  | Recall@lim.Val | −0,00134 | −0,00199 | −0,00142 | −0,00159 ± 0,00035 |
|  | FPR@lim.Val | −0,0000577 | −0,0000122 | −0,0000376 | −0,0000358 ± 0,0000228 |
| Referência de ruído — RNN+MC_1 − RNN_1 | PR-AUC | −0,00004 | +0,00004 | +0,00002 | +0,00001 ± 0,00004 |
|  | Recall@lim.Val | +0,00034 | −0,00039 | −0,00100 | −0,00035 ± 0,00067 |
|  | FPR@lim.Val | +0,0000035 | +0,0000516 | −0,0000334 | +0,0000073 ± 0,0000427 |

Ao lado da D2, como a 3.2b da 005, vem a mesma comparação para a RNN+MC. Ela **não** é uma das
quatro diferenças pré‑registradas:

| Diferença | Métrica | seed 42 | seed 43 | seed 44 | média ± desvio |
| --- | --- | --- | --- | --- | --- |
| D2b — RNN+MC_ent − RNN+MC_glob (conjunto comum) | PR-AUC | +0,00152 | +0,00019 | +0,00060 | +0,00077 ± 0,00068 |
|  | Recall@lim.Val | +0,00239 | +0,00345 | +0,00530 | +0,00371 ± 0,00147 |
|  | FPR@lim.Val | −0,0000563 | −0,0000819 | −0,0000477 | −0,0000620 ± 0,0000178 |

O fator confundido declarado na D2 (MR‑306) é o Train, que difere entre as construções. A global
tem 1 008 762 janelas por epoch (61 625 positivas, class weight 15,37), e a por destino 914 065
(61 836 positivas, class weight 13,78). As duas usam `train_stride` 32.

**Critério pré‑registrado de evidência positiva**: D1 > 0 nas três seeds, com média maior que
a maior diferença por seed da referência de ruído, sem FPR maior no limiar de Validation, e com
o gate não uniforme em Validation (§8). Resultado: **não cumprido, em nenhuma das quatro
condições**.
1. D1 > 0 nas três seeds: não. D1 é positiva só na seed 42 (+0,00026, −0,00069, −0,00098).
2. Média de D1 maior que a maior diferença por seed da referência de ruído (+0,00004): não. A
   média é −0,00047.
3. Sem FPR maior no limiar de Validation: não. A FPR é maior nas três seeds.
4. Gate não uniforme em Validation: não por destino. O maior peso médio de segmento é 0,258,
   0,280 e 0,272 nas três seeds, contra o limiar de 0,5 (§8).

**Leitura das diferenças.**

- **D1 e D3 (mecanismo).** O cache não ajuda a RNN em nenhuma construção.
  - Na global, D3 é negativa nas três seeds em PR‑AUC (−0,00141 ± 0,00051), com recall menor e
    FPR maior nas três.
  - Por destino, D1 tem sinal misto em PR‑AUC (a seed 42 é positiva), mas o recall cai e a FPR
    sobe nas três seeds. A RNN+MC erra mais nas três (+1 229, +396 e +1 087 erros por run).
  - Em recall, as três diferenças de D1 ficam fora da faixa da referência de ruído (−0,00100 a
    +0,00034). Em FPR, a seed 43 (+0,0000170) fica dentro dela (−0,0000334 a +0,0000516).
  - O efeito é maior onde a sequência não tem estrutura por entidade.
- **Referência de ruído.** Com L = 1 os dois modelos calculam a mesma função e partem do mesmo
  backbone (§1). Mesmo assim, as trajetórias divergem já na primeira epoch: a loss de treino
  difere entre a quarta e a sexta casa significativa, conforme a seed, e as melhores epochs
  ficam 11/20/10 contra 11/12/10. A
  causa não foi isolada; o compatível são diferenças de ponto flutuante entre os dois caminhos
  de cálculo. Em PR‑AUC, a diferença fica em ±0,00004 por seed, uma ordem de grandeza abaixo de
  |D1| e de |D3|.
- **D2 (construção).** Para a RNN, o recall por destino é maior nas três seeds (+0,00359 ±
  0,00046), mas o PR‑AUC tem sinal misto (+0,00007 ± 0,00032; a seed 42 é negativa), e a FPR
  também. Na RNN+MC (D2b), o destino é melhor nas três métricas e nas três seeds. A predição
  ("positiva e pequena") se confirma no recall, mas não no PR‑AUC da RNN. Pela regra MR‑305 da
  004, a leitura é **composição do contexto** (§5), com o Train diferente entre as construções.
- **D4 (contexto global longo).** −0,00019 ± 0,00007, negativa nas três seeds, com recall menor
  e FPR menor nas três. Os 256 flows globais (~2 s, §5) não ajudam a RNN. A predição ("dentro
  do ruído ou negativa") se confirma.

## 4. Recall por família (com e sem `Attempted`) e por grupo

**Fonte de dados**: `comparison.json#aggregates.recall_by_family`,
`#recall_by_family_excluding_attempted`, `#attempted_fraction_by_family` e
`#recall_by_family_group`. `infiltration` é reportada só com o suporte, sem interpretação
(limitação herdada da 005).

- Tabela por família e modelo, nas três construções: abaixo. Recall no limiar de Validation de
  cada run, média de três seeds; entre parênteses, o desvio quando ≥ 0,01. A fração `Attempted`
  é a dos alvos de Test e é a mesma nas duas construções, exceto em `infiltration` e em `ddos`.
  A global tem 28 alvos `Attempted` de `ddos` (fração 0,0002), e a construção por destino não
  tem nenhum.

| Família | Grupo | alvos de Test (global / destino) | Fração `Attempted` | RNN_glob | MC_glob | RNN_ent | MC_ent | RNN_L1 | MC_L1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| brute_force | sequential_structure_expected | 40 285 / 40 285 | 0,742 | 0,999 | 0,999 | 1,000 | 1,000 | 1,000 | 1,000 |
| bot | sequential_structure_expected | 14 681 / 14 513 | 0,000 | 0,998 | 0,993 | 1,000 | 1,000 | 0,998 | 0,998 |
| dos_slow | sequential_structure_expected | 1 307 / 1 307 | 0,175 | 0,815 | 0,806 | 0,999 | 0,991 | 0,820 | 0,820 |
| portscan | sequential_structure_expected | 4 820 / 4 716 | 0,000 | 0,886 | 0,861 | 0,982 | 0,931 | 0,936 | 0,926 |
| infiltration | sequential_structure_expected | 42 / 0 | 0,071 / — | *não interpretável* | | — | — | *não interpretável* | |
| ddos | controls_no_structure_expected | 143 976 / 143 948 | 0,000 | 1,000 | 0,999 | 1,000 | 0,999 | 1,000 | 1,000 |
| dos_fast | controls_no_structure_expected | 7 620 / 7 620 | 0,222 | 0,987 | 0,963 (0,01) | 0,992 | 0,983 (0,03) | 0,996 | 0,993 |
| web_attack | controls_no_structure_expected | 37 / 37 | 0,297 | 0,000 | 0,000 | 0,595 (0,44) | 0,315 (0,29) | 0,468 (0,41) | 0,369 (0,06) |

Sem os alvos `Attempted` (mesma ordem de colunas). Ficam de fora as famílias sem `Attempted`,
que não mudam, e `ddos`, cujos 28 alvos `Attempted` não mudam a terceira casa:

| Família | RNN_glob | MC_glob | RNN_ent | MC_ent | RNN_L1 | MC_L1 |
| --- | --- | --- | --- | --- | --- | --- |
| brute_force | 1,000 | 0,999 | 1,000 | 1,000 | 1,000 | 1,000 |
| dos_slow | 0,988 (0,01) | 0,974 | 0,999 | 0,989 | 0,994 | 0,994 |
| dos_fast | 0,985 | 0,957 (0,01) | 0,991 | 0,983 (0,03) | 0,995 | 0,992 |
| web_attack | 0,000 | 0,000 | 0,628 (0,46) | 0,269 (0,24) | 0,667 (0,58) | 0,526 (0,09) |

| Grupo | RNN_glob | MC_glob | RNN_ent | MC_ent | RNN_L1 | MC_L1 |
| --- | --- | --- | --- | --- | --- | --- |
| sequential_structure_expected | 0,9856 | 0,9818 | 0,9986 | 0,9945 | 0,9899 | 0,9892 |
| controls_no_structure_expected | 0,9989 | 0,9968 | 0,9995 | 0,9979 | 0,9994 | 0,9992 |

`infiltration` tem 42 alvos de Test na global e no L1, 3 deles `Attempted`, e nenhum na
construção por destino. Os valores medidos estão no `comparison.json` e não são interpretados:
RNN_glob 0,000, MC_glob 0,000, RNN_L1 0,032 (0,095 numa seed) e MC_L1 0,000.

**Leitura.**

- `bot` **satura** em todas as configurações (≥ 0,993). Não sobra margem para o cache em `bot`.
- Onde há variação, a RNN+MC perde, sempre nas três seeds:
  - por destino, `portscan` cai de 0,982 para 0,931 e `dos_slow` de 0,999 para 0,991;
  - na global, `portscan` cai de 0,886 para 0,861 e `dos_fast` de 0,987 para 0,963.

  Por destino, `web_attack` cai de 0,595 para 0,315, mas com 37 alvos e desvios de 0,44 e 0,29
  não há leitura além do sinal. Nenhuma família ganha com o cache acima do ruído.
- **Ruído por família.** No L1, os dois modelos calculam a mesma função. Mesmo assim, as
  diferenças chegam a 0,010 em `portscan` (0,936 contra 0,926) e a 0,099 em `web_attack` (0,468
  contra 0,369, 37 alvos).
- **Construção.** Por destino, a RNN tem recall igual ou maior que na global em todas as
  famílias com suporte, inclusive nos controles: `dos_fast` vai de 0,987 para 0,992 e
  `web_attack` de 0,000 para 0,595 (37 alvos). Entre as famílias com mais de mil alvos, os
  maiores ganhos estão em `dos_slow` (0,815 → 0,999) e `portscan` (0,886 → 0,982).
- **`Attempted`.** `dos_slow` cai quando os alvos `Attempted` (17,5 %) entram: de 0,994 para
  0,820 no L1 e de 0,988 para 0,815 na global. Por destino, fica em 0,999 com e sem eles: a
  construção por destino reconhece as tentativas de Slowloris. Isso descreve o efeito do
  contexto sobre a categoria `Attempted`, sem afirmação sobre o MC.

## 5. Composição do contexto

**Fonte de dados**: `results/rnn006/<experimento>/reports/sequence-report-test.json`. A
composição depende só da construção e da preparação, que são as da 005. O esperado é que os
relatórios coincidam com os da 005 nesses campos; qualquer diferença será reportada.

- **Conferência contra os relatórios da 005: coincidem.** Os dois `sequence-report-test.json` da
  006 (destino e global) são iguais aos da 005 em todos os campos, entre eles `algorithm`,
  `availability_span`, `context_composition`, `coverage`, `num_sequences`,
  `sequence_index_hash` e `targets_flow_ids_hash`. A única exceção é `test_access`, que aponta a
  abertura registrada da 006. Nenhuma diferença a reportar.

Composição, dos relatórios da 006:

| Família do alvo (Test) | janelas por destino | ataque no contexto, destino | ataque no contexto, global | origem do contexto por destino: Train / Validation / gap / Test |
| --- | --- | --- | --- | --- |
| benign | 5 455 208 | 0,000 | 0,019 | 0,150 / 0,081 / 0,189 / 0,580 |
| brute_force | 40 285 | 0,999 | 0,145 | 0,000 / 0,000 / 0,016 / 0,984 |
| bot | 14 513 | 1,000 | 0,065 | 0,000 / 0,000 / 0,054 / 0,946 |
| dos_slow | 1 307 | 0,986 | 0,068 | 0,000 / 0,000 / 0,097 / 0,903 |
| portscan | 4 716 | 0,884 | 0,775 | 0,076 / 0,027 / 0,048 / 0,849 |
| infiltration | 0 | — | 0,011 | — |
| ddos | 143 948 | 0,999 | 0,580 | 0,000 / 0,001 / 0,003 / 0,997 |
| dos_fast | 7 620 | 0,999 | 0,459 | 0,000 / 0,000 / 0,017 / 0,983 |
| web_attack | 37 | 0,201 | 0,005 | 0,426 / 0,129 / 0,326 / 0,119 |

- **Origem do contexto, média ponderada pelas janelas.** Por destino: 59,5 % de Test, 14,5 % de
  Train, 7,8 % de Validation e 18,2 % de `gap`. Na global: 99,7 % de Test e 0,3 % de `gap`.
  `unlabeled_context_share` = 0 nas duas.
- **Intervalo de disponibilidade por janela**, p50 / p95: 34,8 / 4 678 s por destino e 1,27 /
  2,31 s na global.
- **Train das construções** (`construction-comparison.json#train_sets`):
  - global: 1 008 762 janelas por epoch (61 625 positivas, class weight 15,37), com 2 550 alvos
    de Train descartados por histórico incompleto;
  - destino: 914 065 janelas (61 836 positivas, class weight 13,78), com 3 221 384 descartados.

## 6. Detecção precoce por família (destino primário, origem secundário)

**Fonte de dados**: `results/rnn006/<experimento>/early-detection.json` e o registro que ele
referencia (`aggregate.mc_minus_rnn`).

- Fração detectada, alvos até o primeiro alarme e `r@k` por família e modelo, nas duas chaves:
  §6.1 e §6.2.
- MC − RNN pareado por episódio e seed: as tabelas de diferença em §6.1 e §6.2.
- Ressalva da 005 (limitação 12 de lá): a fração detectada conta como não detectados os
  episódios sem alvo indexável, então só é comparável dentro de cada construção.

**Registros.** `early-detection-e39b05a8…` (L1), `-5d760e5f…` (global) e `-58a410a0…` (destino),
gerados em 2026‑10‑05 no commit `ebe970f`.

**Episódios.** Os episódios de Test, com corte em 300 s ou na troca de dia, são:
- 62 por destino e 125 por origem;
- iguais nos três experimentos;
- idênticos, registro a registro, aos da 005;
- todos com `truncated_before` = 0.

**Definições, as da 005.**
- "Detectados" é a fração de episódios × seeds com algum alarme no limiar de Validation do run.
- A mediana e o p90 de alvos até o primeiro alarme são calculados só sobre os detectados.
- `r@k` é a fração de alarmes entre os primeiros min(k, `size_indexed`) alvos indexados.
- `significance: null`.

**Denominador por destino.** Por destino, `ddos` (0,286 = 4/14) e `portscan` (0,769 = 10/13)
têm a mesma fração detectada nos dois modelos. Isso é compatível com o mecanismo descrito na
005: um episódio sem alvo indexável conta como não detectado.

### 6.1 Chave `destination_host` (primária)

| Família | episódios (por seed) | experimento | detectados RNN / MC | alvos até o 1º alarme, mediana (p90), RNN / MC | r@1 RNN / MC | r@10 RNN / MC | r@100 RNN / MC |
| --- | --- | --- | --- | --- | --- | --- | --- |
| brute_force | 5 | L1 | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
|  |  | global | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 0,933 | 1,000 / 0,993 | 1,000 / 0,999 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
| bot | 7 | L1 | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 0,995 / 0,995 | 0,996 / 0,996 |
|  |  | global | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 0,995 / 0,986 | 0,997 / 0,989 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
| dos_slow | 1 | L1 | 1,000 / 1,000 | 3 (3,0) / 3 (3,0) | 0,000 / 0,000 | 0,600 / 0,600 | 0,810 / 0,810 |
|  |  | global | 1,000 / 1,000 | 3 (3,0) / 3 (3,0) | 0,000 / 0,000 | 0,600 / 0,633 | 0,800 / 0,783 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 0,923 |
| portscan | 13 | L1 | 0,974 / 0,974 | 0 (1,3) / 0 (1,0) | 0,744 / 0,744 | 0,782 / 0,782 | 0,675 / 0,635 |
|  |  | global | 0,923 / 0,897 | 2 (22,0) / 5 (22,0) | 0,128 / 0,000 | 0,410 / 0,192 | 0,434 / 0,294 |
|  |  | destino | 0,769 / 0,769 | 2 (11,4) / 2 (4,0) | 0,233 / 0,433 | 0,610 / 0,663 | 0,871 / 0,766 |
| infiltration | 16 | L1 | — | — | — | — | — |
|  |  | global | — | — | — | — | — |
|  |  | destino | — | — | — | — | — |
| ddos | 14 | L1 | 0,500 / 0,286 | 0 (0,0) / 0 (0,0) | 0,500 / 0,286 | 0,500 / 0,286 | 0,498 / 0,283 |
|  |  | global | 0,667 / 0,286 | 0 (0,3) / 0 (0,0) | 0,595 / 0,286 | 0,560 / 0,286 | 0,560 / 0,284 |
|  |  | destino | 0,286 / 0,286 | 0 (1,0) / 0 (3,8) | 0,750 / 0,750 | 0,967 / 0,833 | 0,996 / 0,797 |
| dos_fast | 1 | L1 | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
|  |  | global | 1,000 / 1,000 | 0 (0,8) / 1 (1,0) | 0,667 / 0,333 | 0,967 / 0,933 | 0,997 / 0,993 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 0,997 / 0,997 |
| web_attack | 5 | L1 | 0,667 / 0,533 | 0 (1,0) / 0 (1,0) | 0,400 / 0,400 | 0,533 / 0,467 | 0,533 / 0,467 |
|  |  | global | 0,000 / 0,000 | — / — | 0,000 / 0,000 | 0,000 / 0,000 | 0,000 / 0,000 |
|  |  | destino | 0,800 / 0,600 | 0 (1,8) / 0 (4,4) | 0,667 / 0,333 | 0,607 / 0,280 | 0,603 / 0,274 |

MC − RNN por destino, pareado por episódio e seed (média ± desvio entre seeds, n = 3;
`infiltration` omitida):

| Família | experimento | Δ detectados | Δ r@1 | Δ r@10 | Δ r@100 |
| --- | --- | --- | --- | --- | --- |
| brute_force | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | global | +0,000 ± 0,000 | −0,067 ± 0,115 | −0,007 ± 0,012 | −0,001 ± 0,001 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
| bot | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,001 |
|  | global | +0,000 ± 0,000 | +0,000 ± 0,000 | −0,010 ± 0,008 | −0,008 ± 0,005 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
| dos_slow | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | global | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,033 ± 0,058 | −0,017 ± 0,015 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | −0,077 ± 0,015 |
| portscan | L1 | +0,000 ± 0,077 | +0,000 ± 0,077 | +0,000 ± 0,027 | −0,040 ± 0,077 |
|  | global | −0,026 ± 0,044 | −0,128 ± 0,160 | −0,218 ± 0,086 | −0,140 ± 0,061 |
|  | destino | +0,000 ± 0,000 | +0,200 ± 0,100 | +0,053 ± 0,098 | −0,104 ± 0,046 |
| ddos | L1 | −0,214 ± 0,371 | −0,214 ± 0,371 | −0,214 ± 0,371 | −0,214 ± 0,371 |
|  | global | −0,381 ± 0,289 | −0,310 ± 0,322 | −0,274 ± 0,292 | −0,275 ± 0,292 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | −0,133 ± 0,052 | −0,199 ± 0,031 |
| dos_fast | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | global | +0,000 ± 0,000 | −0,333 ± 1,155 | −0,033 ± 0,115 | −0,003 ± 0,012 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
| web_attack | L1 | −0,133 ± 0,643 | +0,000 ± 0,600 | −0,067 ± 0,611 | −0,067 ± 0,611 |
|  | global | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | destino | −0,200 ± 0,600 | −0,333 ± 0,808 | −0,327 ± 0,647 | −0,329 ± 0,661 |

### 6.2 Chave `source_host` (secundária)

| Família | episódios (por seed) | experimento | detectados RNN / MC | alvos até o 1º alarme, mediana (p90), RNN / MC | r@1 RNN / MC | r@10 RNN / MC | r@100 RNN / MC |
| --- | --- | --- | --- | --- | --- | --- | --- |
| brute_force | 5 | L1 | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
|  |  | global | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 0,933 | 1,000 / 0,993 | 1,000 / 0,999 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
| bot | 58 | L1 | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 0,995 / 0,995 | 0,999 / 0,999 |
|  |  | global | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 0,996 / 0,986 | 0,999 / 0,996 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
| dos_slow | 1 | L1 | 1,000 / 1,000 | 3 (3,0) / 3 (3,0) | 0,000 / 0,000 | 0,600 / 0,600 | 0,810 / 0,810 |
|  |  | global | 1,000 / 1,000 | 3 (3,0) / 3 (3,0) | 0,000 / 0,000 | 0,600 / 0,633 | 0,800 / 0,783 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 0,923 |
| portscan | 4 | L1 | 1,000 / 1,000 | 1 (22,0) / 1 (22,0) | 0,417 / 0,417 | 0,542 / 0,558 | 0,624 / 0,587 |
|  |  | global | 1,000 / 1,000 | 7 (41,8) / 20 (50,0) | 0,000 / 0,000 | 0,175 / 0,050 | 0,323 / 0,180 |
|  |  | destino | 1,000 / 1,000 | 0 (23,7) / 2 (4,0) | 0,583 / 0,417 | 0,658 / 0,742 | 0,775 / 0,775 |
| infiltration | 10 | L1 | — | — | — | — | — |
|  |  | global | — | — | — | — | — |
|  |  | destino | — | — | — | — | — |
| ddos | 41 | L1 | 0,976 / 0,967 | 0 (0,0) / 0 (0,0) | 0,976 / 0,967 | 0,975 / 0,967 | 0,975 / 0,967 |
|  |  | global | 1,000 / 0,976 | 0 (0,0) / 0 (0,0) | 0,984 / 0,967 | 0,986 / 0,974 | 0,985 / 0,973 |
|  |  | destino | 0,976 / 0,976 | 0 (0,0) / 0 (0,0) | 0,975 / 0,933 | 0,996 / 0,948 | 0,999 / 0,960 |
| dos_fast | 1 | L1 | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
|  |  | global | 1,000 / 1,000 | 0 (0,8) / 1 (1,0) | 0,667 / 0,333 | 0,967 / 0,933 | 0,997 / 0,993 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 0,997 / 0,997 |
| web_attack | 5 | L1 | 0,667 / 0,533 | 0 (1,0) / 0 (1,0) | 0,400 / 0,400 | 0,533 / 0,467 | 0,533 / 0,467 |
|  |  | global | 0,000 / 0,000 | — / — | 0,000 / 0,000 | 0,000 / 0,000 | 0,000 / 0,000 |
|  |  | destino | 0,800 / 0,600 | 0 (1,8) / 0 (4,4) | 0,667 / 0,333 | 0,607 / 0,280 | 0,603 / 0,274 |

MC − RNN por origem, pareado por episódio e seed (média ± desvio entre seeds, n = 3;
`infiltration` omitida):

| Família | experimento | Δ detectados | Δ r@1 | Δ r@10 | Δ r@100 |
| --- | --- | --- | --- | --- | --- |
| brute_force | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | global | +0,000 ± 0,000 | −0,067 ± 0,115 | −0,007 ± 0,012 | −0,001 ± 0,001 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
| bot | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | −0,000 ± 0,002 | +0,000 ± 0,001 |
|  | global | +0,000 ± 0,000 | +0,000 ± 0,000 | −0,010 ± 0,006 | −0,003 ± 0,001 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
| dos_slow | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | global | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,033 ± 0,058 | −0,017 ± 0,015 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | −0,077 ± 0,015 |
| portscan | L1 | +0,000 ± 0,000 | +0,000 ± 0,250 | +0,017 ± 0,052 | −0,037 ± 0,066 |
|  | global | +0,000 ± 0,000 | +0,000 ± 0,000 | −0,125 ± 0,090 | −0,143 ± 0,080 |
|  | destino | +0,000 ± 0,000 | −0,167 ± 0,289 | +0,083 ± 0,076 | +0,000 ± 0,046 |
| ddos | L1 | −0,008 ± 0,014 | −0,008 ± 0,014 | −0,007 ± 0,013 | −0,007 ± 0,013 |
|  | global | −0,024 ± 0,000 | −0,016 ± 0,014 | −0,012 ± 0,011 | −0,012 ± 0,010 |
|  | destino | +0,000 ± 0,000 | −0,042 ± 0,014 | −0,048 ± 0,016 | −0,039 ± 0,006 |
| dos_fast | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | global | +0,000 ± 0,000 | −0,333 ± 1,155 | −0,033 ± 0,115 | −0,003 ± 0,012 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
| web_attack | L1 | −0,133 ± 0,643 | +0,000 ± 0,600 | −0,067 ± 0,611 | −0,067 ± 0,611 |
|  | global | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | destino | −0,200 ± 0,600 | −0,333 ± 0,808 | −0,327 ± 0,647 | −0,329 ± 0,661 |

`infiltration` tem 16 episódios por destino e 10 por origem, sem interpretação. Por destino,
nenhum dos seus alvos é indexável.

**Leitura.**

- **Não há detecção mais precoce pela RNN+MC.** Em `brute_force` e `bot`, e em `dos_fast` no L1
  e por destino, o primeiro alvo de quase todo episódio já dispara o alarme nos dois modelos
  (mediana 0, `r@1` ≈ 1). Ali não há como o cache detectar antes.
- **Onde há margem, a RNN+MC fica pior ou com sinal misto entre as métricas:**
  - destino, `ddos`: Δ `r@10` −0,133 ± 0,052 e Δ `r@100` −0,199 ± 0,031, negativos nas três
    seeds, com a mesma fração detectada;
  - global, `portscan`: Δ `r@10` −0,218 ± 0,086 e Δ `r@100` −0,140 ± 0,061, negativos nas três
    seeds;
  - destino, `portscan`: o único ganho, Δ `r@1` +0,200 ± 0,100, positivo nas três seeds, vem
    com Δ `r@100` −0,104 ± 0,046, negativo nas três. O cache dispara no primeiro alvo de alguns
    episódios e perde alarmes no resto.
- **Ruído da fração detectada.** No L1, a fração detectada de `ddos` por destino difere em
  −0,643 na seed 44 (9 de 14 episódios) e em 0 nas outras, mesmo com os dois modelos
  calculando a mesma função. Os episódios pequenos de `ddos` tornam essa fração instável entre
  modelos equivalentes. Por isso o Δ detectados da global em `ddos` (−0,381 ± 0,289, negativo
  nas três seeds) fica na ordem do ruído.

## 7. Custo (L4; comparável só dentro desta grade)

**Fonte de dados**: `comparison.json#per_run.throughput` e `evaluations/*/metrics.json#benchmark`.

- Throughput, latência p50/p95/p99 e memória CUDA por modelo e construção: as tabelas abaixo.
  O benchmark usa escopo `forward_batch`, 3 passadas e batch de 1 024.

| Experimento | throughput RNN (seq/s, 3 seeds) | throughput RNN+MC | MC − RNN por seed | Δ relativo | latência p50 por batch, RNN / MC (ms) | pico de memória CUDA alocada (reservada), RNN / MC (GiB) |
| --- | --- | --- | --- | --- | --- | --- |
| cicids2018-rnn-embargo-L1 | 968 736, 962 697, 953 994 | 678 362, 676 535, 676 014 | −290 375, −286 162, −277 980 | −29,6 % | 0,60 / 1,04 | 19,09 / 19,09 (19,10 / 19,10) |
| cicids2018-rnn-global-embargo-L256 | 138 357, 132 766, 133 837 | 133 762, 133 578, 133 210 | −4 594, +812, −627 | −1,1 % | 5,18 / 5,73 | 20,36 / 20,36 (21,12 / 21,12) |
| cicids2018-rnn-entity-L256 | 140 621, 141 123, 140 949 | 131 325, 131 127, 131 193 | −9 295, −9 995, −9 757 | −6,9 % | 5,18 / 5,71 | 20,42 / 20,42 (21,12 / 21,12) |

Latência por batch de 1 024 (ms, média das três seeds):

| Experimento | RNN p50 / p95 / p99 | RNN+MC p50 / p95 / p99 |
| --- | --- | --- |
| cicids2018-rnn-embargo-L1 | 0,60 / 0,63 / 0,69 | 1,04 / 1,08 / 1,17 |
| cicids2018-rnn-global-embargo-L256 | 5,18 / 5,22 / 5,24 | 5,73 / 5,80 / 5,89 |
| cicids2018-rnn-entity-L256 | 5,18 / 5,22 / 5,25 | 5,71 / 5,76 / 5,84 |

- `cost.comparable = true` nos três experimentos. Dentro de cada um, RNN e RNN+MC rodaram na
  mesma L4, com o mesmo protocolo de benchmark.
- **Throughput.** Com L = 256, o cache custa 1,1 % na global (com sinal misto: +812 na seed 43)
  e 6,9 % por destino. Com L = 1 custa 29,6 %, porque o forward é tão curto que as operações
  extras do cache pesam.
- **Memória.** Os picos de memória alocada da RNN e da RNN+MC ficam iguais até 0,0001 GiB em
  cada experimento, nas três seeds. O pico é dominado pelas linhas do contexto colocadas na
  GPU, e por isso a diferença de memória entre os modelos **não** fica legível nesta grade.

## 8. Inspeção do gate (Validation, diagnóstico de desenvolvimento)

**Fonte de dados**: `results/rnn006/<experimento>/inspection/<run>/inspection.json` (seção 9
do notebook; as primeiras 512 janelas de Validation de cada run `rnn_mc` em L = 256).

N = 4 segmentos de 64 flows. O endpoint do segmento 4 é o estado do próprio alvo; os dos
segmentos 1–3 são estados anteriores a ele.

**Sobre a amostra.** As 512 janelas de cada run vêm da regra `first_n_in_index_order`:
- todas são benignas e vêm do mesmo bloco de Validation (`block-00000000-s000003-validation`);
- os pesos somam 1 em cada janela (erro ≤ 1e‑7);
- a inspeção só lê Validation e não abre o Test.

Ela é um diagnóstico de desenvolvimento, nunca um resultado.

- Peso médio do cache por segmento ao lado do uniforme 1/N = 0,25:

| Construção | seed | peso médio por segmento (1 / 2 / 3 / 4) | maior média | gate não uniforme (≥ 0,5) | fração de janelas com algum segmento ≥ 0,5 | segmento de maior peso, contagem (1 / 2 / 3 / 4) |
| --- | --- | --- | --- | --- | --- | --- |
| global-embargo-L256 | 42 | 0,167 / 0,138 / 0,146 / 0,549 | 0,549 | sim | 0,822 | 89 / 59 / 77 / 287 |
| global-embargo-L256 | 43 | 0,170 / 0,153 / 0,142 / 0,534 | 0,534 | sim | 0,795 | 84 / 75 / 67 / 286 |
| global-embargo-L256 | 44 | 0,195 / 0,174 / 0,182 / 0,450 | 0,450 | não | 0,811 | 105 / 92 / 92 / 223 |
| entity-L256 | 42 | 0,238 / 0,258 / 0,248 / 0,256 | 0,258 | não | 0,283 | 110 / 144 / 119 / 139 |
| entity-L256 | 43 | 0,237 / 0,280 / 0,246 / 0,237 | 0,280 | não | 0,434 | 110 / 145 / 128 / 129 |
| entity-L256 | 44 | 0,257 / 0,230 / 0,242 / 0,272 | 0,272 | não | 0,383 | 146 / 116 / 114 / 136 |

- Critério pré‑registrado: o gate é não uniforme se algum segmento tiver peso médio ≥ 0,5.
  Resultado:
  - **por destino, uniforme em média nas três seeds**, com maior média de 0,258, 0,280 e
    0,272. Essa é a condição 4 do critério de evidência positiva (§3), que não se cumpre;
  - **na global, não uniforme nas seeds 42 e 43**: o segmento 4, que termina no alvo, recebe
    0,549 e 0,534. Na seed 44 a maior média é 0,450, abaixo do limiar.
- Descritivo, não pré‑registrado: por destino, o peso por janela não é uniforme. Em 28–43 %
  das janelas algum segmento passa de 0,5, mas o segmento de maior peso se distribui pelos
  quatro, e a média fica perto de 0,25. Na global, ~80 % das janelas têm um segmento ≥ 0,5, e
  em 48–63 % delas é o último.

## 9. Limitações (spec, Hypothesis handling)

1. A exposição do Test da 2018, já aberto na 005. **Observado**: a 006 abriu o Test uma vez por
   experimento novo (abaixo). Nenhuma escolha da 006 foi revista depois da grade.
2. O teto: o L = 1 já atinge 0,99966 na 005, e diferenças pequenas podem não discriminar.
   **Observado**: PR‑AUC ≥ 0,9975 em todos os runs da 006, e a RNN em L = 1 tem 0,99953 ±
   0,00003. As diferenças ficam entre 1e‑4 e 1e‑3, com 317 a 3 294 erros por run num Test de
   5,7 a 6,1 M de alvos.
3. A RNN+MC tem ~49 % mais parâmetros que a RNN (40 769 contra 27 393, F = 81), e não há
   controle de capacidade. **Observado**: as contagens estão registradas em cada run
   (`states.jsonl`). Como o sinal é nulo a negativo, os parâmetros extras não viraram ganho, e
   a contagem não sustenta nenhuma conclusão positiva.
4. Sem GRU no mesmo experimento, a pergunta "o cache substitui as portas?" só é respondida
   qualitativamente, contra a 005 (§10).
5. As herdadas da 005 que se aplicam, com o observado na 006:
   - o embargo isola alvos, não contexto: nas janelas de Test por destino, 14,5 % do contexto
     vem de Train e 7,8 % de Validation (§5);
   - o Train difere entre as construções (§3, §5);
   - a política de `Attempted` (§4);
   - o denominador da detecção precoce: `ddos` 4/14 e `portscan` 10/13 por destino (§6);
   - o custo comparável só dentro da grade (§7).

Observações da execução (aberturas do Test além da avaliação única, runs no teto de epochs,
falhas numéricas):

- **Aberturas do Test.** Cada experimento tem exatamente um `access_intent`, com seis saídas
  bem‑sucedidas, sem avaliação repetida ou falha. O protocolo foi congelado antes da abertura
  nos três (de 4 a 5 s antes). As demais leituras do Test são `inspection_access` declarados,
  depois do `evaluate`:
  - L1: `early-detection`;
  - global e destino: `sequence-report`, `compare-constructions` e `early-detection`.
- **Runs no teto de epochs.**
  - Quatro runs pararam na epoch 20 ainda melhorando a Validation (paciência 5):
    `cicids2018-rnn-embargo-L1-rnn-43` (melhor epoch 20),
    `cicids2018-rnn-global-embargo-L256-rnn-42` (18),
    `cicids2018-rnn-global-embargo-L256-rnn_mc-42` (19) e `cicids2018-rnn-entity-L256-rnn-44`
    (19).
  - `cicids2018-rnn-global-embargo-L256-rnn-44` parou pela paciência exatamente na epoch 20
    (melhor epoch 15).
  - Os outros 13 pararam antes pela paciência. As RNN+MC por destino das seeds 43 e 44 pararam
    nas epochs 9 e 8, com melhores epochs 4 e 3.
- **Falhas numéricas: nenhuma.** Nenhuma loss e nenhum gradiente foram não finitos, e os 18
  runs foram selecionados.
- **Explosão de gradiente antes do corte**, só na construção por destino. A norma máxima do
  gradiente antes do corte chegou a:
  - RNN, seeds 42–44: 1,4e4, 2,2e8 e 7,6e7;
  - RNN+MC: 7,2e8, 5,2e3 e 1,1e7.

  Cada run teve de 2 a 9 epochs acima de 1e3. Na global a norma ficou em ≤ 210, e no L1 em
  ≤ 84. O corte de norma 1 (FR‑506, o mesmo da 005) manteve o treino finito. A explosão fica
  reportada, não corrigida: a spec proíbe ajuste específico para a RNN depois de ver
  resultados.
- **Retomadas e código.** Nenhum run foi retomado. Os runs, os `freeze`, as avaliações e os
  relatórios rodaram em `ebe970f`, com `code_hash aad5cb78…` e `dirty: false`. A avaliação roda
  com `deterministic_algorithms = false`, como na 004 e na 005; o treino, com determinismo
  estrito.
- **Lacuna de registro.** A saída de `preparation-identity --expect` não foi versionada (§1).

## 10. Comparação qualitativa com a 005 (GRU)

**Fonte de dados**: leitura lado a lado com `results/cicids2018-entity/analysis.md`; nenhuma
métrica comparada numericamente entre as duas features.

- Onde o sinal do MC na RNN concorda ou diverge do sinal do MC na GRU: nos itens abaixo.
- **Mecanismo (MC − célula base): concorda.** Na 005, o MC piorou a GRU pouco e de forma
  consistente nas duas construções L = 256, mais na global. Na RNN acontece o mesmo:
  - D3 é negativa nas três seeds;
  - D1 é negativa em média, com recall e FPR piores nas três seeds;
  - o efeito é maior na global.

  Tirar as portas não abriu espaço para o cache. Qualitativamente, "o cache substitui as
  portas?" fica sem evidência a favor, mas a resposta é fraca. A RNN sem cache já fica no teto,
  e nesta tarefa não há o que substituir: o sinal está no próprio flow.
- **Célula sem portas: também no teto.** A RNN chega à mesma região de teto que a GRU nas três
  construções. A 2018 corrigida também não distingue células com e sem portas.
- **Construção (destino − global): concorda no recall e é mais fraca no PR‑AUC.** Na 005, a
  construção por destino melhorou a GRU nas três seeds. Aqui, a RNN melhora no recall nas três
  seeds, mas tem sinal misto no PR‑AUC, e a RNN+MC repete o padrão da 005.
- **Contexto global longo: concorda.** D4 é negativa nas três seeds, como a 3.4 da 005.
- **Gradientes: a diferença visível entre as células.** Na construção por destino, a norma do
  gradiente antes do corte da RNN chegou a ordens de grandeza que a GRU da 005 não atingiu na
  mesma construção. É a dificuldade clássica das recorrências sem portas em sequências longas.
  O corte manteve o treino finito, e o cache não evitou a explosão: a maior norma é de um run
  RNN+MC. A diferença não aparece nas métricas de Test.
- **Gate.** A 005 não inspecionou o gate da GRU+MC, então §8 não tem contraparte.
- **Diferenças de desenho.** As duas grades têm a mesma preparação, as mesmas construções, o
  mesmo protocolo, as mesmas seeds, a mesma GPU (L4), o mesmo `train_stride` e o mesmo teto de
  epochs. A comparação é mais próxima que a da 005 com a 004, mas continua qualitativa por
  pré‑registro. A GRU não foi treinada nesta grade; o código é outro pacote; os runtimes são
  outros; e o Test já tinha sido aberto.

## 11. Conclusão

**Fonte de dados**: síntese de §2–§9; compatível com o sinal observado, inclusive nulo.

- **D1 = RNN+MC_ent − RNN_ent = −0,00047 ± 0,00065 PR‑AUC**, com sinal misto entre as seeds
  (+0,00026, −0,00069, −0,00098). O recall (−0,00233 ± 0,00105) e a FPR (+0,0000751 ±
  0,0000522) pioram nas três seeds, com +904 ± 446 erros por run.
- **D3 = RNN+MC_glob − RNN_glob = −0,00141 ± 0,00051**, negativa nas três seeds, com FPR maior
  nas três.
- **Referência de ruído**: entre dois modelos equivalentes (L = 1), a diferença é +0,00001 ±
  0,00004.
- **Critério de evidência positiva**: não se cumpre em nenhuma das quatro condições, e o gate
  fica uniforme em média na construção por destino (§8).
- **Leitura do mecanismo.** O Memory Caching, tal como adaptado, **não melhora** a RNN simples
  em nenhuma construção do CSE‑CIC‑IDS2018 corrigido. O resultado vai de nulo a ligeiramente
  negativo, mais na ordem global, e o cache também não detecta mais cedo (§6). A predição
  registrada (nula) se confirma, com tendência negativa.
- **D2 = RNN_ent − RNN_glob = +0,00007 ± 0,00032 PR‑AUC**, com sinal misto, e recall +0,00359 ±
  0,00046, positivo nas três seeds. O efeito da construção é consistente no recall, mas não no
  PR‑AUC da RNN. Lê‑se como composição do contexto (§5), com o Train diferente entre as
  construções.
- **D4 = RNN_glob256 − RNN1 = −0,00019 ± 0,00007**, negativa nas três seeds: o contexto global de
  256 flows (~2 s) não ajuda.
- **Leitura geral.** Também com a RNN, o CSE‑CIC‑IDS2018 corrigido fica no teto com um flow
  isolado. A pergunta secundária tem resposta nula dentro das limitações (§9): sem portas, o
  cache também não ajuda, e o qualitativo concorda com a 005 (§10). Este resultado não testa o
  cache onde a memória longa importa, porque nesta tarefa ela não importa. A marca visível da
  ausência de portas é a explosão de gradiente antes do corte, que não aparece nas métricas.
- **Pendência antes do uso no artigo**: a revisão constitucional (gate 5, T533) e o aceite do
  pesquisador.
