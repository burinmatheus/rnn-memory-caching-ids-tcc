# Grade de referência CICIDS2017 — análise (feature 003, T226–T229)

**Preparação**: `data/processed/cicids2017-blocked-v1` (split `blocked_temporal_segments_v1`,
300 s, padrão `[train ×5, validation, test]`; identidade reproduzida em
`results/validation/cicids2017-blocked-reconstruction.json`).
**Perfis**: `configs/final/reference-L1.json`, `reference-L16.json`, `reference.json`.
**Commits dos treinos**: `f49af36` (L = 1), `8e99586` (L = 16; GRU seed 42 em `1a0d83e`) e
`6047265` (L = 256, árvore limpa). L = 1 e L = 16 compartilham `code_hash`
`3d61b1f3…`; L = 256 tem `c6114ea7…` porque `27c3c36` alterou apenas a persistência de
registros (`records.py`, tolerância ao Drive), sem tocar modelos, dados ou protocolo. O mesmo
`lock_hash` (`3bf222ca…`) vale para os três. **Seeds**: 42, 43, 44.

| Experimento | L | Segmento | Device | Estado em 2026-09-15 |
| --- | ---: | ---: | --- | --- |
| `cicids-reference-L1` | 1 | 64 (N = 1) | cpu (MacBook) | concluído: 6 treinos, freeze, uma avaliação de Test, comparação |
| `cicids-reference-L16` | 16 | 4 | cpu (MacBook) | concluído: 6 treinos, freeze, uma avaliação de Test, comparação |
| `cicids-reference-L256` | 256 | 64 | cuda (Colab, Tesla T4) | concluído: 6 treinos, freeze, uma avaliação de Test, comparação; 3059 eventos publicados no MLflow local |

Este documento é atualizado a cada experimento concluído. Nada abaixo usa o Test para
decidir nada: seleção e limiares vieram de Validation e foram congelados antes do freeze.

## 1. Partições efetivas (composição do Test observada apenas após a avaliação autorizada)

| Partição | Flows | Positivos | Janelas L = 1 |
| --- | ---: | ---: | ---: |
| Train | 2.015.657 | 379.559 (18,8%) | 251.958 (stride 8) |
| Validation | 417.188 | 90.882 (21,8%) | 417.188 |
| Test | 397.898 | 87.205 (21,9%) | 397.898 |

Suporte por família no Test (janelas alvo), do diagnóstico da avaliação:

| Família | Test | Validation | Train |
| --- | ---: | ---: | ---: |
| dos | 51.363 | 62.405 | 138.893 |
| ddos | 33.541 | 23.865 | 70.621 |
| brute_force | 1.799 | 1.897 | 10.139 |
| bot | 284 | 352 | 1.330 |
| web_attack | 213 | 295 | 1.672 |
| infiltration | 5 | 7 | 24 |
| heartbleed | 0 | 1 | 10 |
| portscan | **0** | 2.060 | 156.870 |

**Limitação encontrada.** O PortScan não aparece no Test e quase não aparece em Validation.
Sua rajada concentra dezenas de milhares de flows em poucos minutos (o maior grupo de
simultaneidade do dataset tem 46.216 flows em um minuto), e esses minutos caíram em
segmentos de Train do padrão de 5 minutos. O split por blocos garante presença nas três
partições para rajadas mais longas que um período do padrão (35 min), não para rajadas de
minutos. Recall de PortScan é portanto **indisponível** nesta grade. Qualquer nova
segmentação (por exemplo 60 s) é um **novo experimento**, com preparação e pré‑registro
próprios, porque este Test já foi aberto (constituição I e MR‑012).

## 2. L = 1 — controle sem contexto (`cicids-reference-L1`)

Com L = 1 o MC tem uma única memória e reduz‑se à baseline; as diferenças abaixo medem
apenas ruído numérico de trajetórias de treino, não o mecanismo. Seed 44 produziu
resultados idênticos a quatro casas nos dois modelos.

