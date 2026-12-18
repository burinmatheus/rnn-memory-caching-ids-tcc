# Implementation Plan: Sonda do estado final — o cache substitui a memória do estado?

**Branch**: `main` | **Date**: 2026-10-23 | **Spec**: [spec.md](spec.md)

**Note**: plano copiado à mão do template, sem `setup-plan.sh` nem o hook de contexto (FR‑1701).

## Summary

A 017 cria um pacote novo, `src/ids_state_probe_experiment/`, que não treina nenhum modelo. Para
cada uma das 24 runs `gru` e `gru_mc` da 013, ele:
1. carrega o checkpoint `best_ref` selado e o probe da 007 do mesmo L, conferido;
2. passa o Train e a Validation pela GRU do modelo e guarda, por janela, a saída na última posição
   (o estado final) e na posição 63 (o fim do segmento 0);
3. confere que o modelo reproduz a sua PR‑AUC de Validation registrada;
4. ajusta duas sondas logísticas no Train (estado final e segmento 0) e grava os coeficientes e os
   escores da Validation num registro selado.

O bootstrap pareado, os Δ e o resultado saem de um comando `summary` sobre os escores selados, sem
GPU.

## Technical Context

- **Linguagem e dependências**: as da 007, sem dependência nova. A sonda é a
  `LogisticRegression` do scikit‑learn, já no lock.
- **Dados**: a preparação da 005 e o probe da 007 em L = 1 024 e 4 096 (`dd65096b…`, `8045dfa0…`),
  conferidos pelas identidades instaladas em `results/probe013/`.
- **Modelos**: os 24 checkpoints `best_ref` de `probe013-L{1024,4096}-{gru,gru_mc}-{42..47}`, com o
  resumo da 013 fixado (`b6aacb49…`).
- **Experimentos**: `stateprobe017-L1024` e `stateprobe017-L4096`.
- **Execução**: Colab L4, pelo notebook `notebooks/probe017/run_probe017.ipynb`.
- **Custo**: forward sobre 20 480 pares por L e checkpoint, com 24 checkpoints. Leva cerca de 1 a 2 h
  de L4, mais cerca de 40 min para restaurar a preparação.
- **Testes**: `tests/probe017/`. A unidade usa modelos pequenos em CPU com os invariantes de
  US‑069; a integração usa a cadeia da 013 em miniatura, como na 016.

## Constitution Check

- [x] **I / XVIII**: sonda, limiar, bootstrap e regra fixados antes de qualquer número.
- [x] **II**: o Train ajusta a sonda e a Validation a mede; o Test não é lido.
- [x] **III**: a mesma sonda, a mesma posição e os mesmos pares nos dois modelos.
- [x] **IV**: os modelos não mudam; os estados vêm do módulo `gru` de cada um, com os pesos fixos.
- [x] **V / XIII**: registros selados com o checkpoint, a identidade do probe, o commit e o
      ambiente.
- [x] **IX**: PR‑AUC pelo cálculo do projeto (`average_precision_score`).
- [x] **XIV**: só arquivos novos.

Não há violação.

## Project Structure

```text
src/ids_state_probe_experiment/
├── __init__.py  __main__.py  cli.py
├── config.py    # nomes stateprobe017-L<L>, pins, posições, sonda, bootstrap, regra (R-01, R-02)
├── states.py    # estados do Train e da Validation e reprodução do modelo (R-03, R-04)
├── probe.py     # padronização e regressão logística determinísticas (R-05)
├── scoring.py   # escopo das runs, registro selado por run (R-02, R-06)
└── summary.py   # bootstrap pareado, Δ, resultado e secundárias (R-07)

notebooks/probe017/run_probe017.ipynb
tests/probe017/{unit,integration}/
results/probe017/analysis.md
```

## Phase 0 / Phase 1

Ver [research.md](research.md), [data-model.md](data-model.md),
[contracts/cli.md](contracts/cli.md) e [quickstart.md](quickstart.md).

**Constitution Check depois do desenho**: continua sem violação.
