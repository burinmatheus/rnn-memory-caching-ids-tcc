# Feature Specification: Intervenção causal no cache — a GRU+MC usa a memória na inferência?

**Feature Branch**: `main`, a branch observada na criação. A identificação da feature não
depende da branch.

**Feature Directory**: `specs/016-cache-causal-intervention`

**Created**: 2026-10-22

**Status**: Pré‑registro com as decisões do pesquisador de 2026‑10‑22. Nenhum código,
configuração ou número desta feature existe.

**Restrição do pesquisador (mesmo precedente da 006 a 015)**: tudo o que a 016 produz fica em
diretórios e arquivos novos. Nenhum arquivo existente é alterado, inclusive `.specify/feature.json`
e `CLAUDE.md`.

**Input**: User description: "Intervir diretamente no conteúdo do cache durante a inferência, com
os pesos fixos, para saber se a GRU+MC depende funcionalmente dos estados armazenados ou se a
vantagem do cache vem só da otimização."

**Contexto**:
- **A linha 007–015**: nenhum resultado mostra o cache estendendo o alcance (013, H‑O) nem ajudando
  a selecionar a evidência entre distratores (015, H‑T). O que resiste é a aceleração do
  aprendizado sem distratores (003, 007, 013).
- **O que falta**: em nenhuma feature se interveio no cache. As leituras do mecanismo (003, 007,
  012, 015) usaram só os pesos do gate. Um gate quase uniforme não prova que a memória não é usada,
  porque o cache pode contribuir por agregação não seletiva.
- **O que o código fixa** (`gru_memory_caching.py`, gate `gru_mc_state_key_gate_v2`):
  - a GRU roda numa única passada contínua sobre a janela;
  - o cache são os estados ocultos no fim de cada segmento de 64 flows; o último deles é o estado
    final, o mesmo que a GRU sem cache leria;
  - as chaves são uma projeção dos próprios estados cacheados, e a consulta vem só do último flow;
  - o classificador lê a mistura dos estados pelos pesos do gate.
- **O que o probe da 007 oferece**: pares casados. A janela positiva difere da negativa só no
  primeiro flow, onde está o gatilho. O último flow (o alvo) é o mesmo, então a consulta do gate é
  idêntica nas duas. Depois do gatilho, todo estado da passada contínua do positivo difere do
  negativo.

Por isso a intervenção limpa é **cruzada com o par**: trocar um conjunto de estados do cache pelos
estados correspondentes da janela par. Os estados trocados são estados reais de janelas reais,
então a troca não cria uma distribuição artificial.

**Predições registradas antes de qualquer número da 016**:
- Pelo gate quase uniforme da 007 e pela leitura "caminho de gradiente mais curto" da 003, a
  predição fraca é que a GRU+MC dependa do estado final e o cache antigo seja redundante.
- Sem predição forte para L = 1 024 contra L = 4 096.

## Clarifications

### Session 2026-10-22

Decisões do pesquisador antes de qualquer código ou número da 016:
- Q: Quais checkpoints selados? → A: **só a 013**: as 12 runs da GRU+MC em L = 1 024 e 4 096, seeds
  42–47, que aprenderam todas. Nenhum treino novo.
- Q: Qual a diferença mínima de interesse? → A: **|Δ PR‑AUC| ≥ 0,01 com o IC 95% excluindo zero**,
  por bootstrap sobre os pares, nas mesmas janelas em todas as condições.
- Q: Quais intervenções? → A: **só as cruzadas com o par**: trocar só o estado final, e trocar só o
  cache antigo (todos os estados menos o final). Cache zerado, cache embaralhado entre janelas e
  leitura forçada do último segmento ficam fora.

Consequências fixadas aqui:
- Só Validation. O Test do probe da 007 já foi lido pela 007, 013, 014 e 015, e a 016 não o lê.
- A 016 lê os checkpoints `best_ref` da 013, conferidos pelo sha256 selado no `run.json`.
- A 016 depende do aceite do gate 5 da 013. Se o pesquisador recusar a 013, a 016 é revista antes
  de rodar.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - US-066 — Intervenções corretas por construção (Priority: P1)

Como pesquisador, quero intervenções no cache que trocam exatamente os estados escolhidos pelos da
janela par e não mudam mais nada. Assim, toda diferença de desempenho vem do conteúdo trocado.

**Why this priority**: sem intervenções corretas, nenhum Δ é interpretável.

