# Feature Specification: Controle de orçamento e de seeds da GRU no probe da 007

**Feature Branch**: `main`, a branch observada na criação. A identificação da feature não
depende da branch.

**Feature Directory**: `specs/013-probe-gru-budget-control`

**Created**: 2026-10-16

**Status**: Pré‑registro com as decisões do pesquisador de 2026‑10‑16. Nenhum código,
configuração ou número desta feature existe.

**Restrição do pesquisador (mesmo precedente da 006 a 012)**: tudo o que a 013 produz fica em
diretórios e arquivos novos. Nenhum arquivo existente é alterado, inclusive `.specify/feature.json`
e `CLAUDE.md`.

**Input**: User description: "Controle da GRU na 007, análogo ao da 011: o H‑B verdadeiro do probe
(GRU+MC com L\* = 4 096 contra GRU com 256) compara com uma GRU cujas seeds que falham ficam
presas no acaso. Testar se o L\* da GRU era limite de orçamento ou sorte de seed."

**Contexto**:
- **007 (probe plantado)**: H‑B verdadeira, com L\*_GRU+MC = 4 096 e L\*_GRU = 256 ("aprende" é
  PR‑AUC de Validation > 0,9 em alguma epoch, em ≥ 2 de 3 seeds, com 30 epochs e lr 1e‑3).
- **Como a GRU falha na 007**: não diverge. Em L = 1 024 e L = 4 096, as seeds que não aprendem
  terminam as 30 epochs com loss de Train ≈ 0,693 (= ln 2) e PR‑AUC ≈ 0,50: presas no acaso. As
  que aprendem escapam **tarde**: L = 1 024 na seed 44, epoch 9; L = 4 096 na seed 42, epoch 25.
- **011 e 012**: no CTU‑13, a vantagem do cache em L\* se explicou pela otimização do modelo de
  comparação. A síntese 007–012 deixou em aberto se o mesmo vale para a 007.
- **Pergunta da 013**: com mais orçamento e mais seeds, a GRU sem cache aprende em L = 1 024 e
  L = 4 096? Se sim, o H‑B da 007 é efeito de orçamento ou de seed, e não do cache.

**Predições registradas antes de qualquer número da 013**:
- O escape do acaso parece estocástico e tardio, então mais epochs e mais seeds devem fazer a GRU
  aprender em L = 1 024 em ≥ 4 de 6 seeds.
- Sem predição forte para L = 4 096.
- A GRU+MC deve continuar aprendendo nos dois L.

## Clarifications

### Session 2026-10-16

Decisões do pesquisador antes de qualquer código ou número da 013:
- Q: Qual controle, já que as seeds da GRU ficam presas no acaso sem divergir? → A: **mais epochs
  e mais seeds**, com lr 1e‑3 igual à 007, e não uma taxa menor.
- Q: Comparar com a GRU+MC selada da 007 ou treiná‑la no mesmo controle? → A: **treinar a GRU+MC
  também**, com o mesmo orçamento e as mesmas seeds, para que o par compare o cache, e não o
  orçamento.
- Q: Tamanho? → A: **6 seeds (42–47) × 60 epochs**, em L = 1 024 e L = 4 096. São 24 runs e
  cerca de 14 h de L4, pelas taxas do smoke da 007.

Consequências fixadas aqui:
- "Aprende" é o critério da 007 (PR‑AUC de Validation > 0,9 em alguma epoch) em **≥ 4 de 6
  seeds**, o mesmo 2/3.
- Os L = 64 e 256 não são retreinados: na 007, a GRU já aprendia 3/3 neles.

### Session 2026-10-16 — O probe exato da 007

**O que aconteceu** (Colab, commit `fb1bd43`, antes de qualquer treino): `prepare-probe` reconstruiu
o probe de L = 1 024 com o gerador atual e a trava de identidade recusou o resultado
(`REFERENCE_MISMATCH`). A análise da 007 já registrava que o sorteio de famílias dos gatilhos foi
corrigido depois da grade e que "este probe só se reproduz no commit `85d4300`".

