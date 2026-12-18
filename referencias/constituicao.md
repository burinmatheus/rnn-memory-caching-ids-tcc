<!--
Sync Impact Report (1.3.0, 2026-10-27)
- Version change: 1.2.0 -> 1.3.0 (MINOR: expansão material do objetivo central e dos princípios
  III e XIV; nada que era permitido passa a ser proibido)
- Modified principles:
  - I. Rigor Científico Acima de Desempenho: a vedação de presumir superioridade vale para
    qualquer célula com Memory Caching sobre a mesma célula sem ele
  - III. Comparação Experimental Justa: a comparação principal passa a ser, para cada célula
    recorrente estudada (GRU e RNN simples tanh), a célula contra a mesma célula com o mesmo
    Memory Caching versionado; a RNN simples deixa de ser só experimento secundário; as condições
    (a)–(d) da emenda 1.2.0 continuam como controles e a condição (e) fica revogada
  - IV. Memory Caching como Adaptação Científica: a adaptação é descrita para redes recorrentes
    (GRU e RNN simples)
  - XI. Código Simples, Modular e Testável: a duplicação a minimizar é entre cada célula e a sua
    versão com Memory Caching
  - XIV. Disciplina de Escopo: o MVP inclui a RNN simples ao lado da GRU; o Memory Caching aplicado
    à RNN simples continua não contando como variante adicional
  - XVIII. Conclusão Científica Compatível com a Evidência: "a GRU baseline" passa a "a rede
    recorrente de base (GRU ou RNN simples)"
- Modified sections: Mandato Científico e Escopo (objetivo central reescrito como a pergunta do
  TCC aprovada em 2026-10-27)
- Justificativa: o tema do TCC são redes neurais recorrentes com Memory Caching. A linha de
  experimentos já respondeu à pergunta com as duas células (GRU nas features 003–005, 007, 013,
  015–017; RNN simples nas 006, 009–011, 018), e a pergunta aprovada pelo pesquisador põe as duas
  na resposta central, junto com a separação entre memória de longo alcance e treino mais fácil
- Aprovação: o pesquisador aprovou a pergunta em 2026-10-27 e pediu, no mesmo dia, que as
  pendências fossem resolvidas, entre elas esta emenda ("resolva as pendências")
- Impacto sobre experimentos existentes: nenhum número muda e nenhum experimento é reaberto. A
  emenda muda o enquadramento: as conclusões da RNN simples (006, 009–011, 018) podem ser
  apresentadas como resposta à pergunta central, ao lado das da GRU. As comparações entre as
  células (GRU contra RNN) continuam qualitativas, como foram registradas
- Templates and guidance: ✅ plan-template.md, spec-template.md e tasks-template.md: "GRU e GRU +
  Memory Caching" generalizado para cada célula e a mesma célula com Memory Caching. ✅ README.md:
  objetivo de pesquisa atualizado para a pergunta nova, com referência a esta emenda. N/A
  .specify/templates/commands/ não existe neste repositório
- Follow-up TODOs: none

Sync Impact Report (1.2.0, 2026-10-02)
- Version change: 1.1.0 -> 1.2.0 (MINOR: expansão material dos princípios III e XIV)
- Modified principles:
  - III. Comparação Experimental Justa: admite, depois do experimento principal concluído, um
    experimento secundário mecanístico com a RNN simples (tanh, sem portas) vs a mesma RNN com
    o mesmo Memory Caching, sob as condições (a)–(e); a RNN simples é a única exceção ao item
    de "outras arquiteturas"
  - XIV. Disciplina de Escopo: registra essa introdução posterior e esclarece que o Memory
    Caching aplicado à RNN simples não conta como variante adicional
- Justificativa: o experimento principal (GRU vs GRU+MC, features 001–005) concluiu nulo em
  dois datasets, e o probe da 003 indicou que o benefício do MC na GRU é um atalho de
  gradiente que as portas já oferecem. Um controle sem portas (feature 006) testa essa
  explicação sem substituir a pergunta central
- Aprovação: aceitação explícita do responsável acadêmico pelo repositório em 2026-10-02
- Impacto sobre experimentos existentes: nenhum; 001–005 continuam válidos e inalterados. A
  emenda não é retroativa e não reinterpreta nenhum resultado. A 006 é um experimento novo, com
  a exposição do Test da 2018 (já aberto na 005) declarada
