# Análise da feature 018 — controle de receita da RNN+MC no CTU‑13

**Status**: pré‑registro (T1818), escrito em 2026‑10‑26 antes de qualquer treino da 018.
**Preenchida em 2026‑10‑27 (T1823)**, depois da grade, só a partir dos registros importados em
`results/ctu018/` (`ctu018-export.tar.xz`, sha256 `a3391736…`). Nenhuma regra mudou. As
observações feitas depois dos números estão marcadas como tais e não mudam o resultado.

## §1 Identidade

- **Admissão da 009, reutilizada**: admission `ac911aa2…`, partition `6a320205…`, labels
  `58ed095d…`, preprocessor `908350c7…`.
- **Visão `cc_only` da 010 (desenho 3)**: o arquivo `view-cc_only.json` tem sha256 `8f4bcbc5…`, e
  a view `024b6b88…` é o `targets_hash` de toda run da 018.
- **Registros da 010 fixados**: a decisão do gate `b5b3852d…` (aprovada) e o resumo `61f6df15…`.
- **Registros da 011 fixados (R‑03)**: o resumo `29bf3323…` (arquivo `b4516f48…`; L\*_RNN = 4 096
  nas duas receitas) e os seis experimentos `stab011-<receita>-L<L>`.
- **Commit da grade, `code_hash` e lock**: as 18 runs no commit `a8afc2d` (`dirty: false`),
  `code_hash` `9665ad51…`, lock `3bf222ca…` (o mesmo da 010 e da 011). NVIDIA L4, CUDA 13.0, torch
  `2.13.0+cu130`, o mesmo ambiente da 011. Rodada em 2026‑10‑27, das 14:40 (criação da primeira run) às 17:57 UTC (resumo).
- **Importação**: 73 registros com selo íntegro, 6 protocolos, 18 ponteiros de métricas, 105
  artefatos de run e 18 `predictions.npy` conferidos contra os seus descritores; nenhuma
  divergência. O resumo refeito localmente a partir dos registros importados é idêntico ao do
  Colab, exceto `created_at` e o selo (record `377f5041…`).

## §2 Receitas e o par (spec, Clarifications 2026‑10‑26)

| Modelo | Taxa de aprendizado | Origem |
| --- | --- | --- |
| RNN+MC, `lr3e-4` | 3e‑4 | 018 |
| RNN+MC, `lr1e-4` | 1e‑4 | 018 |
| RNN, `lr3e-4` e `lr1e-4` | 3e‑4 e 1e‑4 | 011, selada |
| RNN+MC da 010 (só descritiva) | 1e‑3 | 010, selada |

Todos usam AdamW, clip de norma 1, 30 epochs e 256 batches de 128 por epoch. A arquitetura da
RNN+MC (hidden 128, 1 camada, dropout 0,1, segmento 64, gate 64, `rnn_mc_state_key_gate_v2`), a
visão, os alvos, as seeds e a seleção são os da 010. Os perfis diferem do `grid010-L<L>` só em
`models` e na taxa, e do `stab011-<receita>-L<L>` só no modelo e nos campos do cache. Isso é
conferido por teste e na carga de cada perfil. Por seed, a RNN+MC parte do mesmo backbone inicial
da RNN da 011.

## §3 Grade por receita (Validation, conjunto do gate)

"Aprende" significa PR‑AUC de Validation no conjunto do gate ≥ 0,99; um modelo aprende num L com
≥ 2 de 3 seeds. Uma seed que falhou não aprende, como na 010 e na 011.

PR‑AUC de Validation no conjunto do gate, seeds 42 / 43 / 44; em **negrito**, as que aprendem. A
epoch de aprendizado é a primeira com PR‑AUC de Validation (amostra de seleção) ≥ 0,99; "—" é
"nunca".

**`lr3e-4`**

| L | RNN+MC (018) | epoch de aprendizado | maior queda | RNN (011) | epoch de aprendizado (011) |
| --- | --- | --- | --- | --- | --- |
| 256 | **0,9946** / **0,9993** / **0,9945** | 6 / 1 / 7 | 0,094 / 0,198 / 0,162 | 0,9889 / 0,9892 / 0,9887 | — / — / — |
| 1 024 | **0,9949** / **0,9968** / **0,9993** | 10 / 18 / 2 | 0,087 / 0,073 / 0,096 | 0,9765 / **0,9944** / 0,9893 | — / 9 / — |
| 4 096 | **0,9999** / **0,9998** / **1,0000** | 1 / 1 / 10 | 0,017 / 0,044 / 0,025 | **1,0000** / **0,9998** / **0,9965** | 21 / 20 / 4 |