| Modelo | Seed | Melhor epoch | PR‑AUC Val | Limiar Val | PR‑AUC Test | ROC‑AUC Test | Recall (limiar Val) | FPR (limiar Val) | Recall (0,5) | FPR (0,5) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GRU | 42 | 15 | 0,9910 | 0,636 | 0,9734 | 0,9910 | 0,8414 | 0,0141 | 0,9392 | 0,0257 |
| GRU | 43 | 22 | 0,9901 | 0,873 | 0,9758 | 0,9921 | 0,8108 | 0,0039 | 0,8334 | 0,0132 |
| GRU | 44 | 5 | 0,9857 | 0,973 | 0,9649 | 0,9876 | 0,7569 | 0,0041 | 0,9171 | 0,0316 |
| GRU + MC | 42 | 18 | 0,9913 | 0,398 | 0,9703 | 0,9898 | 0,8421 | 0,0178 | 0,8193 | 0,0089 |
| GRU + MC | 43 | 18 | 0,9904 | 0,846 | 0,9841 | 0,9950 | 0,8109 | 0,0043 | 0,8784 | 0,0115 |
| GRU + MC | 44 | 5 | 0,9857 | 0,973 | 0,9649 | 0,9876 | 0,7569 | 0,0041 | 0,9171 | 0,0316 |

Agregados (média ± desvio amostral, n = 3):

| Métrica no Test | GRU | GRU + MC | MC − GRU |
| --- | ---: | ---: | ---: |
| PR‑AUC | 0,9713 ± 0,0057 | 0,9731 ± 0,0099 | +0,0017 ± 0,0059 |
| ROC‑AUC | 0,9902 ± 0,0023 | 0,9908 ± 0,0038 | +0,0006 ± 0,0021 |
| Recall no limiar de Validation | 0,8031 ± 0,0428 | 0,8033 ± 0,0431 | +0,0003 ± 0,0004 |
| FPR no limiar de Validation | 0,0074 ± 0,0059 | 0,0088 ± 0,0079 | +0,0014 ± 0,0020 |

Recall por família no Test, no limiar de Validation (média das três seeds):

| Família | GRU | GRU + MC |
| --- | ---: | ---: |
| ddos | 0,984 | 0,985 |
| brute_force | 0,750 | 0,750 |
| dos | 0,693 | 0,693 |
| bot | 0,202 | 0,194 |
| web_attack | 0,052 | 0,160 |
| infiltration | 0,000 | 0,067 |

FPR por arquivo de captura (GRU, seed 42, limiar de Validation): entre 0,6% e 1,2% em
todos os dias, exceto terça‑feira com 3,0%.

**Leitura.** Sem contexto, um flow isolado já separa DDoS quase perfeitamente e brute force
razoavelmente, mas deixa DoS em 0,69, Bot em 0,20 e ataques web abaixo de 0,16. Esses são
os alvos onde contexto poderia contribuir; a comparação pré‑registrada GRU256 − GRU1 está
na seção 4. A dispersão entre seeds (recall ± 0,04) é da
mesma ordem das diferenças que se espera medir; três seeds bastam para descrever, não para
inferir significância.

**Custo.** Throughput médio de três passes, cpu: GRU 132–145 mil sequências/s; GRU + MC
121–131 mil. Parâmetros: GRU 76.801; GRU + MC 89.409 (F = 69, H = 128, G = 64; gate v2).
Percentis de latência indisponíveis por poucos batches medidos.

## 3. L = 16 — contexto curto (`cicids-reference-L16`, segmento 4, N = 4)

Run ids `cicids-reference-L16-{gru,mc}-{42,43,44}` (uma tentativa `final-gru-42` falhou na
criação do diretório de checkpoints por colidir com o id do L1 e permanece registrada como
`failed`; o freeze considera apenas runs `selected`).

