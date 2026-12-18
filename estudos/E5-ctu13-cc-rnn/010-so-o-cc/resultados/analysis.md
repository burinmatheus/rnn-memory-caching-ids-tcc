# Análise da feature 010 — controle de evidência esparsa no CTU‑13

**Status**: T1015. Os registros selados do desenho 3 foram importados em 2026‑10‑15 para
`results/ctu010/design3/` (`ctu010-export.tar.xz`, sha256 `1cb70afd…`). São 95 registros com selo
e 19 ponteiros, todos conferidos, e os números abaixo batem com eles. Nenhuma regra mudou depois
dos números do desenho 3. Os registros do desenho 2 não fazem parte do export: a evidência dele
(`4058f04f…`) está transcrita das saídas do Colab.

## §1 Identidade e desenhos

- Admissão da 009 reutilizada: admission `ac911aa2…`, partition `6a320205…`, labels `58ed095d…`,
  preprocessor `908350c7…`. Alvos: o conjunto do gate da 009. Em Train há 29 563 positivos
  (14 hosts) e 187 807 negativos (13 hosts); em Validation, 100 839 positivos (10 hosts) e 17 709
  negativos (4 hosts). Em Test são 79 612 alvos.
- **Desenho 1 (remover os flows do próprio host)**: parou em `INSUFFICIENT_TARGETS` antes de
  qualquer treino. Sem esses flows, os bots têm mediana de 107 (Train) e 37 (Validation) entradas
  de contexto antes do alvo. Nenhum negativo de Validation passa de 61. A distância esparsa até o
  C&C tem mediana 2 (Train) e 1 (Validation). Registros em `diagnostics/`.
- **Desenho 2 (tokens nos flows do próprio host; contexto real)**: reprovado por vazamento
  (evidence `4058f04f…`, H‑V falsa). Ver §3.
- **Desenho 3 (token em tudo, exceto o C&C; alvo real)**: o gate passou (evidence `346b3baa…`)
  e a grade rodou. Visões: `design3/views/view-cc_only.json` (sha256 `8f4bcbc5…`, record
  `d14a8019…`, view `024b6b88…`, que é o `targets_hash` de todas as runs) e
  `view-cc_only_ablation.json` (sha256 `9c434d66…`, record `b38f88ae…`). Os sha256 dos dois
  arquivos são os que a evidence `346b3baa…` fixa, e as duas visões têm `test_read: false`.

## §2 Distâncias até o C&C (H‑F, H‑G)

Nos desenhos 2 e 3, a distância é a da 009 (posições reais). Train + Validation: 130 402 alvos
positivos, 6 sem C&C anterior no bloco. Mediana 64, quartis 28 / 64 / 142, máximo 9 233. Alcance
em 64 de 0,500; em 256 de 0,825; em 1 024 de 0,909; em 4 096 de 0,984. H‑F e H‑G passam.

## §3 Teto e ablação (RNN, Validation, conjunto do gate)

Linha de base da PR‑AUC: ≈ 0,85 (fração de positivos). Valores por seed 42 / 43 / 44.

| Experimento | Desenho | PR‑AUC | ROC‑AUC | Excesso de ROC sobre L = 1 |
| --- | --- | --- | --- | --- |
| ceiling010-L1 | 2 e 3 (só o alvo) | 0,9397 / 0,9370 / 0,9360 | 0,7399 / 0,7332 / 0,7303 | — |
| ablation010-L64 | 2 | 0,9300 / 0,9185 / 0,9264 | _registro do desenho 2_ | — |
| ablation010-L1024 | 2 | 0,9792 / 0,9732 / 0,9780 | _idem_ | — |
| ablation010-L4096 | 2 | 0,9985 / 0,9980 / 0,9976 | _idem_ | — |
| ablation010-L64 | 3 | — | 0,6776 / 0,6760 / 0,6753 | −0,062 / −0,057 / −0,055 |
| ablation010-L1024 | 3 | — | 0,7366 / 0,7266 / 0,7259 | −0,003 / −0,007 / −0,004 |
| ablation010-L4096 | 3 | — | 0,7366 / 0,7268 / 0,7239 | −0,003 / −0,006 / −0,006 |

Em L = 1 a janela é só o alvo, então o teto é o mesmo nos dois desenhos. No desenho 2, o contexto
real (inclusive os flows `To-Botnet`) e o padrão dos tokens separam bot de normal sem o C&C. No
desenho 3, a ablação só com tokens não passa do alvo sozinho.

## §4 Decisão do gate

O desenho 2 reprovou (H‑V); é só registro. O desenho 3 passou nas quatro condições, e o
pesquisador aprovou (spec, Clarifications 2026‑10‑09). Decision sha256 `b5b3852d…`, fixado nos
perfis `grid010-L{256,1024,4096}`.

## §5 Grade RNN vs RNN+MC (desenho 3)

"Aprende" significa PR‑AUC de Validation no conjunto do gate ≥ 0,99 em ≥ 2 de 3 seeds. Uma seed
que falhou numericamente não aprende. Valores por seed 42 / 43 / 44.

