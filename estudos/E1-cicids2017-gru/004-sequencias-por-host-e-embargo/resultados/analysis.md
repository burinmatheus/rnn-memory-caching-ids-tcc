# Análise — feature 004 (pré‑registrada)

**Feature**: [specs/004-entity-sequences](../../specs/004-entity-sequences/spec.md) · **ADR**: [ADR‑009](../../docs/adr/009-entity-sequences-and-partition-embargo.md) · **Data**: 2026‑09‑17
**Experimentos finais** (Colab T4, `uv sync --locked`, determinismo estrito, `code_hash 4ce99a99…` em todos os 19 runs; commits `94d275c` e `44c1822`, este último só o notebook): `cicids-embargo-L1`, `cicids-global-embargo-L256`, `cicids-entity-L256` — GRU e GRU+MC × seeds 42/43/44, `freeze`, **uma** abertura de Test por experimento, `compare`, `compare-constructions`. Preparação única `cicids2017-blocked-embargo-v1` (`preparation_hash 579e47b9…`; identidade portátil `4ef846f13ded…`, idêntica à reprodução local em todos os hashes, `results/validation/cicids2017-blocked-embargo-reconstruction.json`).
O run `cicids-entity-L256-mc-42` foi interrompido por perda do runtime na epoch 5 e retomado como `-mc-42-r1` (linhagem registrada; o `resume` exigiu reidentificar a preparação reconstruída no runtime com o `preparation_id` original — aceito porque o `preparation_hash` resultante foi idêntico, prova de artefatos byte a byte; detalhe no notebook).

## Decisão orçamentária sobre US‑025 (segmentos de 60 s) — 2026‑09‑17
Registrada antes de qualquer leitura de Test da grade de 300 s (os resultados de T343 foram
copiados do Drive para `results2/` nesta data, mas nenhuma métrica de Test foi lida nem
publicada antes deste registro).
Decisão: **executar** a preparação `cicids2017-blocked-embargo-60s-v1` e a grade mínima com
os perfis `*-60s-*.json`, independentemente do resultado observado na grade de 300 s.
Motivo: há orçamento de sessões de Colab T4 para os 18 runs adicionais. A decisão é
exclusivamente orçamentária (spec US‑025).
Execução (2026‑09‑17): preparação `cicids2017-blocked-embargo-60s-v1` reproduzida localmente
com todos os hashes idênticos (`results/validation/cicids2017-blocked-embargo-60s-reconstruction.json`;
identidade portátil `20532d90…`); composição sem Test: Train 104 254 e Validation 1 038 alvos
`portscan` (condição de US‑025 satisfeita); 731 segmentos `gap` (869 743 flows). A grade de
60 s (`cicids-*-60s-*`) roda no Colab com `GRID_VARIANT = "60s"`; resultados pendentes.

## 1. Partições, embargo e cobertura (cego a rótulos de Test até a avaliação)

- Split `[train ×5, gap, validation, gap, test, gap]`, 300 s: Train 1,304,920 / Validation 346,897 / Test 278,984 alvos; **899,942 flows descartados** em 144 segmentos `gap` (31.8% dos flows; SC‑301). Nenhum arquivo ficou sem partição.
- Cobertura da construção por destino (janela = 256 flows anteriores do mesmo destino, no mesmo arquivo): Train 73.7% dos alvos, Validation 79.9% (gate SC‑302 ≥ 50 % atendido antes da grade), Test 77.0% (214,710 de 278,984). A construção global cobre 100 % em Validation/Test e 99.8% em Train.
- Os alvos descartados pela construção por destino são quase todos benignos (Test: 64,160 benignos, 104 bot, 10 infiltration); as famílias com estrutura esperada têm cobertura ~100 %, exceto **bot** (145/249) e infiltration (0/10).
- Intervalo de disponibilidade coberto por janela (p50 / p95): por destino 60 / 1920 s no Test (60 / 2259 s no Train); global 0 / 60 s. A janela por entidade é de fato contexto de longo alcance; a global continua intra‑minuto.

## 2. Métricas de Test por experimento (agregados de 3 seeds; limiar de Validation congelado por run)

| cicids-embargo-L1 (L = 1) | modelo | PR‑AUC | ROC‑AUC | Recall@lim.Val | FPR@lim.Val | Precision@lim.Val | alvos de Test |
|---|---|---|---|---|---|---|---|
| | gru | 0.8088 ± 0.0102 | 0.9255 ± 0.0089 | 0.6907 ± 0.0112 | 0.0271 ± 0.0162 | 0.8326 ± 0.0802 | 278984 |
| | gru_mc | 0.8089 ± 0.0103 | 0.9256 ± 0.0090 | 0.6879 ± 0.0099 | 0.0268 ± 0.0164 | 0.8336 ± 0.0810 | 278984 |

