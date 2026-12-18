# Feature Specification: Admissão do CSE‑CIC‑IDS2018 corrigido e grade por entidade com embargo

**Feature Branch**: `main` — branch observada na criação; identificação da feature independente da branch.

**Feature Directory**: `specs/005-cicids2018-admission-grid`

**Created**: 2026-09-18

**Status**: Rascunho de pré‑registro. Nenhum byte do dataset foi baixado, nenhuma preparação,
treino ou avaliação desta feature foi executada. Os Tests das features 003 e 004 (CICIDS2017)
já foram abertos e analisados; esta feature é um experimento novo sobre um **dataset novo**,
com inventário, preparação, identificadores e pré‑registro próprios.

**Input**: User description: "Admissão do CSE-CIC-IDS2018 corrigido (DistriNet, Liu et al.
CNS 2022) e replicação da grade por entidade com embargo sobre ele, com notebooks
executáveis a partir do VS Code com a extensão oficial do Colab. Contexto: a feature 004
concluiu que o Memory Caching adaptado (v2) é nulo no CICIDS2017 em todos os desenhos e que
a sequência por host de destino melhora a detecção por composição de contexto; as famílias
em que memória além da janela poderia importar (bot, infiltration) têm ~2 000 / 36 flows no
CICIDS2017, insuficiente para qualquer conclusão. Esta feature NÃO altera modelo, gate,
loss, seeds, hidden size, L, S nem o mecanismo v2; ela traz um dataset novo com suporte real
nessas famílias e produz a baseline sobre a qual a feature 006 (memória persistente por
entidade e chave cruzada, MC v3, detecção precoce) será comparada. Escopo: (1) admissão do
dataset `CSECICIDS2018_improved.zip` (10,4 GB, DistriNet, CSVs por dia com Flow ID, Src IP,
Dst IP, portas, protocolo, timestamp UTC em microssegundos, Label e Attempted Category) com
inventário, SHA-256, evidência temporal por arquivo e schema novo `cicids2018_improved_v1`,
método de disponibilidade por timestamp de início como na ADR-006, política pré-registrada
para rótulos `- Attempted`, mapeamento de rótulos para famílias e grupos existentes sem
reordenar códigos; (2) aquisição, extração, auditoria e preparação no runtime do Colab
(disco local insuficiente), zip verificado por SHA-256 contra o inventário versionado;
(3) preparação nova `cicids2018-improved-blocked-embargo-v1` com o split por blocos com gap
da 004 (300 s), armazém de contexto e chaves de entidade com hash salgado; (4) grade final
separada, ids novos `cicids2018-embargo-L1`, `cicids2018-global-embargo-L256`,
`cicids2018-entity-L256`, GRU e GRU+MC v2, cinco seeds (42..46), freeze, uma abertura de
Test por experimento, compare e compare-constructions, cobertura e composição do contexto,
custo; a 004 não é reexecutada; (5) diferenças pré-registradas iguais às da 004 mais recall
por família e por grupo com bot e infiltration com suporte, e métrica nova pré-registrada de
detecção precoce por episódio (vítima, campanha); (6) notebooks orquestradores finos que
funcionem no Colab web e a partir do VS Code com a extensão oficial do Colab, sem chamar
`drive.mount` cegamente, código por bundle no Drive, sem credenciais, células idempotentes;
(7) análise pré-registrada `results/cicids2018-entity/analysis.md`. Resultado nulo continua
válido."

**Authority**: [Constituição v1.1.0](../../.specify/memory/constitution.md). O princípio
VIII fixa o CICIDS2017 como dataset inicial e admite outro dataset "quando o pipeline
principal estiver funcional, houver justificativa científica e o escopo permanecer viável".
As três condições são cumpridas aqui: o pipeline completo (001–004) está funcional e
congelado; a justificativa é o suporte insuficiente das famílias‑alvo no CICIDS2017 (bot ≈
1 966 flows, infiltration = 36, medidos na 004); a viabilidade é limitada por esta spec a
uma replicação **sem mudança de modelo, mecanismo, loss, seleção, L, S ou hidden size**. O
princípio XIV (MVP = CICIDS2017) é estendido por esta justificativa explícita, não por
emenda: nenhum MUST é dispensado. Toda mudança metodológica após os Tests observados da 003
e da 004 é registrada como experimento novo (princípio I), e a leitura de linhas de features
de Test como contexto sem rótulo permanece sob as quatro condições da emenda 1.1.0, com o
teste de MR‑302 da 004 reutilizado sobre a nova preparação.

## Clarifications

### Session 2026-09-18

- Q: Como tratar os flows com rótulo `<ataque> - Attempted` (categorias 0–6 do DistriNet) no
  alvo binário e no diagnóstico por família? → A: **`Attempted` conta como ataque da mesma
  família** (opção A, decidida em 2026‑09‑18 antes de qualquer download ou treino). É tráfego
  do atacante durante a campanha e, para um IDS, é atividade maliciosa mesmo sem sucesso. A
  `Attempted Category` original é persistida por flow (nunca como feature) e o recall por
  família é reportado **com e sem** os flows `Attempted`, para que a leitura "ataques
  bem‑sucedidos" continue disponível. Risco declarado: flows sem payload (categoria 0) têm
  features próximas de tráfego benigno e podem puxar o recall dessas famílias para baixo;
  a fração de `Attempted` por família é reportada ao lado (limitação 3).
- Q: Qual chave de entidade define o "episódio" na métrica de detecção precoce, dado que nas
  famílias‑alvo a vítima documentada é a origem (bots → C&C; host comprometido → atacante e
  varredura interna) e não o destino? → A: **duas chaves, ambas derivadas só de rótulos**:
  episódios por **host de destino** são o resultado primário pré‑registrado (é a sequência
  que a construção `destination_host` de fato vê); episódios por **host de origem** são
  reportados como secundário, correspondendo à vítima documentada em bot e infiltration.
  Nenhuma tabela de direção por família é necessária; nenhuma das duas chaves usa predições.
