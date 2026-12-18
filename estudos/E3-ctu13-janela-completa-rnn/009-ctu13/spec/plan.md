# Implementation Plan: Validação da distância aprendida com Memory Caching em tráfego real de botnet (CTU‑13)

**Branch**: `main` | **Date**: 2026-10-08 | **Spec**: [spec.md](spec.md)

**Input**: `specs/009-ctu13-botnet-memory/spec.md`

**Note**: plano feito a partir do template do Spec Kit, copiado à mão. O `setup-plan.sh` e o hook
`agent-context` não rodaram, porque gravam em `.specify/feature.json` (que aponta para a 005) e
no `CLAUDE.md`, e a restrição do pesquisador (FR‑901) proíbe alterar arquivos existentes.

## Summary

A 009 admite o CTU‑13 (13 cenários de botnet, NetFlow bidirecional do Argus) e testa, com um gate
antes de qualquer comparação, se o cache da 007 tem espaço num dataset em que a evidência fica
no histórico do próprio host: os canais de C&C do bot.

- **Partição por cenário** (R‑05): Train {1, 3, 5, 6, 8, 10}, Validation {9, 11, 12} e Test {2,
  4, 7, 13}, selada só com a tabela publicada, antes de qualquer rótulo.
- **Etapa 0** (R‑11), só nos cenários de desenvolvimento:
  - primeiro as distâncias até o C&C mais recente do host, sem GPU;
  - se elas já reprovarem o gate, a feature pode encerrar ali, de forma prevista;
  - senão, o teto: GRU sem MC com L ∈ {1, 64, 256, 1 024, 4 096} × 3 seeds.
- **Conjunto do gate** (R‑08): flows DNS, HTTP e HTTPS do bot que não são C&C, contra os mesmos
  serviços dos hosts normais.
- **Etapa 2**: só com o gate aprovado, GRU vs GRU+MC com os controles da 007.

A implementação é um pacote novo, `src/ids_ctu13_experiment/`. Ele importa sem modificação o
`ids_experiment`, o benchmark da 006 e, da 008, as classes de batch e as regras do gate
(research.md R‑01). Aquisição, admissão e treinos rodam no Colab.

## Technical Context

**Language/Version**: Python 3.12.3 (o mesmo `uv.lock`, sem dependência nova).

**Primary Dependencies**: PyTorch 2.13.0 e NumPy; `ids_experiment`, `ids_rnn_experiment` e
`ids_unraveled_experiment`, importados sem mudança.

**Storage**:
- Fora do Git:
  - os 13 `.binetflow` no Drive (`MyDrive/ids-experiment/datasets/ctu13/`);
  - o diretório admitido em tar no Drive (`prepared/ctu009-admitted.tar`);
  - os checkpoints em `MyDrive/ids-experiment/checkpoints/ctu009/`.
- No Git: `results/ctu009/`, com os registros JSON selados, as predições (se houver etapa 2) e a
  análise.

**Dataset and Provenance**: CTU‑13 (Stratosphere Laboratory, CTU Praga; Garcia et al., Computers
& Security 45, 2014), arquivos `detailed-bidirectional-flow-labels/capture<data>.binetflow` de
`mcfp.felk.cvut.cz/publicDatasets/CTU-Malware-Capture-Botnet-42` a `-54`. Sem hash publicado: o
sha256 de cada arquivo é calculado na aquisição e selado no inventário (R‑02). Sem licença
declarada na página; uso acadêmico com citação (R‑16).

**Temporal Unit and Boundaries**:
- **Unidade e ordem**: o flow, em ordem de `StartTime` (µs), com desempate pela linha de origem.
- **Janela**: os L flows anteriores do histórico do host `(cenário, endereço)`, com o alvo `y[t]`
  como último.
- **Blocos**: um cenário por vez; lacunas maiores que 3 600 s abrem bloco (R‑04).
- **Partição**: por cenário inteiro (R‑05). Não há embargo temporal, porque os cenários são
  capturas separadas.

**Testing**: pytest em `tests/ctu009/{unit,integration}/`, sobre uma fixture sintética no formato
exato do `.binetflow` (R‑15). A suíte existente roda sem mudança. ruff check e format.

**Target Platform**: o Mac para desenvolvimento e testes (CPU); a L4 do Colab para aquisição,
admissão e treinos.

