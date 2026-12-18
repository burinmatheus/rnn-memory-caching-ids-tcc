# Implementation Plan: Admissão do CSE‑CIC‑IDS2018 corrigido e grade por entidade com embargo

**Branch**: `main` | **Date**: 2026-09-18 | **Spec**: [spec.md](spec.md)

**Input**: `specs/005-cicids2018-admission-grid/spec.md`

## Summary

Admitir a versão corrigida do CSE‑CIC‑IDS2018 (DistriNet/KU Leuven, Liu et al. IEEE CNS
2022) com inventário, evidência temporal em UTC/microssegundos, schema
`cicids2018_improved_v1`, mapeamento de rótulos para as famílias existentes e política
`Attempted = ataque`; construir a preparação `cicids2018-improved-blocked-embargo-v1` com o
split com embargo da 004; executar no Colab a grade `cicids2018-embargo-L1`,
`cicids2018-global-embargo-L256`, `cicids2018-entity-L256` (GRU e GRU+MC v2, cinco seeds),
com freeze, uma abertura de Test, `compare`, `compare-constructions` e a métrica nova de
detecção precoce por episódio calculada a partir dos logits persistidos. Orquestração por
um notebook que funciona no Colab web e no VS Code com a extensão oficial (Drive montado
pelo comando da extensão; detecção de runtime por ambiente; sem `drive.mount` em célula).
Nada aqui altera modelo, gate, loss, otimizador, seleção, L, S ou hidden size; a 003/004
não é reexecutada. O disco local não comporta o dataset: aquisição, admissão e preparação
acontecem no runtime do Colab; localmente ficam fixtures, testes, importação e análise.

## Technical Context

**Language/Version**: Python 3.12; PyTorch 2.13.0; NumPy; pandas; scikit‑learn 1.9.0;
SQLite via stdlib; `urllib`/`http.client` da stdlib para o download com retomada. Nenhuma
dependência nova.

**Primary Dependencies**: as da 001–004. `uv` com `uv.lock` travado; `ruff`; `pytest`.

**Storage**: fora do Git: `data/raw/CSECICIDS2018-improved/{CSECICIDS2018_improved.zip,
csv/}` (no runtime do Colab; o zip também no Drive), preparação
`/content/scratch/cicids2018-improved-blocked-embargo-v1` (≈ 12–15 GB; persistida como
tar + sha256 em `MyDrive/ids-experiment/prepared/`), checkpoints no Drive. No Git:
`source-inventory.json`, `temporal-evidence.json`, `label-map.json`, perfis, fixture
pseudonimizada (`tests/fixtures/data/cicids2018_improved_sample.csv`), registro de
reconstrução, `results/cicids2018-*/…` (registros JSON, `predictions.npy` ≈ 1 MB por run),
análise.

**Dataset and Provenance**: CSE‑CIC‑IDS2018 (CSE + CIC/UNB; página oficial
`https://www.unb.ca/cic/datasets/ids-2018.html`; redistribuição permitida com citação),
na versão corrigida "improved" do DistriNet (`CSECICIDS2018_improved.zip`, 10 426 851 729
bytes, servidor datado 2023‑04‑03; documentação e código de rotulagem públicos). SHA‑256
medido no primeiro download e versionado; toda cópia posterior MUST reproduzi‑lo. Colunas
`Src IP`/`Dst IP` lidas apenas para derivar hashes salgados; nenhum IP em claro é gravado.

**Temporal Unit and Boundaries**: disponibilidade = início do flow em UTC com
microssegundos (método `cicids2018_utc_start_timestamp_v1`); rank int64 em microssegundos
desde a época; ordem (dia, rank, `flow_id`); segmentos de 300 s (= 3 × 10⁸ unidades de
rank); alvo `y[t]`; janela = os L flows anteriores da mesma chave no mesmo dia/arquivo,
terminando em t; padrão `[train ×5, gap, validation, gap, test, gap]`. Dia/arquivo são
intransponíveis. L = 256 (S = 64) e L = 1 como controle.

**Testing**: pytest unitário e integração sobre uma fixture sintética 2018 (cabeçalho
declarado, UTC/µs, `Attempted`) e sobre a amostra real pseudonimizada; testes dourados de
identidade das preparações 2017; teste de integridade científica estendido ao notebook novo.