| cicids-global-embargo-L256 | modelo | PR‑AUC | ROC‑AUC | Recall@lim.Val | FPR@lim.Val | Precision@lim.Val | alvos de Test |
|---|---|---|---|---|---|---|---|
| | gru | 0.9650 ± 0.0051 | 0.9916 ± 0.0013 | 0.8767 ± 0.0204 | 0.0137 ± 0.0043 | 0.9234 ± 0.0212 | 278984 |
| | gru_mc | 0.9652 ± 0.0030 | 0.9923 ± 0.0013 | 0.8559 ± 0.0354 | 0.0110 ± 0.0017 | 0.9356 ± 0.0068 | 278984 |

| cicids-entity-L256 | modelo | PR‑AUC | ROC‑AUC | Recall@lim.Val | FPR@lim.Val | Precision@lim.Val | alvos de Test |
|---|---|---|---|---|---|---|---|
| | gru | 0.9975 ± 0.0005 | 0.9989 ± 0.0002 | 0.9872 ± 0.0049 | 0.0012 ± 0.0008 | 0.9954 ± 0.0030 | 214710 |
| | gru_mc | 0.9963 ± 0.0025 | 0.9989 ± 0.0008 | 0.9825 ± 0.0100 | 0.0052 ± 0.0034 | 0.9798 ± 0.0132 | 214710 |

Suporte de ataque no Test: 43,908 alvos na construção global/L1 e 43,794 na construção por destino. `scientifically_valid = true` em todas as 18 avaliações; `cost.comparable = true` nos três experimentos.

## 3. As quatro diferenças pré‑registradas (B − A por seed; média e desvio amostral, ddof = 1)

### 3.1 MC_ent − GRU_ent (mecanismo sob estrutura por entidade)

Mesmos alvos, mesma preparação, índice, seeds, loss, seleção e avaliação.

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
|---|---|---|---|---|
| PR‑AUC | -0.0018 | +0.0013 | -0.0031 | -0.0012 ± 0.0022 |
| Recall@lim.Val | +0.0013 | -0.0074 | -0.0078 | -0.0046 ± 0.0051 |
| FPR@lim.Val | +0.0052 | +0.0001 | +0.0069 | +0.0040 ± 0.0035 |

### 3.2 GRU_ent − GRU_glob no conjunto comum de alvos (construção)

Conjunto comum: 214,710 alvos de Test (43,794 ataques), interseção por `flow_id` dos índices das duas construções; métricas recalculadas de `predictions.npy`. Fator confundido declarado (MR‑306): o Train difere — global 162,863 janelas (27,599 positivas, class weight 4.90) vs. destino 120,301 janelas (27,648 positivas, class weight 3.35), ambos com stride 8 sobre os elegíveis.

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
|---|---|---|---|---|
| PR‑AUC | +0.0264 | +0.0173 | +0.0234 | +0.0224 ± 0.0046 |
| Recall@lim.Val | +0.0913 | +0.1142 | +0.1202 | +0.1086 ± 0.0153 |
| FPR@lim.Val | -0.0155 | -0.0068 | -0.0116 | -0.0113 ± 0.0044 |

### 3.2b MC_ent − MC_glob no conjunto comum (mesma comparação para o MC)

Reportada ao lado da 3.2; não é uma das quatro diferenças pré‑registradas.

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
|---|---|---|---|---|
| PR‑AUC | +0.0203 | +0.0221 | +0.0215 | +0.0213 ± 0.0009 |
| Recall@lim.Val | +0.1586 | +0.0789 | +0.1374 | +0.1250 ± 0.0413 |
| FPR@lim.Val | -0.0028 | -0.0103 | -0.0023 | -0.0051 ± 0.0045 |

### 3.3 MC_glob − GRU_glob (replicação da 003 sob embargo)

Construção global, história por arquivo, embargo.

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
|---|---|---|---|---|
| PR‑AUC | +0.0026 | -0.0030 | +0.0009 | +0.0001 ± 0.0029 |
| Recall@lim.Val | -0.0666 | +0.0288 | -0.0247 | -0.0208 ± 0.0478 |
| FPR@lim.Val | -0.0076 | +0.0039 | -0.0043 | -0.0026 ± 0.0059 |

### 3.4 GRU_glob256 − GRU1 (contexto sob embargo)

Mesmos 278,984 alvos (L = 1 e global/256 elegem todos os flows de Test); pareado por seed.

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
|---|---|---|---|---|
| PR‑AUC | +0.1657 | +0.1532 | +0.1498 | +0.1562 ± 0.0084 |
| Recall@lim.Val | +0.2025 | +0.1712 | +0.1845 | +0.1860 ± 0.0157 |
| FPR@lim.Val | -0.0282 | -0.0092 | -0.0027 | -0.0134 ± 0.0133 |


