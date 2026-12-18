# Research — feature 005 (admissão do CSE‑CIC‑IDS2018 corrigido e grade por entidade)

Fatos medidos em 2026‑09‑18 e decisões de desenho. Cada item traz decisão, justificativa e
alternativas rejeitadas. Tudo que depende de bytes ainda não baixados está marcado como
**a confirmar na primeira sessão do Colab** e tem uma tarefa própria antes de qualquer treino.

## R‑01 — Variante do dataset: DistriNet "improved" em vez dos CSVs oficiais da AWS

- **Decisão**: usar `CSECICIDS2018_improved.zip` (Liu, Engelen, Lynar, Essam, Joosen, "Error
  Prevalence in NIDS datasets: A Case Study on CIC‑IDS‑2017 and CSE‑CIC‑IDS‑2018", IEEE CNS
  2022), distribuído em `https://intrusion-detection.distrinet-research.be/CNS2022/Datasets/`.
  Medido pelo cabeçalho HTTP: `Content-Length 10 426 851 729`, `Last-Modified 2023‑04‑03
  14:53:27 GMT`, `Accept-Ranges: bytes` (download retomável). Documentação de rotulagem em
  `…/CNS2022/CSECICIDS2018.html`; código de rotulagem em `GintsEngelen/CNS2022_Code`
  (`Labelling/CICIDS2018_labelling_fixed_CICFlowMeter.ipynb`); exportador em
  `GintsEngelen/CICFlowMeter`.
- **Justificativa**: os CSVs oficiais (`s3://cse-cic-ids2018/Processed Traffic Data for ML
  Algorithms/`) não trazem `Src IP`/`Dst IP` na maioria dos dias — sem IP não há chave de
  entidade (FR‑406). A versão corrigida foi re‑extraída dos pcaps com CICFlowMeter corrigido
  (término de flow por FIN mútuo/RST, ICMP, bulk, TCP segmentation offset), timestamps em
  **UTC com microssegundos**, rótulos revistos por janela de tempo × IPs × filtros, e a
  categoria `Attempted` explícita.
- **Alternativas rejeitadas**: CSVs oficiais (sem IPs); re‑extrair os pcaps nós mesmos
  (≈ 500 GB de pcap, fora do orçamento e da reprodutibilidade por terceiros); CIC‑IDS‑2017
  corrigido do mesmo grupo (não resolve o suporte de bot/infiltration).
- **Fatos de rotulagem relevantes (do notebook de rotulagem)**: Botnet Ares em
  02‑03‑2018, 1520000008–1520020492 s (≈ 5,7 h), todo flow com o C&C `18.219.211.138` como
  origem ou destino; teardown por RST como `Attempted` cat. 2; sem payload como cat. 0.
  Infiltration em 28‑02 (vítima `172.31.69.24`) e 01‑03 (vítima `172.31.69.13`) em três
  sub‑rótulos: `Dropbox Download`, `Communication Victim Attacker` (atacante
  `13.58.225.34`), `NMAP Portscan` (vítima varre 21 hosts internos, `Src Port != 68`).
  DoS Slowhttptest não existe na versão corrigida (relabelado como FTP‑BruteForce
  Attempted); Heartbleed não existe. **IPs citados aqui só para documentar a fonte; nenhum
  entra em artefato do pipeline (MR‑408).**

## R‑02 — Aquisição no runtime do Colab e persistência no Drive

- **Decisão**: um comando `acquire` na CLI baixa o zip da URL do inventário para o disco do
  runtime com retomada por `Range`, verifica o SHA‑256 declarado no inventário versionado
  **antes** de extrair e extrai com o extrator seguro existente (`extract_zip`). O notebook só
  chama o comando. O SHA‑256 é medido no primeiro download (a página não publica hash) e
  gravado em `source-inventory.json`; downloads posteriores MUST reproduzi‑lo.
- **Persistência** (Clarifications Q2: Drive com ≥ 30 GB livres): o zip **e** a preparação
  ficam no Drive. Política do notebook: se `MyDrive/ids-experiment/dataset/
  CSECICIDS2018_improved.zip` existir e bater o hash, usa; senão baixa para
  `/content/scratch`, verifica e copia ao Drive. A preparação tarada no Drive (R‑07) é o
  caminho normal de retomada; o notebook mede o espaço livre (`shutil.disk_usage`) e recusa
  iniciar a preparação com < 15 GB.
