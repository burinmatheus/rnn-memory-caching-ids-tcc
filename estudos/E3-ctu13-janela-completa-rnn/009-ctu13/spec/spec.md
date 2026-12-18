# Feature Specification: Validação da distância aprendida com Memory Caching em tráfego real de botnet (CTU‑13)

**Feature Branch**: `main`, a branch observada na criação. A identificação da feature não
depende da branch.

**Feature Directory**: `specs/009-ctu13-botnet-memory`

**Created**: 2026-10-08

**Status**: Rascunho de pré‑registro, com as três clarificações resolvidas em 2026‑10‑08. Nenhum dado do CTU‑13 foi
baixado, nenhuma contagem de rótulo foi feita e nenhum código, configuração, treino ou avaliação
desta feature existe.

**Restrição do pesquisador (mesmo precedente da 006 a 008)**: tudo o que a 009 produz fica em
diretórios e arquivos novos. Nenhum arquivo existente do repositório é alterado: código,
configurações, testes, specs anteriores, resultados de 001–008, notebooks, `CLAUDE.md` e
`.specify/feature.json`. Por isso esta spec foi criada sem gravar `.specify/feature.json` e sem
o hook que reescreve o `CLAUDE.md`.

**Input**: User description: "Feature 009: validar a hipótese da 007 (o Memory Caching estende a
distância de dependência que a GRU aprende) em tráfego real de botnet do CTU‑13
(Stratosphere/CTU Praga, Garcia et al. 2014; 13 cenários, NetFlow bidirecional Argus, ~1,9 GB).
[...] No CTU‑13 o rótulo botnet é do host infectado, inclusive flows de aparência normal, e os
canais de C&C (rótulo próprio) se repetem no histórico do próprio host — evidência atrás, alvo à
frente. Desenho: split por cenário (cenários de desenvolvimento e de teste disjuntos, fixados
antes de ler qualquer rótulo dos cenários de teste); etapa 0 de viabilidade barata só nos
cenários de desenvolvimento (distância entre o C&C mais recente do host e o alvo, e o teto da GRU
com L = 1) antes de construir o pipeline completo; gate pré‑registrado com as três condições da
008; etapa 2 GRU vs GRU+MC com os controles da 007 só com o gate aprovado. [...]"

**Contexto**:
- **007**: num probe construído sobre tráfego benigno real da 2018, o cache estendeu a distância
  que a GRU aprende sob 30 epochs fixas, de L\* = 256 para L\* = 4 096
  (`results/probe007/analysis.md`).
- **2017 e 2018**: o flow isolado já resolve a detecção (na 2018, L = 1 com PR‑AUC 0,99966). A
  memória longa não tem o que fazer (condição i).
- **008 (Unraveled)**: o gate reprovou pela condição (iii). Só 1,7 % dos alvos do APT tinham um
  flow de etapa anterior no histórico do próprio host a até 4 096 flows; 98 % não tinham
  evidência nenhuma (spec 008, §Clarifications 2026‑10‑08). O atacante é externo, e a evidência
  não fica no histórico do host‑alvo.
- **Pergunta da 009**: num dataset em que a evidência fica, por construção, no histórico do
  próprio host (os canais de C&C do host infectado), o flow atual deixa de bastar e a evidência
  fica ao alcance de uma janela viável? Havendo, o efeito da 007 aparece na detecção?
- **Critério de escolha do dataset**: o CTU‑13 foi escolhido por ter a estrutura que torna a
  hipótese *testável*, não por favorecer um resultado. O gate pode reprovar, e "não testável" é
  um resultado válido (princípio XVIII).