## 4. Recall por família e por grupo pré‑registrado (limiar de Validation; média de 3 seeds)

| família | grupo | alvos Test (global / entidade) | GRU_glob | MC_glob | GRU_ent | MC_ent | GRU_L1 |
|---|---|---|---|---|---|---|---|
| brute_force | estrutura | 1133 / 1133 | 0.719 | 0.802 | 0.989 | 0.990 | 0.771 |
| bot | estrutura | 249 / 145 | 0.134 | 0.123 | 0.209 | 0.274 | 0.364 |
| dos_slow | estrutura | 1052 / 1052 | 0.962 | 0.948 | 0.992 | 0.991 | 0.978 |
| portscan | estrutura | 9025 / 9025 | 0.861 | 0.738 | 0.968 | 0.948 | 0.969 |
| ddos | controle | 31954 / 31954 | 0.902 | 0.906 | 1.000 | 0.999 | 0.613 |
| dos_fast | controle | 124 / 124 | 0.003 | 0.000 | 0.000 | 0.000 | 0.000 |
| web_attack | controle | 358 / 358 | 0.104 | 0.045 | 0.977 | 0.980 | 0.025 |
| heartbleed | outra | 3 / 3 | 0.333 | 0.222 | 0.000 | 0.000 | 0.000 |
| infiltration | outra | 10 / 0 | 0.100 | 0.200 | — | — | 0.000 |

| grupo | GRU_glob | MC_glob | GRU_ent | MC_ent | GRU_L1 |
|---|---|---|---|---|---|
| sequential_structure_expected | 0.841 | 0.750 | 0.963 | 0.948 | 0.937 |
| controls_no_structure_expected | 0.890 | 0.893 | 0.996 | 0.995 | 0.604 |
| other | 0.154 | 0.205 | 0.000 | 0.000 | 0.000 |

Leitura: a construção por destino melhora o recall **em todas as famílias com suporte**, inclusive nos controles (ddos 0.902 → 1.000; web_attack 0.104 → 0.977). A expectativa pré‑registrada (efeito concentrado no grupo com estrutura) **não** se confirma para a diferença de construção: o ganho é geral. `dos_fast` tem 124 alvos no Test e recall ≈ 0 em todas as configurações; `bot` tem 249 (global) / 145 (destino) alvos e permanece a família pior detectada.

## 5. Composição do contexto (Test, relatório após a avaliação autorizada)

| família do alvo (Test) | janelas ent. | ataque no contexto ent. | ataque no contexto glob. | contexto ent. vindo de gap | span p95 ent. (s) |
|---|---|---|---|---|---|
| benign | 170916 | 0.003 | 0.064 | 0.174 | 1920 |
| brute_force | 1133 | 0.905 | 0.089 | 0.202 | 1920 |
| bot | 145 | 0.442 | 0.038 | 0.355 | 1920 |
| dos_slow | 1052 | 0.948 | 0.269 | 0.093 | 1920 |
| portscan | 9025 | 0.986 | 0.728 | 0.006 | 1920 |
| ddos | 31954 | 0.998 | 0.683 | 0.004 | 1920 |
| dos_fast | 124 | 0.901 | 0.243 | 0.686 | 1920 |
| web_attack | 358 | 0.867 | 0.039 | 0.571 | 1920 |

- Na construção por destino o contexto de um alvo de ataque é quase todo ataque (brute_force 0.91, ddos 1.00, web_attack 0.87); na global é diluído (brute_force 0.09, web_attack 0.04). Pela regra MR‑305 (spec, Hypothesis handling), um ganho que aparece também nos controles e coincide com contexto homogêneo é lido como **composição do contexto da vítima**, não como memória de longo alcance.
- **Condição (d) da emenda constitucional 1.1.0** (features de Test como contexto sem rótulo): fração do contexto vinda de segmentos de Test em alvos de **Train** por destino = 1.9% (benign 2.4%, bot 6.7%, web_attack 3.3%, demais famílias de ataque 0 %); em alvos de **Validation** 0.4%; na construção global 0 %. Nenhum rótulo de Test foi lido antes do `freeze` (MR‑302 provado por `tests/integration/test_label_independence.py`; `context/labels.npy` mantém −1).

## 6. Custo no mesmo ambiente (Tesla T4, `forward_batch`, apenas dentro de cada construção)

| experimento | throughput GRU (seq/s, 3 seeds) | throughput MC | MC − GRU por seed | Δ relativo |
|---|---|---|---|---|
| cicids-embargo-L1 | 46,732, 46,816, 46,495 | 41,426, 40,856, 41,188 | -5,306, -5,959, -5,308 | -11.8% |
| cicids-global-embargo-L256 | 13,382, 13,879, 15,310 | 13,195, 12,200, 13,010 | -187, -1,679, -2,299 | -9.8% |
| cicids-entity-L256 | 14,502, 14,019, 12,472 | 12,475, 13,429, 11,856 | -2,028, -590, -616 | -7.9% |