- **Conflito com FR‑115 (002)**: a 002 proibia comandos que baixassem dados porque a
  aquisição era ato do pesquisador; aqui a aquisição é explícita, com URL e hash versionados
  e sem tocar nos originais — a proibição da 002 era de escopo daquela feature, não
  constitucional.
- **Alternativa rejeitada**: montar o Drive como origem dos CSVs extraídos (FUSE lento e
  sem fsync; ADR‑008 item 4 já proíbe memmaps/SQLite no Drive).

## R‑03 — Schema `cicids2018_improved_v1`

- **Decisão**: registrar um schema novo em `data/schema.py`, **dirigido pelo cabeçalho**:
  colunas de identidade `flow id`, `src ip`, `src port`, `dst ip`, `dst port`, `timestamp`,
  `label` e **`attempted category`** (rótulo auxiliar, nunca feature); todas as demais
  colunas do cabeçalho declarado são features candidatas. Cabeçalho esperado (do
  `FlowFeature.java` do fork, ordem do exportador): `Flow ID, Src IP, Src Port, Dst IP, Dst
  Port, Protocol, Timestamp, Flow Duration, Total Fwd Packet, Total Bwd packets, Total Length
  of Fwd Packet, Total Length of Bwd Packet, Fwd/Bwd Packet Length Max/Min/Mean/Std, Flow
  Bytes/s, Flow Packets/s, Flow IAT Mean/Std/Max/Min, Fwd IAT Total/Mean/Std/Max/Min, Bwd IAT
  Total/Mean/Std/Max/Min, Fwd/Bwd PSH Flags, Fwd/Bwd URG Flags, Fwd/Bwd RST Flags, Fwd/Bwd
  Header Length, Fwd/Bwd Packets/s, Packet Length Min/Max/Mean/Std/Variance, FIN/SYN/RST/
  PSH/ACK/URG/CWR/ECE Flag Count, Down/Up Ratio, Average Packet Size, Fwd/Bwd Segment Size
  Avg, Fwd/Bwd Bytes/Bulk Avg, Fwd/Bwd Packet/Bulk Avg, Fwd/Bwd Bulk Rate Avg, Subflow
  Fwd/Bwd Packets/Bytes, FWD/Bwd Init Win Bytes, Fwd/Bwd Act Data Pkts, Fwd/Bwd Seg Size Min,
  Active Mean/Std/Max/Min, Idle Mean/Std/Max/Min, ICMP Code, ICMP Type, Total TCP Flow Time,
  Label, Attempted Category`. O `master` atual do fork acrescenta `Fwd/Bwd/Total TCP Retrans.
  Count` e `Total Connection Flow Time`; o zip de 2023‑04 pode ou não tê‑los. **A confirmar
  na primeira sessão**: o `audit` falha com `INVALID_SCHEMA` em cabeçalho inesperado; a
  tarefa de admissão ajusta o registro do schema (adicionando/removendo nomes) **antes** de
  qualquer treino, e a versão do schema fica `v1` porque nenhuma preparação foi criada.
- `CIC_FEATURES` já contém a maioria dos nomes do CICFlowMeter v4 (`total fwd packet`, `fwd
  segment size avg`, `cwr flag count`, `fwd init win bytes` …); faltam `fwd rst flags`, `bwd
  rst flags`, `icmp code`, `icmp type`, `total tcp flow time`, `bwd act data pkts`, `bwd seg
  size min` e os quatro possíveis do master. Duplicatas registradas: nenhuma (o fork removeu
  a segunda `Fwd Header Length`).
- **Preprocessing**: mesmo pipeline (`drop_identifiers`, `drop_ports`, `invalid_to_missing`,
  mediana do Train, `drop_constant_train`, standard scaler); `F` resultante registrado no
  protocolo (MR‑407). `Protocol` continua feature como em 2017.
- **Alternativa rejeitada**: reaproveitar `cicids2017_numeric_v2` com aliases — misturaria
  identidades de schema e esconderia colunas novas.

