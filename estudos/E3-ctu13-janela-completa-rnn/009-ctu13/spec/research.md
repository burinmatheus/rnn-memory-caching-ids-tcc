# Research — Feature 009 (CTU‑13)

Cada item segue o formato Decisão / Motivo / Alternativas. Os fatos sobre os dados vêm da página
pública do CTU‑13 (stratosphereips.org), dos README e das listagens de diretório do servidor dos
autores (`mcfp.felk.cvut.cz`) e da tabela agregada publicada, lidos em 2026‑10‑08. **Nenhum
arquivo de flows foi baixado e nenhum rótulo foi lido.**

## R‑01 — Fronteira de reuso

- **Decisão**: um pacote novo, `src/ids_ctu13_experiment/`, sem cópias. Ele importa sem
  modificação:
  - de `ids_experiment`: `Preprocessor`, `build_model` (GRU e GRU+MC v2), `run_epoch`,
    `Selection`, `TrainingError`, `checkpoint`, `records` (selos e máquina de estados),
    `environment`, `metrics.{from_logits, ranking_metrics}`;
  - de `ids_rnn_experiment`: `run_benchmark`;
  - de `ids_unraveled_experiment` (008, já commitada): `data.loader.{TrainBatches,
    ValidationSample, GateEvaluation, epoch_seed}`, `data.distances.summarize` e
    `evaluation.gate.evaluate_conditions`.
- **Motivo**:
  - as classes de batch da 008 recebem um objeto de tensores por *duck typing* (`device`,
    `positions`, `targets`, `gate`, `stages`, `windows()`), e não dependem do formato do
    Unraveled. A 009 fornece o seu próprio objeto de tensores com esses campos;
  - `summarize` e `evaluate_conditions` são as regras do gate da 008 (mediana, frações por L e as
    três condições). Importá‑las garante, por construção, o mesmo gate nos dois datasets;
  - o resto do `ids_experiment` foi reaproveitado do mesmo jeito pela 007 e pela 008.
- **Também importados sem mudança (revisão na implementação, 2026‑10‑08)**: o
  `training.trainer.train_experiment` da 008 (com `train_run`, `resume_run` e o `create_run` dos
  runs), as funções de histórico de `data.hosts` (`host_histories`, `locate`, `prior_in_block`,
  `target_hosts`), o cliente HTTP da aquisição e `gate_decision` / `require_gate_approved`. O
  trainer lê só a configuração efetiva do run e um objeto de tensores; a identidade que ele grava
  usa a chave `split_hash`, que na 009 é o `partition_hash`. Assim os dois datasets treinam sob o
  mesmo protocolo, por construção.
- **Não reaproveitáveis sem mudança**: a admissão, os rótulos, os alvos, o `HostTensors` e o
  `gate_metrics` da 008. Eles leem o `ProfileConfig` e o layout do
  Unraveled (as 61 colunas, `Signature`/`Stage`). A FR‑901 proíbe estendê‑los. A 009 tem os
  seus, no mesmo padrão.
- **Alternativas**:
  - generalizar o pacote da 008: proibido (FR‑901);
  - copiar o trainer da 008 e trocar os imports: dá o mesmo resultado com código duplicado. O
    trainer da 009 é escrito no mesmo padrão, mas só com o que a 009 usa.

## R‑02 — Aquisição

- **Decisão**:
  - **Arquivos**: o NetFlow bidirecional rotulado de cada cenário, em
    `https://mcfp.felk.cvut.cz/publicDatasets/CTU-Malware-Capture-Botnet-<41+n>/detailed-bidirectional-flow-labels/`.
    O cenário n do CTU‑13 é a captura `Botnet-<41+n>` (1 → 42, …, 13 → 54).
  - **Qual arquivo**: o único da listagem com nome `capture<data>[-<k>].binetflow` (por exemplo,
    `capture20110810.binetflow`, 369 MB no cenário 1). Zero ou mais de um falha com
    `SOURCE_MISMATCH`. Os `.biargus.long.labeled` e os `.binetflow.2format` (formato novo, com
    outra coluna) ficam fora.
  - **Integridade**: o servidor não publica hashes. O sha256 é calculado no download e gravado
    no inventário, com o tamanho. Uma aquisição posterior confere
    contra esse inventário. Requisições repetidas com espera crescente, e um download
    interrompido recomeça do início.
  - **Persistência**: os 13 arquivos ficam no Drive (`MyDrive/ids-experiment/datasets/ctu13/`),
    baixados uma vez, e são copiados para o disco do runtime.