O escopo `forward_batch` exclui o loader; o throughput do loader por entidade foi medido à parte no smoke local (`results/validation/entity-loader-smoke.json`: gather de 256 linhas do memmap a 9.61 batches/s só no loader, 4.37 batches/s com o passo da GRU vs 5.01 na global; o gather não domina). Custo entre construções **não** é comparável (conjuntos de alvos e loaders diferentes).

## 7. Limitações obrigatórias (spec, Hypothesis handling)

1. **O embargo isola alvos, não contexto** (US‑021). Com história por arquivo, a janela de um alvo de Validation/Test contém flows de Train do mesmo host e vice‑versa (Test por destino: benign 4.9% de contexto de Train, bot 29.0%; famílias de ataque ≈ 0 %). Não há leitura de rótulo, mas GRU_glob256 − GRU1 (3.4) reflete em parte sobreposição de contexto entre partições.
2. **Train difere entre construções** (3.2): cobertura por destino menor, stride por chave, class weight 3.35 vs 4.90, 120,301 vs 162,863 janelas por epoch. A diferença de construção inclui esse fator.
3. **Sobreposição 003 → 004** (cega a rótulos, dos dois `split-index.sqlite`): dos alvos de **Test** da 004, 91.9% eram Train na 003, 4.8% Validation e 3.3% Test; dos alvos de Train da 004, 12.2% eram Test na 003. Os agregados de Test da 003 eram conhecidos ao desenhar esta feature; nenhum modelo da 003 foi reutilizado, e os experimentos da 004 são novos com preparação própria (princípio I), mas o desenho foi motivado por um Test já observado e os dias são os mesmos.
4. Limitação intra‑minuto herdada (ADR‑006) e comparação em tamanho de partição não equivalente à 003 (71/14/14 vs 50/10/10 com 30 % descartado).
5. Três seeds descrevem, não inferem; nenhum teste de significância (`significance: null`).

## 8. A 003 como controle negativo (referência histórica, split sem embargo)

Na 003 (ordem global, sem embargo): GRU256 − GRU1 = −0,034 PR‑AUC (o contexto piorava o Test enquanto a Validation adjacente ao Train preferia L maior) e MC256 − GRU256 = +0,005 ± 0,013 (nulo). Sob embargo (esta feature) o sinal de contexto inverte: GRU_glob256 − GRU1 = +0.156 PR‑AUC — consistente com o diagnóstico de que a adjacência Validation/Train inflava a preferência por contexto longo na 003 (embora a comparação entre as duas features misture split e embargo, e as partições não sejam as mesmas). O mecanismo continua nulo nas duas construções.

## 9. Conclusão (SC‑304)

- **MC_ent − GRU_ent = -0.0012 ± 0.0022 PR‑AUC** e **MC_glob − GRU_glob = +0.0001 ± 0.0029**: o Memory Caching não altera a detecção nem sob sequência por entidade nem sob a ordem global com embargo; em Recall/FPR no limiar de Validation as diferenças ficam dentro da dispersão entre seeds e com sinal misto. Com dois desenhos (003 e 004), o projeto conclui que o mecanismo, tal como adaptado, **não é adequado** a flows de rede agregados dessa forma — resultado nulo, válido e pré‑registrado.
- **GRU_ent − GRU_glob = +0.0224 ± 0.0046 PR‑AUC, +0.109 de recall** no conjunto comum: a construção por destino é a mudança que melhora a detecção — mas o ganho é geral (inclui os controles) e coincide com contexto homogêneo da vítima (§5), e o Train difere entre construções (§7.2). Pela regra pré‑registrada (MR‑305), lê‑se como **estado por vítima / composição do contexto**, não como evidência de memória de longo alcance.
- **GRU_glob256 − GRU1 = +0.1562 ± 0.0084**: sob embargo o contexto de 256 flows na ordem global ajuda claramente, ao contrário da 003 — com a ressalva de que a janela global de 256 continua intra‑minuto (p95 = 60 s) e de que o embargo não isola contexto (§7.1).
- Ablação por origem (§10) e grade de 60 s (§11) executadas depois; conclusão consolidada em §12. Revisão constitucional (gate 5 do fluxo) antes do uso no artigo.

## 10. Ablação de atalho por origem (US‑024, desenvolvimento, só Validation)