## R‑04 — Rótulos, famílias, grupos e política `Attempted`

- **Decisão**: `ATTACKS` ganha os rótulos do DistriNet (minúsculos, sufixo ` - attempted`
  incluído): `botnet ares`, `infiltration - nmap portscan`, `infiltration - dropbox
  download`, `infiltration - communication victim attacker`, `ftp-bruteforce`,
  `ssh-bruteforce`, `dos slowloris`, `dos hulk`, `dos goldeneye`, `ddos-loic-http`,
  `ddos-loic-udp`, `ddos-hoic`, `web attack - brute force`, `web attack - xss`, `web attack -
  sql`, cada um também com ` - attempted`. `FAMILIES` mapeia conforme FR‑404 (`nmap portscan`
  → `portscan`; os outros dois `infiltration` → `infiltration`). `FAMILY_CODES` **não muda**
  (todas as famílias já existem); `families.npy` de 2017 continua decodificável.
- **Attempted = ataque da mesma família** (Clarifications). Persistido por partição como
  `attempted.npy` int8: −1 = não se aplica (2017 ou benigno), 0–6 = categoria do DistriNet.
  Test: materializado junto de `families.npy` na avaliação autorizada. O `compare` e o
  relatório por família reportam recall com e sem `Attempted` quando o array existe.
- **Grupos por schema**: `family_groups(schema)` — para `cicids2018_improved_v1`,
  `sequential_structure_expected = (brute_force, bot, dos_slow, portscan, infiltration)`;
  para os demais schemas, os grupos da 004 inalterados. Motivo: FR‑404 acrescenta
  `infiltration` ao grupo com estrutura só onde ela tem suporte.
- **Alternativa rejeitada**: sub‑famílias novas (`infiltration_c2`, `infiltration_dropbox`)
  — reordenariam/alongariam `FAMILY_CODES`; o diagnóstico por sub‑rótulo fica disponível
  pela coluna `attempted.npy` + rótulo original no relatório de admissão, não em `families`.

## R‑05 — Método temporal `cicids2018_utc_start_timestamp_v1`: rank em microssegundos

- **Fato**: o método de 2017 (`cicids2017_start_timestamp_v1`) parseia um relógio de 12 h
  sem AM/PM com regra de +12 h, fuso `-03:00` declarado e rank = segundos inteiros
  (`availability_rank`), ordem `(rank, flow_id)`. O 2018 corrigido tem `Timestamp` em UTC
  com microssegundos (Tools_Documentation do DistriNet; o notebook de rotulagem converte com
  `pd.to_datetime` e compara em ns). **Formato textual exato a confirmar na primeira
  sessão** (esperado `%Y-%m-%d %H:%M:%S.%f`, com `%Y-%m-%d %H:%M:%S` como segundo formato
  para linhas com microssegundo zero; o `audit` prova 100 %).
- **Decisão**: segundo método real, `clock = "24h"`, `hour_rule = null`, `timezone =
  "+00:00"`, `unit = "microseconds_since_epoch"`, `resolution = "microsecond"` por arquivo,
  `tie_policy = same_instant_is_simultaneous`. O rank passa a ser int64 de microssegundos
  (cabe: ≈ 1,52 × 10¹⁵ < 2⁶³). A ordem admitida `(rank, flow_id)` fica então **exata ao
  microssegundo**, o que remove, para este dataset, a limitação intra‑minuto da 002/003/004
  (limitação passa a ser "intra‑microssegundo", desprezível).
- **Propagação da unidade**: `temporal-evidence.json` declara `unit`; o `split.json` e o
  `prepared.json` persistem `rank_unit_seconds` (1 para 2017, 1e‑6 para 2018; ausente ⇒ 1).
  `split.py` calcula segmentos como `(rank − first) // (segment_seconds × units_per_second)`;
  `sequences.py` converte `availability_span_ranks` em segundos com o mesmo fator; os
  relatórios de cobertura/composição (span p50/p95) leem o fator do manifesto. **Teste
  dourado**: com fator 1 os manifestos e índices de todas as preparações de 2017 são
  byte‑idênticos (o `split-index.sqlite` não ganha coluna; só um campo no manifesto JSON,
  que entra no `split_hash` das preparações **novas** apenas — o hash das existentes é
  verificado contra o registro já gravado, sem recomputação).
