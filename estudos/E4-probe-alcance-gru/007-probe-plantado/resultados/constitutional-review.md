# Revisão constitucional (gate 5) — feature 007

**Constituição**: 1.2.0.
- "Fluxo de Desenvolvimento e Conformidade", item 5: antes de usar resultados no artigo, uma
  revisão MUST confirmar split imutável, preprocessing train-only, sequências causais,
  configuração reproduzível, métricas obrigatórias e identificação do ambiente.
- Princípio III: as condições (a)–(e) do experimento secundário, que cobrem o par RNN/RNN+MC
  da 007 pela opção (a) (spec §Clarifications, 2026‑10‑05).

**Estado**: verificação preparada em 2026‑10‑06 pelo agente de código, contra os registros
importados em `results/probe007/` (T633) e a análise de T634 (`analysis.md`). **Aceita pelo
pesquisador em 2026‑10‑27** (seção final).

**Escopo**:
- os quatro experimentos finais (`probe007-L64`, `probe007-L256`, `probe007-L1024` e
  `probe007-L4096`) e seus 48 runs;
- as 48 avaliações do Test do probe, as comparações, as inspeções do gate e o `summary.json`;
- `results/probe007/analysis.md`.

## Os seis itens

| Item | Veredito | Ressalva |
| --- | --- | --- |
| 1. Split imutável | confirmado | reconstrução independente da preparação (SC‑402 parte 2, T460 da 005) não registrada, herdada |
| 2. Preprocessing train-only | confirmado em relação ao split real; **pede julgamento** em relação ao split do probe | as estatísticas do preprocessing da 005 incluem as linhas que formam a Validation e o Test do probe |
| 3. Sequências causais | confirmado | o fundo pula as linhas removidas (limitação 4); não é uma questão de causalidade |
| 4. Configuração reproduzível | confirmado | o registro das avaliações diz `deterministic_algorithms = false` por uma inversão de ordem; o probe só se reproduz no commit `85d4300`; a avaliação rodou com uma variável de ambiente |
| 5. Métricas obrigatórias | confirmado | latência p99 indisponível no custo (`insufficient_batches`) |
| 6. Identificação do ambiente | confirmado | — |

Nenhum requisito MUST foi violado de forma inequívoca nesses seis itens. O item 2 depende de uma
leitura que só o pesquisador pode fazer (abaixo). As ressalvas que pedem decisão estão na seção
final.

### 1. Split imutável

- **Uma única preparação, a da 005, com a identidade gravada.** A seção 3 do notebook rodou
  `preparation-identity --expect` e gravou a saída em `preparation-identity.json`: identidade
  portátil `9385b74d…`, idêntica, no commit `85d4300`. Isso fecha a ressalva da 006, em que a
  conferência não ficava versionada. Os 48 `run.json` e as quatro identidades do probe têm
  `preparation_hash 71c99adf…`.
- **As partições do probe são fixas e seladas.**
  - A regra (`capture_day_index_mod5_v1`), a `generation_seed` 7007 e os pares estão no perfil
    e em cada `probe-identity-L<L>.json`, com o sha256 de todos os arrays.
  - Train, validation e test do probe vêm de dias de captura disjuntos.
  - Os pools de gatilhos são disjuntos pelo hash do `flow_id`.
  - O treino e a avaliação conferiram os hashes antes de usar os arrays.
- **Dentro de cada experimento**, os 12 runs têm um único `comparison_fingerprint`, igual ao do
  `experiment.json`, e o mesmo `probe_identity_hash`.
- **Ordem temporal.** Em cada experimento, o `frozen-protocol.json` foi criado depois do último
  run selecionado (de 25 min a 5 h depois) e de 39 a 92 s antes do único `access_intent`.
- **Ressalva (herdada da 005, T460).** A SC‑402 pede que uma **reconstrução** reproduza a
  identidade, e isso não foi registrado. A 007 restaurou o mesmo tar e não mudou a preparação,
  então herda a ressalva sem agravá‑la.

### 2. Preprocessing train-only

- **Em relação ao split real: confirmado.**
  - A 007 nunca prepara. Usa a preparação da 005, com o preprocessing ajustado só na Train real
    (`Preprocessor.fit`: mediana para imputar valores não finitos, remoção de colunas vazias ou
    constantes e média e escala do padronizador).
  - O código de dados é importado de `ids_experiment` sem mudança (FR‑601).
  - O class weight é 1,0 por construção e fica registrado em cada `states.jsonl`.