- Q: Quanto espaço há no Google Drive para persistir artefatos entre sessões do Colab? → A:
  **≥ 30 GB livres** (opção A): o zip original (10,4 GB) **e** a preparação completa (tar +
  SHA‑256, ≈ 12–15 GB) ficam no Drive; o notebook mede o espaço antes de gravar e recusa
  começar a preparação sem ≥ 15 GB livres. A reconstrução por sessão passa a ser apenas
  contingência (tar ausente ou hash divergente), não o caminho normal.
- Q: Qual a regra pré‑registrada para decidir `train_stride` dos perfis finais a partir do
  smoke de orçamento? → A: **teto de 24 h de GPU para a grade final, numa L4** (opção B):
  o smoke mede segundos por batch de treino e de avaliação na L4; a extrapolação cobre os
  30 runs (três experimentos × GRU e MC × cinco seeds) com o número máximo de epochs do
  perfil; escolhe‑se o **menor** `train_stride` ∈ {8, 16, 32} cuja extrapolação caiba em 24 h.
  Se nem 32 couber, a decisão volta ao pesquisador como emenda registrada da spec antes de
  qualquer treino final. A medição, a extrapolação e o valor escolhido ficam em
  `results/cicids2018-entity/analysis.md` §0 e nos três perfis.
- Q: Os flows `Attempted` compõem os episódios da métrica de detecção precoce? → A: **Sim**
  (opção A): a mesma regra do alvo binário vale para os episódios — todo alvo de ataque da
  família e da chave, `Attempted` ou não, conta no tamanho do episódio e na contagem de alvos
  até o primeiro alarme; cada episódio registra `attempted_fraction` para leitura. Não há
  segunda derivação sem `Attempted`.

### Session 2026-09-29 — emenda de escopo (T455, antes de qualquer treino final)

- Q: A grade pré‑registrada (30 runs, `max_epochs` 30, Validation com stride 1) cabe em 24 h
  de L4? → A: **Não, nem com as otimizações que não mudam a ciência.** O smoke de orçamento
  (T455) mediu o treino dominado pela leitura das janelas, não pela GPU: batches de treino
  embaralhados vindos do mapa do armazém de contexto custavam 5,2 s de dados contra 8 ms
  com as linhas em RAM, e o passo de treino na L4 é de 13,5 ms (GRU) e 15,7 ms (MC). Foram
  adotadas quatro otimizações de engenharia (abaixo). A estimativa com elas ainda passava
  de 24 h no limite superior pré‑registrado, então o escopo foi reduzido por decisão do
  pesquisador (opção A): **três seeds (42–44)** e **`max_epochs` 20**, mantendo os três
  experimentos, os dois modelos e as quatro diferenças. Três seeds é o número da 004. O teto
  de 20 epochs não teria interrompido nenhum run da 004, que parou entre 9 e 19 epochs com
  paciência 5. A regra de `train_stride` continua a mesma (o menor de {8, 16, 32} que cabe
  em 24 h de L4), agora sobre 18 runs × 20 epochs mais o `evaluate` de cada experimento; se
  nenhum couber, a decisão volta ao pesquisador. Nada mais muda: modelo, gate, loss,
  seleção, L, S, hidden size, split, embargo e preparação são os mesmos.
- Q: Quais otimizações entram e o que muda nos resultados? → A: Três não mudam nenhum byte
  que o modelo vê, e os testes provam pesos e epochs idênticos:
  - (A/E) as linhas do contexto ficam em RAM ou na memória da GPU em vez do mapa em disco:
    é a mitigação R‑09 prevista na 004, `runtime.context_placement = auto`, fora da
    impressão digital de comparação;
  - (B) cada batch é montado numa única indexação;
  - as entradas carregadas e as linhas colocadas são reusadas dentro de um processo.

  A quarta, (C), é **declarada**: a Validation durante o treino e o Test no `evaluate`
  passam a ser pontuados em batches de `evaluation.batch_size` = 1 024 (antes 128, igual ao
  treino). O treino não muda. As predições podem diferir no arredondamento de ponto
  flutuante; no teste local as métricas de Validation ficaram iguais dentro de 1e‑6. O
  valor é o mesmo para os dois modelos e entra na impressão digital. O benchmark de custo
  passa a medir a latência por batch de 1 024, e o pico de memória da GPU passa a incluir
  as linhas do contexto colocadas nela; o custo só é comparável dentro desta grade (§7 da
  análise).
- Q: Com o escopo emendado e as otimizações, algum `train_stride` cabe em 24 h de L4? → A:
  **Não**, e o teto passa a **32 h de L4, com `train_stride` = 32** (decisão do pesquisador,
  2026‑09‑29, antes de qualquer treino final). Os seis smokes por construção e modelo
  (`train-stride-budget.json`) mediram o limite superior em 74,5 h (stride 8), 46,1 h
  (stride 16) e 31,9 h (stride 32). O stride 32 se divide em 14,2 h de treino, 10,8 h de
  Validation, 4,7 h de custo fixo por run e 2,2 h de `evaluate`. Com a parada antecipada
  típica da 004 (~14 epochs), o esperado é ~24 h. Nada mais muda; a grade pode ocupar mais de
  uma sessão, porque o notebook retoma runs interrompidos.

## User Scenarios & Testing *(mandatory)*

O ator é o pesquisador responsável pelo TCC. P1 admite o dataset e prova que o pipeline da
004 roda sobre ele sem alteração científica; P1 também produz a grade final que responde às
mesmas diferenças pré‑registradas sobre famílias com suporte; P2 acrescenta a métrica de
detecção precoce que a feature 006 precisa ter congelada antes de existir; P2 torna a
execução possível a partir do VS Code; P3 é a análise comparativa com a 004.