**Project Type**: pipeline científico em Python, com um pacote novo e um notebook fino.

**Performance Goals**: medir, não presumir. O teto, se rodar, tem de 3 a 6 h estimadas, medidas
pelo smoke antes (R‑14). As distâncias rodam em minutos, sem GPU.

**Constraints**:
- FR‑901: só arquivos novos.
- Nenhum rótulo antes da partição selada; nenhum rótulo de cenário de Test antes do protocolo
  congelado da etapa 2.
- Determinismo estrito no treino; orçamento fixo e igual em todo L.
- Disco local de ~9 GB livres.

**Scale/Scope**:
- **Dados**: cerca de 20,6 milhões de flows, 15,6 milhões nos cenários de desenvolvimento.
- **Features**: 8 numéricas + one‑hot de `Proto`, `Dir` e `State` (até ~70 colunas antes do
  descarte de constantes).
- **Etapa 0**: as distâncias e, se não encerrar antes, 15 runs.
- **Etapa 2**: até 3 L × 2 modelos × 3 seeds = 18 runs.
- **Código**: o pacote novo terá ~1 800 a 2 300 linhas, menor que o da 008 porque importa as
  classes de batch e as regras do gate.

**Experiment Classification**:
- **Admissão**: não é experimento.
- **Etapa 0**: experimento final de viabilidade, pré‑registrado, só em desenvolvimento.
- **Grade**: experimento final do par principal, condicionado ao gate.
- **Smokes**: de desenvolvimento.

## Constitution Check

*Verificado antes da Phase 0 e de novo depois da Phase 1 (2026‑10‑08).*

- [x] **Scientific validity** (I, XVIII):
      - nenhum rótulo é lido antes da partição selada, e os cenários de Test só são lidos com o
        gate aprovado e depois do protocolo congelado;
      - a feature termina com resultado válido se o gate reprovar ("não testável") ou se o MC não
        superar a GRU (SC‑906);
      - a escolha do conjunto do gate é uma regra de protocolo e porta fixada antes dos rótulos,
        não uma seleção pelo resultado (R‑08).
- [x] **Temporal causality** (II):
      - a janela só tem flows anteriores do mesmo host no mesmo cenário, em ordem, dentro de um
        bloco; o alvo é `y[t]`;
      - nenhuma janela atravessa cenários nem lacunas maiores que 3 600 s (R‑04).
- [x] **Train-only learning** (II):
      - o `Preprocessor` e os vocabulários categóricos são ajustados só nos cenários de Train;
      - class weight 1,0, com amostragem balanceada fixada antes;
      - a política de features é por coluna, fixada antes dos rótulos (R‑09).
      - **Contexto**: o `Background`, o `To-Botnet` e o `To-Normal` são contexto sem rótulo do
        próprio cenário. Não há linhas de outra partição em nenhuma janela (R‑16).
- [x] **Fair comparison** (III):
      - **No teto**: os L diferem só no comprimento da janela, com os mesmos alvos em todo L
        (R‑07).
      - **Na grade**: GRU e GRU+MC seguem os controles da 007.
- [x] **Adaptation fidelity** (IV): a GRU+MC é a adaptação deste projeto, sem alegação de
      reprodução.
- [x] **Reproducibility** (V, XIII):
      - perfis versionados, seeds 42–44 e a seed de amostragem 9009;
      - sha256 de cada arquivo de origem, `admission_hash`, `partition_hash`, `labels_hash` e
        `preprocessor_hash`;
      - ambiente e `code_hash`; checkpoints por sha256, com retomada.
- [x] **Data provenance** (VIII):
      - origem oficial, inventário com sha256 e transformações por script;
      - os arquivos e os arrays ficam fora do Git;
      - a tabela publicada é conferida contra as contagens reais dos cenários de desenvolvimento
        (FR‑904).
- [x] **Evaluation adequacy** (IX, X):
      - métricas: Precision, Recall, F1, FPR, matriz de confusão, PR‑AUC e ROC‑AUC, por cenário e
        no agregado, com Recall separado em C&C e não C&C;
      - custo na mesma L4, sem alegação de tempo real.