- **Em relação ao split do probe: pede julgamento.**
  - Train, validation e test do probe são todos linhas da Train real, separadas por dia de
    captura (R‑02). As estatísticas do preprocessing foram ajustadas sobre toda a Train real,
    então incluem as linhas que formam a Validation e o Test do probe.
  - São estatísticas sem rótulo, fixadas pela 005 antes de a 007 existir, e iguais para os
    quatro modelos.
  - Elas não carregam o rótulo construído (o gatilho plantado). O efeito sobre a comparação
    entre modelos é nulo por construção. O efeito sobre o nível absoluto das métricas não foi
    medido.
  - O plano registrou "o preprocessing é o da 005 (ajustado no Train real)", mas não declarou
    essa sobreposição com as partições do probe.

### 3. Sequências causais

- **Janelas.** Cada janela é uma sequência de L flows benignos consecutivos da Train real, do
  mesmo arquivo e do mesmo host de destino, em ordem de rank. O alvo é o último flow, e o
  rótulo depende só da posição 0, a mais antiga. Nenhuma janela cruza arquivo (invariantes de
  contracts/probe-data.md, testados em `tests/probe007/unit/test_probe_generator.py` e
  `tests/probe007/integration/test_probe_build.py`).
- **Modelos causais.** As quatro células vêm das factories da 005 e da 006, sem mudança:
  unidirecionais, com o último endpoint do cache no próprio alvo
  (`tests/probe007/unit/test_probe_models.py`).
- **Sem Test real como contexto.** Ao contrário da 005, nenhuma linha do Test real entra numa
  janela, então a ressalva da condição (d) da emenda 1.1.0 não se aplica à 007.
- **Ressalva.** O fundo usa só linhas benignas de Train e pula as linhas removidas (ataques,
  Validation, Test e `gap` reais). O histórico do host não é o fluxo contínuo real (limitação
  4 da spec). A ordem é preservada, então isso não fere a causalidade.

### 4. Configuração reproduzível

- **Perfis.** Os perfis versionados `configs/probe007/final/*.json` (commit `85d4300`, com o
  batch de avaliação 128 decidido antes da grade) são iguais em tudo menos `probe.length`. As
  cópias de runtime (`results/probe007/notebook-runtime/*-runtime.json`) diferem deles só nas
  raízes de resultados, checkpoints e scratch, e cada `experiment.json` guarda exatamente a sua
  cópia.
- **`run.json`.** Registra a configuração efetiva (modelo, hidden, segmento, gate, versão do MC,
  batch, learning rate, 30 epochs fixas, early stopping desligado e seed), os 81 nomes de
  features, `initialization_hash`, `sampler_seed` e o sha256 de cada checkpoint. O
  `states.jsonl` registra `parameter_count`, `common_backbone_hash`, as seeds de inicialização,
  o class weight e o posicionamento dos arrays.
- **Treino determinístico.** Os 48 runs treinaram em modo determinístico estrito
  (`deterministic_algorithms = true`, `cudnn_benchmark = false`).
- **Ressalvas**:
  - **Registro das avaliações.** As 48 avaliações registram `deterministic_algorithms = false`.
    No commit `85d4300`, o avaliador coletava o ambiente antes de chamar `seed_everything`, que
    ativa o modo determinístico. O código mostra que isso acontece antes de carregar o probe e
    os modelos, então as avaliações rodaram em modo determinístico, mas o registro não mostra
    isso. A mesma inversão causou a falha da primeira tentativa (próximo item). O avaliador foi
    corrigido depois (`tests/probe007/unit/test_probe_evaluator.py`).
  - **Variável de ambiente.** A avaliação rodou com `CUBLAS_WORKSPACE_CONFIG=:4096:8` definido
    no ambiente do notebook, o valor que o próprio treino grava (`analysis.md` §9, observação 5).
  - **Reprodução do probe.** O gerador foi corrigido depois da grade (famílias dos gatilhos,
    `analysis.md` §1). O probe destes resultados só se reproduz no commit `85d4300`, que está no
    `code_hash` e no `git_commit` de cada registro.
  - **Checkpoints.** Ficam no Drive (`checkpoints/probe007/`), identificados por sha256 no
    protocolo congelado. As predições (`predictions.npy`) estão versionadas em
    `results/probe007/`, então as métricas são reproduzíveis a partir do repositório.

### 5. Métricas obrigatórias

