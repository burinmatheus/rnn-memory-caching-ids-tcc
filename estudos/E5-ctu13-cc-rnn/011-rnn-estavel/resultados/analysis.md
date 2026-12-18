# Análise da feature 011 — controle de estabilidade de otimização no CTU‑13

**Status**: T1120. O pré‑registro (T1117) foi escrito e commitado (`242ff72`) antes de qualquer
treino. A grade rodou na L4 em 2026‑10‑15, e os registros selados foram importados para
`results/ctu011/` (`ctu011-export.tar.xz`, sha256 `898b5651…`). São 79 registros com selo íntegro
e 18 ponteiros conferidos, e cada experimento abriu o Test uma única vez, sem acesso anterior.
Nenhuma regra mudou depois dos números. O que está marcado como **observação** em §6 foi visto
depois dos números e não altera o resultado de §4.

## §1 Identidade

- **Admissão da 009, reutilizada**: admission `ac911aa2…`, partition `6a320205…`, labels
  `58ed095d…`, preprocessor `908350c7…`.
- **Visão `cc_only` da 010 (desenho 3)**: o arquivo `view-cc_only.json` tem sha256 `8f4bcbc5…`, e
  a view `024b6b88…` é o `targets_hash` de toda run da 011.
- **Registros da 010 fixados (R‑03)**: a decisão do gate `b5b3852d…` (aprovada) e o resumo
  `61f6df15…` (L\*_MC = 4 096, L\*_RNN nulo).
- **Commit da grade**: `242ff72`, com `code_hash` `a948b22a…`, lock `3bf222ca…` (o mesmo da 010) e
  NVIDIA L4 em todas as runs. Smoke: cota superior de 3,2 h. Resumo: `29bf3323…`.

## §2 Receitas (spec, Clarifications 2026‑10‑15)

| Receita | Taxa de aprendizado | Resto do treino |
| --- | --- | --- |
| RNN da 010 (referência) | 1e‑3 | AdamW, clip de norma 1, 30 epochs, 256 batches de 128 por epoch |
| `lr3e-4` | 3e‑4 | idem |
| `lr1e-4` | 1e‑4 | idem |

A arquitetura (hidden 128, 1 camada, dropout 0,1), a visão, os alvos, as seeds e a seleção são
os da 010. Os perfis diferem do `grid010-L<L>` só nos campos de R‑02, e isso é conferido por teste
e na carga de cada perfil.

## §3 Grade por receita (Validation, conjunto do gate)

"Aprende" significa PR‑AUC de Validation no conjunto do gate ≥ 0,99 em ≥ 2 de 3 seeds. Uma seed
que falhou não aprende, como na 010.

Para cada receita, a tabela terá:
- por L e seed: a PR‑AUC de Validation, se aprende, a epoch em que aprendeu, o estado e o motivo
  de falha;
- por run: a maior queda de PR‑AUC entre epochs consecutivas (`max_epoch_drop`);
- por receita: L\*, o número de falhas, as falhas `non_finite` e a validade.

PR‑AUC de Validation no conjunto do gate, seeds 42 / 43 / 44. Valores em **negrito** aprendem
(≥ 0,99). Nenhuma run falhou nas duas receitas.

| L | RNN da 010 (1e‑3) | `lr3e-4` | `lr1e-4` | RNN+MC da 010 (1e‑3) |
| --- | --- | --- | --- | --- |
| 256 | 0,9665 / 0,9845 / 0,9522 | 0,9889 / 0,9892 / 0,9887 | 0,9888 / **0,9993** / 0,9883 | **0,9994** / **0,9980** / 0,9887 |
| 1 024 | 0,9826 / **0,9993** / falhou | 0,9765 / **0,9944** / 0,9893 | **0,9900** / **0,9945** / 0,9892 | **0,9944** / **0,9984** / **0,9951** |
| 4 096 | falhou / **0,99996** / 0,9839 | **1,0000** / **0,9998** / **0,9965** | **0,9945** / **0,9992** / **0,9974** | **0,99987** / **0,99985** / **0,99986** |

