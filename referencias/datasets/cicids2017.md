# CICIDS2017: origem, schema e gate temporal

## Fonte inicial e obtenção

A fonte real é o **CICIDS2017** do Canadian Institute for Cybersecurity, University of New
Brunswick. A [página oficial](https://www.unb.ca/cic/datasets/ids-2017.html) descreve o
conjunto e suas modalidades de distribuição. Duas variantes são reconhecidas: a
**GeneratedLabelledFlows** (`TrafficLabelling /`, 85 colunas com Flow ID, IPs, portas,
protocolo e `Timestamp`) é a variante **admissível** para treino temporal desde a
ADR-006; a **MachineLearningCSV** (`MachineLearningCVE/`, 79 colunas, sem colunas
temporais) é apenas inventariável. Não inferir que as variantes possuem as mesmas colunas.

A página disponibiliza dados para pesquisa e orienta a citação do trabalho do dataset.
Consultar seus termos na obtenção; não redistribuir arquivos com permissões presumidas.
Download é opcional e não há automação do formulário da UNB. Uma resposta HTML não é ZIP.

O pesquisador deve registrar a **data real** de obtenção com offset, página oficial,
instituição, variante, versão informada (ou null com source_version_reason), encoding e
hashes. Não preencher uma data fictícia nem usar a data da implementação como data de download.

### Cópias locais recebidas em 2026-09-12

| Variante | Arquivo | SHA-256 | Chegada à máquina do pesquisador | Admissão |
| --- | --- | --- | --- | --- |
| MachineLearningCSV | `dataset/MachineLearningCSV.zip` (235.102.953 B, 8 CSV sob `MachineLearningCVE/`) | `c3f26274…7928` | `2026-09-12T14:36:44-03:00` | inventariável; **`unverified` (`NO_AVAILABILITY_FIELD`)** |
| GeneratedLabelledFlows | `dataset/GeneratedLabelledFlows.zip` (283.876.488 B, 8 CSV sob `TrafficLabelling /`, com espaço final; MD5 `5ca3f8f6…9973` igual ao publicado) | `7bdbef28…a27a` | `2026-09-12T15:06:25-03:00` | **`verified`** pelo método `cicids2017_start_timestamp_v1` (ADR-006) |

Canal declarado: servidor oficial de distribuição da CIC/UNB vinculado à página oficial —
**confirmado pelo pesquisador em 2026-09-13**. Os inventários mantêm `researcher_confirmed=false`
como o valor vigente na auditoria (mudar o campo altera `inventory_hash` e, portanto, a
identidade da preparação admitida); a confirmação está registrada em
`results/validation/cicids2017-admission.json#researcher_confirmation` e será refletida no
inventário na próxima auditoria/preparação. Os ZIPs ficam em
`dataset/` (git-ignorado) e foram extraídos com `extract_zip`, somente leitura, em
`data/raw/CICIDS2017/` e `data/raw/CICIDS2017-GeneratedLabelledFlows/`. Os inventários e as
evidências temporais (`source-inventory.json`, `temporal-evidence.json`) são pequenos,
versionados ao lado dos originais e gerados por `scripts/build_source_inventory.py`, que
mede os bytes e exige a proveniência por argumento — não certifica nada.

Fatos medidos, comuns às duas variantes: 2.830.743 linhas de dados, idênticas arquivo a
arquivo; coluna `Fwd Header Length` duplicada (posições 40/61 na variante com identidade),
**igual em 100 % das linhas**; arquivo `Thursday-WorkingHours-Morning-WebAttacks` em cp1252
(byte 0x96 = "–" nos labels) e, na GeneratedLabelledFlows, seguido de 288.602 linhas
totalmente vazias. Na MachineLearningCSV o mesmo separador aparece como U+FFFD, registrado
como alias explícito de label. Diagnósticos completos em
`results/validation/cicids2017-source-diagnostics.json` e
`results/validation/cicids2017-generatedlabelledflows-diagnostics.json`; relatório de
admissão em `results/validation/cicids2017-admission.json`.

## Inventário e integridade

source-inventory.json segue SourceInventory em
[data-model.md](../../specs/001-reproducible-gru-mc-pipeline/data-model.md).
selected_files é ordenada por caminho relativo, com SHA-256, size_bytes, rows, encoding,
schema normalizado, capture_id, boundary_id e completeness_evidence textual verificável.
inventory_hash é o SHA-256 do JSON canônico sem o próprio campo de hash.
Arquivos originais são somente leitura; ZIPs são extraídos em diretório temporário novo.
A numeração de original_row_number começa em zero na primeira linha **de dados**.

A seleção full de qualquer variante espera os oito nomes abaixo (comparação sem diferença
entre maiúsculas/minúsculas; subdiretórios são admitidos e seus nomes preservados
literalmente, inclusive o espaço final de `TrafficLabelling `):

- Monday-WorkingHours.pcap_ISCX.csv
- Tuesday-WorkingHours.pcap_ISCX.csv
- Wednesday-workingHours.pcap_ISCX.csv
- Thursday-WorkingHours-Morning-WebAttacks.pcap_ISCX.csv
- Thursday-WorkingHours-Afternoon-Infilteration.pcap_ISCX.csv
- Friday-WorkingHours-Morning.pcap_ISCX.csv
- Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv
- Friday-WorkingHours-Afternoon-DDos.pcap_ISCX.csv

O registro é uma restrição de ingestão desta versão, não uma prova de integridade dos bytes
públicos. Embalagens diferentes exigem inventário e revisão explícita; não renomear arquivos
para contornar o gate. CSV único ou seleção reduzida exige selection_kind=subset e
experiment_kind=development. Uma cópia byte a byte de um arquivo sob outro nome é rejeitada.
A quantidade declarada no inventário é confrontada com a leitura, não usada como certificado.

## Schemas cicids2017_numeric_v1 e v2

Headers são normalizados por trim, minúsculas e espaços internos. Colisão de nomes,
largura de linha incompatível, Label ausente/vazio/desconhecido e CSV truncado são erros.
Não renomear automaticamente headers duplicados. A lista explícita em
[src/ids_experiment/data/schema.py](../../src/ids_experiment/data/schema.py) define features
estatísticas, labels e aliases suportados; novas variantes precisam de revisão versionada.

`cicids2017_numeric_v2` (ADR-006) é a revisão que aceita **exatamente** a colisão
`fwd header length` registrada em `SCHEMAS[...]["duplicate_columns"]`: a primeira ocorrência
é feature, a segunda é excluída e a auditoria verifica que as duas colunas são iguais linha
a linha (`DUPLICATE_COLUMN_DIFFERS` caso contrário). Qualquer outra colisão continua erro;
`v1` permanece intacto e rejeita o header real. Os 85 headers da GeneratedLabelledFlows
resultam em 77 features numéricas de entrada (`preprocessor.json#input_names`); colunas
constantes no Train podem ser removidas depois, como antes. Encoding é declarado por
arquivo no inventário e lido em modo estrito; linhas totalmente vazias só são toleradas
**após** a última linha de dados, contadas em `rows_blank_trailing` e confrontadas com os
bytes — uma linha vazia antes de dados continua sendo CSV malformado.

BENIGN é 0; ataques reconhecidos pelo registro são 1. Flow ID, IPs, portas, timestamp,
identidade de captura e ordem de disponibilidade nunca entram no modelo. NaN, infinitos
e texto em features numéricas tornam-se ausências, com contagem explícita pela rotina
numeric_features; nenhum flow é descartado por esses valores. Imputação/normalização
serão ajustadas exclusivamente no Train, na fase de preparação.

O [código público de FlowFeature](https://raw.githubusercontent.com/ahlashkari/CICFlowMeter/master/src/main/java/cic/cs/unb/ca/jnetpcap/FlowFeature.java)
ajuda a interpretar famílias de estatísticas, mas a versão atual **não certifica** o
exportador usado nos arquivos de 2017. Encoding e semântica da variante devem ser comprovados.

## Disponibilidade: estrutura não equivale a causalidade

TemporalEvidence liga a declaração aos bytes do inventário e ao exportador. No modo
verified_order, um TemporalOrderManifest referencia JSONL com apenas flow_id e
availability_rank, hash do JSONL, método/versão e referências não vazias.
A cobertura de IDs é exata, sem duplicados, ausentes ou estranhos. Ranks são inteiros
globais não negativos; a implementação inicial limita-os ao intervalo int64 não negativo,
rejeitando valores maiores explicitamente. A checagem usa SQLite temporário para não
manter milhões de identidades em dicionários Python.

Lacunas são estruturalmente aceitas. Empates só significam simultaneidade quando o método
a comprovar; desempate por flow_id não inventa informação temporal. A posição física no
JSONL não é evidência. Nome de arquivo, posição de linha, timestamp de início e
start+duration isolados não demonstram quando todas as features estavam disponíveis.
AM/PM ambíguo, relógios incomparáveis, unidade desconhecida e baixa precisão permanecem
insuficientes. Não usar labels ou distribuição de Test para aprovar a fonte.

Métodos implementados:

| method_id / versão | Escopo e fundamento | Verificações metodológicas |
| --- | --- | --- |
| synthetic_delayed_bit_v1 / 1 | Somente dados construídos pelo gerador do projeto; disponibilidade é o índice global criado durante a geração. | Regeração exata dos bytes a partir dos parâmetros/seeds; identidade de cada linha e rank esperado; fronteiras de blocos; ausência de empates. |
| cicids2017_start_timestamp_v1 / 1 | Somente `source.kind=cicids2017` com coluna `timestamp` (GeneratedLabelledFlows). Disponibilidade = **início** do flow (`Timestamp` do CICFlowMeter), sob regras declaradas em `temporal-evidence.json` (ADR-006). | Parse de 100 % dos timestamps pelos formatos declarados por arquivo; hora bruta em 1..12; uma data por arquivo igual ao `capture_id`; resolução declarada = observada; instante local após a regra de 12 h dentro da faixa plausível; sobreposição entre arquivos do mesmo dia ≤ resolução; colunas duplicadas iguais; linhas vazias finais iguais às declaradas; contagem de grupos de simultaneidade. |
| Qualquer outro | Sem validador científico aprovado nesta versão. | unverified mesmo com hashes e estrutura corretos; não permite preparar ou treinar. |

Os dois métodos nunca se cruzam: aplicar o sintético a fonte real, ou o real a fixture
construída, é contradição (`rejected`).

### Método `cicids2017_start_timestamp_v1`: fatos medidos e pressupostos declarados

| Item | Origem | Valor / regra | Limitação |
| --- | --- | --- | --- |
| `Timestamp` = início do flow | **pressuposto declarado** (fonte pública do CICFlowMeter; decisão do pesquisador em 2026-09-12) | `semantics=flow_start`; `Flow Duration` não entra no rank | as features do flow só existem em `início + duração`; nenhuma alegação de "tempo real" decorre dos experimentos |
| Fuso | **pressuposto declarado** | offset fixo `-03:00` (ADT, Fredericton, julho/2017) | não consta nos bytes |
| Relógio de 12 h sem AM/PM | **medido** (horas brutas só de 1 a 12 em 100 % das linhas) | regra `1..7 ⇒ +12 h; 8..12 permanecem`, verificada pela faixa plausível `08:00–18:00` local | a regra é verificável apenas indiretamente; faixas observadas 08:42–17:10 |
| Formatos e resolução | **medido** | `d/M/yyyy H:mm` (minuto) em sete arquivos; `dd/MM/yyyy HH:mm:ss` (segundo) na segunda-feira | empates exatos: 27.965 grupos de simultaneidade, maior com **46.216 flows** (um minuto da sexta-feira PortScan) |
| Ordem física | **medido** | irrelevante para o método: dias inteiros entrelaçados linha a linha, meio-dias ordenados por início | — |
| Fronteiras | **medido + regra** | `[file, capture_day]`; manhãs terminam 12:59 e tardes começam 13:00 (sobreposição 0 s) | blocos por arquivo/dia; janelas nunca cruzam |
| Rank | regra | `int(epoch_seconds(início local))`; chave `(dia, instante, flow_id)` | `flow_id` só torna a ordem determinística; dentro de um grupo não há ordem temporal |

Consequência para as sequências: com resolução de minuto, uma janela de 256 flows fica
frequentemente inteira dentro de um ou dois grupos de simultaneidade; a "ordem" que a
rede vê dentro do grupo é canônica, não temporal. Isso vale igualmente para GRU e GRU + MC
e deve ser declarado em qualquer interpretação de dependência temporal.

Medido na preparação admitida (feature 003, ADR‑007): 57% das janelas de Train e 75% das
de Validation ficam inteiras dentro de um único grupo; o intervalo coberto por uma janela
tem mediana 0 s e percentil 95 de 60 s. Como a ordem dentro do grupo é o hash do flow_id,
uma janela pode conter flows do mesmo minuto iniciados **depois** do alvo, até 59 s; a
causalidade vale na resolução do minuto. Cada índice de sequência registra essa
estatística em `availability_span`.

### Split de referência: blocos de tempo dentro de cada arquivo

Sob o split global 70/15/15 da feature 001, as famílias de ataque ficavam separadas por
partição: Train com Patator, DoS, Heartbleed, Web e parte de Infiltration; Validation com
2.352 positivos (14 Infiltration, 1.966 Bot, 372 PortScan) em 428.253 flows; Test, inferido
do cronograma público sem ler a partição, apenas com PortScan e DDoS. A referência passou a
`blocked_temporal_segments_v1`: segmentos de 300 s dentro de cada arquivo e dia seguem o
padrão `[train ×5, validation, test]` a partir do primeiro rank do arquivo. A partição é
função só do rank, então grupos de simultaneidade nunca são divididos e janelas continuam a
não cruzar arquivo, dia ou partição. Train deixa de preceder globalmente Validation e Test;
a adjacência entre segmentos é limitação declarada. Detalhes em
[specs/003-reference-protocol-revision/research.md](../../specs/003-reference-protocol-revision/research.md).

### Embargo entre partições e preparação `cicids2017-blocked-embargo-v1` (feature 004)

A feature 004 ([ADR-009](../adr/009-entity-sequences-and-partition-embargo.md)) acrescenta
a posição `gap` ao padrão do split por blocos: `[train ×5, gap, validation, gap, test, gap]`
(nominal 50/10/10 com 30 % descartado; o `gap` final cobre a fronteira entre ciclos, porque
o padrão é cíclico dentro de cada arquivo). Os flows dos segmentos `gap` não são alvo de
nenhuma partição, ficam fora de `split-index.sqlite` e são contados por arquivo na seção
`embargo` de `split.json`. Um padrão sem `gap` produz exatamente o manifesto e o hash da
003 (teste dourado). A preparação com embargo tem identificador próprio,
`data/processed/cicids2017-blocked-embargo-v1` (e `-60s-v1` para segmentos de 60 s), e
nunca reutiliza diretórios ou hashes da 003.

Com `sequence.history = file` a preparação grava também o **armazém de contexto**
`context/`: `features.npy` (float32, transform‑only com o preprocessing ajustado só no
Train, todos os flows de cada arquivo em ordem de admissão — inclusive gap e Test),
`index.sqlite` (posição, origin block, rank, partição do flow, posição na partição e as
chaves de entidade) e `labels.npy` (0/1 para train, validation e gap; **−1 para Test,
permanentemente**; lido apenas por `sequence-report`). As linhas de features de Test servem
somente como contexto causal sem rótulo de alvos que não são de Test (constituição I,
emenda 1.1.0); `test/labels.npy` e `test/families.npy` continuam escritos apenas por uma
avaliação autorizada.

### Chave de entidade em hash

As colunas `Destination IP` e `Source IP` continuam fora das features (identificadores). A
feature 004 as lê apenas para derivar a **chave de entidade**
`sha256("ids-experiment-entity-v1:" + valor.strip())[:32]` (128 bits), gravada em
`context/index.sqlite` e declarada em `context/keys.json` (função, sal, largura, campos —
nunca um valor). É pseudonimização com sal público, não anonimização: o objetivo é que
nenhum IP em claro apareça em índice, manifesto, registro, tracking ou log. A chave define
apenas quais flows anteriores compõem a janela (`sequence.key = destination_host`; o
agrupamento por origem existe só como ablação de atalho, em desenvolvimento); nunca entra
em features, preprocessing, class weight ou seleção.

### Famílias de ataque como diagnóstico

A preparação grava, ao lado do rótulo binário, um código de família por flow
(`families.npy`, registro em `families.json`): benign, brute_force (FTP/SSH‑Patator), dos
(registro da 003), heartbleed, web_attack, infiltration, bot, portscan, ddos e, a partir da
feature 004, `dos_slow` (slowloris, Slowhttptest) e `dos_fast` (Hulk, GoldenEye),
acrescentados ao fim do registro para que `families.json` de preparações antigas continue a
decodificar por posição. Os grupos pré‑registrados são `sequential_structure_expected`
(brute_force, bot, dos_slow, portscan) e `controls_no_structure_expected` (ddos, dos_fast,
web_attack). Os códigos derivam do mesmo registro de rótulos, nunca entram nas features
nem no split, e só servem para o recall por família e por grupo e o FPR por arquivo
reportados depois de uma avaliação autorizada.

A variante MachineLearningCSV é inventariável com o mesmo schema, mas não tem campo de
disponibilidade: `audit` termina `unverified` (`NO_AVAILABILITY_FIELD`) e nada é preparado.

O gerador define primeiro os blocos e seus tempos de disponibilidade, sorteia ruído
independente do target e coloca o bit alvo em x0 do primeiro flow e no label do último.
Seeds das três partições são filhas de SeedSequence da seed de dados, independentes das
seeds de modelos. Targets completos são balanceados por construção, **não por inspeção
ou alteração do Test real**. Janelas que os cortes fracionarem continuam fragmentadas.
A configuração smoke tem 120 blocos; a probe tem 4096. Ambas são desenvolvimento.

Somente status=verified permite prosseguir. Inconsistência ou contradição produz rejected;
método não suportado/evidência insuficiente produz unverified. audit persiste também esses
relatórios e retorna código 3. O relatório separa `declared` (pressupostos) de `checked`
(verificações com valores observados) e `per_file` (faixas, resolução, grupos), sem IPs,
Flow IDs, timestamps individuais ou contagens de labels. Adicionar ou revisar um método real
exige nova versão com fundamentação, testes e validador; não basta trocar um status.