**Independent Test**: numa fixture com um modelo pequeno e pares sintéticos:
- a condição original reproduz exatamente os logits do `forward` do modelo;
- trocar todos os estados (antigos e final) reproduz exatamente os logits da janela par;
- trocar só o estado final muda só o estado e a chave do último segmento; os outros estados, as
  outras chaves e a consulta ficam iguais;
- trocar o cache antigo muda todos os estados e chaves menos os do último segmento;
- nos pares do probe, o último flow é idêntico entre positivo e negativo, então a consulta também é;
- a intervenção é determinística.

**Acceptance Scenarios**:

1. **Given** um checkpoint e a condição original, **When** a Validation é pontuada, **Then** a
   PR‑AUC reproduz a de Validation da epoch selecionada no `history.jsonl` da run, dentro da
   tolerância de FR‑1606.
2. **Given** um par e a troca do estado final, **When** o positivo é pontuado, **Then** o
   classificador vê o cache antigo do positivo, que tem o gatilho, e o estado final do negativo.
3. **Given** um par e a troca do cache antigo, **When** o positivo é pontuado, **Then** o
   classificador vê o estado final do positivo e o cache antigo do negativo.

### User Story 2 - US-067 — Pontuação das 12 GRU+MC da 013 (Priority: P1)

Como pesquisador, quero pontuar a Validation do probe da 007 em L = 1 024 e 4 096 com os 12
checkpoints selados da GRU+MC da 013, nas três condições, com os mesmos pares em todas elas.

**Independent Test**: cada registro da 016 aponta para o `run.json` e o sha256 do checkpoint da
013, para a identidade selada do probe em cada L, e tem as três condições sobre os mesmos índices de
janela.

### User Story 3 - US-068 — Resultado e análise pré‑registrados (Priority: P2)

A análise reporta, por run e por L:
- a PR‑AUC de Validation nas três condições, os Δ e os IC;
- a classe de cada run pela regra pré‑registrada e o resultado por L;
- as medidas secundárias e as limitações, inclusive se o resultado for nulo.

### Edge Cases

- **A condição original não reproduz a PR‑AUC registrada**: a 016 para antes de qualquer
  intervenção naquela run e reporta a diferença.
- **L não é múltiplo de 64**: não acontece (L = 1 024 e 4 096); o código recusa.
- **Um Δ negativo** (a intervenção melhora o desempenho): é reportado com o sinal. "Muda" exige
  queda, e o caso fica descrito à parte.
- **A PR‑AUC original já está perto de 1**: um Δ de 0,01 continua detectável, porque as condições
  usam os mesmos pares e o IC vem do bootstrap pareado.

## Scientific Context & Scope *(mandatory)*

### Research contribution

Primeiro teste causal do uso do cache na linha. Ele separa duas explicações para o efeito da
GRU+MC:
- **memória funcional na inferência**: o classificador recupera a evidência dos estados antigos;
- **efeito de treino**: os estados antigos não são necessários na inferência, e o cache só mudou a
  otimização.

### Experiment classification

- **Experimento final de inferência**: 12 checkpoints selados × 3 condições, na Validation do probe
  da 007 em L = 1 024 e 4 096. Nenhum treino, nenhuma seleção nova de checkpoint.
- **Exposição**: a Validation do probe já foi usada na seleção de checkpoint da 013. A 016 não
  seleciona nada por ela e não lê o Test.

### In scope

- Reconstrução do probe da 007 em L = 1 024 e 4 096 pelo commit `85d4300`, conferida pelo
  `install-probe`.
- Intervenções, pontuação, bootstrap, resumo, análise e gate 5.

### Out of scope

- Treino de qualquer modelo, inclusive a GRU com supervisão auxiliar (candidata à 017).
- Cache zerado, embaralhado entre janelas ou leitura forçada do último segmento (decisão de
  2026‑10‑22).
- Os checkpoints da 007, 010–012, 014 e 015.
- O Test do probe.

### Hypothesis handling

Para cada run e cada intervenção, Δ = PR‑AUC(original) − PR‑AUC(intervenção), na Validation, com
IC 95% por bootstrap pareado sobre os pares (2 000 reamostragens, seed fixa). A intervenção
**muda** o desempenho quando Δ ≥ 0,01 e o limite inferior do IC é maior que zero.

Com Δ_F para a troca do estado final e Δ_C para a troca do cache antigo, cada run cai numa classe:

| Classe | Δ_F muda | Δ_C muda | Leitura |
| --- | --- | --- | --- |
| **R — cache redundante** | sim | não | o classificador depende do estado final; o cache antigo não é usado |
| **C — só o cache** | não | sim | o classificador recupera a evidência do cache antigo, e o estado final não basta |
| **A — os dois necessários** | sim | sim | a decisão combina o estado final e o cache antigo |
| **Q — qualquer um basta** | não | não | o cache antigo recupera a evidência quando o estado final não a tem, e vice‑versa |

