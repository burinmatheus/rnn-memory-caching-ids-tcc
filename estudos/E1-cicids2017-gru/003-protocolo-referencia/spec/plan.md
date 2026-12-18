# Implementation Plan: Revisão do Protocolo de Referência

**Branch**: `main` | **Date**: 2026-09-13 | **Spec**: [spec.md](spec.md)

**Input**: `specs/003-reference-protocol-revision/spec.md`

## Summary

Implementar os dez ajustes da revisão de 2026-09-13 como pré‑registro: split por blocos de
tempo, stride de treino, grade de comprimentos, probe de cópia atrasada, seleção por PR‑AUC
com limiar de Validation congelado, diagnósticos por família, gate v2, estatística de
contexto e limpeza. Nada aqui abre Test, altera seeds, loss, otimizador ou orçamento de
epochs. A base é a feature 001 com a admissão da feature 002.

## Technical Context

**Language/Version**: Python 3.12; PyTorch 2.13.0; scikit‑learn 1.9.0 (PR‑AUC/ROC‑AUC).
Nenhuma dependência nova.

**Storage**: inalterado. Novos artefatos pequenos: `families.npy` e `families.json` por
partição em `data/processed/<preparation>/<split>/`; `availability_span` em
`sequence-*.json`; `selection_summary` em `run.json`; `validation_threshold` por checkpoint
em `frozen-protocol.json`; `metrics_at_validation_threshold`, `ranking` e `diagnostics` em
cada `evaluations/<id>/metrics.json`.

**Temporal Unit and Boundaries**: inalterados dentro da janela. O split passa a atribuir
partições por segmento de 300 s dentro de cada arquivo e dia; blocos de continuidade são
as sequências contíguas de mesmo arquivo, dia e partição.

**Testing**: pytest unitário e integração; fonte construída `delayed_copy_v1` para a
cadeia completa; fixtures de minuto para o split por blocos.

**Experiment Classification**: infraestrutura e pré‑registro. Perfis finais só geram
resultados finais após freeze.

## Constitution Check

| Gate | Pós‑design | Evidência |
| --- | --- | --- |
| Scientific validity | PASS | Test nunca aberto; diagnóstico do split via cronograma público e rótulos de Train/Validation; mudanças registradas antes do freeze. |
| Temporal causality | PASS com limitação declarada | Janelas continuam dentro de arquivo, dia e partição; limitação intra‑minuto declarada no ADR‑006 e reportada por índice. |
| Train-only learning | PASS | Preprocessing e peso de classe seguem calculados só em Train; limiar escolhido em Validation e congelado antes do Test. |
| Fair comparison | PASS | Mesmo split, stride, seleção e limiar para o par; gate v2 muda apenas a origem das keys; backbone comum verificado por hash. |
| Adaptation fidelity | PASS | Metodologia e contrato de modelos documentam v1 e v2 como adaptações. |
| Reproducibility | PASS | Estratégia, segmento, padrão, stride e métrica de seleção na configuração e no manifesto; hashes inalterados na forma. |
| Data provenance | PASS | Inventário e evidência da feature 002 inalterados. |
| Evaluation adequacy | PASS | Precision, Recall, F1, FPR e matriz mantidos; PR‑AUC, ROC‑AUC e recall por família acrescentados. |
| Code and shape contracts | PASS | Contratos `[B,L,F]` e `[B]` inalterados; testes por versão do gate. |
| Scope and experiment status | PASS | Dois modelos, binário, CICIDS2017; grade de L é a mesma arquitetura. |
| Ethics and defensive purpose | PASS | Famílias derivam de rótulos públicos; nenhum IP ou flow em registros. |

## Project Structure

```text
specs/003-reference-protocol-revision/
├── spec.md
├── plan.md
├── research.md
├── quickstart.md
├── tasks.md
└── contracts/configuration.md   # campos novos da configuração e dos registros

src/ids_experiment/
├── config.py                    # registries: estratégias, variantes, gates, métricas
├── data/split.py                # blocked_temporal_segments_v1
├── data/schema.py               # FAMILIES, encode_families, family_registry
├── data/preparation.py          # families.npy/json; estratégia de split
├── data/sequences.py            # train_stride; availability_span
├── data/synthetic.py            # delayed_copy_v1
├── data/audit.py                # método sintético por variante
├── evaluation/metrics.py        # predictions, ranking_metrics
├── evaluation/evaluator.py      # limiar de Validation, ranking, diagnósticos
├── evaluation/inspection.py     # peso médio por segmento
├── experiments/protocol.py      # limiar por checkpoint no protocolo
├── experiments/compare.py       # métricas estendidas e recall por família
├── experiments/records.py       # selection_summary
├── experiments/tracking_records.py  # colunas e seções novas
├── models/gru_memory_caching.py # gate v2
└── training/trainer.py          # seleção generalizada; ranking em Validation

configs/final/reference.json, reference-L1.json, reference-L16.json, reference-gate-v1.json
configs/development/probe-copy-L{32,64,128,256}.json
docs/adr/007-blocked-temporal-split-and-protocol-revision.md
```

## Protocolo de referência revisado

| Parâmetro | Referência anterior | Referência revisada |
| --- | --- | --- |
| Split | global 0,70/0,15/0,15 | blocos de 300 s, padrão `[T,T,T,T,T,V,Te]` |
| Stride de treino / avaliação | 1 / 1 | 8 / 1 |
| Comprimentos | 256 | 1, 16 e 256 (segmentos 64, 4 e 64) |
| Gate do MC | v1, keys das médias de entrada | v2, keys dos estados cacheados; v1 como ablação |
| Seleção | F1 no limiar 0,5 | PR‑AUC em Validation; limiar ótimo de F1 congelado |
| Métricas de Test | limiar 0,5 | limiar 0,5, limiar de Validation, PR‑AUC, ROC‑AUC, recall por família |
| Probe | `delayed_bit_v1`, 4.096 blocos de 256 | `delayed_copy_v1`, 32 blocos de 4.096, L em 32 a 256 |
| Demais parâmetros | inalterados | inalterados |

## Complexity Tracking

| Requirement or Complexity | Why Needed | Evidence / Simpler Alternative Rejected |
| --- | --- | --- |
| Segunda passagem sobre logits do Test | PR‑AUC e limiar de Validation exigem todos os logits | logits do Test cabem em memória; contagens continuam por batch |
| Códigos de família por flow | diagnóstico exigido pela análise do artigo | derivar do CSV na avaliação reabriria os originais no Test |
| Duas versões do gate | isolar o efeito da origem das keys | substituir a v1 apagaria a ablação e o probe anterior |