- **Motivo**: são os arquivos que os autores recomendam para pesquisa. Baixar por cenário dá um
  sha256 por arquivo e evita o tar de 1,9 GB comprimido, que traz também pcaps truncados e
  formatos fora do escopo.
- **Alternativas**:
  - `CTU-13-Dataset.tar.bz2`: um único hash, mas descompactar ~1,9 GB para ler 13 arquivos;
  - o espelho no MEGA: exige cliente próprio.

## R‑03 — Formato e leitura sem rótulo

- **Decisão**: CSV com cabeçalho exato `StartTime,Dur,Proto,SrcAddr,Sport,Dir,DstAddr,Dport,
  State,sTos,dTos,TotPkts,TotBytes,SrcBytes,Label`. Um cabeçalho diferente falha com
  `SCHEMA_MISMATCH`.
  - **Admissão**: lê as 14 primeiras colunas; nunca a `Label`.
  - **Campos por linha**: conferidos com o leitor de CSV antes de qualquer uso (a lição da 008).
    Uma linha com outro número de campos falha com `SCHEMA_MISMATCH`, e as contagens por número
    de campos ficam no registro.
  - **Tipos**: `StartTime` no formato `YYYY/MM/DD HH:MM:SS.ffffff`, convertido para µs desde a
    época, no fuso declarado da captura (UTC+2 em agosto de 2011; só a ordem importa). Portas
    decimais ou hexadecimais (`0x…`, comuns em ICMP) viram inteiros; vazias viram ausentes.
    `sTos` e `dTos` vazios viram ausentes.
- **Motivo**: o formato de 15 colunas é o dos arquivos `.binetflow` usados na literatura do
  CTU‑13. A conferência por linha impede o deslocamento silencioso que a 008 encontrou.
- **Alternativas**: ler com pandas e `usecols`, que deslocaria colunas em silêncio numa linha
  malformada.

## R‑04 — Ordem e continuidade

- **Decisão**:
  - **Escopo**: cada cenário é uma captura própria. Nenhum histórico, janela ou bloco atravessa
    cenários.
  - **Ordem**: `StartTime` (µs), com desempate pela linha de origem no arquivo.
  - **Continuidade**: dentro de um cenário, uma lacuna maior que 3 600 s entre flows
    consecutivos abre um bloco novo, como na 008. Todas as lacunas maiores que 60 s ficam em
    `temporal-evidence.json`, com a monotonicidade do arquivo.
- **Motivo**: os cenários duram de 15 minutos a cerca de 66 horas, cada um numa sessão de
  captura. O desempate por linha não lê rótulo.
- **Alternativas**: concatenar cenários pelo tempo real (agosto de 2011): juntaria capturas
  diferentes, com o mesmo IP em papéis diferentes.

## R‑05 — Partição por cenário

- **Decisão** (FR‑906, Q1 da spec), fixada só com a tabela publicada (família, bots, flows):

  | Papel | Cenários | Famílias | Bots |
  | --- | --- | --- | --- |
  | Train | 1, 3, 5, 6, 8, 10 | Neris, Rbot, Virut, Menti, Murlo, Rbot | 15 |
  | Validation | 9, 11, 12 | Neris, Rbot, NSIS.ay | 16 |
  | Test | 2, 4, 7, 13 | Neris, Rbot, Sogou, Virut | 4 |

  A regra que gera a tabela:
  1. **Famílias com vários cenários** (Neris 1/2/9, Rbot 3/4/10/11, Virut 5/13): o cenário de
     menor número vai para Train, e o segundo de um bot só vai para Test (Neris 2, Rbot 4,
     Virut 13). Os de vários bots que restam vão para Validation (Neris 9, Rbot 11), menos o
     Rbot 10, que fica em Train para que o Train também tenha um cenário de 10 bots.
  2. **Famílias de um cenário**: Menti (6) e Murlo (8) vão para Train; NSIS.ay (12, 3 bots) vai
     para Validation; Sogou (7, cerca de 34 flows de botnet) vai para Test, porque não sustenta
     treino nem gate.

  A atribuição fica no perfil de admissão e é selada (`partition_hash`) antes de qualquer leitura
  de rótulo. Os cenários de Test recebem a sentinela de rótulo e só são lidos na etapa 2.