**`lr1e-4`**

| L | RNN+MC (018) | epoch de aprendizado | maior queda | RNN (011) | epoch de aprendizado (011) |
| --- | --- | --- | --- | --- | --- |
| 256 | **0,9993** / **0,9993** / **0,9993** | 4 / 2 / 2 | 0,178 / 0,005 / 0,164 | 0,9888 / **0,9993** / 0,9883 | — / 3 / — |
| 1 024 | **0,9998** / **1,0000** / **1,0000** | 1 / 1 / 1 | 0,119 / 0,100 / 0,090 | **0,9900** / **0,9945** / 0,9892 | 26 / 3 / — |
| 4 096 | **1,0000** / **1,0000** / **1,0000** | 1 / 1 / 1 | 0,035 / 0,044 / 0,029 | **0,9945** / **0,9992** / **0,9974** | 9 / 10 / 9 |

Por receita:

| Receita | L\*_MC | L\*_RNN (011) | Falhas da RNN+MC | `non_finite` |
| --- | --- | --- | --- | --- |
| `lr3e-4` | 4 096 | 4 096 | 0 em 9 | 0 |
| `lr1e-4` | 4 096 | 4 096 | 0 em 9 | 0 |

Para comparar, os números já selados são:
- RNN da 011 em L = 256: aprende em 0 de 3 (`lr3e-4`) e 1 de 3 (`lr1e-4`); L\* = 4 096 nas duas;
  nenhuma falha; quedas de até 0,169 (`lr3e-4`) e 0,177 (`lr1e-4`);
- RNN+MC da 010 (lr 1e‑3) em L = 256: aprende em 2 de 3; L\* = 4 096; nenhuma falha.

## §4 Evidência positiva por receita e L

E(r, L) vale quando a RNN+MC(r) aprende em L, a RNN(r) da 011 não aprende em L e a PR‑AUC de Test
da RNN+MC(r) é estritamente maior que a da RNN(r) nas três seeds, pareadas por seed. Uma seed sem
par não cumpre a condição.

| Receita | L | MC aprende | RNN aprende | Test maior nas 3 seeds | E(r, L) |
| --- | --- | --- | --- | --- | --- |
| `lr3e-4` | 256 | sim (3/3) | não (0/3) | sim | **sim** |
| `lr3e-4` | 1 024 | sim (3/3) | não (1/3) | não (seed 43: −0,090) | não |
| `lr3e-4` | 4 096 | sim (3/3) | sim (3/3) | sim | não |
| `lr1e-4` | 256 | sim (3/3) | não (1/3) | não (seed 43: −0,013) | **não** |
| `lr1e-4` | 1 024 | sim (3/3) | sim (2/3) | sim | não |
| `lr1e-4` | 4 096 | sim (3/3) | sim (3/3) | sim | não |

## §5 Resultado (regra pré‑registrada)

| Desfecho | Condição | Leitura |
| --- | --- | --- |
| melhora (`improves`) | E(r, 256) nas duas receitas | com a mesma receita, o cache faz a RNN aprender em L = 256 e melhora o Test |
| não melhora (`no_improvement`) | nenhuma E(r, L) e L\*_MC(r) = L\*_RNN(r) nas duas receitas | com a mesma receita, o cache não muda o que a RNN aprende |
| piora (`worsens`) | L\*_MC(r) < L\*_RNN(r) nas duas receitas | com as receitas estáveis da RNN, o cache atrapalha a otimização |
| misto (`mixed`) | qualquer outro caso, inclusive melhora e piora juntas | o efeito depende da receita ou do L |

Não se escolhe a receita depois dos números: a regra usa as duas.

**Resultado**: **misto** (summary `377f5041…`; `conditions`: as três falsas).
- **Melhora** não vale: E(`lr3e-4`, 256) vale, mas E(`lr1e-4`, 256) não. Em `lr1e-4`, a RNN+MC
  aprende em L = 256 nas 3 seeds e a RNN em 1, mas no Test a seed 43 da RNN (0,975) fica acima da
  RNN+MC (0,962).
- **Não melhora** não vale: E(`lr3e-4`, 256) vale.
- **Piora** não vale: L\*_MC = L\*_RNN = 4 096 nas duas receitas.