- Q: Como seguir? → A: **o probe exato da 007**. Os arrays são gerados pelo `build-probe` do
  próprio commit `85d4300`, numa worktree separada no Colab, e instalados pelo novo comando
  `install-probe`. Esse comando copia o registro selado da 007 (sha256 fixado) para a raiz da 013
  e confere cada array no disco pelo hash dele. O gerador atual não é usado na grade.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - US-057 — GRU e GRU+MC com o orçamento dobrado (Priority: P1)

Como pesquisador, quero treinar a GRU e a GRU+MC da 007 no mesmo probe, em L = 1 024 e 4 096,
com 60 epochs e 6 seeds. Assim, uma GRU que não aprende não pode mais ser atribuída a orçamento
curto ou a poucas seeds.

**Why this priority**: é a pergunta da feature.

**Independent Test**: os perfis diferem dos da 007 só em `models`, `training.max_epochs`,
`reproducibility.seeds` e `learning_criterion.seeds_required`, e o probe é o selado da 007 (as
mesmas identidades).

**Acceptance Scenarios**:

1. **Given** os perfis da 013, **When** são comparados com `probe007-L<L>`, **Then** só diferem
   nos quatro campos acima e nos caminhos de runtime.
2. **Given** o probe construído, **When** é preparado, **Then** a identidade é a do
   `probe-identity-L<L>.json` da 007.
3. **Given** as seeds 42–44, **When** as epochs 1–30 são comparadas com a 007, **Then** a análise
   reporta se a história de Validation se repete. É uma verificação de reprodutibilidade, e não
   uma regra.

### User Story 2 - US-058 — Resultado pré‑registrado (Priority: P1)

Como pesquisador, quero o L\* de cada modelo com 6 seeds e 60 epochs, e a decisão entre
"orçamento" e "cache" pela regra fixada antes dos números.

**Independent Test**: o resumo classifica corretamente casos sintéticos de cada resultado.

### User Story 3 - US-059 — Análise pré‑registrada (Priority: P2)

A análise reporta as seeds que aprendem e a epoch em que aprendem, por L e modelo, e mais:
- a curva de "aprendeu até a epoch e" (de 1 a 60);
- o que muda entre 30 e 60 epochs;
- o Test do probe e as limitações, inclusive se o resultado for nulo.

### Edge Cases

- **A GRU+MC não aprende em ≥ 4 de 6 num L**: esse L não entra na comparação, e o resultado
  daquele L é inconclusivo.
- **A GRU aprende só depois da epoch 30**: isso confirma "orçamento". A análise reporta o número
  de seeds que aprendem até a epoch 30 e até a 60.
- **Falha numérica**: conta como "não aprende", como na 007.

## Scientific Context & Scope *(mandatory)*

### Research contribution

Fecha a ressalva da 007 levantada pela síntese. Se a GRU aprende com mais orçamento ou seeds, o
único resultado positivo do cache na linha 007–012 (o H‑B do probe) também se explica pelo modelo
de comparação. Se não aprende, o H‑B da 007 se sustenta como efeito do cache sob orçamento igual.

### Experiment classification

- **Smoke de orçamento**: desenvolvimento, nunca resultado.
- **Grade (US‑057)**: experimento final com `gru` e `gru_mc` em L ∈ {1 024, 4 096}, seeds 42–47 e
  60 epochs. São 24 runs, com uma avaliação do Test do probe por experimento.
- **Exposição**: o Test do probe é construído (pares plantados) e foi lido uma vez por
  experimento na 007. A 013 o lê de novo, uma vez por experimento, depois do protocolo congelado,
  e declara a reutilização.

### In scope

- Smoke, grade, `freeze`, avaliação do Test do probe, resumo, análise e gate 5.

### Out of scope

