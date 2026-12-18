# Implementation Plan: Probe de dependência longa plantada sobre tráfego real do CSE‑CIC‑IDS2018

**Branch**: `main` | **Date**: 2026-10-05 | **Spec**: [spec.md](spec.md)

**Input**: `specs/007-planted-dependency-probe/spec.md`

**Note**: plano feito a partir do template do Spec Kit, copiado à mão. O `setup-plan.sh` e o hook
`agent-context` não rodaram, porque gravam em `.specify/feature.json` e no `CLAUDE.md`, e a
restrição do pesquisador (FR‑601) proíbe alterar arquivos existentes.

> **Gate de escopo resolvido (2026‑10‑05, spec §Clarifications)**: o pesquisador escolheu a
> opção (a) da R‑16. A emenda 1.2.0 cobre o par RNN/RNN+MC na 007, que cumpre as condições
> (a)–(e), então não há emenda nem exceção à FR‑601. O par principal GRU/GRU+MC num teste
> sintético de dependência temporal está no escopo original (princípio XV).

## Summary

A 007 constrói, sobre o histórico benigno real de hosts de destino da 2018, pares de janelas
idênticas que diferem só num gatilho plantado na primeira posição. O rótulo depende só do
gatilho, a L − 1 flows do alvo.

A grade treina GRU, GRU+MC, RNN e RNN+MC em L ∈ {64, 256, 1 024, 4 096} × 3 seeds: 48 runs,
com orçamento fixo e sem early stopping. Ela mede a maior distância que cada célula aprende
(L\*), se o cache a estende e se ele substitui as portas.

A implementação é um pacote novo e enxuto (`src/ids_probe_experiment/`). Ele importa sem
modificação as factories, o passo de treino, os checkpoints, os registros, as métricas, o
armazém de contexto e o benchmark da 005/006. Nenhum arquivo existente é alterado, e o Test real
da 2018 não é lido.

## Technical Context

**Language/Version**: Python 3.12.3 (o mesmo `uv.lock`, sem dependência nova).

**Primary Dependencies**: PyTorch 2.13.0 e NumPy; os pacotes `ids_experiment` e
`ids_rnn_experiment`, importados sem mudança (research.md R‑01).

**Storage**:
- Fora do Git:
  - a preparação da 005 (tar no Drive, restaurada no scratch);
  - os arrays do probe, reconstruíveis (R‑06);
  - os checkpoints em `MyDrive/ids-experiment/checkpoints/probe007/`.
- No Git: `results/probe007/`, com registros JSON, predições do Test do probe, identidade dos
  conjuntos, orçamento, viabilidade, resumo e análise.

**Dataset and Provenance**: CSE‑CIC‑IDS2018 corrigido (DistriNet, Liu et al., IEEE CNS 2022),
pela preparação da 005 (`preparation_hash 71c99adf…`, identidade portátil `9385b74d…`). A única
transformação nova é a construção dos pares por um gerador versionado com seed 7007, usando só
linhas de Train real (R‑02 a R‑05). Os dados resultantes são **construídos** e assim
identificados.

**Temporal Unit and Boundaries**:
- **Janela**: L flows benignos de Train real do mesmo host de destino, no mesmo arquivo, em ordem
  de rank UTC em µs.
- **Alvo e gatilho**: o alvo é o último flow; o gatilho fica na posição 0 nos positivos.
- **Fronteiras**: nenhuma janela cruza arquivo. As partições do probe são dias disjuntos.

**Testing**: pytest em `tests/probe007/{unit,integration}/`, sobre a fixture CSE‑CIC‑IDS2018
existente (só leitura), com L pequeno e segmento 2. A suíte existente roda sem mudança. ruff
check e format em `src tests scripts`.

**Target Platform**: o Mac para desenvolvimento e testes (CPU); a L4 do Colab para a geração e a
grade.

**Project Type**: pipeline científico em Python, com um pacote novo e um notebook fino.

**Performance Goals**: medir, não presumir. Throughput, latência p50/p95/p99 e memória CUDA por
modelo e L, na mesma L4. Estimativa de ~12 a 15 h de L4, com teto de partida de 24 h (R‑11).

**Constraints**:
- FR‑601: só arquivos novos.
- O Test real nunca é lido (FR‑602).
- Determinismo estrito no treino.
- Orçamento fixo e igual em todo L.
- Uma abertura do Test do probe por experimento.
- O orçamento e a viabilidade são medidos antes da grade.

**Scale/Scope**: 4 L × 4 modelos × 3 seeds = 48 runs. Cada conjunto tem 16 384 / 4 096 / 8 192
pares (Train / Validation / Test do probe), e cada run treina 30 epochs. O pacote novo terá
~1 500 a 2 000 linhas.