| L | RNN, Validation | RNN+MC, Validation | Aprende (RNN / MC) | RNN, Test | RNN+MC, Test |
| --- | --- | --- | --- | --- | --- |
| 256 | 0,9665 / 0,9845 / 0,9522 | 0,9994 / 0,9980 / 0,9887 | 0 / 2 | 0,574 / 0,823 / 0,551 | 0,974 / 0,898 / 0,775 |
| 1 024 | 0,9826 / 0,9993 / falhou | 0,9944 / 0,9984 / 0,9951 | 1 / 3 | 0,848 / 0,987 / — | 0,670 / 0,949 / 0,785 |
| 4 096 | falhou / 0,99996 / 0,9839 | 0,99987 / 0,99985 / 0,99986 | 1 / 3 | — / 0,997 / 0,618 | 0,997 / 0,984 / 0,997 |

- **L\***: a RNN não aprende em nenhum L (L\* nulo). A RNN+MC aprende nos três L (L\* = 4 096).
- **H‑B′** (L\*_MC > L\*_RNN): **verdadeira** (summary `61f6df15…`).
- **Evidência positiva** (regra da 007): **sim**, em L = 256. Lá a MC aprende em 2 de 3 seeds, a
  RNN em 0 de 3, e a PR‑AUC de Test da MC é maior nas três seeds (diferenças +0,400, +0,074 e
  +0,224).
- **Diferenças pareadas de Test (MC − RNN)**:
  - L = 1 024: −0,178 e −0,038, com a seed 44 sem par;
  - L = 4 096: −0,012 e +0,379, com a seed 42 sem par.
- **Falhas**: duas runs da RNN sem cache falharam, e a MC não falhou nenhuma vez. Nas duas o
  motivo registrado é `non_finite`: a norma do gradiente ficou não finita no clipping.
  - L = 1 024, seed 44: falhou na epoch 29. A melhor PR‑AUC de Validation antes disso foi 0,9906
    (epochs 23 e 24).
  - L = 4 096, seed 42: falhou na epoch 27. A melhor foi 0,9898 (epoch 25), sem chegar a 0,99.
  - Nenhuma das duas foi avaliada no Test (`test-access.jsonl`).

## §6 Leitura

O pré‑registro previa quatro resultados (ablação vaza; teto alto ou C&C perto ou raro; o cache
estende L\*; o cache não estende L\*). O desenho 2 caiu no primeiro. O desenho 3 caiu no terceiro:
**o cache estende L\***.

- Com o C&C real como única pista distante, nas distâncias reais do CTU‑13, a RNN sem cache não
  chega a 0,99 de forma confiável em nenhum L. Ela oscila muito entre epochs e falha numericamente
  em 2 de 9 runs. A RNN+MC chega a 0,99 nos três L e fica estável a partir de L = 1 024.
- A predição registrada se confirmou em parte. A RNN passa de 0,94 já em L = 256. Chegar a 0,99
  exigiu o cache em L = 256, mas não exigiu L longo.
- Isso reproduz o efeito da 007 (o cache estende a distância que o modelo aprende) com evento e
  distâncias reais, numa janela construída.
- **No Test o quadro é misto.** Em L = 256 a MC ganha nas três seeds. Em L = 1 024 perde nas duas
  seeds pareadas. Em L = 4 096 empata numa e ganha muito na outra. A seleção na Validation (10
  hosts bot e 4 hosts normais) não garante o Test.

## §7 Limitações

1. As da 009, inclusive a de poucos hosts: Validation tem 4 hosts normais.
2. A janela é construída e não é a que um detector veria em produção. No desenho 3 só o C&C e o
   alvo têm features reais: é um probe semi‑real, mais perto da 007 que do tráfego.
3. O Test do CTU‑13 já tinha sido lido pela etapa 2 da 009, com outra tarefa (janela completa).
4. H‑V foi emendada antes de qualquer número: o limite absoluto ≤ 0,60 reprovaria por construção.
5. O desenho 2 foi escolhido depois dos diagnósticos do desenho 1 (só distâncias e elegibilidade
   de Train e Validation, nenhuma métrica de modelo).
6. O desenho 3 foi escolhido depois da ablação do desenho 2 (métricas de Validation, nenhum rótulo
   de Test).
7. Pela regra, as duas falhas da RNN contam como "não aprende". Os registros mostram até onde
   cada uma chegou antes de falhar:
   - Em L = 1 024, a seed 44 chegou a 0,9906. Se ela contasse, a RNN aprenderia em 2 de 3 nesse L,
     e o L\*_RNN seria 1 024.
   - Em L = 4 096, a seed 42 parou em 0,9898. Com ela, a RNN ficaria com 1 de 3.
   - Com a melhor epoch de cada falha, o L\* seria 1 024 para a RNN e 4 096 para a MC, e **H‑B′
     continuaria verdadeira**. A versão prévia supunha que o L\* empataria; isso não acontece.
   - A evidência positiva em L = 256 não depende das falhas. Em L = 1 024 ela continuaria falsa,
     porque lá a MC perde no Test.
8. A instabilidade da RNN sem cache entra no resultado. As duas falhas e as quedas grandes entre
   epochs (por exemplo, 0,9993 → 0,8843 na seed 43 em L = 1 024) vêm do mesmo treino, sem
   ajuste por modelo. Parte da vantagem da MC pode ser estabilidade de otimização, e não só
   alcance da memória.
