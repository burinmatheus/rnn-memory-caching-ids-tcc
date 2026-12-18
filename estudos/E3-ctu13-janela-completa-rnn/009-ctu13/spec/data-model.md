# Data Model — Feature 009

Entidades, campos e regras de validação. Os registros selados usam `_sealed` / `_read_sealed`
de `ids_experiment.experiments.records` (campo `record_hash` ou o hash nomeado, `schema_version =
1`).

| Entidade | Campos | Regras |
| --- | --- | --- |
| **Inventário da aquisição** (`acquisition-inventory.json`, selado: `inventory_hash`) | data da aquisição e, por cenário (1–13): captura (`Botnet-<41+n>`), URL do diretório, nome do arquivo, URL, tamanho e sha256; `source_identity` | Exatamente um `.binetflow` por cenário (R‑02); uma restauração com outro sha256 falha com `SOURCE_MISMATCH`. `source_identity` (cenário, arquivo e sha256, sem a data) é o que a admissão sela |
| **Evidência temporal** (`temporal-evidence.json`, selado: `evidence_hash`) | por cenário: linhas, contagens por número de campos, primeiro e último `StartTime`, fração de pares fora de ordem, lacunas maiores que 60 s (com a marca das que abrem bloco) e os blocos | Sem leitura de rótulo; linha com outro número de campos falha com `SCHEMA_MISMATCH` |
| **Flow admitido** (`admitted/arrays/*.npy`) | por posição: `scenario` (int8), `start_us` (int64), `row` (linha de origem), `block` (int32), `src_host` e `dst_host` (códigos de hosts internos, −1 = externo; nunca features), `numeric` (float64 `[n, 8]`, ausentes NaN) e `categorical` (os textos de `Proto`, `Dir` e `State` como códigos de um dicionário por coluna) | Ordem por cenário, `StartTime`, linha; sem a coluna `Label` |
| **Relatório da admissão** (`admission.json`, selado: `admission_hash`) | `profile_hash` (seções `source` e `admission`), `source_identity`, `evidence_hash`, arquivos, contagens por cenário (lidas, admitidas, com extremo interno), colunas retidas e excluídas com o motivo, chave de ordem, hosts internos por cenário e o sha256 de cada array | Fixado antes da partição |
| **Partição selada** (`admitted/partition/`) | `partition.json` (selado: `partition_hash`) com o `admission_hash`, o papel de cada cenário, a regra e os metadados publicados usados (família, bots, flows); `partition.npy` (0 Train, 1 Validation, 2 Test) alinhado às posições | Selada antes de qualquer leitura de rótulo (R‑05) |
| **Rótulos** (`admitted/labels/`) | `class` em int8 (−2 sentinela de Test, −1 contexto, 0 normal, 1 botnet, 2 botnet C&C); `labels.json` (selado: `labels_hash`) com o mapa (`label_map_hash`), as contagens por cenário e classe, a comparação com a tabela publicada e os prefixos lidos | Lidos só com a partição selada (`LABELS_BEFORE_SEAL`) e só em Train e Validation; valor fora do mapa falha com `UNKNOWN_LABEL`; cenário com C&C publicado e nenhum lido falha com `CC_PATTERN_MISMATCH` |
| **Preprocessing** (`admitted/targets/preprocessor/` + `preprocessor_hash`) | o estado do `Preprocessor` importado (medianas, máscaras, média, escala) sobre as numéricas e os vocabulários de `Proto`, `Dir` e `State` | Ajustado só nas linhas dos cenários de Train; nunca reajustado; F final registrado |
| **Histórico por host** (`admitted/targets/`) | `history` + `offsets` (posições de cada host `(cenário, endereço)` nos dois extremos, em ordem); `target_host`, `target_index` e `prior_in_block` dos alvos | A janela de L é `history[target_index − L + 1 : target_index + 1]`; nunca atravessa cenário nem bloco |
| **Alvos elegíveis** (`admitted/targets/{train,validation,test}.npy`, `train-gate.npy`, `validation-gate.npy`; `targets.json`, selado: `targets_hash`) | por partição: as posições elegíveis (≥ `max_length` − 1 anteriores no bloco) e, em Train e Validation, a marca do conjunto do gate; coberturas por cenário, partição, classe e conjunto do gate; hosts positivos e negativos por partição | Alvos só `From-*` (classe 0, 1 ou 2), na janela do `SrcAddr`; o mesmo conjunto para todo L; o Test só tem as posições candidatas, sem rótulo, na etapa 0 |
| **Distâncias** (`distances.json`, selado) | por alvo positivo do conjunto do gate em Train e Validation: as posições até o C&C mais recente do host no bloco, ou −1; resumos por partição, por cenário e `train_and_validation` (o `summarize` da 008) | Nunca lê Test |
| **Run do teto** (`ceiling009-L<L>/<run>/`) | os campos do `run.json` da 005/007/008 | Mesma máquina de estados (`read_run` / `transition_run`) |
| **Métricas do gate** (`ceiling009-L<L>/<run>/gate-metrics.json`, selado) | PR‑AUC, ROC‑AUC, FPR e Recall por cenário no conjunto do gate da Validation inteira, no checkpoint selecionado | Uma avaliação por run; só Validation |
| **Evidência do gate** (`gate-evidence.json`, selado) | `evidence_scope` (`full` ou `distances_only`), as condições (i), (ii) e (iii) com os números (a (i) marcada `not_evaluated` em `distances_only`) e o resultado de cada uma | Gerada depois das distâncias (e dos 15 runs, se `full`) |
| **Decisão do gate** (`gate-decision.json`, selado) | decisão, referência à spec, data e o hash da evidência | Escrita pelo pesquisador; `approved` exige evidência `full` que não reprova; sem decisão aprovada, a etapa 2 recusa rodar |
| **Experimento da etapa 2** (`grid009-L<L>/`) | os registros da 007/008: runs, protocolo congelado (`test_kind = "ctu13_test"`), acessos ao Test, avaliações, comparação, inspeção | Só com o gate aprovado; uma leitura dos rótulos de Test por experimento |

## Transições

```text
aquisição → evidência temporal → admissão → partição selada → rótulos (Train, Validation)
         → hosts e alvos → distâncias
         → [ponto de decisão: (ii) ou (iii) reprova?]
              sim → evidência distances_only → decisão "rejected" → análise nula; Test nunca lido
              não → smoke de orçamento → teto (15 runs) → métricas do gate → evidência full
                    → [decisão do pesquisador]
                         aprovado → grade GRU vs GRU+MC → freeze → evaluate → compare
                         reprovado → análise nula; Test nunca lido
```