**Fatos do dataset já verificados** (só documentação pública dos autores e a tabela agregada
publicada; nenhuma contagem nova, nenhum arquivo baixado):
- **Origem**: Stratosphere Laboratory, CTU Praga (Garcia, Grill, Stiborek, Zunino, "An empirical
  comparison of botnet detection methods", Computers & Security 45, 2014). Capturas de 2011 na
  rede da universidade.
- **Estrutura**: 13 cenários (CTU‑Malware‑Capture‑Botnet‑42 a 54), cada um com uma amostra de
  malware executada em 1, 3 ou 10 hosts infectados, misturada a tráfego normal e de fundo. Os
  arquivos de NetFlow bidirecional (Argus) trazem início, duração, protocolo, endereços e portas,
  direção, estado, ToS, pacotes, bytes e o rótulo. O pacote completo tem cerca de 1,9 GB.
- **Rótulos**: todo flow começa como `Background`. Flows de hosts verificados como legítimos
  recebem rótulos `Normal`, e o tráfego de ou para os IPs infectados recebe rótulos `Botnet`. Os
  rótulos de C&C são um subtipo dos de botnet. Os README dos cenários avisam que `To‑Botnet` (flows
  enviados ao bot por computadores desconhecidos) não deve ser tomado como malicioso em si.
- **Tabela publicada pelos autores** (por cenário: flows totais; % botnet, normal, C&C e
  background; bots):

  | Cenário | Família | Bots | Flows | Botnet | Normal | C&C | Background |
  | --- | --- | --- | --- | --- | --- | --- | --- |
  | 1 | Neris | 1 | 2 824 636 | 1,41 % | 1,07 % | 0,03 % | 97,47 % |
  | 2 | Neris | 1 | 1 808 122 | 1,04 % | 0,5 % | 0,11 % | 98,33 % |
  | 3 | Rbot | 1 | 4 710 638 | 0,56 % | 2,48 % | 0,001 % | 96,94 % |
  | 4 | Rbot | 1 | 1 121 076 | 0,15 % | 2,25 % | 0,004 % | 97,58 % |
  | 5 | Virut | 1 | 129 832 | 0,53 % | 3,6 % | 1,15 % | 95,7 % |
  | 6 | Menti | 1 | 558 919 | 0,79 % | 1,34 % | 0,03 % | 97,83 % |
  | 7 | Sogou | 1 | 114 077 | 0,03 % | 1,47 % | 0,02 % | 98,47 % |
  | 8 | Murlo | 1 | 2 954 230 | 0,17 % | 2,46 % | 2,4 % | 97,32 % |
  | 9 | Neris | 10 | 2 753 884 | 6,5 % | 1,57 % | 0,18 % | 91,7 % |
  | 10 | Rbot | 10 | 1 309 791 | 8,11 % | 1,2 % | 0,002 % | 90,67 % |
  | 11 | Rbot | 3 | 107 251 | 7,6 % | 2,53 % | 0,002 % | 89,85 % |
  | 12 | NSIS.ay | 3 | 325 471 | 0,65 % | 2,34 % | 0,007 % | 96,99 % |
  | 13 | Virut | 1 | 1 925 149 | 2,01 % | 1,65 % | 0,06 % | 96,26 % |

  Os percentuais vêm de uma reprodução secundária da tabela dos autores. O plano confere a tabela
  original antes de usá‑la para fixar o split.

**Predições registradas antes de qualquer dado baixado**:
- **Etapa 0**: sem predição forte.
  - **A favor**: o rótulo é do host, e parte dos flows do bot (DNS, HTTP comum) não se distingue
    sozinha de tráfego normal. O C&C se repete no histórico do bot.
  - **Contra**: trabalhos anteriores relatam acurácia alta ao nível do flow no CTU‑13, e
    atividades como spam e varredura são reconhecíveis num flow só. O teto em L = 1 pode
    reprovar o gate, como na 2018. Nos cenários com C&C raro (0,001 % a 0,007 %), a condição
    (iii) também pode reprovar.
- **Etapa 2 (se houver)**: a mesma da 007, de que o cache estende a distância que a GRU aprende.

## Clarifications

### Session 2026-10-08

O pesquisador escolheu as opções recomendadas nas três questões, antes de qualquer dado baixado.

- Q: Como atribuir os cenários às partições? (FR‑906) → A: Famílias nos dois lados. Famílias com
  mais de um cenário (Neris, Rbot, Virut) têm cenários em desenvolvimento e em Test. A pergunta é
  sobre memória, não sobre generalização para família não vista. A regra exata é fixada no plano
  só com os metadados publicados.
- Q: Quem é negativo? (FR‑907) → A: Só os flows `Normal` verificados. O `Background` fica como
  contexto sem rótulo nos históricos, nunca como alvo.
- Q: Qual o conjunto do gate? (FR‑911) → A: Os flows `From‑Botnet` que não são C&C e que,
  sozinhos, parecem tráfego comum, por uma regra de protocolo e porta de destino fixada no plano
  antes de qualquer leitura de rótulo (por exemplo, DNS e HTTP/HTTPS). Spam, varredura e os
  demais positivos ficam fora desse conjunto, mas continuam positivos no treino e na avaliação
  geral. O tamanho do conjunto é registrado por partição.

### Session 2026-10-08 (T902: conferência da tabela publicada)

Feita só com metadados públicos, sem baixar nenhum arquivo de flows.
- **Fontes**:
  - a tabela de percentuais por cenário aparece igual em duas reproduções independentes: a
    usada nesta spec e a Tabela 5 de arXiv 2109.07593;
  - os README dos 13 diretórios `CTU-Malware-Capture-Botnet-42` a `-54` dão a família, os IPs
    infectados, a duração e os flows bidirecionais do bot.
- **Bots**: os 13 README confirmam os números da tabela (1, 1, 1, 1, 1, 1, 1, 1, 10, 10, 3, 3 e 1).
  Em todos os cenários o primeiro bot é `147.32.84.165`, o que confirma a chave
  `(cenário, endereço)`.
- **Flows do bot** (README): 40 961; 20 941; 53 518; 5 160; 1 802; 9 260; 126; 12 254; 185 087;
  106 353; 3 bots (sem total no README); 2 143; 40 003. Conferem com os percentuais botnet + C&C
  da tabela (por exemplo, cenário 1: 1,44 % de 2 824 636 = 40 675; cenário 10: 8,11 % de
  1 309 791 = 106 224).
- **Divergência**: o README do cenário 6 chama a família de DonBot, e a tabela, de Menti. A regra
  de R‑05 não muda, porque é uma família de um cenário só e fica em Train nos dois casos. A
  análise cita os dois nomes.
- **Consequência registrada, sem mudança de regra**: os cenários 5 (Train, 1 802 flows do bot em
  30 min), 7 (Test, 126) e 12 (Validation, cerca de 700 por bot) devem ter poucos alvos
  positivos elegíveis com ≥ 4 095 anteriores. A Validation fica dominada pelo cenário 9; as
  coberturas por cenário saem em `targets.json` e na análise.

### Session 2026-10-08 (execução, T933–T934: rótulos não documentados)

- **T933**: os 13 arquivos (2 728 325 603 bytes) foram adquiridos para o Drive; `source_identity`
  c32e3ede…. A admissão leu 19 976 700 linhas, todas com 15 campos, e admitiu 19 932 669 flows
  (44 031 sem extremo interno), com 13 621 hosts e um bloco por cenário. A partição foi selada
  (a5c7d160…).
- Q: `labels` falhou com `UNKNOWN_LABEL` em `flow=From-Background-CVUT-Proxy` (cenário 1). O que
  fazer? Um diagnóstico só nos cenários de desenvolvimento, depois do selo, mostrou três famílias
  de prefixo fora da página do dataset:
  - `To-Background-*` (de ~31 mil a 2,2 milhões por cenário);
  - `From-Background-*` (de 48 a 1 041);
  - `Normal-*` sem `From`/`To` (de 1 a 22, por exemplo `Normal-V42-HTTP-windowsupdate`).

  O token `CC` aparece em todos os cenários de desenvolvimento. → A: as três viram contexto,
  nunca alvo. Decisão do pesquisador, depois de pedir a revisão: a escolha não toca nos
  positivos (`From-Botnet`), na evidência (C&C), nos negativos (`From-Normal`, a Q2) nem no
  conjunto do gate, então é neutra para a hipótese. Como contexto, o tráfego de fundo fica nos
  históricos sem virar rótulo: como negativo traria ruído, e fora dos históricos encurtaria as
  distâncias de forma artificial.
- **Divergência registrada (FR‑904)**: o arquivo do cenário 9 tem 2 087 508 linhas, e a tabela
  publicada diz 2 753 884. Os flows do bot (184 987 = 182 014 + 2 973 de C&C) conferem com o README
  (185 087), então a divergência está no total da tabela. Nada foi corrigido.
- **T934, identidade** (commit fc7eaf4, no Colab L4): admission ac911aa2…, partition 6a320205…,
  labels 58ed095d…, preprocessor 908350c7… (F = 57).
  - **Alvos elegíveis**: Train tem 131 725 positivos e 194 370 negativos, de 14 e 19 hosts.
    Validation tem 144 974 positivos e 17 854 negativos, de 12 e 6 hosts.
  - **Conjunto do gate na Validation**: 100 839 positivos, todos do cenário 9, e 17 709
    negativos. Os cenários 11 e 12 não têm positivos elegíveis no conjunto do gate.
  - **Cenário 5**: nenhum positivo elegível; o bot tem só 901 flows.
- **T935, distâncias** (`distances.json`, resumo `train_and_validation`):
  - 130 402 alvos, dos quais só 6 sem evidência;
  - mediana de 64,0 (quartis 28 e 142);
  - fração a até 4 096 flows: 0,984.
  - Por partição: Train tem mediana 735 (cenário 1: 29 438 alvos), e Validation tem mediana 48
    (cenário 9: 100 839 alvos, máximo 311, 99,5 % a até 256).
  - **Condições**: (ii) passa exatamente no limite (64 não é < 64) e (iii) passa. As distâncias
    não encerram a feature, então segue‑se o teto (R‑11).

### Session 2026-10-08 (T937–T938: teto, evidência e decisão do gate)

- **Teto (T937)**, PR‑AUC de Validation no conjunto do gate (100 839 positivos, todos do cenário 9,
  e 17 709 negativos), seeds 42 / 43 / 44:

  | L | PR‑AUC | ROC‑AUC | Recall em 0,5 | FPR em 0,5 |
  | --- | --- | --- | --- | --- |
  | 1 | 0,9249 / 0,9267 / 0,9220 | 0,71 / 0,71 / 0,70 | 0,073 | 0,012 |
  | 64 | 1,0000 / 1,0000 / 1,0000 | 1,0 | ≈ 1,0 | ≈ 0,0055 |
  | 256, 1 024, 4 096 | 1,0 nas três seeds | 1,0 | 1,0 | 0,0 |

  Com 85 % de positivos no conjunto do gate, a linha de base do PR‑AUC é cerca de 0,85. Em L = 1
  a GRU quase não separa (ROC‑AUC 0,70, Recall 7 %): o flow isolado é ambíguo. Com a janela do
  host a separação é perfeita a partir de L = 64, com o melhor epoch entre 1 e 4.
- **Evidência do gate (T938)**: `gate-evidence.json` 65e7d744…, `evidence_scope` full, outcome
  **passes**. (i) passa (nenhuma seed ≥ 0,99 em L = 1), (ii) passa (mediana 64), (iii) passa
  (0,984). H‑E, H‑F e H‑G são verdadeiras.
- Q: O gate passou, mas a GRU sem cache já é perfeita a partir de L = 64, então GRU vs GRU+MC nos
  L ∈ {256, 1 024, 4 096} empataria em 1,0 e não teria como mostrar vantagem do cache. Como
  seguir? → A: **Gate aprovado** (decisão do pesquisador, 2026‑10‑08). A etapa 2 passa a comparar
  **RNN vs RNN+MC** em vez de GRU vs GRU+MC. Na 007 a RNN sem portas teve memória efetiva mais
  curta que a GRU, então é o par em que o cache pode ter margem aqui. Registrado antes de qualquer
  treino da etapa 2 e de qualquer acesso aos cenários de Test.
  - **Par**: `rnn` e `rnn_mc` (`rnn_mc_state_key_gate_v2`, segmento 64, gate 64), pelas factories
    da 006, com o orçamento, a amostragem e a seleção do teto. GRU e GRU+MC não rodam na etapa 2:
    a GRU sem cache já está saturada, o que fica como resultado da etapa 0.
  - **L da grade (T939)**: {256, 1 024, 4 096}. Cobrem a distância medida (mediana 64, P75 142,
    98,4 % a até 4 096) e dão ao cache 4, 16 e 64 segmentos.
  - **"Aprende" (revisto antes de qualquer run da etapa 2)**: PR‑AUC de Validation no conjunto do
    gate ≥ 0,99 em pelo menos 2 de 3 seeds, o mesmo limite da condição (i). O critério herdado da
    007 (> 0,9) não serve aqui, porque a GRU em L = 1 já dá 0,92 com Recall de 7 %. L\* de um
    modelo é o maior L da grade em que ele aprende.
  - **H‑B′ (para o par sem portas)**: L\*_RNN+MC > L\*_RNN; ou, com o mesmo L\*, a RNN+MC aprende
    em menos epochs nas três seeds no maior L comum. A evidência positiva pré‑registrada segue a
    regra da 007, com o par sem portas: num mesmo L, a RNN+MC aprende em ≥ 2 de 3 seeds, a RNN
    não aprende em ≥ 2 de 3, e o PR‑AUC de Test da RNN+MC é maior nas três seeds.
  - **Escopo**: o item de Out of scope "O par RNN/RNN+MC, já coberto pela 006 e pela 007" deixa de
    valer para a etapa 2 desta feature.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - US-043 — Admissão do CTU‑13 sem vazamento (Priority: P1)

Como pesquisador, quero os flows do CTU‑13 admitidos com proveniência, sem features
identificadoras e com os cenários de teste fixados e selados antes de qualquer leitura de rótulo
deles. Assim, qualquer resultado posterior fica auditável e livre de vazamento.

**Why this priority**: sem a admissão, nenhuma etapa existe. É também onde está o maior risco de
vazamento: o mesmo IP infectado se repete entre cenários, e há poucos hosts infectados.

**Independent Test**: com uma fixture pequena no formato dos arquivos bidirecionais do CTU‑13,
verificar:
- inventário com sha256 de cada arquivo e a origem;
- ausência de endereços, portas de origem e timestamps brutos nas entradas do modelo;
- partição por cenário selada antes de qualquer leitura de rótulo;
- recusa de ler rótulos dos cenários de teste antes do protocolo congelado.

**Acceptance Scenarios**:

1. **Given** os arquivos de NetFlow bidirecional rotulados, baixados da origem oficial, **When**
   a admissão roda, **Then** cada arquivo fica inventariado com sha256, tamanho, URL e data de
   obtenção, e nenhum arquivo de origem é alterado.
2. **Given** os 13 cenários, **When** a partição é fixada, **Then** a atribuição de cada cenário a
   Train, Validation ou Test é selada a partir só dos metadados publicados (família, número de
   bots, flows), antes de qualquer leitura de rótulo.
3. **Given** um IP que aparece em mais de um cenário, **When** os históricos são montados,
   **Then** a chave do host inclui o cenário, e nenhuma janela mistura cenários.
4. **Given** os cenários de teste, **When** qualquer etapa anterior ao protocolo congelado tenta
   ler seus rótulos, **Then** ela falha de forma explícita.

---

### User Story 2 - US-044 — Etapa 0: viabilidade barata nos cenários de desenvolvimento (Priority: P1)

Como pesquisador, quero saber, antes de construir a grade GRU vs GRU+MC, se no CTU‑13 o flow
atual já basta e se a evidência de C&C está ao alcance de uma janela viável. Isso é medido só nos
cenários de desenvolvimento.

**Why this priority**: é o gate que faltou na 2018 e que reprovou a 008. Ele custa uma fração da
grade e evita repetir um experimento sem espaço para a memória.

**Independent Test**: só com os cenários de desenvolvimento, medir a distribuição das distâncias
entre a evidência de C&C e os alvos, e treinar a GRU com L = 1 e com os L longos, sem MC, em três
seeds, avaliando só na Validation. A decisão do gate fica registrada antes de qualquer acesso aos
cenários de teste.

**Acceptance Scenarios**:

1. **Given** os rótulos dos cenários de desenvolvimento, **When** a distância é medida, **Then** a
   análise reporta a distribuição da distância, em flows do histórico do mesmo host no mesmo
   cenário, entre o flow de C&C mais recente e cada alvo do conjunto do gate, e a fração de alvos
   sem evidência.
2. **Given** a partição selada, **When** o teste do teto roda, **Then** cada combinação (L, seed)
   tem métricas de Validation no conjunto do gate, e nenhum dado dos cenários de teste é lido.
3. **Given** o critério pré‑registrado do gate, **When** os números estão disponíveis, **Then** a
   decisão fica registrada na spec, com os números, antes de qualquer acesso aos cenários de teste.
4. **Given** as distâncias já reprovando o gate pela condição (ii) ou (iii), **When** o
   pesquisador decide, **Then** a feature pode encerrar sem o teto. Isso é previsto aqui, e não é
   um desvio como na 008.

---

### User Story 3 - US-045 — GRU vs GRU+MC no CTU‑13, se o gate passar (Priority: P2)

Como pesquisador, quero a grade GRU vs GRU+MC com os controles da 007, nos L escolhidos pela
distância medida. Assim, testo se o efeito da 007 aparece em detecção de botnet.

**Why this priority**: é o teste da hipótese, mas só existe se a US‑044 mostrar espaço para a
memória.

**Independent Test**: para cada L da grade, os runs de GRU e GRU+MC terminam, o protocolo é
congelado antes do Test, e os cenários de teste são abertos uma vez por experimento.

**Acceptance Scenarios**:

1. **Given** o gate aprovado, **When** a grade roda, **Then** GRU e GRU+MC compartilham dados,
   janelas, seeds, ordem dos batches, otimizador, loss, orçamento, seleção, limiar e avaliação, e
   diferem só no cache.
2. **Given** os runs terminados, **When** o Test é aberto, **Then** há uma única abertura por
   experimento, depois do protocolo congelado, e as métricas saem por cenário e no agregado.

---

### User Story 4 - US-046 — Análise pré‑registrada, inclusive nula (Priority: P2)

Como pesquisador, quero uma análise com a estrutura fixada antes de qualquer número. Ela reporta
o gate, as distâncias, o resultado da etapa 2 se houver, os desvios e as limitações.

**Why this priority**: o gate pode reprovar. Nesse caso, a análise é o próprio resultado da
feature e fecha, com três datasets reais, a pergunta sobre memória longa ao nível do flow.

**Independent Test**: cada número da análise vem de um registro selado da 009, e cada hipótese
tem um resultado declarado, inclusive "não testável".

**Acceptance Scenarios**:

1. **Given** o gate reprovado, **When** a análise é escrita, **Then** ela declara que a hipótese
   não é testável no CTU‑13, com os números que decidiram, e os cenários de teste nunca são
   abertos.
2. **Given** a etapa 2 executada, **When** a análise é escrita, **Then** ela reporta o L\* de
   cada modelo, as diferenças pareadas, as métricas obrigatórias, o custo e as limitações.

---

### Edge Cases

- **O gate reprova.** A feature termina com resultado nulo declarado, e os cenários de teste não
  são abertos.
- **O mesmo IP infectado em vários cenários.** Os bots do CTU‑13 reaproveitam endereços entre
  capturas. A chave do host inclui o cenário, o IP nunca é feature, e a partição é por cenário,
  então o modelo não reconhece o host do Test pelo endereço.
- **Poucos hosts positivos.** A maioria dos cenários tem um bot. O modelo pode aprender o "estilo"
  de poucos hosts em vez do comportamento. A partição por cenário põe bots diferentes em Train e
  Test, e a análise declara o número de hosts positivos por partição.
- **C&C raro ou ausente num cenário de desenvolvimento.** Em alguns cenários, o C&C é 0,001 % a
  0,007 % dos flows. Os alvos sem evidência contam como fora do alcance na condição (iii), como na
  008, e não são descartados.
- **Tráfego `Background`.** É 90 % a 98 % dos flows e não tem rótulo verificado. Seu papel (alvo,
  contexto ou descarte) é decidido no FR‑907.
- **Flows `To‑Botnet`.** Os autores avisam que não são maliciosos em si. Eles entram no histórico
  do bot como contexto, mas não são alvos positivos.
- **Hosts com histórico mais curto que L.** Seguem uma regra única de elegibilidade, fixada no
  plano e igual para todos os L, como na 008.
- **Cenários curtos.** Alguns duram menos de uma hora. Hosts com poucos flows podem não ter alvos
  elegíveis no maior L, e as frações descartadas são registradas por cenário.
- **Rótulos fora do mapeamento pré‑registrado.** Qualquer rótulo que não caia nas famílias
  Background, Normal ou Botnet, com ou sem C&C, falha a admissão sem reclassificação silenciosa.
- **Linhas malformadas.** A lição da 008: a leitura confere o número de campos por linha e falha
  de forma explícita, em vez de deslocar colunas em silêncio.

## Scientific Context & Scope *(mandatory)*

### Research contribution

Testa, em tráfego real de botnet, se a propriedade que tornou o cache útil na 007 existe fora de
uma tarefa construída: um flow atual ambíguo, com a evidência no passado do mesmo host e ao
alcance de uma janela viável. É o terceiro dataset real do projeto, e o primeiro escolhido pela
estrutura de evidência no próprio host. Se o gate aprovar, testa se o cache estende a distância
que a GRU aprende também em detecção. Se reprovar, a análise mostra com números, em três datasets
reais com estruturas diferentes, por que a memória longa não teve espaço ao nível do flow.

### Experiment classification

- **Admissão do CTU‑13 (US‑043)**: não é experimento; é admissão de dataset, como a 002, a 005 e
  a 008, pelo princípio VIII.
- **Etapa 0 (US‑044)**: experimento final de viabilidade, pré‑registrado, com três seeds e só nos
  cenários de desenvolvimento. O resultado é um achado sobre o dataset, não uma métrica de
  detecção no Test.
- **Grade (US‑045)**: experimento final do par principal (GRU vs GRU+MC), condicionado ao gate.
- **Smokes e orçamento**: de desenvolvimento (princípio XVI).
- **Exposição declarada**: o CTU‑13 nunca foi usado no projeto, e nenhum dado dele foi baixado. A
  escolha foi motivada pela 008 e pela tabela publicada pelos autores, que já mostra os
  percentuais agregados de botnet e C&C por cenário (inclusive dos que serão de teste).

### In scope

- Aquisição dos arquivos de NetFlow bidirecional rotulados dos 13 cenários, inventário e
  conferência da tabela publicada.
- Partição por cenário, fixada só com metadados públicos e selada antes de qualquer leitura de
  rótulo.
- Sequências por host e por cenário, com ordenação causal.
- Etapa 0: distâncias de C&C e teste do teto (GRU sem MC, L = 1 contra L longos), só nos cenários
  de desenvolvimento.
- Se o gate passar: a grade GRU vs GRU+MC com os controles da 007, a abertura única dos cenários
  de teste, a comparação, a inspeção do gate do cache e o custo.
- A análise pré‑registrada e a revisão constitucional (gate 5).

### Out of scope

- Os pcaps e qualquer reextração de features (os NetFlows dos autores são a entrada).
- Os NetFlows unidirecionais e as saídas do Bro, só os bidirecionais.
- Outros datasets da Stratosphere (CTU‑Malware‑Capture fora dos 13 cenários, IoT‑23) e de APT
  (DAPT2020, CICAPT‑IIoT2024); qualquer um seria uma feature nova.
- Classificação de família de botnet ou detecção de C&C como alvo. O alvo continua binário
  (princípio XIV).
- O par RNN/RNN+MC, já coberto pela 006 e pela 007.
- Busca de hiperparâmetros. A arquitetura e o orçamento são os da 007/008, salvo o que o plano
  justificar.
- Publicação no MLflow. Só se o pesquisador pedir, depois da análise.

### Hypothesis handling

Resultados negativos, nulos e "não testável" são válidos (princípio XVIII). As hipóteses são as da
008, com a evidência redefinida para o C&C do próprio host.

- **H‑E (espaço para memória)**: no conjunto do gate, a GRU com L = 1 tem PR‑AUC de Validation
  menor que 0,99 em pelo menos 2 de 3 seeds.
- **H‑F (distância)**: a mediana da distância entre o C&C mais recente e os alvos do conjunto do
  gate, entre os alvos com evidência, é de pelo menos 64 flows (um segmento do cache).
- **H‑G (alcance)**: pelo menos metade dos alvos do conjunto do gate tem um C&C a até 4 096 flows
  no histórico do host, no mesmo cenário. Alvos sem evidência contam como fora do alcance.
- **H‑B′ (réplica da 007)**: só se H‑E, H‑F e H‑G passarem. L\*_GRU+MC > L\*_GRU nos alvos do gate,
  ou, com o mesmo L\*, a GRU+MC aprende em menos epochs nas três seeds no maior L comum.
- **Evidência positiva pré‑registrada**: a mesma regra da 007. Num mesmo L, a GRU+MC aprende em
  pelo menos 2 de 3 seeds, a GRU não aprende em pelo menos 2 de 3, e a métrica de Test da GRU+MC
  é maior nas três seeds.

Limitações que a análise MUST declarar:
1. **Capturas de 2011**, numa rede universitária. Os protocolos e as famílias de malware são
   antigos.
2. **Poucos hosts infectados**: 35 bots nos 13 cenários, a maioria em cenários de um bot só. O
   resultado é um estudo de caso, não uma estimativa geral.
3. **Rótulos ao nível do host**, aplicados pelos autores por endereço. Flows benignos de um host
   infectado são positivos por definição, e o `Background` não é verificado.
4. **Os rótulos são dos autores** e não são reconferidos a partir dos pcaps.
5. **L\* depende do orçamento fixo de epochs**, como na 007.
6. **Exposição parcial**: os percentuais agregados de cada cenário, inclusive dos de teste, foram
   vistos antes do split, na tabela publicada.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-901**: A 009 MUST NOT modificar, renomear nem apagar nenhum arquivo existente do
  repositório. Tudo o que ela produz MUST viver em arquivos e diretórios novos.
- **FR-902**: A aquisição MUST obter os arquivos de NetFlow bidirecional rotulados dos 13 cenários
  da origem oficial.
  - **Registro**: para cada arquivo, URL, data de obtenção, tamanho e sha256.
  - **Integridade**: nenhum arquivo de origem MUST ser alterado.
  - **Local**: a aquisição e a preparação MUST rodar no ambiente remoto (Colab), como na 008.
- **FR-903**: A admissão MUST registrar, por cenário e sem ler rótulos, o primeiro e o último
  timestamp, a monotonicidade e o número de flows, e MUST conferir o número de campos de cada
  linha. Nenhuma janela MUST atravessar cenários.
- **FR-904**: A admissão MUST conferir, depois do selo da partição e só nos cenários de
  desenvolvimento, as contagens de flows contra a tabela publicada. Divergências são registradas,
  não corrigidas.
- **FR-905**: A política de features MUST excluir das entradas do modelo endereços, portas de
  origem, timestamps brutos e o próprio rótulo. A lista final MUST ser fixada no plano antes de
  qualquer leitura de rótulo. Features categóricas mantidas (protocolo, direção, estado) MUST ser
  codificadas com vocabulário ajustado só no Train.
- **FR-906**: A partição MUST ser por cenário, determinística, fixada só a partir dos metadados
  publicados (família, número de bots, flows e duração) e selada antes de qualquer leitura de
  rótulo.
  - **Papéis**: cenários de Train e de Validation (os de desenvolvimento, usados na etapa 0) e
    cenários de Test (só na etapa 2).
  - **Atribuição**: as famílias com mais de um cenário (Neris, Rbot, Virut) têm cenários em
    desenvolvimento e em Test. A regra exata é fixada no plano, só com os metadados publicados.
- **FR-907**: O alvo MUST ser o rótulo binário do flow atual, `y[t]` (princípio II).
  - **Positivos**: os flows `From‑Botnet` dos hosts infectados, inclusive os de C&C.
  - **Fora dos positivos**: os flows `To‑Botnet`, que entram como contexto sem rótulo.
  - **Negativos**: só os flows `Normal` verificados.
  - **Contexto sem rótulo**: os flows `Background`, que entram nos históricos e nunca são alvos.
  - **Uso**: o conjunto do gate serve para o teste do teto e para os recortes da etapa 2, nunca
    para selecionar modelo.
- **FR-908**: As sequências MUST ser por host e por cenário, com a janela formada pelos L flows
  anteriores em que o host é um dos extremos, em ordem causal. A chave do host MUST vir do
  endereço e do cenário, que nunca são features.
- **FR-909**: O teste do teto MUST treinar a GRU sem MC com L = 1 e com os L longos fixados no
  plano (como na 008, até 4 096). São três seeds, só nos cenários de desenvolvimento, avaliadas só
  na Validation, com a mesma regra de elegibilidade de alvos para todos os L.
- **FR-910**: A distância MUST ser medida só nos cenários de desenvolvimento, em posições do
  histórico do host no mesmo cenário, entre o flow de C&C mais recente e cada alvo do conjunto do
  gate. Ela é reportada como distribuição, com a fração de alvos sem evidência.
- **FR-911**: O gate MUST seguir o critério pré‑registrado da 008. Ele reprova se ocorrer
  qualquer uma destas condições:
  - (i) a GRU com L = 1 tem PR‑AUC de Validation ≥ 0,99 no conjunto do gate em pelo menos 2 de 3
    seeds;
  - (ii) a mediana da distância entre a evidência e o alvo (FR‑910) é menor que 64 flows;
  - (iii) menos da metade dos alvos do conjunto do gate tem a evidência a até 4 096 flows no
    histórico do host.

  O conjunto do gate é formado pelos flows `From‑Botnet` que não são C&C e que caem numa regra de
  protocolo e porta de destino de tráfego comum (por exemplo, DNS e HTTP/HTTPS), contra os
  negativos do FR‑907 que caem na mesma regra. A regra é fixada no plano antes de qualquer
  leitura de rótulo e se aplica igualmente a positivos e negativos. Os demais positivos
  continuam positivos no treino e na avaliação geral.

  As distâncias (ii, iii) MUST ser medidas antes do teto. Se elas já reprovarem, o pesquisador
  pode encerrar sem o teto, com a decisão registrada (US‑044, cenário 4). Caso contrário, o gate
  aprova só com as três condições avaliadas. A decisão MUST ser registrada na spec, com os
  números, antes de qualquer acesso aos cenários de teste.
- **FR-912**: Se o gate passar, a grade MUST comparar GRU e GRU+MC com os controles da 007: três
  seeds, orçamento fixo sem early stopping, seleção pelo PR‑AUC de Validation, protocolo
  congelado e uma abertura dos cenários de teste por experimento.
- **FR-913**: A avaliação MUST reportar Precision, Recall, F1, FPR, a matriz de confusão, PR‑AUC e
  ROC‑AUC (princípio IX), por cenário de teste e no agregado, e o Recall separado em C&C e não
  C&C. Esses recortes são pré‑registrados e nunca selecionam modelo.
- **FR-914**: O custo MUST ser medido na mesma GPU para os modelos comparados: throughput,
  latência p50/p95/p99 quando o volume permitir, e memória.
- **FR-915**: A estrutura da análise MUST ser pré‑registrada antes do primeiro run da etapa 0, e
  preenchida só a partir dos registros selados.
- **FR-916**: O uso do dataset MUST respeitar a licença publicada pela Stratosphere e citar os
  autores. Os dados completos não entram no repositório, só registros pequenos e metadados.

### Scientific and Methodological Requirements

- **MR-901 — Temporal causality**: a ordem vem do início do flow, com desempate determinístico
  fixado no plano. A janela contém só `x[t-L+1], …, x[t]` do mesmo host no mesmo cenário. O alvo
  é `y[t]`.
- **MR-902 — Leakage prevention**:
  - Imputação, escala, vocabulários e class weight são ajustados só no Train.
  - Os rótulos dos cenários de teste ficam indisponíveis até o protocolo congelado.
  - Nenhuma contagem de rótulo sobre os arquivos de origem antes da partição selada.
  - Endereços, portas de origem e cenário fora das entradas.
- **MR-903 — Fair comparison**:
  - **No teto**: L = 1 e os L longos usam o mesmo modelo, dados, alvos, seeds e orçamento, e
    diferem só no comprimento da janela.
  - **Na grade**: GRU e GRU+MC seguem os controles da 007 e diferem só no cache, com backbone
    compartilhado e parâmetros declarados.
- **MR-904 — Data provenance**: CTU‑13, Stratosphere Laboratory, CTU Praga (Garcia et al.,
  Computers & Security 45, 2014), arquivos bidirecionais rotulados por cenário, com URL, data de
  obtenção e sha256 por arquivo. As transformações são reproduzíveis a partir desses arquivos.
- **MR-905 — Reproducibility**: perfis versionados, seeds 42–44, versões, dispositivo, data e
  hora, checkpoints com sha256, e os rótulos de desenvolvimento e final explícitos.
- **MR-906 — Tensor contracts**: a entrada é `[B, L, F]`, com F fixado pela política de features,
  e a saída é `[B]`. Os pesos do cache são `[B, N]` e somam 1.
- **MR-907 — Defensive and ethical use**: dataset público de pesquisa, com citação. Os endereços
  da rede da universidade não são features e não são publicados nos resultados além do que os
  autores já publicaram.

### Key Entities *(include if feature involves data)*

- **Cenário**: número (1–13), família, número de bots, duração, arquivo, URL, sha256 e papel na
  partição (Train, Validation ou Test).
- **Flow admitido**: cenário, chave de ordenação, endereços (só para a chave do host), features
  retidas e o rótulo (lido só depois do selo, e só nos cenários liberados).
- **Partição selada**: atribuição de cada cenário, a regra, os metadados usados e o hash.
- **Histórico do host**: a sequência causal dos flows de um host num cenário.
- **Conjunto do gate**: os positivos definidos no FR‑911 contra os negativos do FR‑907, em cada
  partição de desenvolvimento.
- **Distância de evidência**: para cada alvo do gate, as posições até o C&C mais recente do
  host, ou "sem evidência".
- **Run do teste do teto**: L, seed, configuração e métricas de Validation.
- **Decisão do gate**: os números, o critério e a data, registrados na spec antes do Test.
- **Experimento da grade**: os runs, o protocolo congelado, a abertura do Test e a comparação.

### Required Verification

- **Testes unitários**:
  - exclusão das colunas identificadoras;
  - conferência do número de campos por linha;
  - vocabulário categórico ajustado só no Train;
  - partição por cenário determinística e selada;
  - recusa de ler rótulos dos cenários de teste antes do protocolo;
  - janelas causais por host e cenário, sem atravessar cenários;
  - mapeamento de rótulos (C&C, `From‑Botnet`, `To‑Botnet`, `Normal`, `Background`);
  - distância ao C&C mais recente e a contagem dos alvos sem evidência;
  - alvo `y[t]` correto.
- **Integração**: a cadeia aquisição → admissão → partição → distâncias → teto numa fixture no
  formato dos arquivos do CTU‑13, incluindo o registro da decisão do gate e a recusa de abrir o
  Test com o gate reprovado.
- **Reprodutibilidade**: o notebook só orquestra módulos versionados, e o plano fixa os comandos
  exatos.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-901**: Todos os arquivos usados ficam inventariados com sha256 e origem, e nenhuma coluna
  identificadora está entre as entradas do modelo, o que é verificado por teste.
- **SC-902**: A partição é selada antes de qualquer contagem de rótulo. Nenhuma janela atravessa
  cenários, e nenhum rótulo de cenário de teste é lido antes do protocolo congelado.
- **SC-903**: A etapa 0 reporta a distribuição das distâncias de C&C e, se o pesquisador não
  encerrar antes, três seeds de métricas de Validation para L = 1 e para cada L longo. A decisão
  do gate é registrada com números antes de qualquer acesso ao Test.
- **SC-904**: A etapa 0 cabe em no máximo 24 h de L4, estimadas por um smoke antes dos runs
  finais.
- **SC-905**: Se o gate passar, a grade reporta GRU e GRU+MC em três seeds, com o protocolo
  congelado e uma abertura do Test por experimento, as métricas do princípio IX por cenário e no
  agregado, e o custo do princípio X.
- **SC-906**: A análise declara um resultado para H‑E, H‑F, H‑G e, se executada, H‑B′, inclusive
  nulo ou "não testável". A superioridade de qualquer modelo não é critério de conclusão.
- **SC-907**: Nenhum arquivo que existia antes da 009 aparece modificado ou apagado nos commits da
  009.

## Assumptions

- Os arquivos bidirecionais rotulados continuam acessíveis por HTTP no servidor da Stratosphere
  (`mcfp.felk.cvut.cz`), e o pacote completo tem cerca de 1,9 GB.
- O início do flow ordena os flows de forma confiável dentro de um cenário. Empates são
  resolvidos de forma determinística.
- Os rótulos dos autores são a verdade de referência. O subtipo de C&C é identificável no texto
  do rótulo, o que o plano confere na documentação antes de qualquer leitura de rótulo.
- A GPU é a mesma L4 da 005–008, e a arquitetura, o segmento do cache (64), o gate do cache, o
  orçamento (30 epochs) e as seeds são os da 007/008, salvo justificativa no plano.
- A regra de elegibilidade e as condições do gate são as da 008, para que o resultado seja
  comparável entre os dois datasets.
- O código reaproveita, sem modificar, os módulos model‑agnósticos e as factories das features
  anteriores, inclusive os da 008 quando servirem. O que precisar mudar entra num pacote novo.