**Target Platform**: MacBook (CPU/MPS) para testes e análise; Google Colab (Pro; **L4**,
CUDA) para aquisição, admissão, preparação e grade, a partir do navegador ou do VS Code com
a extensão oficial do Colab (≥ 0.2.1), código por bundle no Drive (ADR‑008).

**Project Type**: pipeline científico Python reutilizável com CLI e notebooks finos.

**Performance Goals**: PR‑AUC de Test e Recall/FPR no limiar de Validation, por família
(com e sem `Attempted`) e por grupo; detecção precoce por episódio (alvos até o primeiro
alarme; recall em k ∈ {1, 10, 100}); throughput e latência p50/p95/p99 por experimento no
mesmo dispositivo; custo de `audit`/`prepare` medido em um dia antes da preparação completa.

**Constraints**: preprocessing train‑only; Test aberto uma vez por experimento após freeze;
releituras registradas em `test-access.jsonl`; cinco seeds; janelas incompletas descartadas;
nenhum IP em claro; identidade portátil da preparação criada na primeira construção e
verificada nas seguintes; `train_stride` = menor ∈ {8, 16, 32} cuja extrapolação medida na
L4 mantenha a grade final ≤ 24 h de GPU, igual nos três perfis; grade inteira numa L4; disco
local sem o dataset; Drive com ≥ 30 GB livres (zip + preparação persistidos); orçamento
estimado de 3–5 sessões de Colab Pro.

**Scale/Scope**: ≈ 16 M flows em dez dias (a confirmar); 30 runs finais (três experimentos
× GRU e MC × seeds 42–46); preparação única de 300 s.

**Experiment Classification**: infraestrutura (admissão, schema, método temporal,
`attempted`, comandos `inventory`/`acquire`/`preparation-identity`/`early-detection`,
notebook) e pré‑registro. Fixtures, perfil de um dia e smoke de orçamento são
desenvolvimento. `cicids2018-embargo-L1`, `cicids2018-global-embargo-L256` e
`cicids2018-entity-L256` são finais após freeze e avaliação com Test intocado até então.

## Constitution Check

*GATE: avaliado antes da pesquisa e reavaliado após o design (Phase 1).*

| Gate | Pré‑pesquisa | Pós‑design | Evidência |
| --- | --- | --- | --- |
| Scientific validity | PASS | PASS | Experimento novo com dataset, preparação, ids e pré‑registro próprios (princípio I); quatro diferenças + detecção precoce fixadas na spec antes de qualquer download; predição registrada (nulo esperado); resultado nulo válido. Test aberto uma vez após freeze; `early-detection` e `compare-constructions` releem sob `require_test_opened`. |
| Temporal causality | PASS | PASS | Rank em microssegundos UTC (R‑05) torna a ordem exata; janela = L flows anteriores da mesma chave no mesmo dia; embargo entre partições; flows de Test só como contexto sem rótulo nas quatro condições da emenda 1.1.0, com o teste de MR‑302 da 004 rodando sobre a fixture 2018 (MR‑402). |
| Train-only learning | PASS | PASS | `Preprocessor.fit` só em Train; armazém transform‑only; class weight dos alvos de Train; `attempted.npy` nunca lido por treino/seleção; rótulos de Test −1 até a avaliação. |
| Fair comparison | PASS | PASS | GRU e MC compartilham preparação, índice, seeds, preprocessing, loss, seleção, limiar, avaliação; entre construções, conjunto comum de alvos com a diferença de Train declarada (MR‑404); entre datasets só leitura qualitativa. |
| Adaptation fidelity | PASS | PASS | Mecanismo v2 intocado; `docs/methodology/memory-caching-adaptation.md` só ganha a nota de que o dataset novo não altera a adaptação. |
| Reproducibility | PASS | PASS | Inventário, evidência, `label-map`, perfis e protocolo versionados; identidade portátil `--write/--expect` (SC‑402); cinco seeds com média e dispersão; checkpoints/retomada como na 004; bundle pinado a commit. |
| Data provenance | PASS | PASS | Origem CSE/CIC/UNB + correção DistriNet documentadas com artigo, URL, data, hash e correções (MR‑405); `acquire` verifica o hash antes de extrair; reconstrução `inventory → audit → prepare`; dataset fora do Git. Princípio VIII: segundo dataset admitido com pipeline funcional, justificativa (suporte de bot/infiltration) e escopo limitado à replicação. |
| Evaluation adequacy | PASS | PASS | Precision, Recall, F1, FPR, matriz, PR‑AUC, ROC‑AUC, recall por família (com/sem `Attempted`) e grupo, detecção precoce; custo medido por experimento no mesmo dispositivo (não comparável com a T4 da 004, declarado). |
| Code and shape contracts | PASS | PASS | `[B, L, F]`/`[B]` inalterados; F registrado no protocolo; lógica nova em módulos (`schema`, `temporal`, `acquisition`, `early_detection`) com testes; notebook só orquestra (contracts/notebook.md). |
| Scope and experiment status | PASS (VIII) | PASS (VIII) | Extensão do MVP (XIV) a um segundo dataset sob a permissão explícita do princípio VIII, sem emenda; nenhuma mudança de modelo/mecanismo; desenvolvimento (um dia, smoke, fixtures) nunca vira final (`freeze` recusa `development`). |
| Ethics and defensive purpose | PASS | PASS | Termos do CSE‑CIC‑IDS2018 (citação) e do DistriNet (citação do artigo) respeitados; IPs de laboratório só como hash salgado; fixture pseudonimizada; finalidade defensiva. |

