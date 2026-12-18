# Implementation Plan: Intervenção causal no cache — a GRU+MC usa a memória na inferência?

**Branch**: `main` | **Date**: 2026-10-22 | **Spec**: [spec.md](spec.md)

**Note**: plano copiado à mão do template, sem `setup-plan.sh` nem o hook de contexto (FR‑1601).

## Summary

A 016 cria um pacote novo, `src/ids_cache_intervention_experiment/`, que não treina nada. Para cada
uma das 12 runs `gru_mc` da 013, ele:
1. carrega o checkpoint `best_ref` selado e o probe da 007 do mesmo L, conferido;
2. pontua a Validation em três condições sobre os mesmos pares: original, troca do estado final e
   troca do cache antigo;
3. grava os logits e um registro selado.

O `forward` da GRU+MC é decomposto em duas funções novas que repetem as operações do modelo na mesma
ordem: os estados do cache, e a leitura (chaves, consulta, gate, classificador). Um teste exige que a
composição das duas reproduza o `forward` bit a bit. As trocas operam só entre os estados das duas
janelas de cada par, dentro do batch.

O bootstrap pareado, os Δ, as classes e o resultado saem de um comando `summary` sobre os logits
selados, sem GPU.

## Technical Context

- **Linguagem e dependências**: as da 007, sem dependência nova.
- **Dados**: a preparação da 005 e o probe da 007 em L = 1 024 e 4 096 (`dd65096b…`, `8045dfa0…`),
  gerados pelo commit `85d4300` e conferidos pelas identidades já instaladas em `results/probe013/`.
- **Modelos**: os 12 checkpoints `best_ref` de `probe013-L{1024,4096}-gru_mc-{42..47}`, conferidos
  pelo sha256 do `run.json` selado. O resumo da 013 é fixado pelo sha256 (`b6aacb49…`).
- **Experimentos**: `intervention016-L1024` e `intervention016-L4096`.
- **Execução**: Colab L4 (a GPU da 013, para a reprodução de FR‑1606), pelo notebook
  `notebooks/probe016/run_probe016.ipynb`.
- **Custo**: só forward, cerca de 4 096 pares × 2 janelas × 3 condições × 12 checkpoints, com
  menos de 1 h de L4. A restauração da preparação leva cerca de 40 min.
- **Testes**: `tests/probe016/`. A unidade usa um modelo pequeno em CPU com os seis invariantes de
  US‑066. A integração usa a fixture da 013 (preparação e probe sintéticos) com um treino curto.

## Constitution Check

- [x] **I / XVIII**: condições, limiar, bootstrap e classes fixados antes de qualquer número.
- [x] **II**: só Validation; o Test não é lido.
- [x] **III**: as três condições usam o mesmo checkpoint e os mesmos pares.
- [x] **IV**: o modelo não muda. A decomposição repete o `forward`, e um teste a compara bit a bit.
- [x] **V / XIII**: registros selados com o checkpoint, a identidade do probe, o commit e o
      ambiente.
- [x] **IX**: PR‑AUC pelo mesmo cálculo da 007 (`average_precision_score`).
- [x] **XIV**: só arquivos novos.

Não há violação.

## Project Structure

```text
src/ids_cache_intervention_experiment/
├── __init__.py  __main__.py  cli.py
├── config.py        # nomes intervention016-L<L>, pins da 007 e da 013, condições, limiar (R-01, R-02)
├── intervention.py  # estados do cache, leitura e trocas com o par (R-03, R-04)
├── scoring.py       # pontuação das três condições, reprodução e registro selado (R-05, R-06)
└── summary.py       # bootstrap pareado, Δ, classes, resultado e medidas secundárias (R-07)

notebooks/probe016/run_probe016.ipynb
tests/probe016/{unit,integration}/
results/probe016/analysis.md
```

Não há perfil novo. A 016 lê o `experiment-config.json` de cada run da 013 e o perfil
`configs/probe013/final/probe013-L<L>.json`, com os caminhos de runtime trocados pelo notebook.

## Phase 0 / Phase 1

Ver [research.md](research.md), [data-model.md](data-model.md),
[contracts/cli.md](contracts/cli.md) e [quickstart.md](quickstart.md).

**Constitution Check depois do desenho**: continua sem violação.