| Modelo | Seed | Melhor epoch | PR‑AUC Val | Limiar Val | PR‑AUC Test | ROC‑AUC Test | Recall (limiar Val) | FPR (limiar Val) | Recall (0,5) | FPR (0,5) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GRU | 42 | 6 | 0,9955 | 0,782 | 0,9556 | 0,9790 | 0,8546 | 0,0038 | 0,8662 | 0,0076 |
| GRU | 43 | 8 | 0,9957 | 0,713 | 0,9543 | 0,9782 | 0,8497 | 0,0034 | 0,8567 | 0,0052 |
| GRU | 44 | 8 | 0,9956 | 0,741 | 0,9498 | 0,9758 | 0,8463 | 0,0035 | 0,8572 | 0,0059 |
| GRU + MC | 42 | 4 | 0,9931 | 0,834 | 0,9360 | 0,9654 | 0,8460 | 0,0039 | 0,8603 | 0,0088 |
| GRU + MC | 43 | 9 | 0,9946 | 0,875 | 0,9739 | 0,9906 | 0,8625 | 0,0037 | 0,8771 | 0,0106 |
| GRU + MC | 44 | 9 | 0,9942 | 0,889 | 0,9756 | 0,9910 | 0,8624 | 0,0032 | 0,8833 | 0,0077 |

Agregados (média ± desvio amostral, n = 3):

| Métrica no Test | GRU | GRU + MC | MC − GRU |
| --- | ---: | ---: | ---: |
| PR‑AUC | 0,9532 ± 0,0030 | 0,9618 ± 0,0224 | +0,0086 ± 0,0246 |
| ROC‑AUC | 0,9777 ± 0,0017 | 0,9823 ± 0,0147 | +0,0046 ± 0,0159 |
| Recall no limiar de Validation | 0,8502 ± 0,0042 | 0,8570 ± 0,0095 | +0,0068 ± 0,0134 |
| FPR no limiar de Validation | 0,0036 ± 0,0002 | 0,0036 ± 0,0004 | +0,0000 ± 0,0003 |

Recall por família no Test, no limiar de Validation (média ± desvio das três seeds):

| Família | GRU | GRU + MC |
| --- | ---: | ---: |
| ddos | 0,999 ± 0,002 | 0,998 ± 0,001 |
| dos | 0,768 ± 0,006 | 0,782 ± 0,013 |
| brute_force | 0,652 ± 0,004 | 0,606 ± 0,106 |
| web_attack | 0,085 ± 0,049 | 0,051 ± 0,019 |
| bot | 0,047 ± 0,017 | 0,023 ± 0,025 |
| infiltration | 0,000 | 0,000 |

**Leitura.** A diferença MC − GRU em L = 16 fica dentro da dispersão entre seeds em todas as
métricas; a seed 42 do MC (PR‑AUC 0,936) puxa a média e o desvio. Não há evidência de
efeito do mecanismo neste comprimento. **Custo**: GRU 28,9–32,1 mil sequências/s; GRU + MC
24,5–28,7 mil (−5% a −19%); parâmetros 76.801 versus 89.409.

## 4. L = 256 — protocolo de referência (`cicids-reference-L256`, segmento 64, N = 4)

Executado no Colab (Tesla T4, CUDA 13.0, torch 2.13.0+cu130) pelo notebook
`run_cicids2017_reference.ipynb` no commit `6047265`, com `tracking.mode = deferred` e
publicação posterior no MLflow local (3059/3059 eventos). Run ids
`cicids-reference-L256-{gru,mc}-{42,43,44}`; protocolo
`protocol-20260915T144109783044Z…`, uma avaliação de Test
(`evaluation-20260915T144114114637Z…`), comparação `comparison-b6b425b3…`.