- **Motivo**:
  - **Q1**: cada família com mais de um cenário aparece em desenvolvimento e em Test;
  - **Validation com vários bots** (16 hosts positivos) torna o teto e as distâncias menos
    dependentes de um único host;
  - **Train com 15 bots** de cinco famílias.
- **Limitação declarada**: o Test tem só 4 bots, e o Sogou é uma família não vista. As métricas
  de Test saem por cenário, além do agregado (FR‑913).
- **Alternativas**:
  - sortear os cenários com uma seed: poderia deixar uma família só de um lado;
  - Validation dentro dos cenários de Train, por tempo: poria o mesmo bot em Train e Validation.

## R‑06 — Rótulos, depois do selo

- **Decisão**: a `Label` é lida só nos cenários de Train e Validation, depois da partição selada.
  O prefixo opcional `flow=` é removido, e a classificação é por prefixo, nesta ordem:

  | Prefixo | Classe | Papel |
  | --- | --- | --- |
  | `From-Botnet` com um token `CC…` (por exemplo, `-CC-`, `-CC6-`) | botnet, C&C | positivo e evidência |
  | `From-Botnet` sem token `CC…` | botnet | positivo |
  | `To-Botnet` | contexto | nunca alvo (aviso dos autores) |
  | `From-Normal` | normal | negativo |
  | `To-Normal` | contexto | nunca alvo, por simetria com `To-Botnet` |
  | `Background` | contexto | nunca alvo (Q2 da spec) |
  | `To-Background`, `From-Background`, `Normal` (sem `From`/`To`) | contexto | acrescentados em T934 (spec §Clarifications 2026‑10‑08) |

  - **Qualquer outro valor**: falha com `UNKNOWN_LABEL`, e o pesquisador decide.
  - **Conferência registrada**: as contagens por classe e por cenário, comparadas com a tabela
    publicada (FR‑904). Divergências ficam registradas, sem correção.
  - **Falha explícita**: um cenário de desenvolvimento com C&C publicado acima de zero e nenhum
    flow `CC` lido falha com `CC_PATTERN_MISMATCH`. Isso protege contra um padrão de rótulo
    diferente do documentado.
- **Motivo**: os README dos autores descrevem `From-Botnet` como o tráfego gerado pelo malware e
  `To-Botnet` como não malicioso em si. A forma exata do subtipo de C&C não está na página
  principal, então a regra é estrita e falha alto se não casar.
- **Alternativas**:
  - listar os rótulos distintos antes: leria rótulos de Test;
  - tratar `To-Botnet` como positivo: os próprios autores desaconselham.

## R‑07 — Histórico por host e alvos

- **Decisão**:
  - **Host interno**: um extremo em `147.32.0.0/16`, a rede da CTU onde estão os bots e os hosts
    normais documentados. A chave do host é `(cenário, endereço)`.
  - **Histórico**: todos os flows do cenário em que o host é um dos extremos, em ordem de R‑04,
    dentro do bloco contínuo. Inclui `Background`, `To-Botnet` e `To-Normal` como contexto sem
    rótulo.
  - **Alvo**: os flows `From-*` são alvos na janela do endereço de origem (`SrcAddr`), que é o
    host rotulado. Contexto nunca é alvo.
  - **Alvos elegíveis**: como na 008, um alvo só é elegível com pelo menos 4 095 flows
    anteriores no histórico do host, no bloco. O mesmo conjunto vale para todos os L.
  - **Registro**: a fração descartada por cenário, partição, classe e conjunto do gate.
- **Motivo**:
  - **O histórico precisa do tráfego de fundo.** Um bot conversa com hosts de fundo, e a
    evidência pode estar em qualquer flow do seu passado;
  - **Escala** (README do cenário 1): o bot tem 40 961 flows rotulados, e os hosts normais têm
    18 438, 7 654 e 3 808. Os três primeiros passam da elegibilidade em boa parte dos alvos.
- **Alternativas**:
  - histórico só com flows rotulados: esconderia o contexto real e encurtaria as distâncias;
  - completar janelas com zeros: diverge da 005/008.

## R‑08 — Conjunto do gate

