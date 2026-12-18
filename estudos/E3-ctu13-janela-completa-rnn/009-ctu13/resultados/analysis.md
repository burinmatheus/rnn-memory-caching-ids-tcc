# Análise — feature 009 (pré-registrada)

**Feature**: [specs/009-ctu13-botnet-memory](../../specs/009-ctu13-botnet-memory/spec.md)
· **Constituição**: 1.2.0 · **Pré-registrado em**: 2026-10-08 · **Preenchida em**: 2026-10-09.

A estrutura é a pré‑registrada (T931). Os números foram transcritos das saídas do Colab L4 em
2026‑10‑09 e **conferidos contra os registros selados em 2026‑10‑27** (T945). Os registros foram
exportados do Drive (`ctu009-export.tar.xz`, sha256 `94932651…`) e importados para
`results/ctu009/`. Foram conferidos 104 registros selados, 1 decisão, 3 protocolos, 20
ponteiros, 190 artefatos de run e 17 `predictions.npy`, sem divergência. Todos os números
abaixo batem com os registros. As correções e os complementos da conferência estão marcados
"(importação)".

**Pergunta**: num dataset em que a evidência fica no histórico do próprio host (o C&C do bot), o
flow atual deixa de bastar e a evidência fica ao alcance de uma janela viável? E o Memory
Caching estende a distância que o modelo aprende?

**Resposta curta**: a primeira parte é **sim** (o gate passou). A segunda é **não testável por
saturação**: GRU e RNN, com ou sem cache, já são perfeitas na Validation em todo L ≥ 64. A
evidência no histórico do bot é densa e recente, então a memória longa não tem o que fazer.

## §0 Aquisição e conferência da tabela

- 13 arquivos `capture*.binetflow` (2 728 325 603 bytes), `source_identity` `c32e3ede…`.
- 19 976 700 linhas, todas com 15 campos; 44 031 sem extremo interno; **19 932 669 admitidos**;
  13 621 hosts `(cenário, endereço)`; um bloco por cenário.
- **Tabela publicada**: os bots e as famílias conferem nos 13 README (cenário 6: Menti na tabela,
  DonBot no README). Nos cenários de desenvolvimento, os percentuais lidos batem com a tabela,
  exceto o total do cenário 9 (2 087 508 linhas contra 2 753 884; os flows do bot conferem).
- **Prefixos não documentados** (`To-Background`, `From-Background`, `Normal`): tratados como
  contexto, por decisão do pesquisador antes de qualquer treino (commit fc7eaf4).
- Identidade: admission `ac911aa2…`, partition `6a320205…`, labels `58ed095d…`,
  preprocessor `908350c7…` (F = 57).

## §1 Partição, rótulos e alvos

- Train {1, 3, 5, 6, 8, 10}: 12 458 846 flows; Validation {9, 11, 12}: 2 515 433; Test {2, 4, 7,
  13}: 4 958 390.
- Alvos elegíveis: Train 131 725 positivos (14 hosts) e 194 370 negativos (19 hosts);
  Validation 144 974 positivos (12 hosts) e 17 854 negativos (6 hosts).
- Conjunto do gate na Validation: **100 839 positivos, todos do cenário 9**, e 17 709 negativos.
  Os cenários 11 e 12 não têm positivos elegíveis no conjunto do gate; o 5 (Train) não tem
  nenhum positivo elegível.
- Test (etapa 2): 95 046 alvos rotulados.

## §2 Distâncias (H‑F e H‑G)

| População | Alvos | Com evidência | Mediana | Quartis | ≤ 64 | ≤ 256 | ≤ 1 024 | ≤ 4 096 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Train | 29 563 | 29 557 | 733 | 265 / 733 / 1 635 | 0,091 | 0,244 | 0,601 | 0,927 |
| Validation | 100 839 | 100 839 | 48 | 22 / 48 / 85 | 0,620 | 0,995 | 1,0 | 1,0 |
| Train + Validation | 130 402 | 130 396 | 64 | 28 / 64 / 142 | 0,500 | 0,825 | 0,909 | 0,984 |

Por cenário: o 1 (29 438 alvos) tem mediana 735; o 9 (100 839) tem mediana 48.

## §3 Teto por L e seed (H‑E)

PR‑AUC de Validation no conjunto do gate (85 % de positivos; linha de base ≈ 0,85):

| L | seed 42 | seed 43 | seed 44 | ROC‑AUC | Recall em 0,5 | FPR em 0,5 | Melhor epoch |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0,9249 | 0,9267 | 0,9220 | 0,71 / 0,71 / 0,70 | 0,073 | 0,012 | 1, 28, 19 |
| 64 | 1,0000 | 1,0000 | 1,0000 | 1,0 | ≈ 1,0 | ≈ 0,0055 | 17, 17, 2 |
| 256 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 0,0 | 2, 1, 1 |
| 1 024 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 0,0 | 2, 1, 2 |
| 4 096 | 1,0 | 1,0 | 1,0 | 1,0 | 1,0 | 0,0 | 3, 1, 4 |

