# Implementation Plan: RNN simples vs. RNN com Memory Caching no CSE‑CIC‑IDS2018 corrigido

**Branch**: `main` | **Date**: 2026-10-02 | **Spec**: [spec.md](spec.md)

**Input**: `specs/006-rnn-mc-cicids2018/spec.md`

**Note**: plano feito a partir do template do Spec Kit, copiado à mão. O `setup-plan.sh` e o
hook `agent-context` não rodaram, porque gravam em `.specify/feature.json` e no `CLAUDE.md`, e
a restrição do pesquisador (FR‑501) proíbe alterar arquivos existentes.

> **Gate de escopo resolvido (2026‑10‑02)**: emenda constitucional 1.2.0 (princípios III e
> XIV), aprovada pelo pesquisador. É a única exceção à FR‑501.

## Summary

Comparar, nos dados do CSE‑CIC‑IDS2018 corrigido, a RNN simples (tanh, sem portas) com a mesma
RNN com o Memory Caching v2 do projeto. Usa a preparação, as três construções e o protocolo da
005: 18 runs numa L4 e três experimentos novos, cada um com uma abertura de Test. A
implementação é um **pacote apartado** (`src/ids_rnn_experiment/`, opção B), com cópias
adaptadas dos 10 módulos acoplados ao par GRU/GRU+MC, mais a classe do MC. Os módulos que não dependem do modelo são
importados de `ids_experiment` sem mudança. Nenhum arquivo existente é alterado. A predição
registrada é nula, por causa do teto da 2018.

## Technical Context

**Language/Version**: Python 3.12.3 (o mesmo `uv.lock`, sem nenhuma dependência nova)

**Primary Dependencies**: PyTorch 2.13.0 (`nn.RNN` tanh), NumPy, pandas e scikit-learn, todos
já travados no lock; o pacote `ids_experiment`, importado sem mudança.

**Storage**:
- Fora do Git: a preparação da 005 (tar no Drive, restaurada em
  `/content/scratch/cicids2018-improved-blocked-embargo-v1`) e os checkpoints em
  `MyDrive/ids-experiment/checkpoints/rnn006/`.
- No Git: `results/rnn006/<experimento>/` (registros JSON e `predictions.npy`),
  `results/rnn006/budget.json` e `results/rnn006/analysis.md`.

**Dataset and Provenance**: CSE‑CIC‑IDS2018 corrigido (DistriNet, Liu et al., IEEE CNS 2022).
O inventário, a admissão e a preparação são os da 005 (`preparation_hash 71c99adf…`,
identidade portátil `9385b74d…`), só leitura. Não há transformação nova.

**Temporal Unit and Boundaries**: os da 005. Rank UTC em microssegundos; janela de L flows
anteriores da mesma chave no mesmo arquivo; split
`[train ×5, gap, validation, gap, test, gap]` de 300 s com embargo; L ∈ {1, 256}.

**Testing**: pytest em `tests/rnn006/{unit,integration}/` sobre a fixture CSE‑CIC‑IDS2018
existente (só leitura). A suíte existente roda sem mudança. ruff check e format em
`src tests scripts`.

**Target Platform**: o Mac para desenvolvimento e testes (CPU); a L4 do Colab para a grade
(contexto colocado na GPU, como na 005).

**Project Type**: pipeline científico em Python, com um pacote apartado e um notebook fino.

**Performance Goals**: medir, não presumir. Throughput, latência p50/p95/p99 e memória CUDA
por modelo e construção, na mesma L4.

**Constraints**:
- FR‑501: só arquivos novos.
- Determinismo estrito no treino.
- Test aberto uma vez por experimento novo, com a exposição da 2018 declarada.
- Orçamento de L4 medido antes da grade (R‑08).

**Scale/Scope**: 2 modelos × 3 seeds × 3 construções = 18 runs, ~14–24 h de L4 mais
avaliação, relatórios e restaurações. São ~4 000 linhas de cópia adaptada e ~300 linhas novas
(modelos e factory).

**Experiment Classification**: experimento **final** novo, sobre a preparação final da 005
(configuração, protocolo congelado, Test único por experimento e metadados completos). Os
smokes de orçamento são de desenvolvimento e nunca viram resultado.

## Constitution Check

*Verificado antes da Phase 0 e de novo depois da Phase 1 (2026‑10‑02).*

