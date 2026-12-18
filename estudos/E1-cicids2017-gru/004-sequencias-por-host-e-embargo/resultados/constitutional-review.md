# Revisão constitucional (gate 5) — feature 004

**Constituição**: 1.1.0 na época da grade (emenda do princípio I, condições (a)–(d) para linhas de
Test como contexto sem rótulo); esta revisão usa os seis itens do "Fluxo de Desenvolvimento e
Conformidade", item 5. **Estado**: preparada em 2026‑10‑27 pelo agente de código a partir dos
registros versionados das seis grades finais e de `results/cicids-entity/analysis.md`. A tarefa
T345 deixou a revisão pendente desde 2026‑09‑17.

**Escopo**: as grades finais de 300 s (`cicids-embargo-L1`, `cicids-global-embargo-L256`,
`cicids-entity-L256`) e de 60 s (`cicids-embargo-60s-L1`, `cicids-global-embargo-60s-L256`,
`cicids-entity-60s-L256`), GRU e GRU+MC × seeds 42–44; as comparações entre construções; a
análise por família (§13, pós‑hoc). A ablação por origem (`cicids-entity-source-ablation`) é
`development`, só com Validation, e não entra nos resultados de Test.

## Os seis itens

| Item | Veredito | Ressalva |
| --- | --- | --- |
| 1. Split imutável | confirmado | `[train ×5, gap, validation, gap, test, gap]` em 300 s e 60 s; identidades reproduzidas localmente (`results/validation/cicids2017-blocked-embargo-reconstruction.json` e `-60s-reconstruction.json`) |
| 2. Preprocessing train-only | confirmado | ajustado só no Train; as linhas de Test entram só como contexto sem rótulo (emenda 1.1.0), com `context/labels.npy` em −1, e a independência dos rótulos é provada por teste (`test_label_independence.py`) |
| 3. Sequências causais | confirmado com ressalva | janelas causais por host de destino dentro de cada arquivo, ou globais; o embargo isola alvos, não contexto (limitação 1 da análise); condição (d) medida: 1,9% (300 s) e 3,4% (60 s) do contexto de alvos de Train por destino vem de Test |
| 4. Configuração reproduzível | confirmado com ressalva | `code_hash` `4ce99a99…` e lock `3bf222ca…` em todas as runs; commits `94d275c` e `44c1822` (este só mudou o notebook). As 18 runs da grade de 60 s têm `dirty: true` (arquivo fora do commit no checkout do Colab), com o mesmo `code_hash`. A run `cicids-entity-L256-mc-42` foi interrompida e retomada como `-mc-42-r1`, com a linhagem registrada |
| 5. Métricas obrigatórias | confirmado | Precision, Recall, F1, FPR, matriz, PR‑AUC, ROC‑AUC e recall por família em cada relatório; `scientifically_valid = true` nas 36 avaliações |
| 6. Identificação do ambiente | confirmado com correção | ver o ponto 1 abaixo |

## Princípio I (Test indisponível)

- Cada experimento tem um `access_intent`, com `prior_test_access: false` e 6 saídas, depois do
  `freeze`.
- Leituras posteriores, todas registradas como `inspection_access` antes da leitura e sem mudar
  checkpoint, limiar ou seleção:
  - `compare-constructions` e `sequence-report`: uma vez em cada experimento global e por host;
  - a análise por família (§13, pós‑hoc): uma vez em cada um, e duas em `cicids-entity-L256`
    (a primeira execução do script falhou numa checagem de identidade depois de registrar o
    acesso).
- **Exposição anterior ao desenho**: os agregados de Test da 003 eram conhecidos ao desenhar a
  004, e 91,9% dos alvos de Test da 004 eram Train na 003 (limitação 3 da análise). A 004 é um
  experimento novo, com preparação própria, e não reutiliza nenhum modelo da 003.

## Pontos que pedem o julgamento do pesquisador

1. **GPU registrada errada na análise.** A análise diz "Colab T4" para as grades e rotula a
   tabela de custo (§6) como Tesla T4. Os registros mostram:
   - treino: `cicids-embargo-L1`, `cicids-global-embargo-L256` e 2 runs de `cicids-entity-L256`
     (gru‑42 e a interrompida mc‑42) na Tesla T4; as outras 5 runs de `cicids-entity-L256` e a
     grade de 60 s na NVIDIA L4;
   - avaliação e benchmark de custo: **todas na NVIDIA L4**.

   A proposta é corrigir com uma errata datada na análise, sem mudar nenhum número. O custo
   continua comparável dentro de cada experimento, porque GRU e MC foram medidos na mesma L4.
   A troca de GPU no meio do treino de `cicids-entity-L256` fica declarada; nenhum resultado
   bit a bit é prometido entre dispositivos.
2. **Árvore com alterações na grade de 60 s** (item 4): aceitar e declarar, com o mesmo
   `code_hash`.
3. **Ganho por host lido como atalho de identidade** (MR‑305): a ablação por origem reproduz o
   nível por destino em Validation; a proposta é manter a leitura da análise (composição do
   contexto, não memória de longo alcance).
4. **Análise por família pós‑hoc** (§13): é secundária e não muda a conclusão; o ganho do MC em
   bot e web_attack é artefato de limiar.
5. **Resultado do MC**: nulo em todos os desenhos, com três seeds e sem teste de significância.

## Aceite do pesquisador

- [X] Itens 1–6 aceitos, com a correção do ponto 1.
- [X] Pontos 1–5 aceitos (2026‑10‑27) com as propostas desta revisão, por delegação do
  pesquisador ("resolva as pendências"):
  1. A errata da GPU entra na análise; nenhum número muda.
  2. As runs com `dirty: true` da grade de 60 s ficam aceitas e declaradas.
  3. O ganho por host é lido como composição do contexto.
  4. A análise por família fica como secundária.
  5. O MC é nulo na 004.