### User Story 1 - US-026 — Admitir o CSE‑CIC‑IDS2018 corrigido (Priority: P1)

Como pesquisador, quero inventariar a versão corrigida do CSE‑CIC‑IDS2018 (Liu, Engelen,
Lynar, Essam, Joosen — IEEE CNS 2022; distribuída pelo DistriNet/KU Leuven como
`CSECICIDS2018_improved.zip`) com hash do arquivo, encoding e contagem de linhas por dia,
evidência temporal por arquivo e um schema versionado próprio, para que o dataset seja
reconstruível e auditável como o CICIDS2017 foi na 002.

**Why this priority**: sem admissão não há preparação; a admissão é o que garante que os
rótulos, timestamps e chaves de entidade do 2018 são lidos com o mesmo rigor do 2017 e que
os erros conhecidos do dataset original (documentados pelo DistriNet) não entram sem
declaração.

**Independent Test**: sobre uma fixture de duas mil linhas extraída dos CSVs reais (versionada,
sem IPs em claro — IPs substituídos por valores sintéticos estáveis) e sobre a fonte real no
Colab: `inventory` produz `source-inventory.json` com SHA‑256 do zip e de cada CSV,
`audit --config configs/final/cicids2018-entity-L256.json` termina `verified` com 100 % dos
timestamps parseados no formato declarado e por dia, e o relatório lista cada pressuposto
como `declared` ou `measured`.

**Acceptance Scenarios**:

1. **Given** o zip original obtido da URL oficial do DistriNet, **When** o inventário roda,
   **Then** ele registra instituição, artigo, página, URL, data de obtenção, SHA‑256 do zip
   e de cada CSV, encoding, linhas de dados e cabeçalho por arquivo, e nunca altera os
   originais.
2. **Given** o schema `cicids2018_improved_v1`, **When** um CSV é lido, **Then** as colunas
   de identidade (`Flow ID`, `Src IP`, `Src Port`, `Dst IP`, `Dst Port`, `Timestamp`,
   `Label`, `Attempted Category`) são reconhecidas e excluídas do vetor de features, as
   colunas numéricas novas em relação a 2017 (ICMP, RST por direção, duração TCP total) são
   registradas como features candidatas, e um cabeçalho inesperado interrompe a admissão.
3. **Given** um rótulo `Botnet Ares`, `Infiltration - NMAP Portscan`, `DoS Slowloris`,
   `DDoS-HOIC` ou `Web Attack - XSS`, **When** as famílias são codificadas, **Then** cada
   rótulo cai em uma família já registrada (bot, portscan, dos_slow, ddos, web_attack …) sem
   reordenar códigos existentes, e um rótulo não mapeado interrompe a admissão.
4. **Given** um rótulo com sufixo `- Attempted`, **When** o alvo binário é derivado,
   **Then** a política pré‑registrada da seção Clarifications é aplicada e a categoria
   original é persistida para diagnóstico.

---

### User Story 2 - US-027 — Preparar, treinar e avaliar a grade no Colab (Priority: P1)

Como pesquisador, quero a preparação `cicids2018-improved-blocked-embargo-v1` (split por
blocos de 300 s com embargo, armazém de contexto, chaves de entidade em hash) e a grade
final `cicids2018-embargo-L1`, `cicids2018-global-embargo-L256`, `cicids2018-entity-L256`
com GRU e GRU+MC (v2) em **três seeds** (cinco até a emenda de 2026‑09‑29), para responder às mesmas quatro diferenças da 004
sobre um Test em que bot e infiltration têm suporte.

**Why this priority**: é o resultado científico da feature e a baseline sem a qual a 006 não
pode ser comparada.

**Independent Test**: no Colab, `prepare` escreve a preparação no disco do runtime e registra
a identidade portátil do split (contagens por partição, descartes do embargo, hashes de
blocos) e do preprocessing; `train` produz cinco runs por modelo por experimento; `freeze`
congela os checkpoints selecionados por PR‑AUC de Validation; `evaluate` abre o Test uma vez
por experimento; `compare` e `compare-constructions` produzem as diferenças pareadas por seed
com média e desvio; tudo importado para `results/` e publicado no MLflow local.

**Acceptance Scenarios**:

1. **Given** a fonte admitida, **When** `prepare` roda com o padrão
   `[train ×5, gap, validation, gap, test, gap]` e segmentos de 300 s, **Then** nenhum alvo
   de Validation ou Test está a menos de um segmento de um alvo de Train, os descartes são
   registrados por dia, os IPs aparecem apenas como hash salgado e o armazém de contexto
   mantém −1 como rótulo de Test.
2. **Given** os três perfis finais, **When** comparados, **Then** eles diferem entre si
   apenas em `sequence.key` e `sequence.length`, e diferem dos perfis da 004 apenas na fonte,
   no schema, na preparação, nos ids de experimento e no conjunto de seeds (42, 43, 44, 45,
   46).
3. **Given** cinco runs selecionados por modelo, **When** `freeze` roda, **Then** o protocolo
   congelado registra chave, alcance, padrão com gap, descartes, cobertura por família em
   Train e Validation e a política de `Attempted`; `evaluate` abre o Test uma única vez e
   toda releitura posterior entra em `test-access.jsonl` com finalidade.
4. **Given** um runtime perdido no meio de um treino, **When** o notebook é reexecutado,
   **Then** a preparação é reconstruída com identidade portátil idêntica, o run interrompido
   é declarado perdido e retomado do último checkpoint, e nenhum run concluído é refeito.

---

### User Story 3 - US-028 — Detecção precoce por episódio (Priority: P2)