## §6 Test por seed

PR‑AUC de Test, seeds 42 / 43 / 44 (`comparison-018.json`). `MC − RNN` é a diferença da regra;
`MC − MC010` é só descritiva.

| Receita | L | RNN+MC (018) | RNN (011) | MC − RNN | RNN+MC da 010 | MC − MC010 |
| --- | --- | --- | --- | --- | --- | --- |
| `lr3e-4` | 256 | 0,664 / 0,972 / 0,660 | 0,601 / 0,608 / 0,594 | +0,063 / +0,364 / +0,066 | 0,974 / 0,898 / 0,775 | −0,310 / +0,075 / −0,115 |
| `lr3e-4` | 1 024 | 0,686 / 0,860 / 0,979 | 0,582 / 0,950 / 0,622 | +0,104 / −0,090 / +0,358 | 0,670 / 0,949 / 0,785 | +0,016 / −0,089 / +0,194 |
| `lr3e-4` | 4 096 | 0,998 / 0,995 / 1,000 | 0,998 / 0,993 / 0,820 | +0,0001 / +0,002 / +0,180 | 0,997 / 0,984 / 0,997 | +0,001 / +0,010 / +0,003 |
| `lr1e-4` | 256 | 0,973 / 0,962 / 0,968 | 0,597 / 0,975 / 0,590 | +0,376 / −0,013 / +0,378 | 0,974 / 0,898 / 0,775 | −0,001 / +0,064 / +0,193 |
| `lr1e-4` | 1 024 | 0,993 / 0,993 / 0,995 | 0,667 / 0,952 / 0,616 | +0,327 / +0,041 / +0,379 | 0,670 / 0,949 / 0,785 | +0,323 / +0,044 / +0,210 |
| `lr1e-4` | 4 096 | 1,000 / 1,000 / 0,999 | 0,949 / 0,994 / 0,984 | +0,051 / +0,006 / +0,015 | 0,997 / 0,984 / 0,997 | +0,003 / +0,016 / +0,002 |

Fora da condição E(r, L), o Test não decide. Precision, Recall, F1, FPR, matriz e as métricas por
cenário estão no relatório de cada run (`evaluations/*/metrics.json`).

## §7 Leitura

**Leitura (regra pré‑registrada)**: misto. O efeito depende da receita; nenhuma conclusão geral
sobre o cache. Com `lr3e-4`, o cache faz a RNN aprender em L = 256 e melhora o Test nas 3 seeds;
com `lr1e-4`, faz a RNN aprender em L = 256, mas não melhora o Test em todas as seeds.

**Observações (vistas depois dos números; não mudam o resultado)**:
1. **Em L = 256 a RNN+MC aprende onde a RNN quase não aprende.** Somando as duas receitas, a
   RNN+MC aprende em 6 de 6 seeds e a RNN em 1 de 6. Em Validation a diferença é pequena e cruza o
   limiar de 0,99: a RNN fica em 0,9883–0,9892 nas seeds que não aprendem, e a RNN+MC em
   0,9945–0,9993.
2. **No Test, a RNN+MC fica igual ou acima da RNN em 16 dos 18 pares.** As duas exceções são a
   seed 43 (`lr1e-4`, L = 256: −0,013; `lr3e-4`, L = 1 024: −0,090), e nos dois casos é uma seed
   em que a RNN da 011 aprendeu. Onde a RNN não aprende, a RNN+MC fica de +0,06 a +0,38 acima.
3. **O cache acelera o aprendizado com a mesma receita.** Com `lr1e-4`, a RNN+MC aprende na epoch 1
   em L = 1 024 e 4 096 nas 6 seeds; a RNN da 011 levou 26 / 3 / — e 9 / 10 / 9. Com `lr3e-4` em
   L = 4 096: 1 / 1 / 10 contra 21 / 20 / 4. É o mesmo padrão da 013 com a GRU.
4. **O cache não reduz a oscilação entre epochs.** As maiores quedas da RNN+MC (0,198 com
   `lr3e-4` e 0,178 com `lr1e-4`) são da ordem das da RNN da 011 (0,169 e 0,177).
5. **A taxa menor melhora a RNN+MC.** Contra a RNN+MC da 010 (lr 1e‑3), a de `lr1e-4` fica acima
   no Test em 8 dos 9 pares, e a de `lr3e-4` em 6 de 9. Com `lr1e-4`, a PR‑AUC de Test da RNN+MC
   fica entre 0,962 e 1,000 nas 9 runs, a configuração mais estável do desenho 3 (visão `cc_only`, 010, 011 e 018).