- Templates and guidance: ✅ plan-template.md, spec-template.md e tasks-template.md revisados;
  sem mudança necessária (os gates de "GRU e GRU + Memory Caching" valem para o experimento
  principal, e a condição (c) estende os mesmos controles ao par RNN/RNN+MC). ✅ README.md
  revisado; sem mudança (cita a emenda 1.1.0 num contexto que continua correto). N/A
  .specify/templates/commands/ não existe neste repositório
- Follow-up TODOs: none

Sync Impact Report (1.1.0, 2026-09-15)
- Version change: 1.0.0 -> 1.1.0 (MINOR: expansão material do princípio I)
- Modified principles: I. Rigor Científico Acima de Desempenho — delimita o que do conjunto
  de teste MUST permanecer indisponível (rótulos, alvos, estatísticas e qualquer sinal de
  seleção) e admite, sob condições explícitas, linhas de features de flows de Test como
  contexto causal sem rótulo de alvos que não são de Test
- Justificativa: a feature 004 (sequências por entidade com histórico por arquivo) precisa
  do histórico da vítima em qualquer partição; sem a delimitação, a leitura literal de
  "conjunto de teste indisponível" conflitava com a decisão pré-registrada da spec 004
- Impacto sobre experimentos existentes: nenhum; as features 001–003 nunca leram linhas de
  Test antes do freeze e continuam válidas. A feature 004 registra a condição no plano, no
  protocolo congelado e nos resultados
- Templates and guidance: ✅ plan-template.md e spec-template.md revisados; gates inalterados
  (a redação "does not optimize against or inspect the final test set" permanece correta:
  inspecionar significa ler rótulos, alvos ou estatísticas)
- Follow-up TODOs: none

Sync Impact Report (1.0.0)
- Version change: unversioned template -> 1.0.0
- Modified principles: five template principle slots -> eighteen adopted scientific,
  experimental, engineering, scope, and ethics principles
- Added sections:
  - Mandato Científico e Escopo
  - Fluxo de Desenvolvimento e Conformidade
- Removed sections: placeholder-only template sections; no prior governed content removed
- Templates and guidance:
  - ✅ .specify/templates/plan-template.md updated with scientific constitution gates
  - ✅ .specify/templates/spec-template.md updated with methodological requirements
  - ✅ .specify/templates/tasks-template.md updated with scientific-integrity tasks
  - ✅ .specify/templates/checklist-template.md reviewed; no change required
  - ✅ README.md updated with the constitutional authority reference
  - ✅ .gitignore updated for local datasets, captures, checkpoints, and trained models
  - N/A .specify/templates/commands/ is absent from this repository
- Follow-up TODOs: none
-->
# Constituição do Projeto de Detecção de Intrusões com RNN e Memory Caching

## Core Principles

### I. Rigor Científico Acima de Desempenho

- O projeto MUST priorizar validade científica, reprodutibilidade e correção metodológica
  sobre a obtenção de métricas artificialmente elevadas.
- Preprocessing, divisão de dados, seleção de features, treinamento e avaliação MUST NOT
  utilizar informação indisponível no momento real da inferência.
- O projeto MUST NOT assumir superioridade de uma célula recorrente com Memory Caching sobre a
  mesma célula convencional (GRU ou RNN simples). As hipóteses MUST ser avaliadas
  experimentalmente, e resultados negativos MUST ser aceitos como resultados científicos
  válidos.
- O conjunto de teste final MUST permanecer indisponível durante desenvolvimento e tuning:
  seus rótulos, seus alvos, qualquer estatística derivada dele e qualquer sinal de seleção
  ou de parada MUST NOT ser lidos antes do congelamento do protocolo. Linhas de features de
  flows de Test MAY servir apenas como **contexto causal sem rótulo** de alvos que não são
  de Test, e somente quando (a) a construção da sequência exigir o histórico contínuo da
  mesma entidade ou arquivo, (b) a transformação aplicada tenha sido ajustada
  exclusivamente no Train, (c) nenhum alvo, rótulo ou estatística de Test seja lido ou
  registrado, e (d) a condição esteja declarada na especificação, no plano, no protocolo
  congelado e nos resultados, com teste automatizado de que rótulos de Test não influenciam
  índice, treino, pesos de classe nem seleção.
  Mudanças metodológicas feitas após observar o teste MUST ser registradas como um novo
  experimento, com justificativa e configuração próprias.