Como pesquisador, quero uma métrica pré‑registrada de detecção precoce — por episódio de
ataque (vítima, família, janela contígua de ataque), quantos flows do episódio passam até o
primeiro alarme e qual o recall nos primeiros k flows — calculada a partir dos logits já
persistidos de cada avaliação, para que a feature 006 tenha um protocolo congelado onde
memória além da janela pode, por construção, fazer diferença.

**Why this priority**: PR‑AUC por flow satura (0,99 por entidade na 004) e não distingue um
mecanismo que acumula evidência de um que não acumula; a métrica precisa existir **antes**
de qualquer modelo com memória persistente ser treinado, senão vira ajuste pós‑hoc.

**Independent Test**: sobre uma fonte construída com dois episódios de ataque conhecidos
(início, fim, vítima), a métrica devolve o índice do primeiro alarme e o recall em k ∈ {1,
10, 100} exatamente como calculado à mão; sobre os `predictions.npy` da grade, o relatório
por experimento lista episódios de Test, flows até o primeiro alarme (mediana e p90) e fração
de episódios detectados até k, por família e por modelo, com registro em
`test-access.jsonl`.

**Acceptance Scenarios**:

1. **Given** os rótulos e as chaves de entidade de uma partição, **When** os episódios são
   derivados, **Then** um episódio é a sequência máxima de alvos de ataque da mesma família
   e mesma chave de entidade no mesmo dia sem intervalo de ataque maior que um segmento
   (300 s), derivada **duas vezes**: por host de destino (primário) e por host de origem
   (secundário); episódios são derivados de rótulos e nunca de predições, e para Test
   somente após avaliação autorizada.
2. **Given** um episódio e os logits de um run, **When** a métrica roda no limiar de
   Validation do run, **Then** ela reporta o número de alvos do episódio antes do primeiro
   alarme (∞ se nenhum), o recall nos primeiros k alvos e o tamanho do episódio; alvos sem
   janela válida na construção são contados como ausentes e reportados.
3. **Given** GRU e MC no mesmo experimento e seed, **When** as métricas são comparadas,
   **Then** a diferença é pareada por episódio e por seed, com média e dispersão, e sem
   teste de significância.

---

### User Story 4 - US-029 — Notebooks executáveis do VS Code com a extensão do Colab (Priority: P2)

Como pesquisador, quero orquestrar aquisição, admissão, preparação, grade e importação a
partir de notebooks que funcionem tanto no Colab web quanto no VS Code conectado a um runtime
do Colab pela extensão oficial, para trabalhar no editor sem abrir mão do rigor da ADR‑005 e
da ADR‑008.

**Why this priority**: o orçamento de execução está no Colab Pro; a extensão muda dois
pressupostos dos notebooks atuais (o módulo `google.colab` não está importado por padrão no
kernel remoto e `drive.mount()` chamado pela célula pode travar sem prompt), e um notebook
que só funciona em um dos dois ambientes gera divergência de procedimento.

**Independent Test**: o mesmo notebook, sem edição, (i) no Colab web e (ii) no VS Code com a
extensão: detecta o runtime por sinais do sistema (não por `sys.modules`), verifica que
`/content/drive/MyDrive` está montado e, se não estiver, interrompe com a instrução exata
(`Colab: Mount Google Drive to Server...` no VS Code; `drive.mount` no navegador) sem chamar
`drive.mount` por conta própria; localmente, o notebook apenas verifica o checkout. O teste
de integridade científica continua provando que os notebooks só orquestram a CLI e não
contêm credencial, URL com token, nem lógica científica.

**Acceptance Scenarios**:

1. **Given** um kernel do Colab conectado pelo VS Code sem Drive montado, **When** a primeira
   célula roda, **Then** ela para com a instrução de montagem e nada mais executa.
2. **Given** o Drive montado (por qualquer dos dois caminhos), **When** a célula de código
   roda, **Then** o bundle é verificado pelo hash do manifesto, o commit é conferido, a árvore
   está limpa e `uv sync --locked` instala o ambiente; o restante do notebook é idêntico nos
   dois ambientes.
3. **Given** o zip do dataset ausente no Drive, **When** a célula de aquisição roda,
   **Then** ela baixa da URL oficial do DistriNet para o disco do runtime, verifica o
   SHA‑256 contra o inventário versionado antes de extrair e copia o zip ao Drive
   (`MyDrive/ids-experiment/dataset/`); nas sessões seguintes o zip do Drive é reutilizado
   após nova verificação de hash.
3b. **Given** a preparação concluída no disco do runtime, **When** a célula de persistência
   roda, **Then** ela grava `MyDrive/ids-experiment/prepared/<preparation_id>.tar` com seu
   SHA‑256; **Given** esse tar presente numa sessão nova, **Then** a preparação é restaurada
   do tar, verificada (hashes dos artefatos e identidade portátil) e **não** reconstruída.
4. **Given** uma sessão que terminou no meio da grade, **When** o notebook é reexecutado,
   **Then** cada célula é idempotente: preparação reconstruída e verificada, runs concluídos
   pulados, run interrompido retomado, eventos de tracking enfileirados (`deferred`) e
   sincronizados localmente depois.

---

### User Story 5 - US-030 — Análise pré‑registrada e comparação com a 004 (Priority: P3)

Como pesquisador, quero `results/cicids2018-entity/analysis.md` com as quatro diferenças
pré‑registradas, recall por família e por grupo (agora com bot e infiltration com suporte),
detecção precoce, cobertura e composição do contexto, custo, limitações obrigatórias e uma
comparação qualitativa com a 004, para que o artigo cite um resultado replicado em dois
datasets e a 006 tenha sua baseline.

**Why this priority**: consolida a evidência; depende de tudo o mais.

