# Implementation Plan: Controle de estabilidade de otimização no CTU‑13

**Branch**: `main` | **Date**: 2026-10-15 | **Spec**: [spec.md](spec.md)

**Note**: plano copiado à mão do template, sem `setup-plan.sh` nem o hook de contexto (FR‑1101).
O `.specify/feature.json` e o `CLAUDE.md` não mudam.

## Summary

A 011 cria um pacote novo, `src/ids_ctu13_stability_experiment/`. Ele treina a RNN sem cache da
010 com duas receitas de taxa de aprendizado (`lr3e-4` e `lr1e-4`) na visão `cc_only`. Depois
congela, avalia o Test uma vez por experimento e compara com os registros selados da 010.

O pacote reaproveita da 010, sem mudança, o treino, as métricas do gate, o objeto de tensores
`cc_only` e o avaliador.

Três peças são novas, porque o código da 009 só congela e compara pares:
- um `freeze` para um experimento de um só modelo, que exige a decisão do gate da 010;
- uma comparação com os registros da 010;
- o resumo com as hipóteses H‑S e H‑R.

## Technical Context

- **Linguagem e dependências**: as da 010 (Python 3.12, PyTorch, `uv.lock`), sem dependência
  nova.
- **Dados**: o diretório admitido da 009, restaurado do Drive, com a identidade conferida, e a
  visão `cc_only` da 010, reconstruída e conferida contra `view-cc_only.json` da 010.
- **Registros de referência**: `results/ctu010/design3/` (no repositório e no Drive), lidos só
  pelos selos.
- **Execução**: Colab L4. O notebook `notebooks/ctu011/run_ctu011.ipynb` só orquestra a CLI.
- **Experimentos**: `stab011-lr3e-4-L{256,1024,4096}` e `stab011-lr1e-4-L{256,1024,4096}`, cada
  um com a RNN e as seeds 42–44. São 18 runs.
- **Custo**: cerca de 3 h na L4, pelas taxas do smoke da 010 (`budget.json`). Um smoke curto
  confirma as taxas antes da grade.
- **Testes**: `tests/ctu011/`, com a fixture da 009, em CPU.

## Constitution Check

- [x] **I / XVIII. Rigor e conclusão compatível**: as hipóteses e a regra de decisão estão
      pré‑registradas na spec. Um resultado inconclusivo ou nulo é reportado.
- [x] **II. Leakage**: a visão é a da 010, causal. O Test é lido só depois do `freeze`, uma vez
      por experimento. A reutilização do Test da 009 e da 010 fica declarada.
- [x] **III. Comparação justa**: as receitas diferem da RNN da 010 só na taxa de aprendizado
      (R‑02). O par com a MC tem receitas diferentes, e isso está declarado como limitação (b).
- [x] **IV. Memory Caching**: a 011 não toca no cache e não treina a RNN+MC.
- [x] **V / XIII. Reprodutibilidade e checkpoints**: os mesmos registros selados, o
      `code_hash`, o lock e a retomada do trainer da 008.
- [x] **VI / XVI. Desenvolvimento ≠ resultado**: o smoke é `development` e fica em
      `notebook-runtime/`.
- [x] **VIII. Proveniência**: a identidade da admissão, da visão e dos registros da 010 é
      conferida antes de qualquer treino ou comparação (R‑03).
- [x] **IX. Métricas**: as do avaliador da 009 (Precision, Recall, F1, FPR, matriz, PR‑AUC e
      ROC‑AUC, por cenário e no agregado).
- [x] **XIV. Escopo**: só arquivos novos (FR‑1101). Sem nova arquitetura e sem retreinar a MC.

Não há violação. Por isso a seção Complexity Tracking foi omitida.

## Project Structure

```text
specs/011-ctu13-rnn-stability/
├── plan.md  research.md  data-model.md  quickstart.md
└── contracts/cli.md

src/ids_ctu13_stability_experiment/
├── __init__.py  __main__.py  cli.py
├── config.py                 # receitas, nomes de experimento, pins da 010 (R-01, R-02)
├── reference.py              # leitura selada da 010 e conferência de identidade (R-03)
└── experiments/
    ├── protocol.py           # freeze de um só modelo (R-04)
    ├── compare.py            # Test da 011 contra a MC e a RNN da 010 (R-05)
    └── summary.py            # L*, estabilidade, H-S / H-R (R-06)

configs/ctu011/final/stab011-{lr3e-4,lr1e-4}-L{256,1024,4096}.json
configs/ctu011/development/stab011-smoke.json   # o smoke de orçamento (R-07)
notebooks/ctu011/run_ctu011.ipynb
tests/ctu011/{unit,integration}/  tests/ctu011/fakes.py   # 010 sintética e experimentos sintéticos
results/ctu011/analysis.md    # pré-registrada antes da grade
```

## Phase 0 — Research

Ver [research.md](research.md), itens R‑01 a R‑08.

## Phase 1 — Design

- [data-model.md](data-model.md): os perfis, o registro de referência, o protocolo, a
  comparação e o resumo.
- [contracts/cli.md](contracts/cli.md): os comandos da CLI.
- [quickstart.md](quickstart.md): a validação local e o roteiro do Colab.

**Constitution Check depois do desenho**: continua sem violação. O único código novo com lógica
científica é o `freeze` de um só modelo, que é uma cópia do da 009 com a contagem de modelos
trocada e a decisão do gate vinda da 010; a comparação e o resumo. Os três têm testes na fixture.