- **Alternativas rejeitadas**: rank em segundos + desempate por hash (mantém 1 s de
  "futuro" dentro da janela sem necessidade); rank em segundos + coluna `sub_rank` no índice
  de split (muda o schema do SQLite lido por `SELECT *` posicional em quatro módulos, mais
  invasivo do que um fator de unidade).

## R‑06 — Dias, fronteiras e identidade de flow

- **Decisão**: um CSV por dia ⇒ `boundary_id` = arquivo, `capture_id` = data do nome do
  arquivo (`Wednesday-14-02-2018.csv` → `2018-02-14`), verificada contra o `capture_day` de
  cada timestamp como em 2017. Dez dias: 14, 15, 16, 20, 21, 22, 23, 28 de fevereiro; 1 e 2
  de março. `flow_id` = `sha256(source_hash, original_row_number)` como na 002 (o `Flow ID`
  do CICFlowMeter repete entre dias e entre conexões reabertas; não é identidade).
- **Confirmado na primeira sessão (T450, 2026‑09‑20)**: os timestamps são UTC, mas o dia do
  nome do arquivo é o **dia local do sítio de captura** (Ottawa/Fredericton, EST = UTC‑05:00
  em todo o período; o horário de verão só começou em 11/03/2018). Todas as capturas começam
  entre 12:16 e 12:47 UTC (07:16–07:47 locais) e a de 02/03 vai até 00:39 UTC de 03/03 (19:39
  locais): 9 flows cruzam a meia‑noite UTC sem sair do dia. A evidência declara
  `capture_site_offset: "-05:00"`; `audit` e `prepare` julgam `capture_day` e
  `plausible_local_range` no relógio do sítio (`capture_site_clock`) e o rank continua UTC em
  µs. O campo só é admitido no método UTC (`timezone: "+00:00"`); `timezone` segue sendo o
  offset do texto. O método permanece `v1` — nenhuma preparação existia.
- **Artefato de arquivamento em `csv/Friday-23-02-2018.csv` (T450)**: um bloco contíguo de
  2609 flows `BENIGN` (linhas 5970021–5972629, índice de linha de dados) traz timestamps de
  21/02 12:33:55 a 22/02 12:21:47 UTC dentro do CSV de 23/02. Nenhum é duplicata dos
  arquivos de 21 e 22/02 (interseção por (`Flow ID`, `Timestamp`) vazia), mas **1273 caem
  dentro da janela do próprio arquivo de 21/02**: admiti‑los faria dois `boundary_id`
  cobrirem o mesmo intervalo de relógio, o que o split com embargo proíbe (é o que
  `same_day_file_overlap` protege, e ela não pega este caso porque o dia nominal do arquivo
  é 23/02). **Decisão**: o inventário declara `excluded_rows` (intervalo, contagem e razão)
  para esse arquivo; o `audit` relê os bytes e **recusa qualquer exclusão que cubra uma linha
  que combine com o `capture_id` do arquivo** (`EXCLUSION_COVERS_ADMISSIBLE_ROWS`), de modo
  que o mecanismo nunca descarta dado admissível em silêncio. Custo: 2609 de 63 195 145
  flows (0,0041 %), todos `BENIGN` — nenhum ataque perdido. `num_flows` e `rows_excluded`
  aparecem no relatório de admissão; `rows` continua sendo a medição dos bytes.
- **Duplicatas**: contagem de linhas idênticas em (`Flow ID`, `Timestamp`) por arquivo no
  inventário, nunca remoção (Edge Cases).

## R‑07 — Escala da preparação e retomada

- **Fato**: `prepare` de 2 830 743 flows levou 4 394 s localmente (M‑series, disco SSD) e
  `audit` 580 s. O CSE‑CIC‑IDS2018 original tem ≈ 16,2 M flows; a re‑extração corrigida deve
  ficar na mesma ordem (a confirmar). Extrapolação linear: `audit` ≈ 55 min, `prepare` ≈ 7 h
  no runtime — inaceitável como custo por sessão.