Seeds que aprendem, por L (256 / 1 024 / 4 096):
- RNN da 010: 0 / 1 / 1, L\* nulo;
- `lr3e-4`: 0 / 1 / 3, **L\* = 4 096**;
- `lr1e-4`: 1 / 2 / 3, **L\* = 4 096**; em L = 1 024, a seed 42 fica em 0,99004, logo acima do
  critério;
- RNN+MC da 010: 2 / 3 / 3, L\* = 4 096.

Em L = 4 096, a epoch em que a run aprende é 21 / 20 / 4 com `lr3e-4` e 9 / 10 / 9 com `lr1e-4`.
Na RNN+MC da 010, é 8 / 3 / 2.

**Falhas e quedas entre epochs** (`max_epoch_drop`, o maior valor por receita):
- RNN da 010: 2 falhas `non_finite` em 9 runs, queda de até 0,186;
- `lr3e-4`: 0 falhas em 9, queda de até 0,169;
- `lr1e-4`: 0 falhas em 9, queda de até 0,177;
- RNN+MC da 010: 0 falhas, queda de até 0,104.

As duas receitas são **válidas**: não têm nenhuma falha `non_finite` e aprendem em pelo menos um
L.

Para comparar, os números da RNN da 010 (lr 1e‑3) são:
- 2 falhas `non_finite` em 9 runs;
- L\* nulo;
- quedas de até 0,115 entre epochs (0,9993 → 0,8843 na seed 43, L = 1 024).

## §4 Resultado (regra pré‑registrada)

L\*_RNNest é o maior L\* entre as receitas **válidas**. Uma receita é válida quando não tem
nenhuma falha `non_finite` nas 9 runs e aprende em pelo menos um L.

| Resultado | Condição | Leitura |
| --- | --- | --- |
| H‑S | L\*_RNNest = 4 096 (= L\*_MC) | a vantagem da 010 era estabilidade de otimização |
| intermediário | L\*_RNNest = 1 024 | a estabilidade explica parte do efeito, e o alcance da memória o resto |
| H‑R | L\*_RNNest = 256 | a vantagem da 010 era alcance da memória |
| inconclusivo | nenhuma receita válida | a receita não serve de controle |

Não se escolhe a receita depois dos números: a regra usa as duas.

**Resultado**: **H‑S**. L\*_RNNest = 4 096 nas duas receitas válidas, igual a L\*_MC
(summary `29bf3323…`).

## §5 Test por seed contra a 010

Para cada receita e cada L, a tabela terá a PR‑AUC de Test da RNN estabilizada e as diferenças
pareadas `rnn_mc(010) − estabilizada` e `estabilizada − rnn(010)` (`comparison-011.json`). Uma
seed que falhou em qualquer um dos lados fica sem diferença. O Test não decide hipótese.

PR‑AUC de Test, seeds 42 / 43 / 44, e as diferenças `rnn_mc(010) − estabilizada`. Um traço (—)
indica que a seed falhou na RNN da 010, sem par para `estabilizada − rnn(010)`.

| L | `lr3e-4` | MC(010) − `lr3e-4` | `lr1e-4` | MC(010) − `lr1e-4` |
| --- | --- | --- | --- | --- |
| 256 | 0,601 / 0,608 / 0,594 | +0,373 / +0,290 / +0,181 | 0,597 / 0,975 / 0,590 | +0,378 / −0,077 / +0,185 |
| 1 024 | 0,582 / 0,950 / 0,622 | +0,088 / −0,001 / +0,164 | 0,667 / 0,952 / 0,616 | +0,003 / −0,003 / +0,169 |
| 4 096 | 0,998 / 0,993 / 0,820 | −0,001 / −0,008 / +0,177 | 0,949 / 0,994 / 0,984 | +0,048 / −0,009 / +0,013 |

Contra a RNN da 010 (`estabilizada − rnn(010)`):
- em L = 4 096, a única seed pareada com ganho grande é a 44: +0,202 com `lr3e-4` e +0,367 com
  `lr1e-4`. A seed 43 empata (−0,004 e −0,003);