**Independent Test**: a análise cita, para cada diferença, a média e o desvio de três seeds
e os valores por seed, reproduzíveis a partir de `comparison.json`,
`construction-comparison.json` e do relatório de detecção precoce; cada limitação obrigatória
da seção Hypothesis handling aparece nomeada.

**Acceptance Scenarios**:

1. **Given** os registros importados, **When** a análise é escrita, **Then** cada número
   nela tem origem em um artefato versionado, e a conclusão é compatível com o sinal
   observado, inclusive se nulo.

---

### Edge Cases

- **Dia sem ataque em uma partição**: um dia cujos ataques caem inteiramente em segmentos
  `gap` ou em uma única partição é registrado; a cobertura por família e partição torna isso
  visível antes da grade (SC‑403).
- **Vítima com histórico curto**: o C&C do botnet é destino de milhares de flows, mas hosts
  de infiltração podem não ter 256 flows anteriores no dia; a cobertura por família decide se
  a construção por destino é interpretável para infiltration e a análise declara.
- **Rótulos ausentes ou inesperados**: qualquer rótulo fora do mapeamento pré‑registrado
  interrompe a admissão; o mapeamento é um artefato versionado.
- **Timestamps em microssegundos com fuso UTC**: a evidência temporal declara o formato e a
  auditoria verifica 100 % das linhas; empates de início são preservados como na 002.
- **Arquivo de dia com linhas duplicadas** (o DistriNet documenta um pcap duplicado
  removido na 02‑03): o inventário registra as contagens; duplicatas exatas de `Flow ID` +
  `Timestamp` são contadas e reportadas, nunca removidas silenciosamente.
- **Espaço no Drive abaixo do esperado** (< 15 GB livres ao iniciar a preparação): o
  notebook para antes de preparar, com a medição impressa; a aquisição continua funcionando
  sem cópia ao Drive (download por sessão), sempre com verificação de hash antes de extrair.
- **Runtime perdido durante `prepare`** (antes do tar no Drive): a preparação é refeita do
  zero na próxima sessão e sua identidade portátil deve ser idêntica; caso contrário o
  notebook para. **Tar no Drive com hash divergente**: descartado e reconstruído, nunca
  restaurado.
- **Episódio que atravessa uma fronteira de partição**: só a parte em Test é avaliada; o
  episódio é marcado como truncado no relatório.

## Scientific Context & Scope *(mandatory)*

### Research contribution

A 004 respondeu, para o CICIDS2017, que o Memory Caching adaptado (v2) não altera a detecção
sob ordem global nem sob sequência por entidade, e que o ganho da construção por destino é
composição de contexto. As famílias em que memória além da janela poderia importar — bot
(beaconing a um C&C ao longo de horas) e infiltration (comunicação vítima‑atacante seguida
de varredura interna) — têm no CICIDS2017 ≈ 1 966 e 36 flows, e ±30 flows no Test decidem o
sinal. Esta feature replica o desenho da 004, sem qualquer alteração de modelo ou mecanismo,
sobre o CSE‑CIC‑IDS2018 corrigido, que tem campanhas de botnet e infiltração de horas com
IPs, timestamps e rótulos revisados. Ela responde: **o resultado da 004 se mantém em um
segundo dataset com suporte nas famílias‑alvo?** — e congela a métrica de detecção precoce
sobre a qual a feature 006 (memória persistente por entidade e chave cruzada) será julgada.

### Experiment classification

Infraestrutura (admissão, schema, perfis, notebooks, métrica de detecção precoce) e
pré‑registro. Fixtures e fontes construídas são desenvolvimento. `cicids2018-embargo-L1`,
`cicids2018-global-embargo-L256` e `cicids2018-entity-L256` são finais após freeze e
avaliação com Test intocado até então. Nenhum experimento da 003/004 é reexecutado; seus
resultados são referência histórica.

### In scope

- Inventário, evidência temporal, schema `cicids2018_improved_v1`, mapeamento de rótulos
  para famílias e grupos existentes, política de `Attempted`.
- Aquisição e extração no runtime do Colab com verificação de hash; fixture local pequena
  e sem IPs em claro.
- Preparação `cicids2018-improved-blocked-embargo-v1` com o split com gap da 004 (300 s),
  armazém de contexto e chaves de entidade em hash.
- Perfis finais dos três experimentos com três seeds (emenda de 2026‑09‑29); freeze; uma abertura de Test cada;
  `compare`; `compare-constructions`; relatórios de cobertura e composição do contexto.
- Métrica de detecção precoce por episódio a partir de logits persistidos.
- Notebooks orquestradores compatíveis com Colab web e VS Code + extensão do Colab.
- Análise pré‑registrada com comparação qualitativa com a 004.

### Out of scope

- Qualquer mudança em modelo, gate, loss, otimizador, hidden size, L (256/1), S (64),
  seleção por PR‑AUC, limiar de Validation, orçamento de epochs ou mecanismo (v2).
- Memória persistente entre janelas, chave cruzada, MC v3, streaming: feature 006.
- Ablação por origem no 2018 (a 004 já quantificou o atalho; pode ser repetida na 006 se
  necessário).
- Preparação de 60 s para o 2018.
- CSVs oficiais da AWS (sem IPs na maioria dos dias) e a versão original do CICFlowMeter.
- Multiclasse, outras arquiteturas, outros datasets.
- Combinar 2017 e 2018 em um único treino ou Test.

### Hypothesis handling

