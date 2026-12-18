# Implementation Plan: Sequências por entidade com embargo entre partições

**Branch**: `main` | **Date**: 2026-09-15 | **Spec**: [spec.md](spec.md)

**Input**: `specs/004-entity-sequences/spec.md`

## Summary

Construir, como experimento novo e pré‑registrado, a infraestrutura que permite perguntar
se a memória de longo alcance ajuda quando a sequência tem estrutura por entidade: posição
`gap` no split por blocos (embargo), armazém de contexto por arquivo com features de todos
os flows e rótulos apenas das partições não‑Test, índice de sequência por chave de entidade
(`destination_host`; `source_host` só para ablação) com alcance `file`, diagnósticos de
cobertura e composição do contexto, logits por alvo persistidos e comparação entre
construções no conjunto comum de alvos. Nada aqui altera modelo, gate, loss, otimizador,
seeds, hidden size, L de referência, segmento do MC ou orçamento de epochs. A 003 não é
reexecutada e serve de controle negativo.

## Technical Context

**Language/Version**: Python 3.12; PyTorch 2.13.0; NumPy; pandas; scikit‑learn 1.9.0;
SQLite via stdlib. Nenhuma dependência nova.

**Primary Dependencies**: as da 001–003. `uv` com `uv.lock` travado; `ruff`; `pytest`.

**Storage**: fora do Git: `data/raw/CICIDS2017-GeneratedLabelledFlows` (fonte), preparação
`data/processed/cicids2017-blocked-embargo-v1` (e `-60s-v1`) com os artefatos da 003 mais
`context/` (`features.npy` float32 [N_all, 69], `index.sqlite`, `labels.npy` int8 com −1 em
Test, `keys.json`). No Git: perfis, `results/<experimento>/…` (registros JSON,
`predictions.npy` ≈ 1,6 MB por run de L = 256), análise.

**Dataset and Provenance**: CICIDS2017 (CIC/UNB), variante `GeneratedLabelledFlows`,
inventário e evidência temporal admitidos na feature 002; método de disponibilidade por
timestamp de início (ADR‑006). Colunas `Destination IP`/`Source IP` são lidas apenas para
derivar hashes salgados; IPs em claro não são gravados.

**Temporal Unit and Boundaries**: rank de disponibilidade = segundos desde a época do
início local do flow; ordem (rank, `flow_id`). Alvo `y[t]`; janela = os L flows anteriores
**da mesma chave** no mesmo origin block (arquivo, captura, dia), terminando em t. Arquivo,
captura e dia são intransponíveis. Com `history = file` a janela atravessa segmentos de
outra partição ou de gap **apenas como contexto sem rótulo**; a partição do alvo decide o
uso. Com `history = block` vale a regra da 003. L = 256 (S = 64) e L = 1 como controle.

**Testing**: pytest unitário e integração; fixtures de minuto para o split com `gap`;
fonte construída `entity_interleaved_v1` (três destinos intercalados) para índice por
entidade, cadeia completa com embargo, MR‑302 e ablação sem Test; teste dourado de
identidade do manifesto de split sem gap.

**Target Platform**: MacBook (CPU/MPS) para desenvolvimento e validação; Google Colab T4
(CUDA) para a grade final, código por bundle no Drive (ADR‑008), preparação em
`/content/scratch`.

**Project Type**: pipeline científico Python reutilizável com CLI e notebooks finos.

**Performance Goals**: PR‑AUC de Test e Recall/FPR no limiar de Validation, por família e
por grupo de famílias; throughput e latência p50/p95/p99 medidos no mesmo ambiente por
experimento; throughput do loader por entidade medido no smoke antes do Colab.

**Constraints**: preprocessing train‑only; Test aberto uma vez por experimento após freeze,
nunca para a ablação, e toda releitura posterior de rótulos de Test registrada em
`test-access.jsonl` com finalidade; três seeds; janelas incompletas descartadas (sem
padding); nenhum IP em claro (pseudonimização com sal público); identidade do split sem
gap idêntica à da 003; padrão de embargo terminando em `gap` (cíclico); ~3 sessões de
Colab T4.