- em L = 256, com `lr1e-4`, a diferença é +0,022 / +0,152 / +0,039.

O Test não decide hipótese.

## §6 Leitura

**Leitura (regra pré‑registrada)**: o resultado é H‑S. Com uma taxa de aprendizado menor, a RNN
sem cache não falhou nenhuma vez e aprendeu em L = 4 096 nas 3 seeds das duas receitas, o mesmo
L\* da RNN+MC. Pela regra, a vantagem da RNN+MC na 010 ("o cache estende L\*") se explica pela
otimização da RNN de comparação. Neste desenho, o cache não estende a distância aprendida por uma
RNN bem treinada.

**O que mudou com a taxa menor**: as falhas `non_finite` sumiram e a RNN passou a aprender em
L = 4 096. As oscilações entre epochs **não** diminuíram: as quedas chegam a 0,17–0,18, contra
0,19 na 010. "Estabilidade" aqui significa ausência de divergência numérica, e não menos
oscilação.

**Observações (vistas depois dos números; não mudam o resultado)**:
1. **O L\* esconde um padrão que não é monotônico.** A RNN estabilizada aprende melhor em L longo
   do que em L curto: 0 e 1 seeds em L = 256, 3 e 3 seeds em L = 4 096. Uma explicação provável
   está nas distâncias da visão da 010. Em Train, só 24 % dos positivos têm o C&C a até 256
   posições, contra 93 % a até 4 096. Com janelas curtas, a maior parte dos exemplos de treino
   não contém a única pista. O limite em L curto é a evidência na janela, e não a memória.
2. **Em L = 256 a RNN+MC ainda aprende onde a RNN estabilizada não aprende.** Na Validation, a MC
   aprende em 2 seeds, contra 0 (`lr3e-4`) e 1 (`lr1e-4`). Contra `lr3e-4`, a MC é melhor no Test
   nas 3 seeds (+0,18 a +0,37), o que satisfaria a regra de evidência positiva da 007 nesse L.
   Contra `lr1e-4`, não satisfaz: a seed 43 da RNN chega a 0,975 no Test e supera a MC. Isso não é
   o critério desta feature (que é o L\*) e fica como pista: em L = 256 o cache pode estar ajudando
   por outro caminho que não o alcance, já que o C&C está fora da janela na maioria dos exemplos
   de Train.
3. **A comparação usa receitas diferentes** (limitação 3): a MC foi treinada com 1e‑3, e não se
   sabe como ela se comportaria com 3e‑4 ou 1e‑4.

O que cada resultado implicaria para a conclusão da 010 (o texto pré‑registrado):
- **H‑S**: a conclusão da 010 ("o cache estende L\* com o C&C real") passa a ser atribuída à
  estabilidade. Neste desenho, o cache não estende a distância aprendida por uma RNN bem
  treinada.
- **Intermediário**: o cache ainda estende L\* de 1 024 para 4 096, mas a diferença em L = 256 e
  L = 1 024 vinha da otimização.
- **H‑R**: a ressalva 8 da 010 fica respondida. A vantagem da RNN+MC não se explica por
  estabilidade.
- **Inconclusivo**: a ressalva 8 continua aberta.

## §7 Limitações

1. As da 010:
   - a janela é construída (só o C&C e o alvo são reais);
   - a Validation tem 4 hosts normais;
   - o Test já foi lido pela 009 e pela 010;
   - os desenhos 2 e 3 da 010 foram escolhidos depois de ver resultados de Validation.
2. (a) As receitas foram escolhidas depois de ver a instabilidade da RNN na 010.
3. (b) A RNN+MC não é retreinada. O par da comparação tem receitas diferentes (MC com 1e‑3,
   RNN com 3e‑4 ou 1e‑4).
4. Só duas taxas de aprendizado foram testadas. Um resultado H‑R vale para essas duas receitas,
   não para toda receita possível.