Racional: a contribuição do trabalho depende da validade da evidência, não da confirmação
de uma hipótese preferida.

### II. Integridade Temporal e Prevenção de Data Leakage

- Toda sequência MUST preservar a ordem temporal. Para classificar o flow no instante `t`, a
  entrada somente pode conter `x[t-L+1], ..., x[t]`; dados `x[t+1], x[t+2], ...` são proibidos.
- O target principal MUST ser `y[t]`, o label do flow no instante `t`. Conceitualmente, o
  sistema responde se o flow atual é malicioso usando somente o histórico disponível até ele.
- Toda transformação que aprenda parâmetros dos dados MUST ser ajustada exclusivamente no
  Train. Isso inclui estatísticas, normalização, imputação, seleção estatística de features,
  reamostragem e pesos de classe. Validation e Test MUST reutilizar apenas parâmetros do Train.
- Sequências MUST NOT atravessar fronteiras sem continuidade temporal comprovada, como
  arquivos, dias, capturas ou cenários independentes.
- A estratégia de split e a definição das fronteiras MUST ser documentada, determinística e
  reproduzível.

Racional: vazamento temporal invalida a simulação de inferência online e pode produzir
estimativas de desempenho excessivamente otimistas.

### III. Comparação Experimental Justa

- A comparação principal MUST ser feita, para cada célula recorrente estudada — a GRU
  convencional e a RNN simples (célula tanh, sem portas) —, entre a célula e a mesma célula
  adaptada com o mesmo mecanismo versionado de Memory Caching.
- Sempre que comparáveis, os modelos de cada par MUST compartilhar features, dados, sequências,
  target, split, preprocessing, loss, política de avaliação, seeds e hiperparâmetros
  equivalentes.
- Diferenças necessárias entre os modelos MUST ser registradas e justificadas.
- O desenho experimental MUST procurar isolar o efeito do Memory Caching, e MUST NOT combinar
  sua introdução com dezenas de mudanças arquiteturais simultâneas.
- Transformer, Mamba, LSTM e outras arquiteturas além da GRU e da RNN simples MUST permanecer
  fora do escopo experimental; elas MAY aparecer apenas no estado da arte e em trabalhos
  relacionados.
- A RNN simples entrou pela emenda 1.2.0 como experimento secundário mecanístico e, pela emenda
  1.3.0, faz parte da comparação principal. Todo experimento com qualquer uma das duas células
  MUST cumprir:
  - (a) não substitui, não reinterpreta e não reabre experimentos anteriores;
  - (b) o Memory Caching aplicado a cada célula mantém a mesma agregação, sem contar como
    variante adicional (XIV);
  - (c) cada célula e a sua versão com Memory Caching seguem entre si os mesmos controles de
    comparação justa deste princípio;
  - (d) é registrado como experimento próprio, com especificação, plano, configuração,
    protocolo e resultados próprios, e com a exposição de qualquer conjunto de teste já
    observado declarada.
  A condição (e) da emenda 1.2.0 (conclusões da RNN fora do resultado principal) fica revogada.
- Comparações entre células (GRU contra RNN simples) MUST ser apresentadas como qualitativas,
  salvo quando um experimento as pré‑registrar com os mesmos controles.

Racional: controles equivalentes permitem atribuir diferenças observadas ao mecanismo sob
investigação. Estudar a mesma adaptação numa célula com portas e numa sem portas testa se o
efeito do mecanismo depende do atalho de memória que as portas já oferecem.

### IV. Memory Caching como Adaptação Científica

- A implementação MUST ser descrita como adaptação do mecanismo de Memory Caching para redes
  neurais recorrentes (GRU e RNN simples) aplicadas a Network Intrusion Detection.
- Ela MUST NOT ser apresentada como reprodução exata do trabalho original quando houver
  diferenças no mecanismo recorrente, representação de memória, construção de caches, gating,
  segmentação ou recuperação de memórias.
- Toda diferença relevante entre o artigo original e esta implementação MUST ser documentada.
  A fundamentação MUST distinguir contribuição original, adaptação deste trabalho e decisões
  específicas do domínio NIDS.
- Alegações de prioridade, como "primeira aplicação", MUST possuir evidência bibliográfica.
  Sem essa evidência, a redação MUST limitar-se ao alcance da revisão realizada.

Racional: a atribuição precisa preserva a integridade acadêmica e delimita a contribuição
real do TCC.

### V. Reprodutibilidade como Requisito Funcional