- [x] **Code and shape contracts** (VI, XI, XII):
      - a lógica fica em módulos, e o notebook só orquestra;
      - entradas `[B, L, F]` → `[B]`, com F registrado no `preprocessor_hash`;
      - os invariantes são testados na fixture.
- [x] **Scope and experiment status** (III, VIII, XIV, XV, XVI):
      - o CTU‑13 entra pelo princípio VIII, sem emenda (R‑16);
      - a tarefa é binária, e os modelos são só GRU e GRU+MC;
      - os smokes são de desenvolvimento.
- [x] **Ethics and defensive purpose** (XVII): dataset público de pesquisa, com citação. Os
      endereços da rede da CTU nunca são features nem aparecem nos resultados além do que os
      autores já publicaram. Os executáveis de malware dos diretórios dos autores nunca são
      baixados.

**Reavaliação depois da Phase 1**: o design (R‑01 a R‑16) não introduz violação. Dois pontos de
leitura metodológica ficam listados para o gate 5:
- a exposição parcial: a tabela publicada mostra os percentuais agregados de todos os cenários,
  inclusive os de Test (limitação 6 da spec);
- o conjunto do gate, que é um recorte por serviço declarado antes dos rótulos (R‑08).

## Project Structure

### Documentation (this feature)

```text
specs/009-ctu13-botnet-memory/
├── spec.md
├── plan.md              # este arquivo
├── research.md          # Phase 0 (R‑01 a R‑16)
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── contracts/           # Phase 1: admission.md, configuration.md, cli.md, notebook.md
├── checklists/requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks), ainda não criado
```

### Source Code (repository root) — só arquivos novos

```text
src/ids_ctu13_experiment/            # pacote novo, sem cópias (R‑01)
├── __init__.py
├── __main__.py                      # python -m ids_ctu13_experiment
├── cli.py                           # contracts/cli.md
├── config.py                        # contracts/configuration.md
├── data/
│   ├── __init__.py
│   ├── acquisition.py               # listagem por cenário, download com sha256, inventário (R‑02)
│   ├── admission.py                 # leitura sem rótulo, campos por linha, ordem, blocos, features (R‑03, R‑04, R‑09)
│   ├── partition.py                 # partição por cenário e selo (R‑05)
│   ├── labels.py                    # mapeamento depois do selo; conferência com a tabela (R‑06)
│   ├── hosts.py                     # históricos (cenário, endereço), alvos elegíveis, conjunto do gate (R‑07, R‑08)
│   ├── distances.py                 # distância ao C&C mais recente; summarize da 008 (R‑10)
│   └── tensors.py                   # objeto de tensores para as classes de batch da 008 (R‑01)
├── training/
│   ├── __init__.py
│   └── trainer.py                   # laço externo sobre o run_epoch importado (R‑11)
├── evaluation/
│   ├── __init__.py
│   └── gate.py                      # métricas do gate, evidência (full ou distances_only) e decisão (R‑11, R‑12)
└── experiments/
    ├── __init__.py
    └── runs.py

configs/ctu009/
├── admission.json
├── development/ceiling009-smoke.json
└── final/ceiling009-L{1,64,256,1024,4096}.json   # grid009-L<L>.json só depois do gate

tests/ctu009/
├── __init__.py
├── fixtures.py      # gerador de .binetflow no formato exato (R‑15)
├── unit/            # leitura, features, partição, rótulos, hosts, gate set, distâncias, tensores, trainer, gate
└── integration/     # cadeia acquire (local) → admit → partition → labels → targets → distances → teto → gate

notebooks/ctu009/run_ctu009.ipynb
results/ctu009/   # criado pela execução; analysis.md pré‑registrada antes da etapa 0
```

Os módulos da etapa 2 (`protocol`, `evaluator`, `compare`, `inspection`, `summary`) só são
escritos depois de um gate aprovado, como na 008.

**Structure Decision**: um pacote irmão em `src/`, como na 006 a 008, importável pela instalação
editável e coberto pelo `code_hash`. Perfis, testes, notebook e resultados ficam em
subdiretórios novos `ctu009/`. Nada existente é tocado.

## Phase 0 — Research (concluída)

[research.md](research.md), R‑01 a R‑16:
- **código e dados**: fronteira de reuso, aquisição, formato, ordem, partição, rótulos, histórico
  por host, conjunto do gate e features;