- Mudar o probe, a arquitetura, a taxa de aprendizado ou outro hiperparâmetro da 007.
- RNN e RNN+MC.
- L = 64 e L = 256.

### Hypothesis handling

"Aprende" é PR‑AUC de Validation > 0,9 em alguma epoch das 60. Um modelo aprende num L quando
≥ 4 de 6 seeds aprendem. L\* é o maior L ∈ {1 024, 4 096} em que o modelo aprende; para L ≤ 256
valem os resultados da 007 (os dois modelos aprendem).

- **H‑O (orçamento ou seed explica o H‑B da 007)**: L\*_GRU = L\*_GRU+MC = 4 096.
- **H‑O parcial**: a GRU aprende em L = 1 024, mas não em L = 4 096, e a GRU+MC aprende nos dois.
- **H‑M (o cache explica)**: a GRU não aprende nem em L = 1 024, e a GRU+MC aprende nos dois.
- **Inconclusivo**: a GRU+MC não aprende em algum L, ou nenhuma das condições acima vale.
- **Medidas secundárias**:
  - a fração de seeds que aprendem até a epoch 30 e até a 60, por modelo e L;
  - a epoch mediana de aprendizado;
  - a evidência positiva pela regra da 007 (Test do probe da GRU+MC maior em todas as seeds
    pareadas), reportada sem decidir.

Limitações: as da 007. Mais:
- (a) o controle foi escolhido depois da síntese 007–012;
- (b) 6 seeds ainda é pouco para estimar a probabilidade de escape;
- (c) 60 epochs ainda é um orçamento fixo.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-1301**: A 013 MUST NOT modificar arquivos existentes; tudo em arquivos novos.
- **FR-1302**: A 013 MUST reutilizar a preparação e os probes selados da 007, com a identidade
  conferida por `preparation-identity.json` e `probe-identity-L<L>.json`.
- **FR-1303**: Os perfis MUST diferir dos `probe007-L<L>` só em `models` (`gru`, `gru_mc`),
  `training.max_epochs` (60), `reproducibility.seeds` (42–47),
  `learning_criterion.seeds_required` (4) e nos caminhos de runtime.
- **FR-1304**: O Test do probe MUST ser lido só depois do protocolo congelado, uma vez por
  experimento.
- **FR-1305**: As métricas MUST ser as da 007 (Precision, Recall, F1, FPR, matriz, PR‑AUC e
  ROC‑AUC no Test do probe).
- **FR-1306**: O resumo MUST registrar, por modelo, L e seed, a epoch de aprendizado (ou nula), e
  por modelo e L o número de seeds que aprendem até a epoch 30 e até a 60.
- **FR-1307**: A grade roda na L4 do Colab pelo notebook da feature, retomável depois de uma queda
  da sessão.

### Scientific and Methodological Requirements

- **MR-1301 — Comparação justa**: GRU e GRU+MC com o mesmo orçamento, as mesmas seeds e o mesmo
  probe.
- **MR-1302 — Pré‑registro**: regra, limites e seeds fixados antes de qualquer número.

## Success Criteria *(mandatory)*

- **SC-1301**: A análise reporta o L\* de cada modelo e o resultado (H‑O, H‑O parcial, H‑M ou
  inconclusivo) pela regra pré‑registrada.
- **SC-1302**: A análise reporta, para as 24 runs, a epoch de aprendizado, e as frações até a
  epoch 30 e até a 60.
- **SC-1303**: Nenhum arquivo existente aparece modificado nos commits da 013.

## Assumptions

- A preparação e os probes da 007 estão no Drive e são restauráveis. A 007 rodou em `85d4300`.
- O custo é de cerca de 14 h de L4 (pelas taxas do `budget.json` da 007): L = 1 024 cerca de 3,9 h
  e L = 4 096 cerca de 10 h. Pode precisar de mais de uma sessão do Colab; o treino retoma do
  último checkpoint.
- Os checkpoints da 013 ficam no Drive, sob `checkpoints/probe013/`.