6. **O alcance não muda.** L\*_MC = L\*_RNN = 4 096 nas duas receitas; a 018 confirma a 011 nesse
   ponto. O que a 018 acrescenta é a parte de L = 256: com a mesma receita, a vantagem da RNN+MC
   em L curto não desaparece, ao contrário do que a frase "a vantagem vinha da otimização" sugeria.
   Ela também não fica forte o bastante para cumprir a regra nas duas receitas.
7. **Origem da vantagem**: a 012 a localizou nos alvos com o C&C dentro da janela, com o gate lendo
   o último segmento; a 018 não separa memória de atalho de gradiente no treino (limitação 4).

O texto pré‑registrado de cada desfecho:
- **Melhora**: com a mesma receita, o cache faz a RNN aprender em L = 256 onde ela não aprende e
  melhora o Test. A vantagem da 010 em L = 256 é do cache, não da receita. A síntese passa a ter um
  resultado positivo do cache sob comparação justa, ainda numa janela construída e sem separar
  memória de atalho de gradiente.
- **Não melhora**: com a mesma receita, o cache não muda o que a RNN aprende. A vantagem da 010 em
  L = 256 dependia da receita com lr 1e‑3.
- **Piora**: com as receitas estáveis da RNN, o cache atrapalha a otimização da RNN.
- **Misto**: o efeito depende da receita ou do L; nenhuma conclusão geral sobre o cache.

## §8 Custo

Benchmark do avaliador no Test (batch 128, `forward_batch`, 3 passadas), média das 6 runs de cada
L. A RNN da 011 rodou no mesmo ambiente (L4, CUDA 13.0, torch `2.13.0+cu130`), em outra sessão do
Colab; a comparação é indicativa.

| L | Throughput RNN+MC (janelas/s) | Throughput RNN (011) | Δ | Latência p50 RNN+MC / RNN (ms por batch) |
| --- | --- | --- | --- | --- |
| 256 | 59 115 | 78 005 | −24 % | 1,66 / 1,13 |
| 1 024 | 22 138 | 24 522 | −10 % | 4,68 / 4,12 |
| 4 096 | 5 978 | 6 153 | −3 % | 17,92 / 17,31 |

- **Parâmetros** (58 features de entrada): RNN 24 449; RNN+MC 36 353 (+48,7 %).
- **Horas de L4**: estimativa de 4,6 h (`budget.json`); da criação da primeira run ao resumo, 3,3 h.

## §9 Limitações

1. As da 010 e da 011:
   - a janela é construída (só o C&C e o alvo são reais);
   - a Validation tem 4 hosts normais;
   - o Test já foi lido pela 009, pela 010 e pela 011, e a 018 o leu de novo, uma vez por
     experimento;
   - os desenhos 2 e 3 da 010 e as receitas da 011 foram escolhidos depois de ver resultados de
     Validation;
   - só duas taxas de aprendizado foram testadas.
2. (a) O desenho da 018 foi motivado pelos resultados da 011 e da 012.
3. (b) Com 3 seeds, o critério "≥ 2 de 3" e a condição "nas 3 seeds" mudam com uma seed.
   **Observado**: o desfecho foi decidido por uma seed (a 43 de `lr1e-4` em L = 256, −0,013 no
   Test).
4. (c) A 018 não separa memória de atalho de gradiente no treino: a ablação ficou de fora por ser
   outra variante de Memory Caching (princípio XIV). A ablação "RNN com a cabeça do MC e um único
   segmento" não existe, porque com um segmento a RNN+MC calcula a mesma função da RNN.
5. A RNN da 011 e a RNN+MC da 018 rodam em sessões diferentes do Colab. O código de treino, a
   visão e as seeds são os mesmos, mas o `code_hash` difere (o pacote da 018 é novo); a 011 não é
   retreinada.
6. **Observado**: "aprende" em 0,99 é um limiar duro; em L = 256 as diferenças de Validation entre
   os dois modelos são de 0,005 a 0,011.

## §10 Detecção e falsos positivos no ponto de operação (descritivo, depois dos números)

Acrescentada em 2026‑10‑27, a pedido do pesquisador, depois do aceite do gate 5. Não faz parte da
regra (que usa a PR‑AUC) e não muda o desfecho. Fonte: `metrics_at_validation_threshold` e
`metrics` (limiar 0,5) do relatório de Test de cada run da 018 e da 011, e os `predictions.npy`.

