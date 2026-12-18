# Adaptação de Memory Caching: arquitetura, versionamento e limites

## Identidade e versionamento

Duas versões coexistem na mesma classe,
[src/ids_experiment/models/gru_memory_caching.py](../../src/ids_experiment/models/gru_memory_caching.py),
instanciadas por [src/ids_experiment/models/factory.py](../../src/ids_experiment/models/factory.py)
a partir de `model.mc_architecture_version`:

| `architecture_version` | Keys do gate | Status |
| --- | --- | --- |
| `gru_mc_continuous_context_gate_v1` | projeção `F→G` da **média das features de entrada** de cada segmento | ablação (feature 001) |
| `gru_mc_state_key_gate_v2` | projeção `H→G` do **próprio estado cacheado** de cada segmento | referência (feature 003, ADR‑007) |

Tudo o mais é idêntico entre as versões: GRU contínua, endpoints, query `F→G` do último
flow, softmax escalado por `sqrt(G)`, agregação e cabeça. Contrato normativo de
shapes/tolerâncias em [contracts/models.md](../../specs/001-reproducible-gru-mc-pipeline/contracts/models.md);
decisão e alternativas descartadas em [research R-04](../../specs/001-reproducible-gru-mc-pipeline/research.md)
e [research 003 R-07](../../specs/003-reference-protocol-revision/research.md).
Qualquer mudança de shape, endpoint, projeção ou normalização exige uma nova
`architecture_version`; nenhuma versão é retrocompatível por acaso com outra.

**Por que a v2 existe.** Na v1 os estados cacheados nunca entram no cálculo de relevância:
as keys vêm de médias de entrada por segmento. No probe sintético de 2026-09-11 essas médias
eram ruído gaussiano com média zero por construção, os scores colapsaram para zero e os
pesos ficaram uniformes (0,246 a 0,255). O gate uniforme não foi aprendido; era inevitável.
A v2 torna a relevância dependente do conteúdo de cada memória, que é a forma padrão de
consultar memórias, mudando uma única coisa. Um teste automatizado demonstra que, para
memórias distinguíveis, o gate v2 se afasta do uniforme enquanto o v1 recebe keys planas
(`tests/unit/test_gru_memory_caching.py::test_state_keys_can_separate_memories_that_input_means_cannot`).

## O que este projeto adaptou, e do quê

