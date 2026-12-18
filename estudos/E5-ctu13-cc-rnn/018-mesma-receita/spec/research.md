# Research — Feature 018

Nenhum ponto ficou como NEEDS CLARIFICATION: as três decisões do pesquisador estão na spec
(Clarifications 2026‑10‑26). Os itens abaixo fixam como o código as cumpre.

## R‑01 — Nomes, visão e raiz

- **Decisão**: os experimentos se chamam `rec018-<receita>-L<L>`, com a receita em
  {`lr3e-4`, `lr1e-4`} e L em {256, 1 024, 4 096}. Todos rodam na visão `cc_only`, e a CLI recusa
  outra. A raiz é `results/ctu018/` no repositório e `MyDrive/ids-experiment/results/ctu018/` no
  Drive. Os checkpoints ficam em `checkpoints/ctu018/`.
- **Por quê**: o mesmo formato da 011, com um prefixo próprio, para não misturar registros.
- **Alternativas**: reutilizar `stab011-*` foi descartado: seriam dois modelos sob um nome que a
  011 reserva para a RNN.

## R‑02 — Perfis e a classe de perfil `["rnn_mc"]`

- **Decisão**: cada perfil é uma cópia do `grid010-L<L>` com estas mudanças, e só estas:
  - `models: ["rnn_mc"]`;
  - `training.learning_rate` com 3e‑4 ou 1e‑4;
  - `runtime` apontando para a raiz da 018.

  Os campos do cache (`segment_size` 64, `gate_size` 64, `rnn_mc_state_key_gate_v2`) e
  `gate.decision_sha256` (a decisão da 010) ficam iguais aos do `grid010`. Um teste confere duas
  coisas: fora desses campos, o perfil é igual ao `grid010-L<L>`; e, comparado com o
  `stab011-<receita>-L<L>` da 011, só difere em `models`, nos três campos do cache e em
  `gate.decision_sha256`.

  A classe de perfil da 018 herda a da 010. Um perfil `["rnn_mc"]` é validado como o par
  `["rnn", "rnn_mc"]` da 010, o que exige os campos do cache e a decisão; qualquer outro conjunto
  de modelos segue a validação da 010. Como `is_grid` é falso para um só modelo, o trainer da 009
  não procura `gate-decision.json` na raiz da 018; a 018 exige a decisão da 010 pelos seus pins
  (R‑03).
- **Por quê**: o validador da 009 só conhece `["gru"]`, `["gru", "gru_mc"]` e `["rnn", "rnn_mc"]`,
  e o da 010 acrescenta `["rnn"]`. O `effective` da 009 já mantém os campos do cache para
  `rnn_mc`, e o despachante da 007 constrói a RNN+MC da 006, a mesma da 010. O backbone inicial
  por seed é o mesmo da RNN da 011, porque a fábrica da 006 constrói a RNN com a seed e copia o
  backbone para a RNN+MC.
- **Alternativas**: treinar o par `["rnn", "rnn_mc"]` e descartar a RNN foi descartado: gastaria
  9 runs a mais e criaria uma segunda RNN com a mesma receita da 011.

## R‑03 — Referências seladas da 010 e da 011

- **Decisão**:
  - a 010 é conferida pelo `require_reference` da 011, com os pins da 011 (decisão `b5b3852d…`,
    visão `8f4bcbc5…`, `view_hash` `024b6b88…`, resumo `61f6df15…`);
  - a 011 é conferida por `reference.py` da 018, com dois pins em `config.py`: o sha256 do
    `summary.json` da 011 (`b4516f48…`) e o seu `record_hash` (`29bf3323…`). Além disso, o resumo
    da 011 deve citar o resumo fixado da 010, e cada `stab011-<receita>-L<L>/experiment.json`
    deve ter selo íntegro, `models == ["rnn"]`, a taxa da receita, as seeds 42–44 e o
    `targets_hash` igual ao `view_hash` fixado.

  Antes de `train`, `freeze`, `compare` e `summary`, as duas conferências rodam.