- Todo experimento científico relevante MUST ser reproduzível a partir do repositório.
- Cada execução final MUST registrar: modelo, dataset, features, tamanho de sequência, tamanho
  dos segmentos de Memory Caching, hidden size, camadas, batch size, learning rate, epochs,
  early stopping, seed, versões de Python e PyTorch, dispositivo, data/hora e métricas.
- Configurações experimentais SHOULD residir em YAML, JSON ou argumentos CLI quando isso
  evitar alteração manual do código. Hiperparâmetros MUST NOT ficar dispersos em notebooks ou
  hardcoded em múltiplos módulos.
- Seeds MUST ser definidas explicitamente. Experimentos finais SHOULD usar múltiplas seeds
  quando o custo permitir e, nesse caso, MUST reportar média e dispersão.

Racional: resultados que não podem ser reconstruídos ou auditados não sustentam conclusões
científicas confiáveis.

### VI. Separação entre Código Científico e Exploração

- Notebooks MAY ser usados para exploração, inspeção, visualização, validações rápidas,
  gráficos e demonstrações.
- Modelos, datasets, preprocessing, geração de sequências, treinamento, avaliação e
  métricas MUST existir em módulos Python reutilizáveis; notebooks MUST consumir esses módulos.
- O mesmo código científico MUST executar em MacBook e Google Colab, em CPU e, quando
  suportados, MPS ou CUDA, sem duplicação dos modelos.

Racional: separar orquestração de implementação torna o código testável, reutilizável e
portável entre ambientes.

### VII. GitHub como Fonte Única do Código

- O repositório Git MUST ser a fonte oficial da implementação; o Google Colab é somente um
  ambiente remoto de execução.
- Código criado no Colab MUST ser incorporado ao repositório antes de integrar o projeto.
- Código, configurações, testes, documentação, notebooks, scripts, resultados pequenos e
  metadados SHOULD ser versionados.
- Datasets completos, PCAPs, checkpoints ou modelos grandes, temporários, credenciais, tokens e
  URLs privadas com tokens MUST NOT ser versionados e MUST estar cobertos pelo `.gitignore`.

Racional: uma fonte oficial versionada evita divergência entre ambientes e exposição de dados
ou segredos inadequados.

### VIII. Proveniência e Integridade dos Dados

- Cada dataset MUST registrar nome, instituição, página oficial, versão quando disponível,
  formato, data de obtenção e transformações aplicadas.
- O pipeline MUST preservar a possibilidade de reconstruir dados processados a partir dos dados
  públicos originais. Dados processados SHOULD ser gerados por scripts reproduzíveis.
- Transformações manuais não documentadas MUST NOT integrar experimentos finais.
- O CICIDS2017 MUST ser o dataset inicial. Outro dataset somente MAY ser adicionado quando o
  pipeline principal estiver funcional, houver justificativa científica e o escopo permanecer
  viável.

Racional: proveniência e transformações auditáveis são necessárias para verificar a evidência
experimental.

### IX. Métricas Adequadas ao Domínio de IDS

- Accuracy MUST NOT ser usada isoladamente para determinar a qualidade do modelo.
- A avaliação MUST incluir Precision, Recall, F1-score, False Positive Rate e matriz de
  confusão. PR-AUC, ROC-AUC e MCC MAY ser adicionadas quando relevantes.
- Recall de ataques e False Positive Rate MUST receber análise explícita.
- A interpretação MUST reconhecer que alta Accuracy é insuficiente quando ataques não são
  detectados ou falsos positivos são excessivos.

Racional: o desbalanceamento e os custos assimétricos de erro em IDS tornam Accuracy isolada
enganosa.

### X. Eficiência Computacional Medida, Não Presumida

- Afirmações de tempo real, eficiência, velocidade, escalabilidade ou baixo consumo de memória
  MUST possuir evidência experimental e MUST NOT ser inferidas apenas de complexidade
  assintótica.
- A avaliação SHOULD medir latência, throughput, memória quando tecnicamente viável e tempo de
  treinamento quando relevante.
- Inferência SHOULD reportar p50, p95 e p99 quando o volume de amostras permitir.
- Se os flows já estiverem concluídos, o trabalho MUST evitar alegação absoluta de "tempo real"
  e SHOULD usar "processamento online de flows", "inferência em streaming" ou "viabilidade para
  processamento online", conforme sustentado pelos dados.

