# Implementation Plan: Controle de orçamento e de seeds da GRU no probe da 007

**Branch**: `main` | **Date**: 2026-10-16 | **Spec**: [spec.md](spec.md)

**Note**: plano copiado à mão do template, sem `setup-plan.sh` nem o hook de contexto (FR‑1301).

## Summary

A 013 cria um pacote novo, `src/ids_probe_budget_experiment/`. Ele reaproveita da 007, sem
mudança, a preparação, o probe, o trainer, o `freeze`, o avaliador, a comparação e a inspeção
(`ids_probe_experiment`).

O validador da 007 exige os quatro modelos. Por isso, a 013 usa uma subclasse do perfil que aceita
só `gru` e `gru_mc` e que valida o resto com as regras da 007. Essa subclasse substitui a da 007
nos módulos que a leem, só durante cada chamada, como a 010 fez com a 009.

O que é novo:
- os pins da 007;
- a conferência do perfil contra o `probe007-L<L>`;
- o resumo com as hipóteses H‑O, H‑O parcial, H‑M e inconclusivo, e as medidas até a epoch 30 e
  até a 60;
- a verificação de reprodutibilidade das epochs 1 a 30 nas seeds 42–44.

## Technical Context

- **Linguagem e dependências**: as da 007, sem dependência nova.
- **Dados**: a preparação e os probes da 007, restaurados do Drive e conferidos pelos pins:
  - `preparation-identity.json`: sha256 `a8a81832…`;
  - `probe-identity-L1024.json`: `dd65096b…`;
  - `probe-identity-L4096.json`: `8045dfa0…`;
  - o resumo da 007: `fe3ad1df…`.
- **Experimentos**: `probe013-L1024` e `probe013-L4096`, com `gru` e `gru_mc`, seeds 42–47 e 60
  epochs. São 24 runs.
- **Execução**: Colab L4, pelo notebook `notebooks/probe013/run_probe013.ipynb`, que só chama a
  CLI e retoma depois de uma queda.
- **Custo**: cerca de 14 h de L4.
- **Testes**: `tests/probe013/`, com a fixture de probe da 007 em CPU.

## Constitution Check

- [x] **I / XVIII**: regra, limiar e seeds fixados antes de qualquer número.
- [x] **II**: o Test do probe só é lido depois do `freeze`, uma vez por experimento, e a
      reutilização fica declarada.
- [x] **III**: GRU e GRU+MC com o mesmo orçamento, as mesmas seeds e o mesmo probe.
- [x] **IV**: o cache não muda.
- [x] **V / XIII**: os registros e a retomada da 007. A reprodutibilidade das epochs 1 a 30 é
      reportada.
- [x] **VI / XVI**: o smoke é `development`.
- [x] **IX**: as métricas da 007.
- [x] **XIV**: só arquivos novos.

Não há violação.

## Project Structure

```text
src/ids_probe_budget_experiment/
├── __init__.py  __main__.py  cli.py
├── config.py     # perfil de 2 modelos, nomes, pins da 007, conferência contra probe007 (R-01, R-02)
├── stages.py     # train/freeze/evaluate/compare/inspect da 007 com o perfil trocado (R-03)
└── summary.py    # L*, frações até 30/60, epoch mediana, resultado, reprodutibilidade (R-04, R-05)

configs/probe013/final/probe013-L{1024,4096}.json
configs/probe013/development/probe013-smoke.json
notebooks/probe013/run_probe013.ipynb
tests/probe013/{unit,integration}/
results/probe013/analysis.md
```

## Phase 0 / Phase 1

Ver [research.md](research.md), [data-model.md](data-model.md),
[contracts/cli.md](contracts/cli.md) e [quickstart.md](quickstart.md).

**Constitution Check depois do desenho**: continua sem violação.