Resultados negativos, nulos e condicionais são válidos. As quatro diferenças da 004 são
mantidas e fixadas antes de treinar: MC_ent − GRU_ent; GRU_ent − GRU_glob no conjunto comum;
MC_glob − GRU_glob; GRU_glob256 − GRU1. Métrica primária no Test: PR‑AUC; depois Recall e FPR
no limiar de Validation; depois recall por família e por grupo; depois detecção precoce
(flows até o primeiro alarme, recall nos primeiros k). Predição registrada a partir da 004:
MC − GRU nulo nas duas construções e ganho da construção por entidade geral, lido como
composição; um ganho do MC concentrado em bot/infiltration com controles estáveis, ou
detecção mais precoce com o mesmo PR‑AUC, seria a primeira evidência positiva do mecanismo
e teria de ser replicado antes de virar afirmação. Cinco seeds descrevem, não inferem; nenhum
teste de significância é prometido.

Limitações que a análise MUST declarar junto às diferenças: (1) o embargo isola alvos, não
contexto; (2) o Train difere entre construções (cobertura, stride por chave, class weight,
janelas por epoch), reportado lado a lado; (3) a política de `Attempted` e a fração desses
flows por família; (4) os erros conhecidos do dataset original e as correções aplicadas pelo
DistriNet (rotulagem revista, ICMP, RST, fragmentação de flows longos), com a versão e data
do zip; (5) a comparação com a 004 é qualitativa: datasets, anos, topologias e composições
de Test diferentes; (6) limitação intra‑minuto da disponibilidade por início de flow (ADR‑006)
mantida; (7) o custo entre construções não é comparável.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-401**: O inventário MUST aceitar o arquivo `CSECICIDS2018_improved.zip` com os CSVs
  de dia da versão corrigida do DistriNet, registrando instituição de origem do dataset
  (CSE/CIC/UNB), autores e artigo da correção (Liu et al., IEEE CNS 2022), página e URL
  oficiais, data de obtenção, SHA‑256 do zip e de cada CSV, encoding, linhas de cabeçalho e de
  dados por arquivo, e `researcher_confirmed`. Nenhum comando MUST alterar os originais.
- **FR-402**: Um schema versionado `cicids2018_improved_v1` MUST declarar as colunas de
  identidade (`Flow ID`, `Src IP`, `Src Port`, `Dst IP`, `Dst Port`, `Protocol`,
  `Timestamp`, `Label`, `Attempted Category`), as colunas numéricas candidatas a feature
  (inclusive as novas em relação a 2017) e as colunas excluídas com motivo; um cabeçalho
  diferente do declarado MUST interromper a admissão. Nenhuma coluna de identidade MUST
  entrar em `features.npy` ou `feature_names`.
- **FR-403**: A evidência temporal MUST suportar `availability_kind=field` com timestamp
  UTC em microssegundos, declarando formato, fuso, granularidade e o dia de captura por
  arquivo; a auditoria MUST verificar 100 % dos flows (parse, monotonicidade por arquivo
  após ordenação, empates preservados) e terminar `verified` antes de `prepare`.
- **FR-404**: O mapeamento de rótulos do 2018 para famílias MUST ser um artefato versionado
  e MUST NOT reordenar os códigos existentes de `families.npy`: `Botnet Ares` → `bot`;
  `Infiltration - NMAP Portscan` → `portscan`; `Infiltration - Dropbox Download` e
  `Infiltration - Communication Victim Attacker` → `infiltration`; `FTP-BruteForce`,
  `SSH-BruteForce` → `brute_force`; `DoS Slowloris` → `dos_slow`; `DoS Hulk`, `DoS
  GoldenEye` → `dos_fast`; `DDoS-LOIC-HTTP`, `DDoS-LOIC-UDP`, `DDoS-HOIC` → `ddos`; `Web
  Attack - Brute Force`, `- XSS`, `- SQL` → `web_attack`; `BENIGN` → `benign`. Um rótulo
  não mapeado MUST interromper a admissão. Os grupos pré‑registrados permanecem os da 004,
  com `infiltration` adicionada ao grupo com estrutura esperada.
- **FR-405**: A política para o sufixo `- Attempted` MUST ser a registrada na seção
  Clarifications, aplicada de forma idêntica em Train, Validation e Test, com a categoria
  original persistida por flow para diagnóstico; o recall por família MUST ser reportado com
  e sem os flows `Attempted`.
- **FR-406**: A preparação MUST ter identificador próprio
  (`cicids2018-improved-blocked-embargo-v1`), o padrão `[train ×5, gap, validation, gap,
  test, gap]` com segmentos de 300 s, armazém de contexto com rótulo −1 em Test e chaves
  `destination_host`/`source_host` em hash salgado; nenhum IP em claro MUST ser gravado em
  índice, manifesto, registro, fixture ou log.
- **FR-407**: Os perfis `configs/final/cicids2018-entity-L256.json`,
  `cicids2018-global-embargo-L256.json` e `cicids2018-embargo-L1.json` MUST diferir entre
  si apenas em `sequence.key` e `sequence.length`, MUST declarar `seeds = [42, 43, 44, 45,
  46]`, e MUST ser idênticos aos perfis correspondentes da 004 em modelo, loss, otimizador,
  seleção, limiar, `segment_size`, `hidden_size` e orçamento de epochs. `train_stride` MUST
  ser o menor valor ∈ {8, 16, 32} cuja extrapolação, medida por um smoke de desenvolvimento
  na L4, mantenha a grade final dentro de 24 h de GPU (Clarifications); o valor, a medição e
  a extrapolação MUST ser registrados nos três perfis e na análise antes de qualquer treino
  final.
- **FR-408**: `freeze` MUST registrar no protocolo congelado a política de `Attempted`, o
  mapeamento de famílias, a identidade do inventário e a cobertura por família em Train e
  Validation; `evaluate` MUST abrir o Test uma única vez por experimento; toda releitura
  posterior MUST constar em `test-access.jsonl`.