- **Por avaliação.** Cada `evaluations/*/metrics.json` tem Precision, Recall, F1, FPR e a matriz
  de confusão, no limiar 0,5 e no limiar de Validation, além de PR‑AUC e ROC‑AUC (`ranking`).
  `unavailable_reasons` está vazio nas três seções dos 48 relatórios, e `scientifically_valid
  = true` nas 48 avaliações.
- **Na análise.** Recall e FPR têm análise explícita por seed, com a matriz de confusão
  (`analysis.md` §4).
- **Princípio X.** Throughput, memória CUDA e latência p50/p95 estão na §7, sem alegação de
  tempo real.
- **Ressalva.** A latência p99 fica indisponível (`insufficient_batches`): o perfil exige 1 000
  batches, e as três passadas somam 384 com o batch de 128. O valor não é estimado; a ausência
  fica declarada.

### 6. Identificação do ambiente

- **Treinos.** Os 48 registram o mesmo ambiente:
  - NVIDIA L4, CUDA 13.0, torch 2.13.0+cu130, Python 3.12.3, Linux 6.6.122+;
  - `lock_hash 3bf222ca…` e `code_hash 9711339f…`;
  - commit `85d4300`, `dirty = false`.
- **Avaliações.** As 48 registram o mesmo `lock_hash`, `code_hash`, commit e acelerador.
- **Registros derivados.** As comparações, as inspeções e o `summary.json` foram gerados no
  mesmo runtime e commit.

## Princípio III: condições do experimento secundário

| Condição | Veredito | Evidência |
| --- | --- | --- |
| (a) não substitui, não reinterpreta e não reabre o experimento principal | confirmada | FR‑601: desde `ba8fde6`, todo arquivo tocado está em caminhos da 007; a importação não mudou nenhum arquivo de `results/` de 001–006, e nenhum experimento anterior foi reaberto ou reavaliado |
| (b) a RNN simples é a única arquitetura acrescentada, e o MC mantém a mesma agregação | confirmada | a 007 não cria arquitetura: despacha para as factories da 005 (GRU, GRU+MC) e da 006 (RNN, RNN+MC) sem mudança (`models.py`); parâmetros 81 409 / 94 785 / 27 393 / 40 769 e equivalência em N = 1 testados (`test_probe_models.py`) |
| (c) os mesmos controles de comparação justa | confirmada | mesmos pares, partições, seeds, ordem dos batches, otimizador, loss, class weight, 30 epochs, seleção, limiar e avaliação (um `comparison_fingerprint` por experimento); `common_backbone_hash` igual entre cada MC e a sua base nas 24 combinações (L, seed, par) |
| (d) experimento próprio, com a exposição declarada | confirmada | `specs/007-planted-dependency-probe/`, `configs/probe007/`, quatro protocolos congelados e `results/probe007/`; a exposição está na spec e no cabeçalho da análise |
| (e) conclusões fora do experimento principal | confirmada | a análise (§10–§11) compara com a 003 e a 006 só qualitativamente, e nenhuma análise anterior foi tocada |

## Pontos que pedem julgamento

Os itens e as condições acima passam. Estes pontos só o pesquisador pode aceitar ou recusar:

1. **Preprocessing em relação ao split do probe** (item 2). As estatísticas sem rótulo do
   preprocessing da 005 incluem as linhas da Validation e do Test do probe.
2. **Desvio da R‑04 (famílias dos gatilhos)**, encontrado na importação, depois de o Test do
   probe ter sido aberto. O pesquisador já decidiu manter os resultados e declarar o desvio
   (spec §Clarifications, 2026‑10‑06). A análise declara a composição real (§1) e não usa o
   desvio para reinterpretar nenhum resultado. Fica aqui para o aceite formal.
3. **Exposição anterior ao desenho.** O Test real da 2018 foi aberto na 005 e na 006, e o
   desenho da 007 foi motivado pelo resultado nulo da 006.
   - A 007 nunca lê linhas do Test real. O gerador abre o armazém de contexto da 005 em
     memory‑map (features de todas as partições, com os rótulos do Test em −1), mas só aceita
     posições da Train real: `ProbeSource.train_rows` levanta `FORBIDDEN_PARTITION` para
     qualquer outra.
   - Os arquivos `test/*` e `validation/*` da preparação nunca são abertos, o que o teste de
     construção confere (`tests/probe007/integration/test_probe_build.py`).
   - O notebook não baixa nem lê CSVs de origem, e nenhuma célula executada no Colab o fez.