- **Decisão** (FR‑911, Q3 da spec):
  - **Regra de tráfego comum**, fixada aqui antes de qualquer rótulo: `(Proto, Dport)` ∈
    {(`udp`, 53), (`tcp`, 53), (`tcp`, 80), (`tcp`, 443)}, ou seja, DNS, HTTP e HTTPS;
  - **Positivos do gate**: alvos `From-Botnet` sem token `CC…` que caem na regra;
  - **Negativos do gate**: alvos `From-Normal` que caem na mesma regra;
  - **Registro**: o tamanho do conjunto do gate por cenário e partição, e a fração dos positivos
    que cai na regra.
- **Motivo**: são os serviços que um host comum usa o tempo todo. Um flow DNS ou HTTP do bot,
  sozinho, se parece com o de um host normal; spam (SMTP), varredura e os demais protocolos ficam
  fora, porque são reconhecíveis num flow só. É o caso que a hipótese descreve: o flow atual
  ambíguo e a evidência no histórico.
- **Risco declarado**: as famílias que usam HTTP como C&C (como o Neris) têm flows HTTP do bot
  que não são C&C, mas que podem carregar a mesma assinatura. Isso é medido pelo teto, não
  presumido.
- **Alternativas**:
  - todos os positivos sem C&C: o teto em L = 1 poderia reprovar por causa de spam e varredura,
    mesmo que a memória importe para os flows ambíguos;
  - uma regra aprendida (por exemplo, os flows que um classificador L = 1 erra): seria seleção
    pelo resultado.

## R‑09 — Features

- **Decisão**:
  - **Numéricas**: `Dur`, `Dport`, `sTos`, `dTos`, `TotPkts`, `TotBytes`, `SrcBytes` e a derivada
    `DstBytes = TotBytes − SrcBytes`. Passam pelo `Preprocessor` importado, ajustado só no Train.
  - **Categóricas**: `Proto`, `Dir` e `State`, em one‑hot com vocabulário ajustado só no Train
    (os valores com pelo menos 100 ocorrências no Train, até 32 por coluna, mais um balde
    "outro"). O vocabulário entra no `preprocessor_hash`.
  - **Excluídas**: `StartTime`, `SrcAddr`, `DstAddr`, `Sport` e `Label`.
- **Motivo**: o Argus dá poucas colunas, e o estado da conexão (`State`) é um dos sinais mais
  informativos do CTU‑13. A porta de destino caracteriza o serviço, como na 2017, na 2018 e na
  008; a de origem é efêmera. Os endereços identificam o bot, que se repete entre cenários.
- **Alternativas**:
  - `State` como texto bruto: centenas de valores raros, risco de identificar captura;
  - Δt para o flow anterior do host: depende do dono do histórico, e um mesmo flow aparece em
    dois históricos; fica fora.

## R‑10 — Distância entre evidência e alvo

- **Decisão**: medida depois do selo, só em Train e Validation.
  - **Evidência**: para cada alvo do conjunto do gate, o flow `From-Botnet` C&C mais recente no
    histórico do host do alvo, no mesmo bloco.
  - **Distância**: o número de posições do histórico entre a evidência e o alvo; a evidência
    cabe na janela de comprimento L quando a distância é menor que L.
  - **Negativos**: um host normal não tem C&C. A distância só é medida nos positivos do gate,
    como na 008.
  - **Relatório e gate**: o `summarize` importado da 008 (mediana, quartis, frações a até 64,
    256, 1 024 e 4 096, fração sem evidência), por partição e em `train_and_validation`, que é o
    resumo do gate.
- **Motivo**: a mesma definição da 008, com a evidência trocada para o C&C do próprio host. O
  cenário inteiro tem um papel só, então toda evidência de um alvo de desenvolvimento é visível.

## R‑11 — Etapa 0: distâncias primeiro, depois o teto

- **Decisão**:
  1. `distances` roda logo depois de `targets`, sem GPU.
  2. Se a condição (ii) ou a (iii) reprovar, o pesquisador pode encerrar ali. O comando
     `gate-evidence --distances-only` grava a evidência com (i) marcada como não avaliada, e o
     `gate-decision` aceita `rejected` sobre essa evidência. Aprovar exige as três condições.
  3. Caso contrário, o smoke de orçamento e o teto: GRU sem MC, L ∈ {1, 64, 256, 1 024, 4 096} ×
     seeds 42–44, 15 runs, com o orçamento da 008 (256 batches balanceados de 128 por epoch, 30
     epochs, class weight 1,0).
  - **Seleção**: PR‑AUC de Validation de todos os positivos contra uma amostra fixa de 100 000
    negativos (seed 9009).
  - **Métrica do gate**: o checkpoint selecionado avaliado uma vez no conjunto do gate inteiro da
    Validation, com PR‑AUC, ROC‑AUC, FPR e Recall por cenário.