**Scale/Scope**: 2.830.743 flows em oito arquivos; 18 runs finais (três experimentos × GRU
e MC × seeds 42, 43, 44) em L = 256/1; preparação secundária de 60 s opcional (P3).

**Experiment Classification**: infraestrutura (split com gap, armazém de contexto, índice
por entidade, diagnósticos, comparação entre construções), perfis e pré‑registro. Execuções
sobre fontes construídas e a ablação por origem são desenvolvimento. `cicids-entity-L256`,
`cicids-global-embargo-L256` e `cicids-embargo-L1` são finais após freeze e avaliação com
Test intocado até então.

## Constitution Check

*GATE: avaliado antes da pesquisa e reavaliado após o design (Phase 1).*

| Gate | Pré‑pesquisa | Pós‑design | Evidência |
| --- | --- | --- | --- |
| Scientific validity | PASS | PASS | Experimento novo com id, preparação e pré‑registro próprios (princípio I), motivado por resultado observado no Test da 003; quatro diferenças fixadas na spec; resultado nulo é válido. Test não abre antes do freeze; a ablação nunca abre Test (`freeze` recusa `source_host`). |
| Temporal causality | PASS sob emenda 1.1.0 | PASS sob emenda 1.1.0 | Janela = L flows anteriores da mesma chave, rank ≤ alvo, dentro de arquivo/captura/dia (MR‑301/302). Linhas de features de flows de Test entram apenas como contexto causal sem rótulo de alvos não‑Test (R‑02), nas quatro condições do princípio I v1.1.0: histórico contínuo da mesma entidade/arquivo, transform‑only com estado de Train, nenhum rótulo/alvo/estatística de Test lido (atrás de `open_test_access`), condição declarada na spec, aqui, no protocolo congelado (T317) e na análise (T345), com o teste de MR‑302 (T321). Limitação intra‑minuto permanece declarada. |
| Train-only learning | PASS | PASS | `Preprocessor.fit` continua só em Train; `context/features.npy` é transform‑only; class weight vem dos alvos de Train; MR‑302 (spec) testado em T321: rótulos de gap/Test alterados ⇒ índice de Train, treino, class weight e seleção idênticos; rótulos de Validation alterados ⇒ índice de Train, class weight e loss de treino por epoch idênticos (seleção lê Validation por desenho). |
| Fair comparison | PASS | PASS | GRU e MC compartilham preparação, índice, seeds, preprocessing, loss, seleção, limiar e avaliação; entre construções, mesma preparação com embargo e comparação primária no conjunto comum de alvos (FR‑307, MR‑306); perfis diferem só em `key` e `length`. |
| Adaptation fidelity | PASS | PASS | Nenhuma mudança no mecanismo; `docs/methodology/memory-caching-adaptation.md` ganha a nota de que a sequência por entidade é decisão de domínio NIDS, não do artigo original. |
| Reproducibility | PASS | PASS | `key`, `history`, padrão com gap, descartes do embargo e perda por janela incompleta na configuração efetiva, em `sequence-<split>.json` e no protocolo congelado (FR‑312); hash de chave com sal declarado; índice por entidade determinístico e hashado por `flow_id` dos alvos. |
| Data provenance | PASS | PASS | Inventário e evidência da 002 inalterados; preparação nova com identificador próprio (FR‑309), reconstruível por `prepare`; IPs só como hash. |
| Evaluation adequacy | PASS | PASS | Precision, Recall, F1, FPR, matriz, PR‑AUC, ROC‑AUC, recall por família e por grupo (estrutura esperada vs. controles); custo medido por experimento no mesmo dispositivo. |
| Code and shape contracts | PASS | PASS | Contratos `[B,L,F]` e `[B]` inalterados; gather `features[context_positions]` produz `[L,F]`; testes de índice (só a mesma chave, ordem, fronteiras, descarte, determinismo, igualdade `global`+`block` com a 003). |
| Scope and experiment status | PASS | PASS | Binário, CICIDS2017, GRU vs GRU+MC; "sequências por host" e "faixa de guarda" eram exclusões da 003 trazidas para o escopo por esta spec com justificativa; nenhum item do MVP excluído pela constituição XIV é introduzido. |
| Ethics and defensive purpose | PASS | PASS | Dados públicos; IPs de laboratório minimizados por hash salgado (XVII); finalidade defensiva (estado por vítima). |