Racional: desempenho operacional é uma propriedade empírica do sistema e do ambiente medido.

### XI. Código Simples, Modular e Testável

- A implementação MUST favorecer clareza científica e responsabilidades separadas para
  aquisição, preprocessing, sequências, modelos, treinamento, avaliação, métricas e resultados.
- Duplicação entre cada célula e a sua versão com Memory Caching SHOULD ser minimizada quando a
  legibilidade for preservada. Abstrações sem necessidade comprovada SHOULD NOT ser introduzidas.
- Lógica crítica SHOULD possuir testes automatizados, especialmente shapes, sequências,
  targets, fronteiras, caches, normalização do gating, preprocessing train-only e checkpoints.
- Linting e formatação SHOULD ser automatizados para tornar qualidade verificável e consistente.

Racional: implementações simples e testáveis reduzem erros silenciosos e facilitam auditoria.

### XII. Shapes como Contratos Explícitos

- Tensores MUST ter shapes documentados. A entrada padrão MUST ser
  `[batch_size, sequence_length, num_features]`, e a saída binária MUST ser `[batch_size]`.
- Toda alteração relevante de shape MUST ser documentada junto ao código.
- Operações sobre batch, tempo, features, hidden state e caches MUST ser claras e verificáveis.
- Erros silenciosos de shape MUST ser tratados como falhas críticas e cobertos por validação.

Racional: contratos explícitos evitam modelos que executam, mas representam incorretamente o
problema temporal.

### XIII. Checkpoints e Retomada de Treinamento

- Treinamentos de maior duração SHOULD produzir checkpoints para reduzir perda de trabalho e
  permitir retomada verificável.
- Checkpoints relevantes MUST registrar, quando aplicável, epoch, parâmetros do modelo, estado
  do optimizer, métricas, configuração e seed.
- A interrupção de um runtime do Colab MUST NOT exigir reconstrução manual da implementação ou
  da configuração usada.

Racional: retomada confiável é parte da reprodutibilidade de experimentos longos.

### XIV. Disciplina de Escopo

- O MVP MUST limitar-se a classificação binária Normal/Attack, CICIDS2017, as células GRU e RNN
  simples com e sem Memory Caching, sequências temporais, avaliação de detecção, avaliação
  computacional básica e reprodutibilidade.
- Transformer, Mamba, LSTM adicional, dashboard, frontend, SIEM, Kafka, captura corporativa real,
  implantação em produção, arquitetura distribuída, aplicativo móvel, classificação multiclasse,
  SSC, Memory Soup, múltiplas variantes de Memory Caching e busca exaustiva de hiperparâmetros
  MUST permanecer fora do MVP.
- Itens excluídos somente MAY ser introduzidos posteriormente por justificativa explícita,
  emenda constitucional quando necessária e demonstração de que o núcleo científico não será
  comprometido.
- A RNN simples, introduzida pela emenda 1.2.0 como experimento secundário, faz parte do
  núcleo científico desde a emenda 1.3.0, sob as condições do princípio III. O Memory Caching
  aplicado à RNN simples não conta como variante adicional de Memory Caching.

Racional: o prazo e a natureza de um TCC exigem foco na pergunta científica central.

### XV. Desenvolvimento Incremental

- O desenvolvimento SHOULD seguir esta ordem: aquisição e leitura do dataset; preprocessing;
  sequências; GRU baseline; treinamento completo da baseline; GRU com Memory Caching; teste
  sintético de dependência temporal; treinamento MC real; comparação; análise dos caches;
  experimentos finais reproduzíveis.
- Cada etapa MUST possuir critérios verificáveis de correção e testes proporcionais ao risco
  antes de ser considerada concluída.
- Executar sem exceção MUST NOT, por si só, ser usado como critério de conclusão.

Racional: gates incrementais localizam falhas metodológicas antes que contaminem experimentos
posteriores e caros.

### XVI. Experimentos de Desenvolvimento Não São Resultados Científicos

- Execuções de debugging, smoke tests, subconjuntos, poucas batches, poucas epochs ou tuning
  informal MUST ser identificadas como experimentos de desenvolvimento.
- Seus resultados MUST NOT ser apresentados como resultados finais do artigo.
- Experimentos científicos finais MUST possuir configuração explícita, proveniência completa e
  meios de reprodução a partir do repositório.

Racional: separar evidência exploratória de evidência final impede conclusões baseadas em
execuções incompletas ou selecionadas informalmente.