Executada em 2026‑09‑17/18 (Colab T4, mesmo `code_hash`, mesma preparação de 300 s), perfil `configs/development/entity-source-ablation.json` (`sequence.key = source_host`), experimento `cicids-entity-source-ablation`: 6 runs, `compare --partition validation`; **nunca congelado, nenhum acesso a Test** (`frozen-protocol.json` e `test-access.jsonl` inexistentes). Registro: `results/cicids-entity-source-ablation/validation-comparison.json` (`ablation: true`, `label: identity_shortcut_ablation`). Comparação na melhor epoch de Validation (limiar 0,5 para recall), com os dois experimentos finais lidos da mesma forma (`validation-comparison.json` em cada um):

| chave (Validation) | alvos | GRU PR‑AUC | MC PR‑AUC | GRU recall | MC recall | MC − GRU PR‑AUC |
|---|---|---|---|---|---|---|
| `source_host` (ablação) | 311,943 | 0.9999 ± 0.0001 | 1.0000 ± 0.0000 | 0.9990 ± 0.0010 | 0.9991 ± 0.0004 | 0.0000 ± 0.0001 |
| `destination_host` (final) | 277,112 | 0.9999 ± 0.0001 | 0.9997 ± 0.0001 | 0.9988 ± 0.0010 | 0.9993 ± 0.0004 | -0.0002 ± 0.0001 |
| `global` (final) | 346,897 | 0.9918 ± 0.0008 | 0.9912 ± 0.0007 | 0.9475 ± 0.0158 | 0.9529 ± 0.0069 | -0.0006 ± 0.0005 |

Leitura (MR‑305, SC‑305): agrupar pelo IP de **origem** — que no CICIDS2017 é o único IP do atacante — reproduz na Validation exatamente o nível da construção por destino (PR‑AUC ≈ 1,000 nas duas; global 0,992). O ganho da construção por entidade sobre a global é portanto **indistinguível de um atalho de identidade/composição do contexto**: a janela por entidade coloca a vítima (ou o atacante) inteira no contexto, e o modelo não precisa de memória de longo alcance para separá‑los. Isto não entra nas diferenças pré‑registradas; quantifica o quanto do nível por destino é explicável por identidade. Convergência rápida: melhores epochs [3, 2, 6, 4, 4, 3] (origem) vs [11, 18, 19, 3, 13, 6] (destino).

## 11. Grade de 60 s (US‑025, executada por decisão orçamentária registrada antes de ler Test)

Preparação `cicids2017-blocked-embargo-60s-v1` (mesmo padrão, segmentos de 60 s): Train 1,422,675 / Validation 260,014 / Test 278,311 alvos, 869,743 flows em 731 segmentos `gap`; reproduzida localmente com todos os hashes idênticos (identidade portátil `20532d900267…`). Experimentos `cicids-embargo-60s-L1`, `cicids-global-embargo-60s-L256`, `cicids-entity-60s-L256` (Colab T4, `code_hash 4ce99a99…`, uma abertura de Test cada, preparação única `88c484fd…`). Cobertura por destino: Train 76.5%, Validation 74.0%, Test 75.1% (209,060 de 278,311). O Test de 60 s tem composição diferente do de 300 s: 24,164 alvos `dos_fast` (vs 124), 12,881 `ddos` (vs 31 954) e 5,013 `portscan` (o objetivo de US‑025 — PortScan já tinha 9,025 alvos no Test de 300 s desta feature; a ausência era da 003).

| cicids-embargo-60s-L1 | modelo | PR‑AUC | ROC‑AUC | Recall@lim.Val | FPR@lim.Val | alvos de Test |
|---|---|---|---|---|---|---|
| | gru | 0.9723 ± 0.0020 | 0.9941 ± 0.0005 | 0.7799 ± 0.0146 | 0.0042 ± 0.0006 | 278311 |
| | gru_mc | 0.9733 ± 0.0041 | 0.9941 ± 0.0011 | 0.7938 ± 0.0068 | 0.0070 ± 0.0024 | 278311 |

| cicids-global-embargo-60s-L256 | modelo | PR‑AUC | ROC‑AUC | Recall@lim.Val | FPR@lim.Val | alvos de Test |
|---|---|---|---|---|---|---|
| | gru | 0.8816 ± 0.0174 | 0.9509 ± 0.0143 | 0.7679 ± 0.0049 | 0.0034 ± 0.0006 | 278311 |
| | gru_mc | 0.8850 ± 0.0100 | 0.9547 ± 0.0078 | 0.7679 ± 0.0015 | 0.0033 ± 0.0001 | 278311 |

| cicids-entity-60s-L256 | modelo | PR‑AUC | ROC‑AUC | Recall@lim.Val | FPR@lim.Val | alvos de Test |
|---|---|---|---|---|---|---|
| | gru | 0.8990 ± 0.0345 | 0.9421 ± 0.0397 | 0.7855 ± 0.0018 | 0.0005 ± 0.0002 | 209060 |
| | gru_mc | 0.9076 ± 0.0089 | 0.9572 ± 0.0066 | 0.7878 ± 0.0011 | 0.0015 ± 0.0005 | 209060 |