- [x] **Scientific validity** (I, XVIII): nada é otimizado contra o Test. Todos os controles
      são os da 005, fixados antes do Test dela, e a célula e as hipóteses são fixadas na spec
      antes de qualquer treino. A conclusão não depende de o MC superar a RNN (SC‑504). O Test
      da 2018 já foi observado na 005, e o desenho foi motivado por esses resultados. Pelo
      princípio I, "mudanças metodológicas feitas após observar o teste MUST ser registradas
      como um novo experimento, com justificativa e configuração próprias", e a 006 é
      exatamente isso, com a exposição declarada.
- [x] **Temporal causality** (II): as janelas, o split, o embargo e o alvo são os da 005,
      importados sem mudança (`data/*`).
- [x] **Train-only learning** (II): o preprocessing e o class weight são os da 005. O teste de
      independência de rótulos da 005 continua valendo (os módulos de dados não mudam).
- [x] **Fair comparison** (III, para o par RNN/RNN+MC): mesmos dados, janelas, seeds, ordem dos
      batches, loss, seleção, limiar e avaliação; backbone compartilhado na inicialização. A
      única diferença é o cache; os parâmetros estão declarados (27 393 contra 40 769).
- [x] **Adaptation fidelity** (IV): contracts/models.md trata a RNN+MC como adaptação da
      adaptação, sem alegação de reprodução nem de prioridade.
- [x] **Reproducibility** (V, XIII): perfis versionados em `configs/rnn006/`. Seeds, ambiente
      e `code_hash` (que cobre o pacote novo), checkpoints e retomada são os da 005, no código
      copiado.
- [x] **Data provenance** (VIII): a preparação da 005, verificada pela identidade portátil.
- [x] **Evaluation adequacy** (IX, X): Precision, Recall, F1, FPR e matriz de confusão por run;
      PR‑AUC e ROC‑AUC; latência p50/p95/p99, throughput e memória na mesma L4.
- [x] **Code and shape contracts** (VI, XI, XII): a lógica fica em módulos; o notebook só
      orquestra; os shapes estão em contracts/models.md, com testes de contrato.
- [x] **Scope and experiment status** (III, XIV, Mandato): resolvido pela **emenda 1.2.0**
      (2026‑10‑02, aceita pelo responsável acadêmico). Ela admite, depois do experimento
      principal concluído, um experimento secundário mecanístico RNN vs RNN+MC sob as
      condições (a)–(e) do princípio III. A 006 cumpre cada uma:
      - (a) não toca a 004 nem a 005;
      - (b) a RNN é a única arquitetura nova, e a agregação do MC é a mesma;
      - (c) os controles justos valem entre RNN e RNN+MC;
      - (d) tem spec, plano, perfis, protocolo e resultados próprios, com a exposição do Test
        da 2018 declarada;
      - (e) a análise só compara com a GRU da 005 de forma qualitativa.

      A emenda alterou só `.specify/memory/constitution.md`, a única exceção autorizada à
      FR‑501.
- [x] **Ethics and defensive purpose** (XVII): os dados e as condições da 005; finalidade
      defensiva e acadêmica.

**Reavaliação depois da Phase 1 e da emenda**: o design (R‑01 a R‑09) não introduz nenhuma
violação, e todos os gates passam.

## Project Structure

### Documentation (this feature)

```text
specs/006-rnn-mc-cicids2018/
├── spec.md
├── plan.md              # este arquivo
├── research.md          # Phase 0
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── contracts/           # Phase 1: cli.md, configuration.md, models.md, notebook.md
├── checklists/requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks), ainda não criado
```

### Source Code (repository root) — só arquivos novos