- **FR-409**: A métrica de detecção precoce MUST derivar episódios apenas de rótulos, chaves
  de entidade e disponibilidade (nunca de predições), **em duas chaves**: por host de
  destino (resultado primário) e por host de origem (secundário); MUST reportar, por
  episódio, o número de alvos até o primeiro alarme no limiar de Validation, o recall nos
  primeiros k alvos (k ∈ {1, 10, 100}) e o tamanho do episódio, agregar por família, chave e
  modelo com média e dispersão entre seeds, e ler rótulos de Test somente sob registro de
  acesso. Flows `Attempted` são alvos de ataque também nos episódios (mesma regra de FR‑405);
  cada episódio registra sua fração de `Attempted`.
- **FR-410**: Os notebooks MUST detectar o runtime do Colab por sinais do sistema (variáveis
  de ambiente e caminhos), não por `sys.modules`; MUST verificar que `/content/drive/MyDrive`
  está montado e, se não estiver, interromper com a instrução para o usuário montar (comando
  da extensão no VS Code ou `drive.mount` no navegador) sem chamar `drive.mount` por conta
  própria; MUST obter o código por bundle pinado a um commit (ADR‑008); MUST NOT conter
  credenciais, tokens ou URLs privadas; MUST usar `tracking.mode = deferred`; e cada célula
  MUST ser idempotente e retomável.
- **FR-411**: A aquisição no Colab MUST baixar o zip da URL oficial do DistriNet apenas
  quando ele não estiver no Drive, verificar o SHA‑256 contra o inventário versionado antes
  de qualquer extração, extrair para o disco do runtime e copiar o zip ao Drive; uma
  divergência de hash MUST interromper tudo. A preparação concluída MUST ser persistida no
  Drive como tar com SHA‑256 e restaurada, verificada, nas sessões seguintes; o notebook MUST
  medir o espaço livre do Drive e recusar iniciar a preparação com menos de 15 GB.
- **FR-412**: O repositório MUST versionar uma fixture pequena derivada dos CSVs reais com
  IPs substituídos por valores sintéticos estáveis e rótulos preservados, suficiente para os
  testes de schema, mapeamento, `Attempted`, evidência temporal e episódios; a fixture MUST
  NOT ser usada em nenhum experimento final.
- **FR-413**: A importação dos resultados do Colab para `results/` e a publicação no MLflow
  local MUST seguir o mesmo caminho da 004 (`tracking-sync`), com os novos ids de experimento
  e sem tocar nos experimentos da 003/004.

### Scientific and Methodological Requirements

- **MR-401 — Causalidade**: disponibilidade = início do flow (UTC, microssegundos) dentro
  do dia de captura; ordem (dia, instante, `flow_id`); janela = L flows anteriores da mesma
  chave, rank ≤ alvo, dentro do mesmo dia/arquivo; alvo `y[t]`.
- **MR-402 — Leakage**: `Preprocessor.fit` só em Train; armazém de contexto transform‑only;
  class weight dos alvos de Train; rótulos de Test −1 até a avaliação autorizada; o teste de
  independência de rótulos da 004 MUST passar sobre a fixture do 2018.
- **MR-403 — Embargo**: alvos de Train e de Validation/Test separados por ao menos um
  segmento descartado, inclusive entre ciclos; atribuição cega a rótulos.
- **MR-404 — Comparação justa**: GRU e MC compartilham preparação, índice, seeds,
  preprocessing, loss, seleção, limiar e avaliação; entre construções, comparação primária no
  conjunto comum de alvos com a diferença de Train declarada; entre datasets (2017 vs 2018),
  nenhuma comparação numérica é pré‑registrada — só leitura qualitativa.
- **MR-405 — Proveniência**: CSE/CIC/UNB como origem; DistriNet/KU Leuven como versão
  corrigida, com artigo, URL, data, SHA‑256 e as correções documentadas pelos autores;
  reconstrução por `inventory` + `audit` + `prepare` a partir do zip.
- **MR-406 — Reprodutibilidade**: inventário, evidência, schema, mapeamento de famílias,
  política de `Attempted`, perfis e protocolo congelado versionados; identidade portátil da
  preparação verificada a cada reconstrução; três seeds com média e dispersão (emenda de
  2026‑09‑29).
- **MR-407 — Contratos**: `[B, L, F]` e `[B]` inalterados; F é o número de features após o
  preprocessing do schema novo e é registrado no protocolo.
- **MR-408 — Ética e uso defensivo**: termos de redistribuição do CSE‑CIC‑IDS2018 (citação
  obrigatória) e do DistriNet (citação do artigo) respeitados; IPs de laboratório
  minimizados por hash; finalidade defensiva.
- **MR-409 — Test**: aberto uma vez por experimento após freeze; nenhuma estatística de
  rótulos de Test lida antes, inclusive por episódios e cobertura; releituras registradas.

### Key Entities *(include if feature involves data)*

- **Fonte CSE‑CIC‑IDS2018 corrigida**: dez CSVs de dia (14–16, 20–23, 28 de fevereiro; 1 e 2
  de março de 2018) com identidade, timestamp UTC, features do CICFlowMeter corrigido,
  `Label` e `Attempted Category`; inventariada por hash.
- **Mapeamento de famílias**: tabela versionada rótulo → família → grupo, com a política de
  `Attempted`.
- **Preparação com embargo**: mesma estrutura da 004 (partições, `gap`, armazém de
  contexto, chaves em hash), com identificador e hashes próprios.
- **Episódio de ataque**: sequência máxima de alvos de ataque da mesma família e mesma
  chave de entidade (host de destino — primário — ou host de origem — secundário) no mesmo
  dia, sem intervalo maior que um segmento; derivado de rótulos, incluindo `Attempted`;
  registra a chave (hash) e seu tipo, família, início, fim, tamanho, fração de `Attempted`,
  partição e truncamento.