- **medida e treino**: distância, etapa 0 com encerramento previsto, decisão do gate, etapa 2,
  execução e orçamento;
- **testes e escopo**: fixture e escopo constitucional.

Não sobrou nenhum NEEDS CLARIFICATION. As três clarificações da spec foram resolvidas em
2026‑10‑08 e estão em R‑05, R‑06/R‑07 e R‑08.

## Phase 1 — Design (concluída)

[data-model.md](data-model.md), [contracts/admission.md](contracts/admission.md),
[contracts/configuration.md](contracts/configuration.md), [contracts/cli.md](contracts/cli.md),
[contracts/notebook.md](contracts/notebook.md) e [quickstart.md](quickstart.md). O contexto do
agente (`CLAUDE.md`) **não** foi atualizado (FR‑901).

## Protocolo pré‑registrado

- **Etapa 0**:
  - `distances` nos cenários de Train e Validation; o resumo `train_and_validation` é o do gate;
  - se não encerrar, os experimentos `ceiling009-L<L>`, com runs `ceiling009-L<L>-gru-<seed>`. A
    medida é o PR‑AUC de Validation no conjunto do gate, no checkpoint selecionado pelo PR‑AUC de
    Validation de todos os positivos.
- **Gate**: reprova se ocorrer qualquer uma das condições:
  - (i) L = 1 ≥ 0,99 em 2 de 3 seeds;
  - (ii) a mediana da distância < 64;
  - (iii) menos de 50 % dos alvos com evidência a até 4 096 flows.

  A decisão do pesquisador fica na spec e em `gate-decision.json`. Uma evidência só de
  distâncias aceita apenas `rejected`.
- **Etapa 2**: experimentos `grid009-L<L>`, com GRU e GRU+MC. Os L são fixados depois do gate, e
  há uma leitura dos rótulos de Test por experimento.
- **Ordem**:
  1. suíte local verde → `analysis.md` pré‑registrada → commit e bundle;
  2. no Colab: aquisição → admissão → partição selada → rótulos e alvos → distâncias;
  3. **ponto de decisão**: se (ii) ou (iii) reprovar, o pesquisador pode encerrar;
  4. senão: orçamento → teto → evidência do gate → decisão do pesquisador;
  5. se aprovado, a etapa 2;
  6. local: importação → análise → gate 5.

## Riscos e mitigações

| Risco | Mitigação |
| --- | --- |
| O flow atual já basta (como na 2017/2018) | conjunto do gate restrito a DNS/HTTP/HTTPS (R‑08); condição (i) |
| C&C raro ou fora do alcance (como na 008) | distâncias antes do teto; condição (iii); encerramento previsto (R‑11) |
| Padrão de rótulo de C&C diferente do documentado | `CC_PATTERN_MISMATCH` e `UNKNOWN_LABEL`; decisão do pesquisador (R‑06) |
| O mesmo IP do bot em vários cenários | chave `(cenário, endereço)`; endereço nunca é feature; partição por cenário (R‑05, R‑07) |
| Poucos hosts positivos (aprender o host, não o comportamento) | bots diferentes em Train, Validation e Test; número de hosts por partição registrado |
| Poucos alvos elegíveis num cenário curto | frações descartadas registradas por cenário; `INSUFFICIENT_TARGETS` se a Validation ficar sem positivos ou negativos do gate |
| Validation dominada pelo cenário 9 (10 bots, ~179 mil flows de botnet) | métricas do gate também por cenário; o resumo agregado é o do gate |
| Linhas malformadas | conferência do número de campos por linha (R‑03) |
| Sem hash publicado pela origem | sha256 próprio selado no inventário e conferido a cada restauração (R‑02) |

## Complexity Tracking

| Requisito ou complexidade | Por quê | Evidência / alternativa mais simples rejeitada |
| --- | --- | --- |
| Pacote novo de ~1 800 a 2 300 linhas | FR‑901 e um formato novo (Argus) que a admissão da 008 não aceita | estender o pacote da 008 (proibido) ou copiá‑lo inteiro (R‑01) |
| Evidência `distances_only` no gate | encerrar sem o teto quando as distâncias já reprovam, sem o desvio da 008 | rodar sempre o teto: horas de L4 que não mudam um gate já reprovado (R‑11) |
