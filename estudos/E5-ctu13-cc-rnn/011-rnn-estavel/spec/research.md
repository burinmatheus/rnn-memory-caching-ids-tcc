# Research — Feature 011

Nenhum ponto ficou como NEEDS CLARIFICATION: as três decisões do pesquisador estão na spec
(Clarifications 2026‑10‑15). Os itens abaixo fixam como o código as cumpre.

## R‑01 — Nomes, visão e raiz

- **Decisão**: os experimentos se chamam `stab011-<receita>-L<L>`, com a receita em
  {`lr3e-4`, `lr1e-4`} e L em {256, 1 024, 4 096}. Todos rodam na visão `cc_only`, e a CLI recusa
  outra. A raiz é `results/ctu011/` no repositório e `MyDrive/ids-experiment/results/ctu011/` no
  Drive. Os checkpoints ficam em `checkpoints/ctu011/`.
- **Por quê**: o `check_view` da 010 só conhece os prefixos da 010. A 011 tem o seu, no mesmo
  formato.
- **Alternativas**: reutilizar os nomes `grid010-*` foi descartado, porque misturaria os
  registros das duas features.

## R‑02 — Perfis

- **Decisão**: cada perfil é uma cópia do `grid010-L<L>` com estas mudanças, e só estas:
  - `models: ["rnn"]`;
  - `model.segment_size`, `model.gate_size` e `model.mc_architecture_version` como `null` (a RNN
    sem cache, como no `ceiling010`);
  - `training.learning_rate` com 3e‑4 ou 1e‑4;
  - `gate.decision_sha256: null`, porque o validador da 009 exige `null` num perfil de um só
    modelo;
  - `runtime` apontando para a raiz da 011.

  Um teste confere que, fora desses campos, o perfil é igual ao `grid010-L<L>`.
- **Por quê**: o `ProfileConfig` da 010 já aceita `["rnn"]` (valida como o perfil de um só
  modelo). Assim, a RNN da 011 é construída pelo mesmo despachante que construiu a RNN da 010.
- **Alternativas**: um validador próprio da 011 foi descartado, porque duplicaria regras.

## R‑03 — Referência da 010 e pin da decisão

- **Decisão**: `config.py` fixa os pins da 010:
  - o sha256 de `gate-decision.json` (`b5b3852d…`);
  - o sha256 de `view-cc_only.json` (`8f4bcbc5…`);
  - o `record_hash` de `summary.json` (`61f6df15…`).

  Antes de `train`, `freeze` e `compare`, `reference.py` exige três coisas:
  - a decisão aprovada, conferida com o `require_gate_approved` da 008;
  - a visão reconstruída com o `view_hash` igual ao do registro da 010 (`024b6b88…`);
  - o resumo da 010 com selo íntegro.
- **Por quê**: o trainer da 009 só exige a decisão em perfis de par. A 011 é condicionada ao gate
  aprovado da 010, e por isso o exige explicitamente.
- **Alternativas**: copiar `gate-decision.json` para a raiz da 011 foi descartado, porque criaria
  um segundo arquivo de decisão sem decisão nova.

## R‑04 — `freeze` de um só modelo

- **Decisão**: `experiments/protocol.py` repete o `freeze_experiment` da 009 com quatro
  diferenças:
  - exige `models == ["rnn"]`;
  - exige o nome `stab011-*`;
  - lê a decisão da 010 (R‑03);
  - grava `reference_010` no protocolo, com os pins.

  O formato do `frozen-protocol.json` é o mesmo. Assim, o avaliador da 009, que não depende do
  número de modelos, lê esse protocolo sem mudança, pelo `evaluate_experiment` da 010.
- **Por quê**: o `freeze` da 009 recusa experimentos que não sejam pares, e o código existente
  não pode mudar.
- **Alternativas**: chamar o `freeze` da 009 trocando atributos do módulo foi descartado, porque
  a checagem fica no corpo da função e não num atributo.

## R‑05 — Comparação com a 010

- **Decisão**: `compare` lê a avaliação da 011 e a comparação selada da 010 do mesmo L. Para cada
  seed, grava a PR‑AUC de Test da RNN estabilizada e as diferenças `rnn_mc(010) − rnn(011)` e
  `rnn(011) − rnn(010)`. Uma seed sem par fica `null`. A comparação não abre o Test da 010:
  lê só os registros.
- **Por quê**: a spec quer o Test reportado por seed, sem decidir hipótese.

## R‑06 — Resumo e hipóteses

- **Decisão**: `summary` monta a tabela de "aprende" com o `_table` da 009, passando o padrão de
  nome da 011. Por receita, registra:
  - o L\*;
  - as falhas e o motivo de cada uma;
  - a validade (nenhuma falha `non_finite` nas 9 runs e pelo menos um L aprendido);
  - a maior queda de PR‑AUC de Validation entre epochs consecutivas, por run.

  Depois registra L\*_RNNest (o maior L\* entre as receitas válidas) e o resultado:
  - `H-S`: L\*_RNNest = 4 096;
  - `H-R`: L\*_RNNest < 4 096 e não intermediário;
  - `intermediate`: L\*_RNNest = 1 024;
  - `inconclusive`: nenhuma receita válida.

  Usa os L\* da MC e da RNN da 010, lidos do resumo da 010.
- **Por quê**: é a regra da spec, sem escolher receita depois dos números.

## R‑07 — Smoke de orçamento

- **Decisão**: um run `development` por L da grade (256, 1 024 e 4 096), de 2 epochs com 32
  batches, seed 42, com a receita `lr1e-4`, em `notebook-runtime/`. O perfil é versionado em
  `configs/ctu011/development/stab011-smoke.json`. As taxas medidas dão a estimativa das 18 runs,
  em `results/ctu011/budget.json`. Se a estimativa passar de 6 h, a grade para e o pesquisador
  decide.
- **Por quê**: a taxa de aprendizado não muda o custo por batch, mas o custo muda com L. Medir
  só L = 4 096 e usar essa taxa para todos os L daria uma cota superior de cerca de 6,5 h, acima
  do limite; o smoke da 010 não mediu L = 256.

## R‑08 — Análise pré‑registrada

- **Decisão**: `results/ctu011/analysis.md` é escrita antes da grade, com as seções e as regras,
  sem números.
- **Por quê**: segue o precedente da 007 à 010.