### XVII. Segurança, Ética e Uso Responsável

- O projeto MUST manter finalidade defensiva e acadêmica, com foco em detecção, análise,
  classificação e avaliação defensiva.
- Dados públicos de segurança MUST ser usados de acordo com seus termos de distribuição.
- Dados corporativos reais MUST NOT ser coletados sem autorização adequada.
- Informações pessoais ou sensíveis MUST ser minimizadas e protegidas.

Racional: pesquisa defensiva deve reduzir risco a pessoas, instituições e sistemas estudados.

### XVIII. Conclusão Científica Compatível com a Evidência

- O projeto MUST ser considerado cientificamente bem-sucedido mesmo se o Memory Caching não
  superar a rede recorrente de base (GRU ou RNN simples).
- A contribuição MAY demonstrar melhoria, ausência de melhoria, melhoria restrita, trade-off de
  memória e custo, ou condições em que Memory Caching não é adequado.
- Conclusões MUST ser estritamente compatíveis com resultados observados, desenho experimental,
  incerteza e limitações.

Racional: a ausência de confirmação da hipótese é evidência científica, não falha do projeto.

## Mandato Científico e Escopo

O projeto, provisoriamente intitulado **Detecção de Intrusões em Redes utilizando Redes
Neurais Recorrentes com Memory Caching**, é um Trabalho de Conclusão de Curso em Ciência da
Computação, na forma de artigo científico, nas áreas de Inteligência Computacional e Segurança
da Informação.

Seu objetivo central (emenda 1.3.0) é responder: **o Memory Caching, adaptado a redes neurais
recorrentes (RNN simples e GRU), melhora a detecção de intrusões em fluxos de rede? E, quando
parece melhorar, o ganho vem de memória de longo alcance ou de um treino mais fácil?** A resposta
inclui a relação entre qualidade de detecção e custo computacional de cada célula com e sem
Memory Caching.

Toda especificação, plano ou tarefa MUST demonstrar conexão com esse objetivo ou com uma
necessidade de integridade, reprodutibilidade e execução que o sustente. Expansões de escopo MUST
seguir a Governança desta Constituição.

## Fluxo de Desenvolvimento e Conformidade

Cada feature MUST passar por estes gates, na medida aplicável:

1. A especificação identifica objetivo, classificação do experimento, dados, ordem temporal,
   fronteiras, riscos de leakage, métricas e itens fora de escopo.
2. O plano demonstra conformidade constitucional antes da pesquisa e novamente após o design.
3. As tarefas incluem testes e evidências para lógica científica crítica, proveniência,
   configuração, registro de resultados e separação entre desenvolvimento e experimento final.
4. A implementação central reside em módulos versionados; notebooks apenas orquestram.
5. Antes de usar resultados no artigo, uma revisão MUST confirmar split imutável, preprocessing
   train-only, sequências causais, configuração reproduzível, métricas obrigatórias e identificação
   do ambiente.

Violações de requisitos MUST bloquear a classificação de uma execução como experimento final.
Uma exceção somente pode prosseguir após emenda explícita desta Constituição ou, para requisitos
SHOULD, justificativa documentada no plano e nos resultados.

## Governance

Esta Constituição possui autoridade sobre decisões de implementação e experimentação. Em
conflitos entre facilidade, ganho aparente de métrica ou velocidade e os princípios científicos,
os princípios MUST prevalecer.

Emendas MUST:

1. apresentar justificativa e impacto esperado;
2. ser versionadas no Git;
3. atualizar os templates e documentos dependentes afetados;
4. registrar migração ou efeito sobre experimentos existentes;
5. MUST NOT ser aplicadas retroativamente para ocultar falhas metodológicas.

O versionamento segue Semantic Versioning para governança: MAJOR para remoção ou redefinição
incompatível de princípios; MINOR para novo princípio, nova seção ou expansão material; PATCH para
clarificações e ajustes editoriais sem mudança normativa.

Toda revisão de especificação, plano, tarefas, implementação ou resultado final MUST verificar
conformidade com esta Constituição. Complexidade ou desvios MUST ser justificados no plano. A
aprovação de uma emenda exige aceitação explícita do responsável acadêmico pelo repositório e,
quando afetar a metodologia científica, registro como novo experimento.

**Version**: 1.3.0 | **Ratified**: 2026-09-08 | **Last Amended**: 2026-10-27