**Resultado por L**: a classe de ≥ 4 das 6 seeds; senão, **misto**.

**Leitura**:
- **R** sustenta o efeito de treino: na inferência, a GRU+MC se comporta como uma GRU que lê o
  estado final.
- **C**, **A** e **Q** mostram uso funcional do cache na inferência. **Q** mostra capacidade de
  recuperação redundante com o estado final.
- **Misto**: o uso do cache depende da seed.

**Medidas secundárias** (reportadas, sem decidir):
- a acurácia pareada (fração dos pares com o logit do positivo maior que o do negativo) nas três
  condições;
- o peso médio do gate no último segmento e no segmento 0, nas três condições, por classe;
- o Δ também nas janelas negativas e positivas separadas, pela média dos logits.

Limitações: as da 007 e da 013. Mais:
- (a) só um probe construído, com o gatilho sempre na primeira posição;
- (b) a Validation é a mesma da seleção de checkpoint da 013;
- (c) a troca cruzada mede dependência do conteúdo dos estados, não do caminho do gradiente no
  treino; o efeito de treino fica inferido, não medido;
- (d) o desenho foi escolhido depois da 013 e da 015.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-1601**: A 016 MUST NOT modificar arquivos existentes; tudo em arquivos novos.
- **FR-1602**: A 016 MUST NOT treinar nenhum modelo. Ela só carrega os checkpoints `best_ref` das 12
  runs `gru_mc` da 013, conferidos pelo sha256 selado.
- **FR-1603**: O probe MUST ser o exato da 007 em L = 1 024 e 4 096, conferido pelos
  `probe-identity-L<L>.json` selados da 013.
- **FR-1604**: As intervenções MUST operar só sobre os estados do cache e as chaves calculadas a
  partir deles. A consulta, os pesos do modelo e as entradas não mudam.
- **FR-1605**: Os pares MUST ser os da Validation do probe; cada janela é pontuada nas três condições
  sobre os mesmos índices.
- **FR-1606**: A condição original MUST reproduzir a PR‑AUC de Validation da epoch selecionada da
  run, com diferença absoluta ≤ 1e‑4; senão, a run para e a diferença é reportada.
- **FR-1607**: O bootstrap MUST reamostrar pares, não janelas, com 2 000 reamostragens e uma seed
  fixa registrada.
- **FR-1608**: Cada run MUST gerar um registro selado com o checkpoint, a identidade do probe, as
  métricas das três condições, os Δ, os IC e a classe.
- **FR-1609**: O resumo MUST registrar a classe de cada run, o resultado por L e as medidas
  secundárias.
- **FR-1610**: A pontuação roda na L4 do Colab pelo notebook da feature, com a preparação e o probe
  conferidos como na 013.

### Scientific and Methodological Requirements

- **MR-1601 — Correção por construção**: cada intervenção troca só os estados declarados, por
  estados reais da janela par.
- **MR-1602 — Comparação pareada**: as três condições usam os mesmos pares e o mesmo checkpoint.
- **MR-1603 — Pré‑registro**: regra, limiar, bootstrap e classes fixados antes de qualquer número.
- **MR-1604 — Sem Test**: a 016 não lê o Test do probe.

## Success Criteria *(mandatory)*

- **SC-1601**: Os testes de construção comprovam os seis invariantes de US‑066 numa fixture.
- **SC-1602**: As 12 runs reproduzem a PR‑AUC de Validation registrada na condição original
  (FR‑1606), ou a diferença fica reportada.
- **SC-1603**: A análise reporta, para as 12 runs, os Δ, os IC, a classe e o resultado por L pela
  regra pré‑registrada.
- **SC-1604**: Nenhum arquivo existente aparece modificado nos commits da 016.

## Assumptions

- Os checkpoints da 013 estão no Drive, em `checkpoints/probe013/`, com os sha256 dos `run.json`
  importados em `results/probe013/`.
- O probe é reconstruído no Colab pelo commit `85d4300` e instalado pelo `install-probe`, como na
  013 a 015. Isso exige restaurar a preparação da 005 (cerca de 40 min).
- A pontuação é só forward: 4 096 pares × 2 janelas × 3 condições × 12 checkpoints. Ela leva bem
  menos de 1 h de L4.
- A convenção de índices é a do probe da 007: o par `p` tem a janela negativa `2p` e a positiva
  `2p + 1`. Isso é conferido na fixture e nos dados.