- **Por quê**: a regra da 018 lê da 011 o "aprende" por seed, o L\* e a PR‑AUC de Test por seed.
  Esses números já estão no resumo selado da 011, montado dos registros dela.
- **Alternativas**: reabrir as avaliações da 011 foi descartado: o resumo selado é a fonte
  registrada, e a 018 não relê o Test da 011.

## R‑04 — `freeze` de um só modelo

- **Decisão**: `experiments/protocol.py` repete o `freeze_experiment` da 011 com três diferenças:
  - exige `models == ["rnn_mc"]` e o nome `rec018-*`;
  - confere a 010 e a 011 (R‑03);
  - grava `reference_010` e `reference_011` no protocolo.

  O formato do `frozen-protocol.json` é o da 009, e o avaliador da 009 lê esse protocolo sem
  mudança.
- **Por quê**: o `freeze` da 011 recusa outro modelo que não a RNN, e o código existente não pode
  mudar.

## R‑05 — `gate-metrics` e `evaluate` com a classe de perfil da 018

- **Decisão**: `experiments/stages.py` repete as duas funções do `stages.py` da 010, trocando a
  classe de perfil dos módulos da 009 (`gate.ProfileConfig` e `evaluator.ProfileConfig`) pela da
  018 durante cada chamada. O resto (tensores `cc_only`, avaliador, métricas) é o da 010.
- **Por quê**: os módulos da 009 reconstroem o perfil a partir do `experiment.json`, e a classe da
  010 recusa `["rnn_mc"]`. A 010 já usa a mesma troca temporária.

## R‑06 — Comparação por seed

- **Decisão**: `compare` lê a avaliação da 018 e grava, por seed:
  - a PR‑AUC e a ROC‑AUC de Test da RNN+MC(r);
  - a PR‑AUC de Test da RNN(r) da 011 (do resumo selado) e `mc_minus_rnn011`;
  - a PR‑AUC de Test da RNN+MC da 010 (da comparação selada `grid010-L<L>`) e
    `mc_minus_mc010`, só descritiva.

  Uma diferença é `null` quando qualquer lado falhou ou falta. O Test da 010 e o da 011 não são
  reabertos.

## R‑07 — Resumo e regra

- **Decisão**: `summary` monta, por receita:
  - a tabela de "aprende" da RNN+MC com o `_table` da 009 e o padrão de nome da 018, mais o estado,
    o motivo de falha e a maior queda entre epochs (as funções do resumo da 011);
  - L\*_MC(r) pelo `_l_star` da 009, e L\*_RNN(r) do resumo da 011;
  - por L, E(r, L) = a MC aprende (≥ 2 de 3 seeds), a RNN não aprende, e `mc_minus_rnn011 > 0` nas
    três seeds (nenhum `null`).

  Depois aplica a regra da spec:
  - `improves`: E(r, 256) nas duas receitas;
  - `worsens`: L\*_MC(r) < L\*_RNN(r) nas duas receitas (L\* nulo é menor que qualquer L);
  - `no_improvement`: nenhuma E(r, L) e L\*_MC(r) = L\*_RNN(r) nas duas receitas;
  - `mixed`: qualquer outro caso, inclusive `improves` e `worsens` ao mesmo tempo.

  Um resumo `final` exige os seis experimentos avaliados e comparados.
- **Por quê**: é a regra da spec, sem parâmetro livre (FR‑1809).

## R‑08 — Smoke de orçamento

- **Decisão**: como na 011, um run `development` por L da grade (256, 1 024 e 4 096), de 2 epochs
  com 32 batches, seed 42, receita `lr1e-4`, em `notebook-runtime/`. As taxas medidas dão a
  estimativa das 18 runs, em `results/ctu018/budget.json`. Acima de 6 h, a grade para e o
  pesquisador decide.

## R‑09 — Análise pré‑registrada

- **Decisão**: `results/ctu018/analysis.md` é escrita antes da grade, com as seções e as regras,
  sem números.
- **Por quê**: segue o precedente da 007 à 017.