**Experiment Classification**: experimento **final sobre dados construídos**, com perfis
congelados em `configs/probe007/final/`, protocolo congelado, Test próprio do probe e metadados
completos. Os smokes de viabilidade e de orçamento são de desenvolvimento e nunca viram
resultado.

## Constitution Check

*Verificado antes da Phase 0 e de novo depois da Phase 1 (2026‑10‑05).*

- [x] **Scientific validity** (I, XVIII): o Test real não é lido, e o Test do probe só é aberto
      depois do protocolo congelado. A conclusão não depende de o MC superar a base: H‑A a H‑D
      têm resultado declarado, inclusive nulo (SC‑603).
- [x] **Temporal causality** (II): a janela só tem flows anteriores ao alvo, do mesmo arquivo e
      do mesmo host, em ordem de rank. O rótulo depende só do passado da janela. Nenhuma janela
      cruza arquivo.
- [x] **Train-only learning** (II): o preprocessing é o da 005 (ajustado no Train real), sem
      mudança. O class weight é 1,0 por construção e fica registrado. A regra das partições e dos
      gatilhos é fixada antes de qualquer treino.
- [x] **Fair comparison** (III):
      - entre os quatro modelos: mesmos pares, partições, seeds, ordem dos batches, otimizador,
        loss, orçamento, seleção, limiar e avaliação;
      - em cada par: backbone compartilhado e gate com seed própria;
      - as diferenças (portas, cache) e os parâmetros ficam declarados (contracts/models.md).
- [x] **Adaptation fidelity** (IV): os MC são adaptações deste projeto (contracts/models.md), sem
      alegação de reprodução nem de prioridade.
- [x] **Reproducibility** (V, XIII):
      - configurações e checkpoints: perfis versionados, seeds de geração e de treino, ambiente
        e `code_hash` (cobre o pacote novo), checkpoints por sha256 e retomada;
      - dados do probe: a identidade dos conjuntos é selada, e a identidade da preparação fica
        gravada (R‑13).
- [x] **Data provenance** (VIII): a preparação da 005, verificada. A construção dos pares é um
      script versionado e determinístico, e os arrays são reconstruíveis.
- [x] **Evaluation adequacy** (IX, X):
      - métricas: Precision, Recall, F1, FPR e a matriz de confusão no limiar de Validation,
        PR‑AUC e ROC‑AUC no Test do probe;
      - custo: latência p50/p95/p99, throughput e memória na mesma L4.
- [x] **Code and shape contracts** (VI, XI, XII): a lógica fica em módulos e o notebook só
      orquestra. Os shapes estão em contracts/models.md e contracts/probe-data.md, com testes.
- [x] **Scope and experiment status** (III, XIV, XV, XVI): resolvido (R‑16, opção (a), spec
      §Clarifications, 2026‑10‑05).
      - O teste sintético de dependência temporal com GRU/GRU+MC está previsto no princípio XV, e
        o mecanismo de MC é o mesmo (XIV: nenhuma variante nova).
      - O par RNN/RNN+MC entra como outro experimento secundário sob a emenda 1.2.0, cumprindo
        (a)–(e): não reabre 001–006, a RNN é a única arquitetura extra, os controles são justos,
        tem registro próprio e só compara qualitativamente.
      - Os smokes são de desenvolvimento (XVI).
- [x] **Ethics and defensive purpose** (XVII): são os dados e as condições da 005. Nenhum tráfego
      é gerado ou injetado em rede (os pares são arrays), e a finalidade é defensiva e acadêmica.

**Reavaliação depois da Phase 1**: o design (R‑01 a R‑16) não introduz nenhuma violação, e todos
os gates passam (o de escopo desde a decisão de 2026‑10‑05).

## Project Structure

### Documentation (this feature)

```text
specs/007-planted-dependency-probe/
├── spec.md
├── plan.md              # este arquivo
├── research.md          # Phase 0 (R‑01 a R‑16)
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── contracts/           # Phase 1: configuration.md, probe-data.md, models.md, cli.md, notebook.md
├── checklists/requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks), ainda não criado
```

### Source Code (repository root) — só arquivos novos

