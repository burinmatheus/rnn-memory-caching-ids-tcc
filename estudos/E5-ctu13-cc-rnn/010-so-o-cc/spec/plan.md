# Implementation Plan: Controle de evidência esparsa no CTU‑13

**Branch**: `main` | **Date**: 2026-10-09 | **Spec**: [spec.md](spec.md)

**Note**: plano copiado à mão do template, sem `setup-plan.sh` nem o hook de contexto (FR‑1001).

## Summary

Um pacote novo, `src/ids_ctu13_sparse_experiment/`, que reaproveita sem mudança a admissão, a
partição, os rótulos e os alvos da 009 (`ids_ctu13_experiment`), o trainer da 008, as classes de
batch, o avaliador e o resumo da 009. O que é novo é a **visão esparsa** (R‑01): para cada alvo do
conjunto do gate, a janela é formada pelos L − 1 flows anteriores do histórico do host **depois
de remover os flows de classe 0 e 1** (classe 2 também, na ablação), seguidos do próprio alvo.

## Technical Context

- **Linguagem e dependências**: as da 009, sem dependência nova.
- **Dados**: o diretório admitido da 009 (identidade conferida), restaurado do Drive.
- **Execução**: Colab L4; o notebook `notebooks/ctu010/run_ctu010.ipynb` só orquestra a CLI.
- **Experimentos**: `ablation010-L{64,1024,4096}` (RNN), `ceiling010-L1` (RNN),
  `grid010-L{256,1024,4096}` (RNN, RNN+MC).

## Constitution Check

- [x] **Validade e causalidade**: a remoção só usa rótulos de Train e Validation antes do
      protocolo; a janela mantém a ordem causal e o cenário; o Test só é lido depois do protocolo
      congelado (a reutilização do Test da 009 fica declarada).
- [x] **Train-only**: o `Preprocessor` e o vocabulário são os da 009, ajustados no Train.
- [x] **Comparação justa**: o par difere só no cache; a ablação e a visão esparsa diferem só no C&C.
- [x] **Reprodutibilidade**: o hash da visão (regra, L máximo, alvos, eligibilidade) entra como
      `targets_hash` na identidade de cada run.
- [x] **Escopo**: tarefa binária; modelos RNN e RNN+MC.

## Research (R‑01 a R‑05)

- **R‑01 — Visão esparsa**: por host, o histórico da 009 filtrado para as classes {−1, 2}
  (ablação: {−1}); o alvo é anexado no fim. A janela de L é
  `sparse[k − L + 1 : k] + [alvo]`, onde `k` é o número de entradas esparsas do host antes do alvo
  no mesmo bloco. A remoção é idêntica para bots e normais.
- **R‑02 — Elegibilidade**: pelo menos 4 095 entradas de contexto (classe −1) anteriores no bloco
  (o maior L; é a contagem da ablação, que nunca excede a da visão esparsa),
  o mesmo conjunto para todo L e para as duas visões. As frações descartadas vão para o registro.
  Se a Validation ficar sem positivos ou negativos, `INSUFFICIENT_TARGETS` e o pesquisador decide.
- **R‑03 — Distância esparsa**: posições na visão esparsa entre o C&C mais recente do host (fonte
  = o host) e o alvo; cabe na janela de L quando a distância é menor que L.
- **R‑04 — Reuso**: o trainer da 008 (via o wrapper da 009) e as métricas do gate da 009 recebem o
  objeto de tensores esparso; o avaliador e o resumo da 009 são reaproveitados apontando para o
  objeto esparso e para os nomes dos experimentos da 010.
- **R‑05 — Gate**: H‑V em cada L da ablação (ROC‑AUC ≤ o de L = 1 da mesma seed + 0,05, emenda
  de 2026‑10‑09), H‑E em L = 1, H‑F e H‑G nas distâncias esparsas. A
  decisão é do pesquisador; `approved` exige as quatro.

## Desenho 2 — visão mascarada (2026‑10‑09, depois da parada do desenho 1)

- **R‑06 — Visão mascarada**: `masked` mantém todas as entradas do histórico (posições reais, janela
  da 009); as de classe fora de {−1, 2} apontam para uma linha de token (features zeradas e uma
  coluna `placeholder` = 1). `masked_ablation` usa {−1}: o C&C também vira token. O alvo entra com
  as features reais.
- **R‑07 — Alvos e distâncias**: os alvos elegíveis da 009 no conjunto do gate (a mesma
  elegibilidade nas duas visões mascaradas); a distância é a da 009, registrada em
  `view-masked.json`.
- **R‑08 — Experimentos**: `ablation010-L*` em `masked_ablation`; `ceiling010-L1` e `grid010-L*` em
  `masked` (a CLI recusa outra visão nesses nomes). `gate-evidence --cc-view view-masked.json
  --ablation-view view-masked_ablation.json`. As visões do desenho 1 (`sparse`, `ablation`)
  ficam na biblioteca só para reproduzir a parada.

## Desenho 3 — só o C&C real (2026‑10‑09, depois do vazamento do desenho 2)

- **R‑09 — Visão `cc_only`**: como R‑06, com classes reais {2}; o contexto também vira token.
  `cc_only_ablation` não tem classe real: toda entrada antes do alvo é o token.
- **R‑10 — Raiz própria**: `results/ctu010/design3/` e `checkpoints/ctu010/design3/`; o desenho 2
  fica em `results/ctu010/`, e sua evidência é selada lá (`gate-evidence --cc-view
  view-masked.json --ablation-view view-masked_ablation.json`), só como registro.
- **R‑11 — Experimentos**: `ablation010-L*` em `cc_only_ablation`; `ceiling010-L1` e `grid010-L*` em
  `cc_only`.