Nenhum MUST é dispensado. Complexidade autorizada listada em Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/005-cicids2018-admission-grid/
├── spec.md
├── plan.md                      # este arquivo
├── research.md                  # R-01 … R-13
├── data-model.md                # fonte, schema, método temporal, preparação, episódios, perfis
├── quickstart.md                # validação ponta a ponta (local + Colab)
├── contracts/
│   ├── configuration.md         # source.kind cicids2018_improved, label_map, selected_files
│   ├── cli.md                   # inventory, acquire, preparation-identity, early-detection
│   └── notebook.md              # Colab web + VS Code: detecção, montagem verificada, células
├── checklists/requirements.md
└── tasks.md                     # /speckit-tasks (não criado aqui)
```

### Source Code (repository root)

```text
src/ids_experiment/
├── config.py                        # source.kind cicids2018_improved; label_map; selected_files (dev)
├── data/schema.py                   # cicids2018_improved_v1; ATTACKS/FAMILIES do DistriNet; attempted;
│                                    # family_groups(schema)
├── data/temporal.py                 # cicids2018_utc_start_timestamp_v1 (24h, UTC, µs); units_per_second
├── data/acquisition.py              # download_archive (Range, sha256), presets de inventário por dataset
├── data/audit.py                    # segundo método real; label-map; attempted; duplicatas; selected_files
├── data/preparation.py              # attempted.npy; rank_unit_seconds; label_map_hash; identidade portátil
├── data/split.py                    # segmento = (rank − first) // (segment_seconds × units)
├── data/sequences.py                # spans em segundos pelo fator de unidade
├── evaluation/evaluator.py          # recall por família excluindo Attempted; attempted no Test materializado
├── evaluation/early_detection.py    # NOVO: episódios + métrica a partir de predictions.npy
├── experiments/protocol.py          # freeze registra label_map_hash, attempted_policy, inventory_hash, unit
├── experiments/compare.py           # agregação com/sem Attempted; family_groups(schema)
├── experiments/tracking_records.py  # registro early-detection como comparação
└── cli.py                           # inventory, acquire, preparation-identity, early-detection