### 11.1 MC_ent − GRU_ent (60 s)

Mesmos alvos e controles.

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
|---|---|---|---|---|
| PR‑AUC | +0.0393 | +0.0052 | -0.0186 | +0.0086 ± 0.0291 |
| Recall@lim.Val | +0.0034 | +0.0024 | +0.0011 | +0.0023 ± 0.0012 |
| FPR@lim.Val | +0.0007 | +0.0009 | +0.0016 | +0.0011 ± 0.0005 |

### 11.2 GRU_ent − GRU_glob no conjunto comum (60 s)

Conjunto comum: 209,060 alvos (44,453 ataques). Train: global 177,583 janelas (class weight 3.56) vs destino 136,168 (2.50).

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
|---|---|---|---|---|
| PR‑AUC | -0.0287 | +0.0033 | +0.0033 | -0.0074 ± 0.0185 |
| Recall@lim.Val | +0.0218 | +0.0117 | +0.0179 | +0.0171 ± 0.0051 |
| FPR@lim.Val | -0.0014 | -0.0024 | -0.0023 | -0.0020 ± 0.0006 |

### 11.3 MC_glob − GRU_glob (60 s)

Construção global, história por arquivo, embargo de 60 s.

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
|---|---|---|---|---|
| PR‑AUC | +0.0261 | -0.0092 | -0.0070 | +0.0033 ± 0.0198 |
| Recall@lim.Val | +0.0055 | -0.0056 | +0.0001 | +0.0000 ± 0.0056 |
| FPR@lim.Val | +0.0005 | -0.0002 | -0.0005 | -0.0001 ± 0.0005 |

### 11.4 GRU_glob256 − GRU1 (60 s)

Mesmos 278,311 alvos.

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
|---|---|---|---|---|
| PR‑AUC | -0.1077 | -0.0882 | -0.0762 | -0.0907 ± 0.0159 |
| Recall@lim.Val | -0.0007 | -0.0141 | -0.0213 | -0.0120 ± 0.0104 |
| FPR@lim.Val | -0.0009 | -0.0008 | -0.0009 | -0.0009 ± 0.0001 |

Recall por família (limiar de Validation; média de 3 seeds) e composição do contexto no Test:

| família | alvos Test (global / entidade) | GRU_glob | MC_glob | GRU_ent | MC_ent | GRU_L1 | ataque no contexto ent. / glob. |
|---|---|---|---|---|---|---|---|
| brute_force | 1382 / 1382 | 0.819 | 0.735 | 0.994 | 0.995 | 0.619 | 0.90 / 0.11 |
| bot | 203 / 173 | 0.076 | 0.064 | 0.580 | 0.773 | 0.195 | 0.71 / 0.04 |
| dos_slow | 614 / 614 | 0.725 | 0.687 | 0.898 | 0.828 | 0.744 | 0.97 / 0.19 |
| portscan | 5013 / 5013 | 0.974 | 0.983 | 0.998 | 1.000 | 0.927 | 0.98 / 0.78 |
| ddos | 12881 / 12881 | 0.998 | 0.998 | 1.000 | 1.000 | 0.981 | 1.00 / 0.69 |
| dos_fast | 24164 / 24164 | 0.611 | 0.614 | 0.612 | 0.616 | 0.664 | 1.00 / 0.90 |
| web_attack | 224 / 224 | 0.274 | 0.353 | 0.942 | 0.988 | 0.040 | 0.77 / 0.05 |

Leitura da grade de 60 s:
- **MC nulo nas duas construções** (11.1, 11.3: dentro da dispersão, que aqui é maior — desvio de 0,02–0,03 em PR‑AUC entre seeds).
- **Construção por entidade nula em PR‑AUC no conjunto comum** (-0.0074 ± 0.0185), com +0.017 de recall e FPR menor; o ganho de +0,022 visto em 300 s não se repete. A diferença está em `dos_fast` (24,164 alvos, recall ≈ 0,61–0,67 em todas as configurações, inclusive L = 1): uma família cujo contexto por destino é ~100 % ataque (0,998) e que nem assim é resolvida — a composição homogênea do contexto não é suficiente, e a família domina o PR‑AUC do Test de 60 s.
- **O contexto de 256 na ordem global piora o Test em 60 s** (11.4: -0.091 PR‑AUC), como na 003 e ao contrário da grade de 300 s (+0,156). O sinal de contexto sob embargo, portanto, **depende da composição do Test** (famílias presentes) e não é um resultado estável desta feature; a variação entre seeds da GRU256 em 60 s (desvio 0.017) também é maior.
- Fração de contexto vinda de Test em alvos de Train por destino: 3.4% (condição (d)); intervalo p95 por destino 2220 s vs 60 s global. Sobreposição 003 → 004‑60 s: 70.6% dos alvos de Test eram Train na 003.