Nenhum MUST é dispensado. O uso de features de Test como contexto sem rótulo é coberto pela
emenda 1.1.0 do princípio I (2026-09-15), aprovada para esta feature; a complexidade que
ela autoriza está em Complexity Tracking, e a condição (d) da emenda é cumprida pela spec
(§Authority, FR‑304, MR‑302), por este plano, pelo protocolo congelado e pela análise.

## Project Structure

### Documentation (this feature)

```text
specs/004-entity-sequences/
├── spec.md
├── plan.md                      # este arquivo
├── research.md                  # R-01 … R-10
├── data-model.md                # entidades, artefatos e regras
├── quickstart.md                # validação ponta a ponta
├── contracts/
│   ├── configuration.md         # split.pattern gap; sequence.key/history; registros
│   └── cli.md                   # sequence-report, compare-constructions, compare --partition, inspect --targets
└── tasks.md                     # /speckit-tasks (não criado aqui)
```

### Source Code (repository root)

```text
src/ids_experiment/
├── config.py                        # gap em split.pattern; sequence.key/history (opcionais, defaults);
│                                    # source_host ⇒ development; history=block ⇒ key=global
├── data/split.py                    # posição gap: flows fora da tabela; seção embargo no manifesto
├── data/schema.py                   # entity_key(); FAMILY_CODES + dos_slow/dos_fast; FAMILY_GROUPS
├── data/preparation.py              # armazém context/ (features, index.sqlite, labels −1 em Test, keys.json)
├── data/context.py                  # NOVO: escrita/leitura do armazém; listas por chave; entity_key hashing
├── data/sequences.py                # EntitySequenceIndex (entity_history_v1) e dataset por gather;
│                                    # TrainingInputs/TestInputs.load(key=, history=)
├── data/synthetic.py                # variante entity_interleaved_v1 (colunas de IP sintéticas)
├── data/audit.py                    # método sintético da nova variante
├── evaluation/evaluator.py          # predictions.npy/json; coverage de Test; recall_by_family_group
├── evaluation/inspection.py         # índices por entidade; entity_key/span por amostra; --targets
├── evaluation/sequence_report.py    # NOVO: composição do contexto; Test só após require_test_opened
├── experiments/compare.py           # recall por grupo; compare --partition validation (ablação)
├── experiments/construction.py      # NOVO: compare-constructions no conjunto comum de alvos
├── experiments/protocol.py          # freeze registra key/history/embargo/coverage; recusa source_host
├── experiments/records.py           # sequence-<split>.json com coverage/span; fingerprint inclui key/history
├── experiments/tracking_records.py  # colunas/seções novas (grupo de famílias, cobertura)
└── cli.py                           # sequence-report, compare-constructions, flags novas

tests/unit/
├── test_temporal_split.py           # gap: descartes, partição vazia, identidade sem gap (dourado)
├── test_entity_keys.py              # NOVO: hash salgado, ausência de IP em claro e nas features
├── test_entity_sequences.py         # NOVO: índice por chave: só a mesma chave, ordem, fronteiras,
│                                    # descarte, determinismo, global+block ≡ 003, stride por chave
├── test_context_store.py            # NOVO: armazém sem rótulos de Test; gather [L,F]
├── test_configuration.py            # campos novos e guardas
└── test_synthetic.py                # entity_interleaved_v1
tests/integration/
├── test_entity_protocol.py          # NOVO: cadeia completa com embargo e destination_host, GRU e MC,
│                                    # freeze, evaluate, compare, compare-constructions no conjunto comum
├── test_label_independence.py       # NOVO: MR-302 (rótulos de gap/Test e de Validation alterados)
├── test_scientific_integrity.py     # Test guardado por labels/families; ablação não abre Test
└── test_cli_contract.py             # comandos novos

configs/final/entity-L256.json, global-embargo-L256.json, embargo-L1.json
configs/final/entity-60s-L256.json, global-embargo-60s-L256.json, embargo-60s-L1.json   # P3
configs/development/entity-source-ablation.json, probe-entity-L64.json
docs/adr/009-entity-sequences-and-partition-embargo.md
docs/methodology/memory-caching-adaptation.md      # nota sobre sequência por entidade
notebooks/run_cicids2017_entity.ipynb              # orquestra a grade sobre a preparação com embargo
results/cicids-entity/analysis.md                  # diferenças pré-registradas
```