- **Decisões**: (1) medir na primeira sessão `audit`/`prepare` sobre **um dia** (perfil de
  desenvolvimento com `source.selected_files` restrito, ver contracts/configuration.md) para
  extrapolar; (2) persistir a preparação completa no Drive como `tar` com SHA‑256
  (`MyDrive/ids-experiment/prepared/<preparation_id>.tar` + `.sha256`) e restaurar para
  `/content/scratch` nas sessões seguintes, com `verify_prepared` reconferindo os hashes dos
  artefatos; (3) a identidade portátil (contagens, hashes de partição, blocos, embargo,
  `preprocessing_hash`, hashes do armazém de contexto) é gerada pelo comando
  `preparation-identity --prepared <dir> --write <record>` na **primeira** construção e
  versionada em `results/validation/cicids2018-improved-blocked-embargo-reconstruction.json`;
  toda construção posterior roda `--expect <record>` e para em divergência (SC‑402); (4) se
  o custo medido do `prepare` completo exceder 4 h, o perfilamento do gargalo (parse de
  timestamp, inserts do SQLite, escrita do armazém) vira tarefa antes da grade — otimizações
  que não mudem a identidade portátil são permitidas.
- **Espaço no Drive**: preparação ≈ 12–15 GB (features float32 [N, F] no armazém + cópias
  por partição), checkpoints ≈ 1 MB × epochs × runs, resultados pequenos. O usuário precisa de
  ≈ 20 GB livres no Drive; o notebook mede e recusa começar sem espaço para a preparação.

## R‑08 — Orçamento de treino e decisão de `train_stride`

- **Fato (T4, 004, 300 s)**: por epoch, `cicids-entity-L256` ≈ 54 s (120 k janelas de treino
  com stride 8 + 277 k janelas de Validation com stride 1), `global-embargo-L256` ≈ 66 s,
  `embargo-L1` ≈ 24 s; runs de 9–19 epochs; grade de 18 runs ≈ 4–5 h de GPU.
- **Extrapolação 2018** (≈ 5,7 × flows, 5 seeds): Validation ≈ 1,2 M janelas/epoch (≈ 90 s
  de forward na T4), treino com `train_stride = 8` ≈ 750 k janelas (≈ 3 min fwd+bwd) ⇒
  ≈ 4,5 min/epoch, ≈ 70 min/run, 20 runs de L = 256 + 10 de L = 1 ≈ 26 h na T4; L4 ≈ 12 h;
  A100 ≈ 7 h. Com `train_stride = 32`: treino ≈ 190 k janelas (como a 004) ⇒ ≈ 2,5 min/epoch
  na T4.
- **Decisão** (Clarifications Q3): um smoke de desenvolvimento
  (`configs/development/cicids2018-smoke.json`, `max_train_batches`/`max_eval_batches`
  limitados, 1 seed) mede segundos por batch de treino e de avaliação **na L4**; a
  extrapolação cobre os 30 runs com `max_epochs` do perfil; escolhe‑se o **menor**
  `train_stride` ∈ {8, 16, 32} cuja extrapolação caiba em **24 h de GPU**. Se 32 não couber,
  a decisão volta ao pesquisador como emenda da spec antes de qualquer treino final. Valor,
  medição e extrapolação vão para os três perfis e para `analysis.md` §0. `stride` de
  Validation permanece 1. O comando `train` do smoke grava segundos por batch em
  `run.json`; o notebook só lê e aplica a regra (sem cálculo científico na célula).
- **GPU**: **L4** do Colab Pro para toda a grade final; se indisponível numa sessão, a
  grade espera (nenhum experimento mistura GPUs); `cost.comparable` só dentro de cada
  experimento; comparação de custo com a T4 da 004 declarada não comparável.

## R‑09 — Métrica de detecção precoce por episódio