- **Relatório de detecção precoce**: por experimento, modelo e seed: por episódio, alvos até
  o primeiro alarme e recall em k; agregados por família.

### Required Verification

- Testes unitários: schema `cicids2018_improved_v1` (cabeçalho, identidade excluída,
  features novas); mapeamento de famílias (todos os rótulos do DistriNet, rótulo desconhecido
  interrompe, códigos existentes inalterados); política de `Attempted`; evidência temporal em
  microssegundos UTC; derivação de episódios (fronteiras de dia, intervalo > 300 s, vítima
  diferente, truncamento) e métrica (primeiro alarme, recall em k, ausentes).
- Integração: cadeia completa sobre a fixture do 2018 com embargo, `destination_host`, GRU e
  MC, freeze, avaliação, comparação e detecção precoce; teste de independência de rótulos da
  004 sobre a fixture; teste de que nenhum IP em claro aparece na preparação, no índice, nos
  registros ou na fixture.
- Notebooks: o teste de integridade científica cobre os notebooks novos (só CLI, sem
  credencial, sem `drive.mount` chamado pela célula, detecção de runtime sem `sys.modules`).
- Reconstrução: uma segunda execução de `prepare` no Colab reproduz a identidade portátil
  do split e o `preprocessing_hash` (como SC‑306 da 004).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-401**: A auditoria da fonte real termina `verified` para 100 % dos flows dos dez dias,
  e o inventário reporta hash, encoding e contagens por arquivo; nenhum IP em claro existe
  fora dos CSVs originais.
- **SC-402**: A preparação com embargo registra descartes por dia e nenhum alvo de
  Validation/Test a menos de um segmento de um alvo de Train; uma reconstrução reproduz a
  identidade portátil e o `preprocessing_hash`.
- **SC-403**: O relatório de cobertura declara, antes da grade, alvos por família e partição
  nas duas construções; `bot` e `infiltration` têm pelo menos 1 000 alvos cada em Validation
  na construção por destino, senão a grade não roda antes de o desenho ser revisto e
  registrado (por exemplo, `source_host` para infiltration, decidido e registrado antes de
  qualquer treino).
- **SC-404**: A grade produz, para cada um dos três experimentos, seis runs selecionados
  (três por modelo, emenda de 2026‑09‑29), freeze, uma avaliação de Test e comparação, com ambiente identificado e
  eventos publicados no MLflow local.
- **SC-405**: A análise reporta as quatro diferenças com média e desvio de três seeds e os
  valores por seed, recall por família (com e sem `Attempted`) e por grupo, a diferença por
  construção no conjunto comum, detecção precoce por família e modelo, custo no mesmo
  ambiente e as sete limitações obrigatórias; a conclusão é compatível com o sinal observado.
- **SC-406**: O mesmo notebook, sem edição, executa a cadeia no Colab web e no VS Code com a
  extensão oficial; a única diferença de procedimento é como o Drive é montado, e ela é
  instruída pelo próprio notebook.

## Assumptions

- O arquivo `CSECICIDS2018_improved.zip` (10 426 851 729 bytes, `Last-Modified` 2023‑04‑03,
  conforme o servidor do DistriNet em 2026‑09‑18) permanece disponível na URL oficial; o
  inventário registra o SHA‑256 medido no primeiro download e qualquer download posterior
  MUST reproduzi‑lo.
- Os CSVs corrigidos trazem `Src IP`/`Dst IP` em todos os dias (a re‑extração a partir dos
  pcaps é o que os diferencia dos CSVs oficiais da AWS); se algum dia não trouxer, ele é
  excluído da preparação com registro no inventário.
- As contagens por rótulo e por dia só são conhecidas após o download; a decisão de SC‑403
  usa o relatório de cobertura, não estimativas.
- O disco local não comporta o zip nem os CSVs extraídos; a aquisição, a auditoria e a
  preparação ocorrem no runtime do Colab (disco do runtime). O Drive do pesquisador tem
  ≥ 30 GB livres (Clarifications): zip e preparação persistem lá. Localmente rodam testes,
  fixture, importação e análise.
- O orçamento de treino cresce com o número de flows (≈ 6× o CICIDS2017 se o dataset tiver
  ≈ 16 M flows) e com cinco seeds. O dataset admitido tem 63,2 M flows, e o orçamento
  medido levou à emenda de escopo de 2026‑09‑29 (Clarifications). A regra de `train_stride`
  (FR‑407) usa o teto de 24 h de
  GPU; extrapolação preliminar na T4 da 004: ≈ 26 h com stride 8, o que na L4 (≈ 2× a T4)
  deve caber com stride 8 ou 16. Nenhum outro controle é ajustado; `stride` de Validation
  permanece 1.
- A grade final roda numa **L4** do Colab Pro (Clarifications); o custo é medido no mesmo
  dispositivo dentro de cada experimento e a comparação com a T4 da 004 é declarada não
  comparável. Se a L4 não estiver disponível numa sessão, a grade espera — não se mistura
  GPU dentro de um experimento.
- A extensão oficial do Colab para VS Code monta o Drive pelo comando
  `Colab: Mount Google Drive to Server...` (disponível de forma geral desde a versão 0.2.1,
  fevereiro de 2026); o notebook não depende do mecanismo interno do comando, apenas do
  ponto de montagem resultante.
- O código de sequências, embargo, armazém de contexto, protocolo, comparação e tracking da
  004 é reutilizado sem alteração de comportamento; o que muda é a admissão (schema,
  mapeamento, evidência) e a métrica de detecção precoce, que é um consumidor de logits já
  persistidos.
- Os `flow_id` do CICFlowMeter corrigido continuam únicos por dia dentro de um arquivo, ou
  são desambiguados pela linha física como na 002; o inventário mede e declara.