```text
src/ids_rnn_experiment/            # pacote apartado (R‑01)
├── __init__.py
├── __main__.py                    # python -m ids_rnn_experiment
├── COPIES.json                    # manifesto das cópias (R‑06)
├── cli.py                         # cópia parcial de ids_experiment/cli.py
├── config.py                      # cópia de ids_experiment/config.py (R‑03)
├── models/
│   ├── __init__.py
│   ├── rnn.py                     # novo
│   ├── rnn_memory_caching.py      # cópia adaptada de gru_memory_caching.py
│   └── factory.py                 # cópia adaptada
├── training/
│   ├── __init__.py
│   └── trainer.py                 # cópia, sem tracking
├── evaluation/
│   ├── __init__.py
│   ├── evaluator.py               # cópia, sem tracking
│   ├── benchmark.py               # cópia, sem tracking
│   ├── inspection.py              # cópia (rnn_mc)
│   └── early_detection.py         # cópia (mc_minus_rnn)
└── experiments/
    ├── __init__.py
    ├── compare.py                 # cópia (rnn/rnn_mc)
    ├── early_detection_records.py # cópia
    ├── tracking_records.py        # cópia (T536, 2026-10-05): CSV rnn/rnn_mc
    └── tracking.py                # cópia (T536): publicação posterior no MLflow

configs/rnn006/
├── development/cicids2018-rnn-smoke.json
└── final/cicids2018-rnn-{embargo-L1,global-embargo-L256,entity-L256}.json

tests/rnn006/
├── __init__.py
├── unit/        # contratos dos modelos, factory, config, manifesto de cópias
└── integration/ # cadeia completa na fixture; GRU injetada vs pipeline existente

notebooks/rnn006/run_cicids2018_rnn.ipynb
results/rnn006/   # criado pela execução
```

**Structure Decision**: um pacote irmão em `src/`, importável pela instalação editável
existente (R‑05) e coberto pelo `code_hash`. Perfis, testes, notebook e resultados ficam em
subdiretórios novos `rnn006/`. Nada em `ids_experiment/`, `configs/final/`, `tests/unit/`,
`tests/integration/`, `notebooks/*.ipynb` ou `results/cicids2018-*` é tocado.

## Phase 0 — Research (concluída)

[research.md](research.md), R‑01 a R‑09: fronteira copiar/importar, modelos, configuração e
identidade, ausência de tracking, locais, prova de equivalência, dados e exposição, custo, e o
Spec Kit sob a restrição. Não sobrou nenhum NEEDS CLARIFICATION técnico.

## Phase 1 — Design (concluída)

[data-model.md](data-model.md), [contracts/cli.md](contracts/cli.md),
[contracts/configuration.md](contracts/configuration.md),
[contracts/models.md](contracts/models.md), [contracts/notebook.md](contracts/notebook.md) e
[quickstart.md](quickstart.md). O contexto do agente (`CLAUDE.md`) **não** foi atualizado
(FR‑501).

## Protocolo pré‑registrado

- Construções e ids: `cicids2018-rnn-embargo-L1`, `cicids2018-rnn-global-embargo-L256` e
  `cicids2018-rnn-entity-L256`.
- Diferenças D1–D4 e a referência de ruído, conforme a spec (Hypothesis handling). PR‑AUC é a
  métrica primária; sem teste de significância; n = 3.
- Orçamento: smoke na L4 antes da grade; uma redução de escopo, se houver, é registrada antes
  de qualquer run final.
- Ordem: suíte local verde → bundle → smoke e `budget.json` → grade → CSVs de origem → freeze,
  evaluate e compare → relatórios, detecção precoce e inspeção → importação local → análise.
- Publicação no MLflow (acrescentada em 2026‑10‑05, spec §Clarifications): depois da
  análise, `tracking-sync` projeta os registros selados no MLflow local pelas cópias de
  tracking (research.md R‑04, atualização). Nenhum número da análise depende dela.

## Riscos e mitigações

| Risco | Mitigação |
| --- | --- |
| Deriva entre cópia e original (correção futura na 005 que não chega à 006) | `COPIES.json` com o sha256 da origem e um teste informativo; cabeçalho de origem em cada cópia |
| Cópia que muda o protocolo sem querer | Teste da GRU injetada idêntica ao pipeline existente (R‑06); revisão do diff de cada cópia contra a lista de mudanças do manifesto |
| RNN tanh com perda não finita | Mesmo corte de norma; estado `failed` registrado; sem ajuste depois de ver resultados |
| Custo maior que o estimado | Smoke e `budget.json` antes da grade; redução de escopo registrada antes |
| Gate de escopo contestado na revisão | Decisão (a), (b) ou (c) registrada antes da implementação |

## Complexity Tracking

| Requisito ou complexidade | Por quê | Evidência / alternativa mais simples rejeitada |
| --- | --- | --- |
| ~4 000 linhas de cópia adaptada (10 módulos mais a classe do MC) | Restrição do pesquisador (FR‑501) mais a opção B (pacote apartado) | A opção A (substituição em tempo de execução) foi recusada pelo pesquisador; mudar os módulos originais viola a FR‑501 |