- **Definição** (FR‑409; Clarifications Q1 e Q4): dentro de uma partição, ordenar os alvos
  de ataque (inclusive `Attempted`) por (família, chave, rank); um **episódio** é a sequência
  máxima de alvos consecutivos da mesma família e chave cujo intervalo entre ataques
  consecutivos ≤ `segment_seconds` (300 s) e que não cruza dia. A derivação roda **duas
  vezes**: `key_kind = destination_host` (primário — a sequência que a construção por destino
  vê) e `key_kind = source_host` (secundário — a vítima documentada em bot e infiltration).
  Campos: `episode_id` (hash de `key_kind` + família + chave + `flow_id` do primeiro alvo),
  `key_kind`, família, chave (hash), `start_rank`, `end_rank`, `size` (alvos de ataque da
  partição), `size_indexed` (alvos com janela válida na construção avaliada),
  `attempted_fraction`, `truncated` (existe ataque da mesma família/chave a ≤ 300 s antes do
  início em outra partição ou gap — lido dos rótulos de Train/Validation/gap já disponíveis;
  para Test, só após a avaliação autorizada, como todo o cálculo).
- **Por run**: com `predictions.npy` e o `validation_threshold` do run: `targets_until_first_alarm`
  (alvos indexados do episódio antes do primeiro alarme; `null` se nenhum),
  `seconds_until_first_alarm` (rank do primeiro alarme − `start_rank`, em segundos),
  `recall_at_k` para k ∈ {1, 10, 100} (alarmes entre os primeiros min(k, size_indexed)
  alvos ÷ min(k, size_indexed)), `detected` (booleano).
- **Agregação**: por `key_kind`, família e modelo: fração de episódios detectados, mediana
  e p90 de `targets_until_first_alarm` entre os detectados, média de `recall_at_k`;
  diferenças MC − GRU pareadas por (episódio, seed), média ± desvio entre seeds;
  `significance: null`. O resumo destaca `destination_host` como primário.
- **Onde vive**: `evaluation/early_detection.py` (derivação de episódios + métrica) e o
  comando `early-detection --experiment <id>` que lê o protocolo congelado, registra
  `require_test_opened(purpose="early-detection")`, materializa o relatório selado em
  `results/<experimento>/early-detection/<record_id>.json` e publica no tracking como
  registro de comparação. Nenhuma reavaliação de checkpoint.
- **Alternativas rejeitadas**: episódios a partir das janelas de rotulagem do DistriNet
  (não versionáveis sem os IPs em claro; a derivação por rótulo é auto‑contida e testável);
  métrica por tempo apenas (o número de alvos é o que a memória "vê").

## R‑10 — Notebook para Colab web **e** VS Code com a extensão oficial

- **Fatos (2026‑09‑18)**: `googlecolab/colab-vscode` v0.2.1 (2026‑02‑04) tornou o `drive
  .mount` **GA** via o comando da paleta `Colab: Mount Google Drive to Server...`, que anexa
  ao notebook a célula de montagem (issue #256 fechada; #363 documenta que chamar
  `drive.mount()` diretamente numa célula pode travar sem prompt em versões anteriores).
  No kernel remoto o módulo `google.colab` **não** está importado por padrão, então a
  detecção `"google.colab" in sys.modules` dos notebooks da 003/004 falha no VS Code.
- **Decisões**: (1) detecção do runtime por `os.environ` (`COLAB_RELEASE_TAG` ou
  `COLAB_GPU`) **e** existência de `/content`; (2) o notebook nunca chama `drive.mount`; a
  primeira célula verifica `os.path.ismount("/content/drive")` e a existência de
  `/content/drive/MyDrive` e, se falhar, levanta `RuntimeError` com as duas instruções (VS
  Code: comando da paleta; navegador: `from google.colab import drive; drive.mount(...)`
  numa célula do usuário); (3) o bootstrap (montagem verificada + bundle + checkout) fica
  inline porque o pacote ainda não existe nesse ponto; tudo depois é `uv run --locked python
  -m ids_experiment …`; (4) células idempotentes: cada etapa testa seu artefato de saída
  antes de rodar; (5) o teste de integridade científica ganha verificações: nenhuma célula
  contém `drive.mount(` nem `google.colab` em `sys.modules`; `"deferred"` presente; sem
  segredos; (6) o notebook antigo da 004 **não** é alterado (histórico); a compatibilidade
  com VS Code é requisito só dos notebooks desta feature em diante — ADR‑010 registra.