**Preparação.** Feita no disco do runtime (`preparation_id ba651400…`). A `preparation_hash`
(`fbb3f027…`) difere da local (`ec4763f6…`) porque inclui o cabeçalho do SQLite, que
grava a versão da biblioteca; o notebook confere a identidade portátil das partições e o
`preprocessing_hash` contra `results/validation/cicids2017-blocked-reconstruction.json` e
interrompe a execução se divergirem — os treinos só existem porque a conferência passou,
mas a saída da célula não foi persistida. O que está gravado em
`results/notebook-runtime/colab-cicids-reference/` é o perfil efetivo do runtime e a
auditoria temporal do Colab (`verified`, 2.830.743 flows, `inventory_hash` e
`evidence_hash` idênticos aos da identidade portátil local).
Corroboração local: as sequências registradas nos runs coincidem com `windows_reference_L256`
do mesmo arquivo — Train 249.695 janelas (stride 8, 72 blocos), Validation 399.593 (69
blocos), mesmo perfil de disponibilidade (máx. 420, p95 60, 65% dentro de um grupo de
minuto). Test em L = 256: 380.705 janelas, 86.496 positivas (22,7%); menos que os 397.898
flows porque cada janela exige 256 flows anteriores no mesmo bloco.

| Modelo | Seed | Melhor epoch | PR‑AUC Val | Limiar Val | PR‑AUC Test | ROC‑AUC Test | Recall (limiar Val) | FPR (limiar Val) | Recall (0,5) | FPR (0,5) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GRU | 42 | 7 | 0,9977 | 0,702 | 0,9485 | 0,9690 | 0,8816 | 0,0049 | 0,8853 | 0,0072 |
| GRU | 43 | 7 | 0,9970 | 0,719 | 0,9319 | 0,9464 | 0,8801 | 0,0055 | 0,8829 | 0,0077 |
| GRU | 44 | 5 | 0,9966 | 0,920 | 0,9313 | 0,9567 | 0,8470 | 0,0037 | 0,8647 | 0,0131 |
| GRU + MC | 42 | 4 | 0,9960 | 0,765 | 0,9389 | 0,9615 | 0,8648 | 0,0054 | 0,8785 | 0,0092 |
| GRU + MC | 43 | 13 | 0,9962 | 0,601 | 0,9452 | 0,9679 | 0,8842 | 0,0059 | 0,8855 | 0,0066 |
| GRU + MC | 44 | 8 | 0,9959 | 0,900 | 0,9429 | 0,9663 | 0,8743 | 0,0039 | 0,8834 | 0,0087 |

Agregados (média ± desvio amostral, n = 3):

| Métrica no Test | GRU | GRU + MC | MC − GRU |
| --- | ---: | ---: | ---: |
| PR‑AUC | 0,9372 ± 0,0097 | 0,9423 ± 0,0032 | +0,0051 ± 0,0127 |
| ROC‑AUC | 0,9574 ± 0,0113 | 0,9652 ± 0,0033 | +0,0079 ± 0,0146 |
| Recall no limiar de Validation | 0,8696 ± 0,0196 | 0,8744 ± 0,0097 | +0,0049 ± 0,0221 |
| FPR no limiar de Validation | 0,0047 ± 0,0009 | 0,0051 ± 0,0010 | +0,0004 ± 0,0002 |

Recall por família no Test, no limiar de Validation (média ± desvio das três seeds):

| Família | GRU | GRU + MC |
| --- | ---: | ---: |
| ddos | 0,999 ± 0,000 | 0,999 ± 0,000 |
| brute_force | 0,853 ± 0,082 | 0,839 ± 0,024 |
| dos | 0,791 ± 0,030 | 0,800 ± 0,016 |
| web_attack | 0,261 ± 0,027 | 0,216 ± 0,175 |
| bot | 0,175 ± 0,025 | 0,163 ± 0,067 |
| infiltration | 0,000 | 0,000 |

### 4.1 Diferença pré‑registrada de contexto: GRU256 − GRU1