## §4 Decisão do gate

`gate-evidence.json` `65e7d744…`, scope full, outcome **passes**: (i) nenhuma seed ≥ 0,99 em
L = 1; (ii) mediana 64 (exatamente no limite); (iii) 0,984. H‑E, H‑F e H‑G verdadeiras. **Gate
aprovado** (`gate-decision.json`: sha256 do arquivo `e93888e4…`, `decision_hash` `4e63f66d…`). Como a GRU já estava saturada em L ≥ 64, o
pesquisador mudou o par da etapa 2 para RNN vs RNN+MC e revisou "aprende" para PR‑AUC ≥ 0,99,
antes de qualquer treino da etapa 2 e de qualquer acesso ao Test.

## §5 Etapa 2 (RNN vs RNN+MC)

PR‑AUC de Validation no conjunto do gate: **≥ 0,99999 em todos os runs**, nos três L, nos dois
modelos, exceto a RNN+MC seed 44 em L = 4 096. Essa run terminou `failed` na epoch 28, com
`reason: non_finite`: a norma do gradiente ficou não finita no clipping (importação). Ela não
foi avaliada no Test.

PR‑AUC de Test (todos os 95 046 alvos: 52 772 de bot e 42 274 normais), seeds 42 / 43 / 44:

| L | RNN | RNN+MC | RNN+MC − RNN |
| --- | --- | --- | --- |
| 256 | 0,99931 / 0,99991 / 1,0 | 0,99998 / 0,99998 / 0,99997 | +0,00067 / +0,00007 / −0,00003 |
| 1 024 | 0,999999 / 0,999999 / 0,99973 | 0,99975 / 0,999999 / **0,9114** | −0,00025 / −0,0000001 / −0,0884 |
| 4 096 | 0,99961 / 0,99992 / 0,99990 | 0,9999998 / 1,0 / — | +0,00039 / +0,00008 / — |

- **L\***: RNN = 4 096; RNN+MC = 4 096 (`summary.json` `9abf5327…`).
- **H‑B′**: **falsa** (mesmo L\*, e não "menos epochs em todas as seeds").
- **Evidência positiva pré‑registrada**: nenhuma (em nenhum L a RNN deixa de aprender).
- A RNN+MC seed 44 em L = 1 024 caiu para 0,911 no Test com Validation 1,0. Pelos recortes por
  cenário (importação, descritivo):
  - a queda está toda no cenário 13: PR‑AUC 0,887, ROC‑AUC 0,785, recall 0,59 em 0,5 (14 681 bots
    perdidos), nenhum falso positivo;
  - no cenário 2 a run é perfeita (PR‑AUC 1,0);
  - as outras runs de L = 1 024 têm PR‑AUC ≥ 0,9997 no cenário 13.

  É uma falha de generalização dessa seed para o bot de um cenário de Test, não uma instabilidade
  geral do modelo.

## §6 Custo

Orçamento do teto: 3,7 h de L4 (smoke: 11,1 ms por batch em L = 1, 151,9 ms em L = 4 096). Teto
real: 3,4 h pelos registros (18:23 a 21:49 UTC; a versão prévia dizia cerca de 3,8 h). Etapa 2:
3,4 h (22:35 a 01:56 UTC). O teto rodou no commit `dc0f362` e a etapa 2 no `34fc82e`, os dois
com a árvore limpa, na NVIDIA L4 (importação).

## §7 Limitações e observações

As limitações 1–6 da spec valem. Observações:
- **Saturação**: com rótulo por host e poucos hosts (Validation do gate é um único cenário, com
  10 bots e 4 hosts normais), a separação é perfeita com memória curta.
- **Desenho do gate**: as condições mediram se a evidência de C&C estava longe e ao alcance, mas
  não se ela era a **única** evidência; flows característicos do bot ficam a poucas posições do
  alvo. É a lacuna que a feature 010 (evidência esparsa) ataca.
- A falha da RNN+MC seed 44 em L = 4 096 é `non_finite` na epoch 28, e os registros estão
  importados (importação).

## §8 Comparação qualitativa

| Dataset | O que impede o teste da hipótese |
| --- | --- |
| 2017/2018 (005/006) | o flow isolado já basta (L = 1 ≈ 1,0) |
| Unraveled (008) | a evidência não está no histórico do host (alcance 1,7 %) |
| CTU‑13 (009) | a evidência está no histórico, mas é densa e recente (saturação em L = 64) |
| Probe (007) | evidência plantada, única e distante: o cache estendeu L\* de 256 para 4 096 |

## §9 Conclusão

No CTU‑13, o flow isolado não basta (ROC‑AUC 0,70 em L = 1) e o histórico do host resolve a
tarefa; isto é, **memória ajuda**. Mas **memória longa não**: 64 flows bastam, para GRU e RNN,
com ou sem cache. A hipótese da 007 (o cache estende a distância aprendida) fica **não testável
por saturação** neste dataset. O próximo teste isola a evidência distante (feature 010).