## 12. Conclusão consolidada (300 s + 60 s + ablação)

1. **Memory Caching: nulo em todos os desenhos** — ordem global sem embargo (003), ordem global com embargo (300 s e 60 s) e sequência por entidade (300 s e 60 s). MC − GRU em PR‑AUC: +0.0086 (ent, 60 s), −0,0012 (ent, 300 s), +0.0033 (glob, 60 s), +0,0001 (glob, 300 s), +0,005 (003). Resposta à pergunta da feature: **não** — memória de longo alcance, tal como adaptada, não ajuda mesmo quando a sequência tem estrutura por entidade.
2. **Sequência por entidade**: +0,022 PR‑AUC em 300 s, -0.007 em 60 s no conjunto comum; recall consistentemente maior e FPR menor nas duas grades; o nível de Validation é reproduzido pelo agrupamento por origem (§10). Leitura: estado por vítima/composição de contexto, útil para um IDS, mas **não** evidência de memória de longo alcance nem resultado robusto à composição do Test.
3. **Contexto sob embargo**: +0,156 (300 s) vs −0,091 (60 s) PR‑AUC — sinal instável, dependente das famílias presentes no Test.
4. Limitações (§7) valem para as duas grades; a de 60 s soma a variância maior entre seeds. Revisão constitucional (gate 5) antes do uso no artigo.

## 13. Análise exploratória por família a partir dos logits persistidos (pós‑hoc, 2026‑09‑18)

**Status**: secundária e pós‑hoc — desenhada depois de observados §4 e §11, para responder se o
sinal aparente do MC em `bot` (e `web_attack` em 60 s) existe no *ranking* ou é artefato do
limiar de Validation. Nenhum checkpoint foi reavaliado; os rótulos de Test foram relidos sob
`require_test_opened` (finalidade `family-ranking-analysis:post-hoc-secondary`, um evento por
experimento em `test-access.jsonl`; o de `cicids-entity-L256` aparece duas vezes porque a
primeira execução do script falhou numa checagem de identidade depois de registrar o acesso).
Script `scripts/family_ranking_analysis.py`; registro completo em
`results/cicids-entity/family-ranking/analysis.{json,md}`. A identidade dos alvos é provada por
`targets_flow_ids_hash` (idêntico ao descritor de cada `predictions.npy`); `preparation_hash`
e `sequence_index_hash` não são portáteis (contêm `preparation_id`) e não foram usados.

Por família: PR‑AUC e ROC‑AUC da família **contra todos os benignos do Test**; recall no limiar
de Validation (o de §4) e recall no limiar que fixa **FPR = 1 %** nos benignos do Test (mesmo
ponto de operação para GRU e MC). MC − GRU, média ± desvio (n = 3), por seed entre parênteses.

| construção | família | n | Δ PR‑AUC vs benignos | Δ recall@lim.Val | Δ recall@FPR 1 % |
|---|---|---|---|---|---|
| ent 300 s | bot | 145 | −0.059 ± 0.055 (−0.02 −0.03 −0.12) | +0.064 ± 0.223 (+0.19 −0.19 +0.19) | **−0.122 ± 0.094** (−0.19 −0.01 −0.17) |
| ent 60 s | bot | 173 | **−0.107 ± 0.030** (−0.10 −0.08 −0.14) | +0.193 ± 0.088 (+0.17 +0.29 +0.12) | −0.021 ± 0.022 (−0.01 −0.01 −0.05) |
| ent 60 s | web_attack | 224 | **−0.066 ± 0.031** (−0.10 −0.06 −0.04) | +0.046 ± 0.013 (+0.03 +0.05 +0.05) | −0.003 ± 0.003 |
| ent 60 s | dos_slow | 614 | −0.106 ± 0.091 | −0.070 ± 0.083 | −0.074 ± 0.130 |
| ent 300 s | brute_force | 1133 | −0.342 ± 0.307 (−0.56 +0.01 −0.48) | +0.001 | +0.001 |
| ent 300 s | web_attack | 358 | −0.444 ± 0.414 (−0.71 +0.03 −0.66) | +0.003 | +0.000 |
| ent 300 s | dos_slow | 1052 | −0.168 ± 0.158 (−0.32 −0.00 −0.19) | −0.001 | −0.001 |
| glob 300 s | brute_force | 1133 | +0.093 ± 0.083 (−0.00 +0.13 +0.15) | +0.083 ± 0.296 | +0.137 ± 0.179 |
| glob 60 s | brute_force | 1382 | −0.019 ± 0.056 | −0.083 ± 0.023 | −0.032 ± 0.019 |