| Métrica no Test | GRU L = 1 | GRU L = 256 | GRU256 − GRU1 |
| --- | ---: | ---: | ---: |
| PR‑AUC | 0,9713 ± 0,0057 | 0,9372 ± 0,0097 | −0,034 |
| ROC‑AUC | 0,9902 ± 0,0023 | 0,9574 ± 0,0113 | −0,033 |
| Recall no limiar de Validation | 0,8031 ± 0,0428 | 0,8696 ± 0,0196 | +0,066 |
| FPR no limiar de Validation | 0,0074 ± 0,0059 | 0,0047 ± 0,0009 | −0,003 |
| Recall ddos | 0,984 | 0,999 | +0,015 |
| Recall dos | 0,693 | 0,791 | +0,098 |
| Recall brute_force | 0,750 | 0,853 | +0,103 |
| Recall web_attack | 0,052 | 0,261 | +0,209 |
| Recall bot | 0,202 | 0,175 | −0,027 |
| Recall infiltration | 0,000 | 0,000 | 0,000 |

O contexto de 256 flows repete, amplificado, o padrão visto em L = 16 (seção 5): melhora o
ponto de operação escolhido em Validation (recall +0,066, FPR −0,003, com DoS, brute force
e ataques web acima de L = 1 e de L = 16) e piora a ordenação global do Test (PR‑AUC −0,034,
ROC‑AUC −0,033), enquanto a Validation prefere cada vez mais o contexto (PR‑AUC 0,9910 →
0,9956 → 0,9971 em L = 1, 16, 256). A separação Validation/Test cresce com L; é a leitura
de sobreajuste às vizinhanças temporais adjacentes (MR‑202) já apontada na seção 5. Ao
contrário de L = 16, em L = 256 as famílias raras brute force e web attack ganham com o
contexto; bot continua abaixo de L = 1 e infiltration segue em zero (5 janelas no Test).

### 4.2 Diferença pré‑registrada de mecanismo: MC256 − GRU256

| Seed | PR‑AUC | ROC‑AUC | Recall (limiar Val) | FPR (limiar Val) |
| ---: | ---: | ---: | ---: | ---: |
| 42 | −0,0095 | −0,0075 | −0,0168 | +0,0005 |
| 43 | +0,0133 | +0,0215 | +0,0042 | +0,0004 |
| 44 | +0,0115 | +0,0096 | +0,0273 | +0,0002 |
| média ± desvio | +0,0051 ± 0,0127 | +0,0079 ± 0,0146 | +0,0049 ± 0,0221 | +0,0004 ± 0,0002 |

O sinal muda com a seed: o MC perde na 42 e ganha nas 43 e 44. A média fica dentro da
dispersão em PR‑AUC, ROC‑AUC e recall; só o FPR no limiar de Validation tem diferença
consistente, e é um aumento de 0,04 ponto percentual. O que o MC muda de forma estável é a
**dispersão**: desvio entre seeds de 0,0032 contra 0,0097 em PR‑AUC e 0,0097 contra 0,0196
em recall, com as três seeds do MC entre 0,939 e 0,945 de PR‑AUC enquanto a GRU vai de
0,931 a 0,949. Com n = 3 e sem protocolo estatístico prévio
(`significance_reason: no_prior_statistical_protocol`), isso descreve e não infere. Não há
evidência de que o mecanismo melhore a detecção no protocolo de referência; há indício de
que reduz a variabilidade entre seeds, a testar com mais seeds em experimento próprio.

### 4.3 Inspeção do gate (MC seed 42, Validation, 512 janelas)

`inspect --split validation --limit 512` sobre o checkpoint selecionado
(`epoch-000004-best.pt`, sha256 `6a77d7e0…`, conferido contra o `run.json`), executado
localmente em cpu com `--checkpoint-path` (cópia do Drive) e `--preparation-path
data/processed/cicids2017-blocked-v1`: a preparação local tem `preparation_id` próprio, mas
o comando só a aceitou depois de provar que é a mesma partição do run — mesmos nomes de
features, mesmo `flow_ids_hash`, mesmos blocos e mesmas 399.593 janelas do
`sequence-validation.json` gravado no Colab. Saída em
`data/processed/cicids-reference-L256-inspection-mc-42/inspection.json` (git‑ignorado).