tests/fixtures/
├── cicids2018.py                    # NOVO: gerador sintético com o cabeçalho 2018 (UTC/µs, Attempted)
└── data/cicids2018_improved_sample.csv   # amostra real pseudonimizada (exportada no Colab, FR-412)
tests/unit/
├── test_source_schema.py            # schema 2018, rótulos, famílias, grupos por schema, códigos inalterados
├── test_temporal_method.py          # método UTC/µs; 2017 inalterado
├── test_temporal_split.py           # golden 2017; segmentos com fator de unidade
├── test_acquisition.py              # download com retomada e hash (servidor local)
├── test_early_detection.py          # NOVO: episódios e métrica
├── test_configuration.py            # kind/label_map/selected_files; invariante dos perfis finais
└── test_inventory_builder.py        # preset 2018; duplicatas; capture_id do nome
tests/integration/
├── test_cicids2018_protocol.py      # NOVO: cadeia completa sobre a fixture 2018 + identidade + early-detection
├── test_label_independence.py       # MR-302 sobre a fixture 2018
└── test_scientific_integrity.py     # notebook novo; nenhum IP em claro

configs/final/cicids2018-entity-L256.json, cicids2018-global-embargo-L256.json, cicids2018-embargo-L1.json
configs/development/cicids2018-one-day-audit.json, cicids2018-smoke.json
data/raw/CSECICIDS2018-improved/{source-inventory.json, temporal-evidence.json, label-map.json}
docs/adr/010-colab-from-vscode-extension.md
docs/adr/011-csecicids2018-improved-admission.md
docs/methodology/memory-caching-adaptation.md      # nota: dataset novo, mecanismo inalterado
notebooks/run_cicids2018_entity.ipynb              # orquestra aquisição → admissão → preparação → grade
scripts/export_fixture_sample.py, scripts/build_source_inventory.py (delega ao comando inventory)
results/validation/cicids2018-improved-blocked-embargo-reconstruction.json
results/cicids2018-entity/analysis.md
```

**Structure Decision**: mesma árvore da 001–004. A lógica nova entra em um módulo de
avaliação (`early_detection.py`), extensões pequenas e guardadas por testes dourados nos
módulos de dados, quatro comandos de CLI e um notebook. O caminho de 2017 permanece
byte‑idêntico (R‑13).

## Phase 0 — Research (concluída)

[research.md](research.md): R‑01 variante DistriNet; R‑02 aquisição e persistência;
R‑03 schema; R‑04 rótulos/famílias/`Attempted`; R‑05 método temporal em microssegundos;
R‑06 dias e identidade de flow; R‑07 escala da preparação e retomada; R‑08 orçamento e
`train_stride`; R‑09 detecção precoce; R‑10 notebook para VS Code; R‑11 fixtures; R‑12
tracking; R‑13 reuso sem mudança de comportamento. Itens **a confirmar na primeira sessão**
do Colab (cabeçalho exato, formato textual do timestamp, contagem de flows, tempo de
`audit`/`prepare`) têm tarefa própria antes de qualquer treino e não bloqueiam o desenho.

## Phase 1 — Design (concluída)

- [data-model.md](data-model.md): fonte admitida, schema, método temporal, preparação
  (`attempted.npy`, `rank_unit_seconds`, identidade portátil), perfis, episódios e relatório
  de detecção precoce, registros do protocolo, estado do notebook no Drive.
- [contracts/configuration.md](contracts/configuration.md),
  [contracts/cli.md](contracts/cli.md), [contracts/notebook.md](contracts/notebook.md).
- [quickstart.md](quickstart.md): suíte local, bundle, notebook nos dois ambientes,
  primeira sessão (aquisição/inventário/admissão/medição), preparação e identidade,
  orçamento, grade, importação.
- Contexto do agente: `CLAUDE.md` passa a apontar para este plano.

## Protocolo pré‑registrado da feature

| Parâmetro | 004 (referência histórica) | 005 |
| --- | --- | --- |
| Dataset | CICIDS2017 `GeneratedLabelledFlows` | CSE‑CIC‑IDS2018 corrigido (DistriNet) |
| Preparação | `cicids2017-blocked-embargo-v1` | `cicids2018-improved-blocked-embargo-v1` |
| Disponibilidade | início do flow, relógio 12 h, `-03:00`, segundos | início do flow, UTC, microssegundos |
| Split | blocos de 300 s, `[T×5, gap, V, gap, Te, gap]` | idêntico |
| Chave / alcance | `destination_host` e `global`; `file` | idêntico |
| Rótulo binário | ataque vs benigno | idem; `Attempted` = ataque da mesma família, categoria persistida |
| Seeds | 42, 43, 44 | 42, 43, 44, 45, 46 |
| `train_stride` | 8 | menor ∈ {8, 16, 32} com a grade ≤ 24 h de GPU na L4, medido por smoke antes do freeze, igual nos três perfis |
| Experimentos finais | `cicids-entity-L256`, `cicids-global-embargo-L256`, `cicids-embargo-L1` | `cicids2018-entity-L256`, `cicids2018-global-embargo-L256`, `cicids2018-embargo-L1` |
| Diferenças pré‑registradas | MC_ent − GRU_ent; GRU_ent − GRU_glob (comum); MC_glob − GRU_glob; GRU_glob256 − GRU1 | idênticas |
| Famílias / grupos | estrutura {brute_force, bot, dos_slow, portscan} vs controles {ddos, dos_fast, web_attack} | estrutura + `infiltration`; recall com e sem `Attempted` |
| Métrica adicional | — | detecção precoce por episódio — chave de destino (primário) e de origem (secundário), `Attempted` incluído — alvos até o primeiro alarme; recall em k ∈ {1, 10, 100} |
| Demais parâmetros | — | inalterados (modelo, gate v2, S = 64, loss, seleção por PR‑AUC, limiar de Validation, orçamento de epochs) |

## Riscos e mitigações

| Risco | Mitigação |
| --- | --- |
| Cabeçalho/formatos do zip diferem do esperado | `audit` falha cedo; ajuste do schema/evidência antes de qualquer treino (tarefa explícita); schema permanece `v1` porque nenhuma preparação existe |
| `prepare` de 16 M flows leva horas e o runtime cai | medição em um dia; tar + sha256 da preparação no Drive; identidade portátil verificada na restauração; perfilamento se > 4 h |
| Espaço no Drive abaixo do declarado (≥ 30 GB) | notebook mede e para antes de preparar (< 15 GB livres); zip e tar só são gravados após verificação de hash |
| Orçamento de treino (≈ 26 h na T4 com stride 8; L4 ≈ 2×) | regra pré‑registrada: smoke na L4 → menor `train_stride` ∈ {8, 16, 32} com a grade ≤ 24 h; grade inteira na L4 |
| Cobertura de `infiltration` por destino insuficiente | gate SC‑403 antes da grade; revisão registrada (por exemplo, chave alternativa) antes de treinar |
| `drive.mount` não suportado no VS Code | montagem sempre pelo comando da extensão ou pelo navegador; o notebook só verifica (ADR‑010) |
| Mudanças em `schema.py`/`temporal.py` afetarem 2017 | testes dourados de identidade dos manifestos e índices de 2017; runs da 003/004 congelados nunca são retreinados |

## Complexity Tracking

| Requirement or Complexity | Why Needed | Evidence / Simpler Alternative Rejected |
| --- | --- | --- |
| Comando `acquire` que baixa o dataset (a 002 proibia downloads em seus comandos) | O disco local não comporta 10,4 GB + CSVs; a aquisição tem de acontecer no runtime, com hash versionado e sem credencial | Download manual pelo navegador do Colab não é reproduzível nem verificável; a proibição da 002 era de escopo daquela feature |
| Rank em microssegundos com fator de unidade propagado a split/sequências (R‑05) | Timestamps UTC/µs do dataset; ordem exata remove a limitação intra‑minuto para este dataset | Rank em segundos + desempate por hash mantém 1 s de "futuro" na janela; coluna `sub_rank` no SQLite é mais invasiva |
| `attempted.npy` por partição e recall com/sem `Attempted` | Política pré‑registrada exige diagnóstico dos dois níveis | Sub‑famílias novas reordenariam `FAMILY_CODES` |
| Métrica de detecção precoce (módulo + comando) | Baseline congelada para a 006; PR‑AUC por flow satura | Calculá‑la depois na 006 seria ajuste pós‑hoc |
| Preparação persistida como tar no Drive | `prepare` de horas; runtime volátil | Preparar no Drive (FUSE) viola ADR‑008 §4; reconstruir a cada sessão custa horas |
| Notebook com bootstrap inline | O pacote só existe após o bundle ser clonado | Módulo Python para o bootstrap não estaria disponível antes do checkout |