Bot por destino (construção por entidade; C&C = destino documentado pelo CIC, só o hash é
gravado):

| grade | subconjunto | n | GRU rec@Val | MC rec@Val | GRU rec@FPR 1 % | MC rec@FPR 1 % |
|---|---|---|---|---|---|---|
| 300 s | destino = C&C | 49 | 0.619 | 0.810 (+0.57 −0.57 +0.57) | 1.000 | 1.000 |
| 300 s | outro destino | 96 | 0.000 | 0.000 | 0.295 | 0.111 |
| 60 s | destino = C&C | 113 | 0.687 | 0.962 (+0.34 +0.35 +0.13) | 0.994 | 1.000 |
| 60 s | outro destino | 60 | 0.378 | 0.417 | 0.794 | 0.722 |

Leitura:

1. **O sinal do MC em `bot` é artefato de limiar, não de ranking.** No ponto de operação fixo
   (FPR 1 %) o MC é igual (C&C: 1.000 vs 1.000 / 0.994) ou pior (outro destino: 0.111 vs
   0.295 em 300 s; 0.722 vs 0.794 em 60 s), e o PR‑AUC de bot contra benignos é menor no MC
   nos três seeds das duas grades (−0.06 e −0.11). O ±0.57 no C&C em 300 s são 28 flows
   cruzando o limiar de Validation; em 60 s o limiar do MC ficou em 0.19–0.22 contra
   0.27–0.73 da GRU, o que produz o "+0.19" ao limiar sem mudar a ordenação. Todos os bots
   dirigidos ao C&C já são detectáveis pela GRU a FPR 1 %; os bots com outro destino
   (96/60 alvos) é que ninguém detecta bem — e o MC piora.
2. **`web_attack` em 60 s**: o mesmo padrão (+0.046 ao limiar, −0.066 de PR‑AUC, −0.003 a
   FPR 1 %).
3. **As quedas grandes de PR‑AUC por família no MC em 300 s** (brute_force −0.34, web_attack
   −0.44, dos_slow −0.17; seeds 42 e 44, ≈ 0 no 43) com ROC‑AUC inalterado (−0.003) são uma
   **cauda de benignos com score alto no MC**, não um efeito por família: benignos acima da
   mediana de score de brute_force — GRU 38/38/14 vs MC 938/43/445 por seed. É a mesma
   dispersão que aparece em §3.1 como FPR +0.0052/+0.0001/+0.0069. O recall a FPR 1 % não
   muda porque essas famílias já saturam antes desse ponto.
4. **A única melhora de ranking do MC** é brute_force na construção global de 300 s (+0.09
   PR‑AUC em 2/3 seeds; +0.14 de recall a FPR 1 %), que inverte em 60 s (−0.02 / −0.03) e é
   irrelevante na construção por entidade (GRU já em 0.93–0.99).
5. Suportes pequenos (bot 145–249, web_attack 224–358, dos_fast 124 em 300 s) e famílias
   sem detecção (dos_fast em 300 s, heartbleed, infiltration) produzem Δ grandes por
   poucos flows; nada disso é evidência.

Conclusão de §13: **não há família em que o MC ordene melhor os ataques do que a GRU de forma
consistente entre seeds e grades**; os ganhos ao limiar de Validation em bot e web_attack
desaparecem ou invertem a FPR fixo. Não se justifica um experimento novo focado nessas
famílias: o dataset tem ≈ 1 966 flows de bot e ≈ 2 180 de web_attack no total, o Test dessas
famílias já foi observado, e o sinal que motivaria a hipótese não existe no ranking. A
conclusão de §12 (MC nulo) permanece.

## 14. Errata (2026‑10‑27, revisão do gate 5)

A GPU citada no cabeçalho, em §6, §10 e §11 ("Colab T4", "Tesla T4") não confere com os
registros de ambiente. Nenhum número desta análise muda. O correto, pelos `environment.json` das
runs e pelos relatórios de avaliação:

- **Treino**:
  - na Tesla T4: `cicids-embargo-L1`, `cicids-global-embargo-L256` e duas runs de
    `cicids-entity-L256` (`gru-42` e a interrompida `mc-42`);
  - na NVIDIA L4: as outras cinco runs de `cicids-entity-L256` (inclusive a retomada `mc-42-r1`),
    a grade de 60 s e a ablação por origem.
- **Avaliação e benchmark de custo (§6)**: todas na NVIDIA L4. O custo continua comparável dentro
  de cada experimento, porque GRU e GRU+MC foram medidos na mesma GPU.

Ver `constitutional-review.md`, ponto 1.