A referência conceitual é Behrouz et al., [arXiv:2602.24281v1](https://arxiv.org/html/2602.24281v1),
seção 3.1 (equações 9–10) e 3.4: consultar a memória atual e checkpoints anteriores com
gating dependente da entrada e do segmento, normalizado por softmax. **Esta implementação
não reproduz** os módulos de memória matricial/profunda do artigo, nem sua recuperação
funcional por memória individual, nem qualquer resultado empírico dos autores. Não há
alegação de equivalência arquitetural, de reprodução exata do mecanismo original, nem de
prioridade científica sobre a proposta dos autores — esta é uma adaptação de projeto,
avaliada por seus próprios contratos e testes, não uma reimplementação certificada do artigo.

A contribuição adicionada por este projeto sobre a GRU baseline é:

- duas projeções lineares sem bias: `query_projection` (`F→G`) e `segment_projection`
  (`F→G` na v1, `H→G` na v2);
- a seleção de endpoints por segmento sobre a saída contínua da GRU;
- a agregação por atenção (dot-product escalado por `sqrt(G)`, softmax) entre esses
  endpoints e uma query construída a partir do último flow da janela.

Memórias aqui são diretamente os **vetores hidden da última camada da GRU** nos
endpoints de cada segmento — não uma representação de memória independente, matricial
ou aprendida por um módulo de escrita/leitura separado. Na v1 as keys vêm da média das
*features* de entrada de cada segmento (não do hidden); na v2 vêm do próprio estado
cacheado. Em ambas a query vem do último flow da janela e a classificação ocorre
exclusivamente no endpoint da própria janela (o mesmo alvo que a baseline classifica).
Ver "Comparação e adaptação científica" em contracts/models.md para a fundamentação
completa dessa distinção.

## Arquitetura

Para uma janela `x` de shape `[B,L,F]`, com `S=segment_size`, `N=ceil(L/S)`, `G=gate_size`,
`H=hidden_size`:

1. A GRU processa a janela inteira em uma única chamada contínua, `h0=zeros([K,B,H])`,
   sem `detach` e sem reinicialização nas fronteiras de segmento — o mesmo estado
   recorrente flui por toda a janela, exatamente como na baseline.
2. Para `j=0,...,N-1`, com `a_j=j*S` e `b_j=min((j+1)*S,L)`: o endpoint do segmento é
   `outputs[:, b_j-1, :]` (o hidden state da GRU nessa posição); o resumo do segmento é
   `mean(x[:, a_j:b_j, :], dim=tempo)` — sobre as *features de entrada*, não sobre o hidden.
   O último segmento é o único potencialmente parcial (`b_{N-1}` pode ser `< a_{N-1}+S`).
3. `query = Wq(x[:, L-1, :])`; `keys_j = Wk(v_j)` na v1 ou `keys_j = Wk(endpoint_j)` na v2;
   `score_j = dot(query, keys_j)/sqrt(G)`, `alpha = softmax(scores)` sobre o eixo dos N
   segmentos.
4. `context = sum_j(alpha_j * endpoint_j)`; `logits = classifier(context).squeeze(-1)`,
   com `classifier = LayerNorm(H) -> Dropout(p) -> Linear(H,1)` — a mesma cabeça da baseline.

O estado final da janela (o próprio flow que está sendo classificado) é contado **uma
única vez**: ele é exatamente `outputs[:, L-1, :]`, que é também o endpoint do último
segmento (`b_{N-1}-1 = L-1`). Não há um caminho separado que soma esse estado de novo
fora da agregação por `alpha`; com `N=1`, `alpha=1` e `context` é exatamente esse único
estado, reproduzindo a baseline sem duplicar sua contribuição.

## Endpoints, N e casos de borda

| L | S | Endpoints | N |
| --- | --- | --- | --- |
| 1 | 1 | [0] | 1 |
| 1 | 64 | [0] | 1 (L<S: uma memória, a atual) |
| 64 | 64 | [63] | 1 (L=S: uma memória) |
| 65 | 64 | [63, 64] | 2 |
| 256 | 64 | [63, 127, 191, 255] | 4 |
| 7 | 1 | [0,1,2,3,4,5,6] | 7 (S=1: uma memória por flow) |

Todos os segmentos, inclusive o parcial, permanecem dentro da janela `[0,L)`; nenhuma
agregação alcança um flow além do endpoint que está sendo classificado (o próprio `L-1`).
Evidências automatizadas destes casos, gradientes e equivalência em
[tests/unit/test_gru_memory_caching.py](../../tests/unit/test_gru_memory_caching.py).

## Inicialização compartilhada e independência do gate

Vale para as duas versões; na v2 a projeção de keys tem entrada `H`, então seus pesos
dependem de `hidden_size` (a independência descrita abaixo vale para a query em ambas e
para as keys apenas na v1).

`factory.build_model` constrói primeiro um backbone GRU+cabeça com a seed comum
(`common_seed = seed` da configuração), copia seus pesos `gru`/`classifier` para a
instância MC — os dois modelos do par começam, portanto, com o mesmo backbone — e só
então reinicializa `query_projection`/`segment_projection` com uma seed própria
(`gate_seed`), reamostrando seus pesos num `fork_rng` isolado. Isso garante que o gate
não dependa de quantos números aleatórios o backbone consumiu (então não depende de
`hidden_size`/`num_layers`), e que construir qualquer um dos dois modelos nunca avança o
RNG externo usado por sampler/treinamento. `common_backbone_hash` (hash apenas das
chaves `gru.*`/`classifier.*`) e `parameter_count` são registrados no histórico da
tentativa para permitir verificar essa igualdade independentemente do treino. Ver
[tests/unit/test_gru.py::test_mc_factory_shares_the_backbone_and_seeds_the_gate_independently](../../tests/unit/test_gru.py).

## Custo computacional

O forward inicial desta adaptação tem custo `O(B*L*H)`: a GRU produz a sequência
completa de outputs `[B,L,H]` antes de qualquer seleção de endpoint, exatamente como a
baseline. Não há streaming incremental nem custo de memória `O(N*H)` apenas — manter
essa saída completa é o que hoje permite indexar qualquer endpoint sem reprocessar a
sequência, mas custa memória proporcional a `L`, não apenas a `N`. Uma implementação
por streaming/cache incremental (mantendo só os `N` estados de endpoint durante a
recorrência) não é prometida nem medida por este projeto; o benchmark de US-008 mede o
custo real desta versão, não de uma variante hipotética mais econômica.

O que o benchmark responde, portanto, é o **custo relativo de inferência por janela** do
mecanismo, com os dois modelos recomputando cada janela inteira. Com stride 1 esse custo é
`O(L)` por flow classificado para ambos; o MC acrescenta duas projeções e a agregação. No
probe de 2026-09-11 isso deu cerca de 6% a menos de throughput e 3% a mais de RSS. Em
parâmetros, com `H=128` e `F=69`: a GRU tem cerca de 76,8 mil; o gate v1 acrescenta
`2·F·G` (cerca de 8,8 mil) e o v2 `F·G + H·G` (cerca de 12,6 mil). Nenhuma alegação de
"processamento online" ou de "viabilidade em tempo real" decorre dessas medidas; o
benefício de custo de um cache de memória em streaming é trabalho futuro explícito
(feature 003, MR‑205).

## O que esta adaptação não promete

- Não reproduz o mecanismo de memória do artigo de referência, nem seus resultados.
- Não alega ineditismo ou prioridade científica sobre a proposta original.
- Não garante superioridade sobre a baseline GRU em nenhum cenário — nem sintético
  (US-005), nem no probe de dependência distante, nem no comparativo real (US-006);
  resultado negativo ou nulo é um resultado científico válido e será reportado como tal.
- Não persiste memórias entre janelas, batches, epochs ou partições: cada `forward` é
  independente, com `h0=zeros` a cada chamada (ver
  `test_hidden_state_is_not_shared_between_forwards`).
- Não é chamada de "Transformer" ou equiparada a atenção multi-cabeça geral só por usar
  uma operação de similaridade escalonada — é uma agregação de pooling contextual sobre
  um número pequeno e fixo (`N`) de estados recorrentes, definida inteiramente acima.

## Sequência por entidade (feature 004) — decisão de domínio, não do artigo

A feature 004 constrói a janela de cada flow alvo com os `L` flows anteriores **do mesmo
host de destino**, dentro do mesmo arquivo/captura/dia (`sequence.key = destination_host`,
`sequence.history = file`; ADR-009). Isso é uma decisão de **domínio NIDS** deste projeto —
um IDS defensivo mantém estado por vítima, e as famílias com estrutura sequencial (brute
force, bot, DoS lento, PortScan) só a exibem por entidade — e **não** uma proposta ou
propriedade do artigo de referência do Memory Caching, que não define como a sequência é
formada. O mecanismo (segmentos, chave de estado, gate, agregação) é exatamente o mesmo da
003 nas duas construções; o que muda é somente o conteúdo da janela `[L, F]` que ele recebe.
A chave de entidade nunca é feature, nunca entra no preprocessing nem no class weight e não
é vista pelo modelo. Se a diferença MC − GRU aparecer só sob a construção por entidade, a
leitura é "o mecanismo encontra pista distante quando a sequência tem estrutura por
entidade", não "o Memory Caching do artigo funciona em flows de rede".

## Segundo dataset (feature 005) — sem mudança na adaptação

A feature 005 admite o CSE‑CIC‑IDS2018 corrigido (DistriNet) e replica a grade por entidade
com embargo da 004 sobre ele. Isso é só a troca da fonte de dados: o método temporal
(microssegundos em vez de segundos), o schema, os rótulos, as famílias e a política
`Attempted` mudam; o mecanismo do Memory Caching (`gru_mc_state_key_gate_v2`: segmentos,
chave de estado, gate, agregação por similaridade) e a adaptação descrita neste documento
são **exatamente os mesmos** da 003/004, byte a byte no código do modelo — nenhuma linha de
`src/ids_experiment/models/` muda por causa desta feature. `Attempted` (uma categoria do
DistriNet para ataques sem sucesso completo) nunca é feature nem influencia o mecanismo; é
tratado como ataque da mesma família no alvo binário e reportado à parte no recall por
família (`recall_by_family_excluding_attempted`), uma questão de rotulagem do domínio NIDS,
não do mecanismo.