| Segmento (flows) | 0–63 | 64–127 | 128–191 | 192–255 (mais recente) |
| --- | ---: | ---: | ---: | ---: |
| Peso médio do gate | 0,130 | 0,133 | 0,131 | **0,606** |
| Desvio entre janelas | 0,218 | 0,204 | 0,199 | 0,328 |
| Janelas em que é o maior peso | 68 | 62 | 50 | 332 |

`uniform_weight = 0,25`. O gate v2 não é uniforme nem degenerado: em média põe 61% no
segmento mais recente e reparte o resto quase igualmente entre os três anteriores, mas
em 180 das 512 janelas (35%) o maior peso vai a um segmento antigo, e os pesos variam de
0 a 1 em todos os segmentos. Ressalva: a regra pré‑registrada (primeiros IDs na ordem de
publicação, sem seleção pós‑hoc) fez as 512 janelas caírem todas no primeiro bloco de
Validation (segunda‑feira, tráfego benigno; todos os logits negativos). A inspeção
descreve o comportamento do gate em tráfego normal; o comportamento durante ataques
exigiria um `--limit` que alcance blocos posteriores, o que é outra inspeção, declarada
como tal.

**Custo** (Test, batch 128, cuda, mesmo ambiente; `cost.comparable = true`): throughput
GRU 12,0 mil sequências/s nas três seeds; GRU + MC 10,7–11,4 mil (−6% a −11%). Latência
de forward por batch, p50/p95/p99: GRU 3,5/4,1–4,3/4,7–5,1 ms; GRU + MC 4,4–4,7/5,4–5,8/
6,1–6,7 ms. Parâmetros como nas seções 2 e 3 (76.801 versus 89.409; F = 69, H = 128,
G = 64, gate v2).

## 5. Contexto: L = 16 versus L = 1 (GRU)

| Métrica no Test | GRU L = 1 | GRU L = 16 | L16 − L1 |
| --- | ---: | ---: | ---: |
| PR‑AUC | 0,9713 ± 0,0057 | 0,9532 ± 0,0030 | −0,018 |
| ROC‑AUC | 0,9902 ± 0,0023 | 0,9777 ± 0,0017 | −0,013 |
| Recall no limiar de Validation | 0,8031 ± 0,0428 | 0,8502 ± 0,0042 | +0,047 |
| FPR no limiar de Validation | 0,0074 ± 0,0059 | 0,0036 ± 0,0002 | −0,004 |
| Recall dos (família) | 0,693 | 0,768 | +0,075 |
| Recall brute_force | 0,750 | 0,652 | −0,098 |
| Recall bot | 0,202 | 0,047 | −0,155 |

O contexto de 16 flows melhora o ponto de operação escolhido em Validation (mais recall,
menos FPR, sobretudo em DoS) e piora a ordenação global do Test (PR‑AUC e ROC‑AUC) e as
famílias raras (brute force, bot, web). A Validation, ao contrário, preferiu L = 16 em
PR‑AUC (0,9955 contra 0,9910). Ou seja: com contexto o modelo se ajusta melhor à
distribuição de Validation e generaliza pior para os segmentos de Test, um sinal de
sobreajuste às vizinhanças temporais que a adjacência de segmentos permite (MR‑202). A
diferença pré‑registrada GRU256 − GRU1 (seção 4.1) confirma e amplia esse padrão.

## 6. Limitações permanentes

- Causalidade na resolução do minuto (ADR‑006, emenda 1.1); 65% das janelas de Train e 69%
  das de Validation em L = 256 ficam dentro de um único grupo de minuto.
- Segmentos adjacentes de partições diferentes (MR‑202); as comparações L16 versus L1 e
  L256 versus L1 sugerem que o contexto explora essa adjacência via Validation, e o efeito
  cresce com L.
- PortScan ausente do Test (seção 1).
- Custo medido como recomputação por janela, sem streaming (MR‑205).