- **Motivo**: a 008 mostrou que as distâncias decidem mais barato que o teto. Prever o
  encerramento por elas no protocolo evita o desvio que a 008 precisou declarar.
- **Alternativas**: rodar o teto sempre: ~3 h de L4 que não mudam um gate já reprovado.

## R‑12 — Decisão do gate

- **Decisão**: como na 008. `gate-evidence` só registra; o pesquisador transcreve a decisão para
  a spec, e `gate-decision` grava o registro selado e ligado à evidência. Sem decisão aprovada,
  os comandos da etapa 2 recusam rodar, e os cenários de Test nunca são lidos.
  - **Novo**: a evidência tem `evidence_scope` `full` (as três condições) ou `distances_only`.
    Uma evidência `distances_only` só aceita `rejected`.

## R‑13 — Etapa 2 (condicional)

- **Decisão**: GRU vs GRU+MC (segmento 64, gate 64, `gru_mc_state_key_gate_v2`), em três seeds,
  com o orçamento, a amostragem e a seleção do teto. Os L ∈ {256, 1 024, 4 096} que cobrem a
  distância medida são fixados na spec depois do gate e antes de qualquer treino. Protocolo
  congelado, uma leitura dos rótulos de Test por experimento, métricas por cenário e no
  agregado, Recall separado em C&C e não C&C.
- **Código**: os comandos da etapa 2 só são escritos depois de um gate aprovado, como na 008.

## R‑14 — Execução e orçamento

- **Decisão**: tudo pesado roda no Colab L4, num notebook que só orquestra a CLI.
  - **Aquisição**: no Drive; cópia no disco do runtime.
  - **Admissão**: o diretório admitido em tar no Drive, restaurado depois de uma queda.
  - **Treino**: checkpoints no Drive.
  - **Smoke**: um run de desenvolvimento por L mede as taxas e grava `budget.json`. Se o limite
    superior passar de 24 h, o pesquisador decide antes.
  - **Escala**: cerca de 20,6 milhões de flows nos 13 cenários (tabela publicada), cerca de 15,6
    milhões nos de desenvolvimento. Com cerca de 30 colunas transformadas em float32, as features
    ocupam cerca de 2,5 GB, o que cabe na L4. Estimativa grosseira do teto: de 3 a 6 h.
- **Motivo**: o disco local tem cerca de 9 GB livres, e o caminho da 008 funcionou.

## R‑15 — Fixture de testes

- **Decisão**: um gerador em memória de arquivos `.binetflow` no formato exato (as 15 colunas),
  com:
  - três cenários curtos, um por papel;
  - um bot com C&C periódico a uma distância conhecida, flows DNS/HTTP de aparência normal e
    spam;
  - hosts normais, tráfego de fundo, `To-Botnet` e `To-Normal`;
  - portas hexadecimais, campos vazios, uma lacuna maior que 3 600 s e uma opção de linha
    malformada;
  - rótulos de Test trocáveis, para o teste de que eles não influenciam nada antes da etapa 2.

  Fica em `tests/ctu009/fixtures.py`.

## R‑16 — Escopo constitucional

- **Decisão**: não é preciso emenda.
  - **Dataset**: o CTU‑13 entra pelo princípio VIII, como o Unraveled na 008.
  - **Modelos**: a tarefa continua binária, e os modelos são só GRU e GRU+MC (XIV).
  - **Contexto sem rótulo**: o `Background`, o `To-Botnet` e o `To-Normal` entram nos históricos
    só como contexto. Não são rótulos de outra partição: o cenário inteiro tem um papel só, então
    as condições (a)–(d) do princípio I não se aplicam aqui.
  - **Licença**: a página do CTU‑13 não declara licença. O uso é o de pesquisa acadêmica, com a
    citação pedida pelos autores. Os dados não entram no repositório (FR‑916), e a falta de
    licença declarada fica registrada como limitação.