- **Alternativas rejeitadas**: dois notebooks (web/VS Code) — duplicação de procedimento;
  detecção por `try: import google.colab` — importa efeitos colaterais e continua falhando
  para a montagem.

## R‑11 — Fixtures locais sem o dataset

- **Decisão**: (1) `tests/fixtures/cicids2018.py` gera CSVs sintéticos com o cabeçalho
  declarado no schema (R‑03), timestamps UTC com µs, IPs sintéticos, rótulos do mapeamento
  (inclusive `Attempted`), dois dias, três vítimas — base dos testes unitários e de
  integração (cadeia completa com embargo, `destination_host`, freeze, evaluate, compare,
  early‑detection); (2) na primeira sessão do Colab, `scripts/export_fixture_sample.py`
  extrai ≈ 2 000 linhas reais estratificadas por rótulo, substitui `Src IP`/`Dst IP` pelo
  `entity_key` salgado (32 hex; a preparação re‑hasheia, nada em claro), preserva `Timestamp`,
  `Label` e `Attempted Category`, e grava `tests/fixtures/data/cicids2018_improved_sample.csv`
  versionado (FR‑412) — usado pelo teste de schema/timestamps reais; nunca por experimento.
- **Alternativa rejeitada**: versionar linhas reais com IPs (viola MR‑408).

## R‑12 — Tracking, importação e MLflow

- **Decisão**: sem mudança de mecanismo: `tracking.mode = deferred` no Colab; eventos e
  registros voltam com `results/` pelo Drive; `tracking-sync` publica nos experimentos
  `ids/cicids2018-embargo-L1`, `ids/cicids2018-global-embargo-L256`,
  `ids/cicids2018-entity-L256`; o registro de detecção precoce publica como comparação
  (`ids.comparison_id = early-detection-…`). Os runs continuam `RUNNING` no MLflow (o
  transporte nunca fecha runs; limitação conhecida, fora de escopo aqui).

## R‑13 — Reuso sem mudança de comportamento (o que é tocado e o que prova que 2017 não muda)

| Módulo | Mudança | Guarda |
| --- | --- | --- |
| `data/schema.py` | schema/labels/famílias/grupos do 2018; `attempted` | testes existentes de 2017 inalterados + teste de que `FAMILY_CODES` e `family_groups("cicids2017_numeric_v2")` são os mesmos |
| `data/temporal.py` | método UTC 24 h/µs; `units_per_second` | testes do método 2017 inalterados; golden do 2017 |
| `data/audit.py` | aceitar o segundo método/unidade; duplicatas; `attempted` | `test_real_cicids2017_admission` inalterado |
| `data/acquisition.py` | `download_archive` com retomada e hash | teste com servidor HTTP local |
| `data/preparation.py` | `attempted.npy`; `rank_unit_seconds`; `selected_files` | identidade do `cicids2017-blocked-embargo-v1` reproduzida no teste dourado |
| `data/split.py` | fator de unidade no segmento | golden: manifestos 2017 idênticos |
| `data/sequences.py` | span em segundos pelo fator | relatórios 2017 idênticos |
| `evaluation/evaluator.py`, `experiments/compare.py` | recall com/sem `Attempted`; grupos por schema | saídas 2017 idênticas (arrays ausentes ⇒ campos `null`) |
| `evaluation/early_detection.py` (novo), `experiments/protocol.py` | métrica; freeze registra política/mapeamento/inventário | — |
| `cli.py` | `acquire`, `inventory`, `preparation-identity`, `early-detection` | contrato de CLI |
| `config.py` | `source.kind = cicids2018_improved`, `selected_files` | testes de configuração |
| `scripts/` | `export_fixture_sample.py`; `build_source_inventory.py` delega ao comando | — |
| `notebooks/run_cicids2018_entity.ipynb` (novo) | orquestração | teste de integridade |

**Regra de ouro**: os experimentos da 003/004 estão congelados com seu `code_hash`; nenhum
run deles é retreinado, congelado ou reavaliado por esta feature. Ferramentas de leitura
(`compare`, relatórios) MUST continuar lendo seus registros.