4. **Aberturas do Test do probe.** Cada experimento tem um único `access_intent`, com 12 saídas
   bem‑sucedidas e sem repetição.
   - A primeira tentativa de `evaluate` de `probe007-L64` falhou antes do `access_intent`.
     Antes de repetir, conferimos que nenhum experimento tinha `test-access.jsonl` nem
     avaliação.
   - A repetição rodou no mesmo commit, com a variável de ambiente do item 4.
5. **Validation vista antes do `freeze`.** Para conferir que os 48 runs tinham terminado, o
   agente leu um resumo do PR‑AUC de Validation por run antes de congelar os protocolos. O
   protocolo é mecânico (checkpoint de melhor PR‑AUC de Validation, limiar ótimo de F1 da
   Validation), então nada foi escolhido a partir desse resumo.

Na importação e na análise (T633, T634), o agente leu do Test do probe só os registros gerados
depois da avaliação autorizada (métricas e descritores de predições). Nenhuma estatística de
rótulo da 2018 real foi calculada.

## Observações sem violação

- **Batch de avaliação.** Mudou de 1 024 para 128 antes de qualquer run final, por falta de
  memória em L = 4 096, com decisão registrada na spec. Os perfis continuam iguais exceto L.
- **Explosão de gradiente.** A norma antes do corte chegou a 3,76e4 (RNN+MC, L = 4 096). O corte
  de norma 1 manteve o treino finito, e a explosão fica reportada, não corrigida
  (`analysis.md` §8).
- **Composição do fundo.** Varia com L: os hosts distintos em train caem de 1 225 para 73, e a
  fração do maior host sobe de 45 % para 85 % (`analysis.md` §1 e §9).
- **Orçamento.** O limite superior foi de 7,88 h, e o treino somou 4,76 h. Não houve redução de
  escopo.

## Atribuição e linguagem no artigo

- **Atribuição.** A GRU+MC e a RNN+MC são as adaptações deste projeto (005 e 006), não o
  mecanismo do artigo de referência nem uma reprodução dele (ver
  `docs/methodology/memory-caching-adaptation.md`).
- **Tarefa construída.** O texto precisa dizer que o probe mostra o que o mecanismo consegue
  reter numa dependência plantada sobre fundo benigno real, não que ataques reais tenham essa
  estrutura.
- **Evidência positiva.** O critério pré‑registrado não se cumpre (`analysis.md` §3). O efeito
  do cache na GRU deve ser relatado pela H‑B (L\* de 256 para 4 096 sob o orçamento fixo), não
  como evidência positiva.
- **Mecanismo.** O gate não é seletivo. O ganho deve ser descrito como compatível com o atalho de
  gradiente, não como recuperação de memória.
- **Custo.** Nenhuma alegação de tempo real. O custo é comparável só dentro de cada L.
- **Desvios.** A composição dos gatilhos, o fundo dominado por um host em L grande e o batch de
  avaliação 128 precisam acompanhar qualquer citação dos resultados.

## Aceite do pesquisador

- [X] Itens 1–6 confirmados, com as ressalvas acima.
- [X] Preprocessing em relação ao split do probe aceito como está e declarado como limitação
      (as estatísticas sem rótulo da 005 incluem linhas da Validation e do Test do probe).
- [X] Condições (a)–(e) do princípio III confirmadas como estavam na 1.2.0; pela emenda 1.3.0,
      a condição (e) foi revogada para o par RNN/RNN+MC.
- [X] Desvio da R‑04 (famílias dos gatilhos) aceito, com os resultados mantidos e declarados.
- [X] Exposição do Test real da 2018 (aberto na 005 e na 006) aceita, com a 007 registrada como
      experimento novo que não lê esse Test.
- [X] Aberturas do Test do probe aceitas: uma por experimento, com a primeira tentativa falha
      de `probe007-L64` antes de qualquer acesso.
- [X] Registro `deterministic_algorithms = false` nas avaliações e a variável de ambiente
      aceitos como declarados.
- [X] Latência p99 indisponível aceita.
- [X] Ressalva herdada da 005 (T460) aceita para a 007 nos mesmos termos da 005.

Responsável: pesquisador, por delegação do pesquisador ("resolva as pendências") · Data: 2026‑10‑27. A leitura do H‑B da 007 fica a da
013 (H‑O: era orçamento e seeds), já aceita.