**Structure Decision**: mesma árvore da 001–003. A lógica nova entra em dois módulos
novos de dados (`context.py`, índice por entidade dentro de `sequences.py`), um de avaliação
(`sequence_report.py`) e um de experimentos (`construction.py`); o resto são extensões
mínimas dos módulos existentes. O caminho `block_offsets_v1` da 003 permanece intocado e
coberto pelos testes atuais.

## Protocolo pré‑registrado da feature

| Parâmetro | 003 (referência histórica) | 004 |
| --- | --- | --- |
| Preparação | `cicids2017-blocked-v1` | `cicids2017-blocked-embargo-v1` (P3: `-60s-v1`) |
| Split | blocos de 300 s, `[T,T,T,T,T,V,Te]` (71/14/14) | blocos de 300 s, `[T,T,T,T,T,gap,V,gap,Te,gap]` (50/10/10, 30 % descartado; `gap` final porque o padrão é cíclico) |
| Limitações declaradas na análise | intra‑minuto; Validation adjacente a Train | intra‑minuto; embargo isola alvos e não contexto; Train difere entre construções; sobreposição de partições 003 → 004 medida cega a rótulos |
| Chave de sequência | ordem global | `destination_host` (principal), `global` (mesmo split), `source_host` (ablação, dev) |
| Alcance do histórico | bloco (partição × arquivo) | `file` nos finais; `block` disponível e idêntico à 003 |
| Janelas incompletas | bloco curto descartado | alvo sem L flows anteriores da chave descartado; cobertura reportada |
| Experimentos finais | `cicids-reference-L{1,16,256}` | `cicids-entity-L256`, `cicids-global-embargo-L256`, `cicids-embargo-L1` |
| Diferenças pré‑registradas | MC256 − GRU256; GRU256 − GRU1 | MC_ent − GRU_ent; GRU_ent − GRU_glob (conjunto comum); MC_glob − GRU_glob; GRU_glob256 − GRU1 |
| Famílias | recall por família | grupos: estrutura esperada {brute_force, bot, dos_slow, portscan} vs. controles {ddos, dos_fast, web_attack} |
| Demais parâmetros | — | inalterados (modelo, gate v2, S = 64, seeds, loss, seleção por PR‑AUC, limiar de Validation) |

## Complexity Tracking

| Requirement or Complexity | Why Needed | Evidence / Simpler Alternative Rejected |
| --- | --- | --- |
| Armazém de contexto com features de Test legíveis antes do freeze (R‑02; emenda constitucional 1.1.0, princípio I) | `history = file` exige o histórico da vítima em qualquer partição; blocos de Validation/Test têm um único segmento | Excluir Test do contexto abriria buracos nas janelas de Train e tornaria a construção diferente por partição; restringir ao bloco deixaria janelas completas quase só para vítimas de DoS. Rótulos de Test seguem inacessíveis; teste de integridade reformulado (T318) |
| Chave de entidade em `context/index.sqlite`, não em `split-index.sqlite` (R‑03) | FR‑301 exige `split_hash` idêntico à 003 sem gap | Coluna nova no índice de split mudaria o hash de todas as preparações |
| Logits por alvo persistidos por avaliação (R‑06) | comparação no conjunto comum de alvos sem reabrir Test | Reavaliar checkpoints sobre a interseção abriria Test duas vezes |
| Segunda leitura de `sequence-<split>.json` com cobertura/intervalo fora do hash (R‑05) | FR‑305/306 exigem cobertura por família e intervalo coberto | Incluir no hash faria o índice depender de rótulos |
| Códigos de família `dos_slow`/`dos_fast` acrescentados (R‑10) | FR‑310 separa DoS lento (estrutura) de hulk/goldeneye (controle) | Reordenar códigos quebraria a leitura de `families.npy` da 003 |