O Test tem 79 612 janelas: 37 569 de bot (fora do C&C) e 42 043 normais. O ponto de operação é o
limiar escolhido na Validation de cada run e congelado no protocolo antes do Test.

Média das 3 seeds, no limiar de Validation:

| Receita | L | Recall RNN+MC | Recall RNN | FPR RNN+MC | FPR RNN | FP RNN+MC / RNN | Precision RNN+MC / RNN | F1 RNN+MC / RNN |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `lr3e-4` | 256 | 0,533 | 0,982 | 0,01 % | 63,3 % | 6 / 26 606 | 1,000 / 0,581 | 0,657 / 0,730 |
| `lr3e-4` | 1 024 | 0,671 | 0,951 | 0,04 % | 43,8 % | 16 / 18 406 | 0,999 / 0,715 | 0,780 / 0,795 |
| `lr3e-4` | 4 096 | 0,996 | 0,865 | 0,15 % | 0,03 % | 61 / 12 | 0,998 / 1,000 | 0,997 / 0,917 |
| `lr1e-4` | 256 | 0,912 | 0,961 | 0,05 % | 42,5 % | 23 / 17 866 | 0,999 / 0,717 | 0,954 / 0,804 |
| `lr1e-4` | 1 024 | 0,981 | 0,745 | 0,02 % | 21,1 % | 8 / 8 889 | 1,000 / 0,860 | 0,990 / 0,734 |
| `lr1e-4` | 4 096 | 0,929 | 0,945 | 0,00 % | 0,23 % | 0 / 96 | 1,000 / 0,997 | 0,960 / 0,970 |

Por run:
- **Falsos positivos**: a RNN+MC tem FPR ≤ 0,44 % nos 18 runs (no máximo 184 FP, em `lr3e-4`,
  L = 4 096, seed 43). A RNN da 011 marca de 63 % a 68 % das janelas normais em 8 dos 18 runs, todos
  em L = 256 e 1 024: `lr3e-4` L = 256 (seeds 42, 43, 44) e L = 1 024 (42, 44); `lr1e-4` L = 256 (42,
  44) e L = 1 024 (44).
- **Detecção**: em L curto, a RNN detecta mais (0,95–0,98) nos runs em que alarma a maioria das
  normais. A RNN+MC com `lr1e-4` em L = 256 detecta 0,903–0,919 com FPR ≤ 0,12 %. A RNN+MC com
  `lr3e-4` em L = 256 detecta só 0,340 e 0,336 nas seeds 42 e 44 (0,923 na 43).

**Por que o FPR salta (verificado nos `predictions.npy`)**: em cada run, blocos grandes de janelas
recebem praticamente a mesma pontuação, um logit perto de 0 (probabilidade logo acima de 0,5). Por
exemplo:
- `rec018-lr1e-4-L256` seed 42: cerca de 10 mil janelas com logit 0,0347;
- `stab011-lr1e-4-L256` seed 42: cerca de 7,5 mil com logit 0,0136;
- `rec018-lr1e-4-L4096` seed 43: cerca de 16 mil com logit 0,2713.

Quando o limiar cai logo acima ou logo abaixo desse valor, dezenas de milhares de janelas normais
mudam de lado de uma vez. Por isso o FPR fica perto de 0 ou perto de 63 %, e o mesmo número de FP
(26 455; por cenário, 3 117 / 8 913 / 14 425) aparece em runs diferentes dos dois modelos no
limiar 0,5. Parte da vantagem da RNN+MC em falsos positivos é o seu limiar de Validation ter caído
acima desse bloco.

**Limiar 0,5**: os dois modelos estão mal calibrados nele. Por exemplo, `rec018-lr1e-4-L4096` seed
43 tem PR‑AUC de Test 1,000 e marca as 42 043 normais em 0,5 (FPR 100 %); no limiar de Validation,
FPR 0 e recall 0,792.

**Leitura**: no ponto de operação escolhido na Validation, a RNN+MC quase não gera falsos alarmes,
e a RNN gera muitos em L curto. A detecção correta não favorece claramente nenhum dos dois. Como as
métricas com limiar dependem de onde o limiar cai em relação aos blocos de pontuação, elas não
sustentam uma afirmação de melhora; a comparação confiável é a PR‑AUC (§4–§6).