```text
src/ids_probe_experiment/           # pacote novo, sem cópias (R‑01)
├── __init__.py
├── __main__.py                     # python -m ids_probe_experiment
├── cli.py                          # contracts/cli.md
├── config.py                       # contracts/configuration.md
├── data/
│   ├── __init__.py
│   ├── probe.py                    # listas de fundo, gatilhos, pares, identidade (R‑02 a R‑06)
│   └── loader.py                   # montagem dos batches no dispositivo (R‑06)
├── models.py                       # despacho para as factories da 005 e da 006
├── training/
│   ├── __init__.py
│   └── trainer.py                  # laço externo sobre o run_epoch importado (R‑07, R‑08)
├── evaluation/
│   ├── __init__.py
│   ├── evaluator.py                # Test do probe, predições, benchmark importado (R‑09)
│   └── inspection.py               # gate por classe (R‑10)
└── experiments/
    ├── __init__.py
    ├── runs.py                     # criação de runs compatível com read_run/transition_run
    ├── protocol.py                 # freeze e acesso ao Test do probe
    ├── compare.py                  # comparação por L, quatro modelos
    └── summary.py                  # L* e insumos de H‑A a H‑D

configs/probe007/
├── development/probe007-smoke.json
└── final/probe007-L{64,256,1024,4096}.json

tests/probe007/
├── __init__.py
├── unit/            # perfil, invariantes do gerador, loader, modelos, laço de treino, resumo
└── integration/     # cadeia completa na fixture 2018; equivalência do passo de treino (R‑14)

notebooks/probe007/run_probe007.ipynb
results/probe007/    # criado pela execução; analysis.md pré‑registrado antes da grade
```

**Structure Decision**: um pacote irmão em `src/`, importável pela instalação editável existente
e coberto pelo `code_hash`. Perfis, testes, notebook e resultados ficam em subdiretórios novos
`probe007/`. Nada em `ids_experiment/`, `ids_rnn_experiment/`, `configs/final/`,
`configs/rnn006/`, `tests/unit/`, `tests/integration/`, `tests/rnn006/`, `notebooks/*.ipynb` ou
`results/` de 001–006 é tocado.

## Phase 0 — Research (concluída)

[research.md](research.md), R‑01 a R‑16:
- **código e dados**: fronteira de reuso, partições, fundo, gatilhos, amostragem, representação;
- **execução**: treino, um processo por experimento, protocolo, inspeção, orçamento e
  viabilidade;
- **registro e escopo**: identidade gravada, equivalência, MLflow e escopo constitucional.

Não sobrou nenhum NEEDS CLARIFICATION técnico. A única pendência é de governança (R‑16).

## Phase 1 — Design (concluída)

[data-model.md](data-model.md), [contracts/configuration.md](contracts/configuration.md),
[contracts/probe-data.md](contracts/probe-data.md), [contracts/models.md](contracts/models.md),
[contracts/cli.md](contracts/cli.md), [contracts/notebook.md](contracts/notebook.md) e
[quickstart.md](quickstart.md). O contexto do agente (`CLAUDE.md`) **não** foi atualizado
(FR‑601).

## Protocolo pré‑registrado

- **Experimentos**: `probe007-L64`, `probe007-L256`, `probe007-L1024` e `probe007-L4096`, com
  runs `probe007-L<L>-<modelo>-<seed>`.
- **Medida primária**: L\* por modelo. "Aprendeu" = PR‑AUC de Validation > 0,9 em alguma epoch, e
  L\* = maior L aprendido em pelo menos 2 das 3 seeds.
- **Medidas secundárias**: a epoch em que aprende, o PR‑AUC do Test do probe, Recall e FPR no
  limiar de Validation, o gate e o custo.
- **Hipóteses**: H‑A a H‑D e o critério de evidência positiva, conforme a spec (Hypothesis
  handling). Sem teste de significância; n = 3.
- **Ordem**:
  1. suíte local verde → `analysis.md` pré‑registrada → commit e bundle;
  2. no Colab: identidade gravada → viabilidade → orçamento e decisão de escopo → grade;
  3. freeze, evaluate e compare por L → inspeção e resumo;
  4. local: importação → análise → gate 5 → MLflow.

## Riscos e mitigações

| Risco | Mitigação |
| --- | --- |
| Poucos candidatos em L = 4 096 numa partição | `feasibility` antes do orçamento (R‑12); falha explícita na geração; redução registrada antes da grade |
| Custo de L = 4 096 acima do teto | smoke e `budget.json` (R‑11); ordem de redução declarada |
| Hosts dominantes no fundo | composição registrada (maior host); leitura na análise |
| Gatilho fácil demais ou difícil demais de reconhecer | o gatilho é um ataque real (detectável por flow, como mostrou a 2018); a referência em L = 64 mostra se a tarefa é aprendível |
| L\* confundido com o orçamento | orçamento fixo e igual; declarado como "sob este orçamento" (limitação 2) |
| Explosão de gradiente na RNN (vista na 006) | mesmo corte de norma; norma antes do corte registrada; falha numérica registrada |
| Gate de escopo recusado para o par RNN | saída (c): só o par principal, sem mudar o resto do desenho |

## Complexity Tracking

| Requisito ou complexidade | Por quê | Evidência / alternativa mais simples rejeitada |
| --- | --- | --- |
| Pacote novo de ~1 500 a 2 000 linhas | FR‑601 (só arquivos novos), quatro modelos e um formato de dados novo (pares) | Copiar e generalizar a 005/006 (~4 000 linhas acopladas a outro formato) ou modificar o existente (proibido): R‑01 |
