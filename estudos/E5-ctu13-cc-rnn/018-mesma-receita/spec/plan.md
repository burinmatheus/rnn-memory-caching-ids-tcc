# Implementation Plan: Controle de receita da RNN+MC no CTU‑13

**Branch**: `main` | **Date**: 2026-10-26 | **Spec**: [spec.md](spec.md)

**Note**: plano copiado à mão do template, sem `setup-plan.sh` nem o hook de contexto (FR‑1801).
O `.specify/feature.json` e o `CLAUDE.md` não mudam.

## Summary

A 018 cria um pacote novo, `src/ids_ctu13_mc_recipe_experiment/`. Ele treina a RNN+MC da 010 com
as duas receitas da 011 (`lr3e-4` e `lr1e-4`) na visão `cc_only`. Depois congela, avalia o Test uma
vez por experimento, compara por seed com a RNN selada da 011 da mesma receita e aplica a regra
pré‑registrada (melhora, não melhora, piora ou misto).

O pacote reaproveita da 010, sem mudança, o treino, as métricas do gate, o objeto de tensores
`cc_only` e o avaliador; da 011, os pins da 010, a leitura selada da 010 e o resumo por run
(estado, motivo de falha e maior queda entre epochs).

Quatro peças são novas:
- uma classe de perfil que aceita a RNN+MC sozinha (`["rnn_mc"]`), validada como o par da 010;
- o `freeze` de um só modelo, com a RNN+MC e os pins da 010 e da 011 no protocolo;
- a comparação por seed com a RNN da 011;
- o resumo com a regra da spec.

## Technical Context

- **Linguagem e dependências**: as da 010 e da 011 (Python 3.12, PyTorch, `uv.lock`), sem
  dependência nova.
- **Dados**: o diretório admitido da 009, restaurado do Drive, e a visão `cc_only` da 010,
  conferida pelos pins da 010.
- **Registros de referência**: `results/ctu010/design3/` e `results/ctu011/` (no repositório e no
  Drive), lidos só pelos selos.
- **Execução**: Colab L4. O notebook `notebooks/ctu018/run_ctu018.ipynb` só orquestra a CLI.
- **Experimentos**: `rec018-lr3e-4-L{256,1024,4096}` e `rec018-lr1e-4-L{256,1024,4096}`, cada um
  com a RNN+MC e as seeds 42–44. São 18 runs.
- **Custo**: cerca de 3,5 h na L4 (spec, Assumptions). Um smoke curto confirma as taxas antes da
  grade; acima de 6 h a grade para e o pesquisador decide.
- **Testes**: `tests/ctu018/`, com a fixture da 009, em CPU.

## Constitution Check

- [x] **I / XVIII. Rigor e conclusão compatível**: a regra está pré‑registrada na spec. Os quatro
      desfechos, inclusive "piora" e "não melhora", são resultados válidos.
- [x] **II. Leakage**: a visão é a da 010, causal. O Test é lido só depois do `freeze`, uma vez por
      experimento. A reutilização do Test da 009, da 010 e da 011 fica declarada.
- [x] **III. Comparação justa**: a RNN+MC(r) e a RNN(r) da 011 têm a mesma receita, a mesma visão,
      as mesmas seeds e o mesmo backbone inicial por seed; a única diferença é o cache (R‑02). É o
      experimento secundário mecanístico do princípio III, condições (a)–(e).
- [x] **IV. Memory Caching**: a RNN+MC é a da 010, sem nenhuma mudança (`rnn_mc_state_key_gate_v2`,
      segmento 64, gate 64).
- [x] **V / XIII. Reprodutibilidade e checkpoints**: os registros selados, o `code_hash`, o lock e
      a retomada do trainer da 008.
- [x] **VI / XVI. Desenvolvimento ≠ resultado**: o smoke é `development` e fica em
      `notebook-runtime/`.
- [x] **VIII. Proveniência**: a identidade da admissão, da visão e dos registros da 010 e da 011 é
      conferida antes de qualquer treino ou comparação (R‑03).
- [x] **IX. Métricas**: as do avaliador da 009 (Precision, Recall, F1, FPR, matriz, PR‑AUC e
      ROC‑AUC, por cenário e no agregado).
- [x] **XIV. Escopo**: só arquivos novos (FR‑1801). Sem variante nova de MC (a ablação de
      gradiente ficou de fora) e sem retreinar a 010 ou a 011.

Não há violação. Por isso a seção Complexity Tracking foi omitida.

## Project Structure

```text
specs/018-ctu13-mc-recipe-control/
├── plan.md  research.md  data-model.md  quickstart.md  tasks.md
└── contracts/cli.md

src/ids_ctu13_mc_recipe_experiment/
├── __init__.py  __main__.py  cli.py
├── config.py                 # nomes, perfil ["rnn_mc"], pins da 011 (R-01, R-02)
├── reference.py              # leitura selada da 010 (pela 011) e da 011 (R-03)
└── experiments/
    ├── protocol.py           # freeze de um só modelo, a RNN+MC (R-04)
    ├── stages.py             # gate-metrics e evaluate com o perfil da 018 (R-05)
    ├── compare.py            # Test da 018 contra a RNN da 011 e a MC da 010 (R-06)
    └── summary.py            # aprende, L*, evidência positiva e desfecho (R-07)

configs/ctu018/final/rec018-{lr3e-4,lr1e-4}-L{256,1024,4096}.json
notebooks/ctu018/run_ctu018.ipynb
tests/ctu018/{unit,integration}/  tests/ctu018/fakes.py
results/ctu018/analysis.md    # pré-registrada antes da grade
```

## Phase 0 — Research

Ver [research.md](research.md), itens R‑01 a R‑09.

## Phase 1 — Design

- [data-model.md](data-model.md): os perfis, os pins, o protocolo, a comparação e o resumo.
- [contracts/cli.md](contracts/cli.md): os comandos da CLI.
- [quickstart.md](quickstart.md): a validação local e o roteiro do Colab.

**Constitution Check depois do desenho**: continua sem violação. O código novo com lógica
científica é a regra do resumo, a comparação por seed e o `freeze` (cópia do da 011 com o modelo
trocado e os pins da 011). Os três têm testes na fixture, e a regra tem um teste por desfecho.
