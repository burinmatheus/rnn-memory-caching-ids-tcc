# Revisão constitucional (gate 5) — feature 003

**Constituição**: 1.1.0 na época da grade; esta revisão usa os seis itens do "Fluxo de
Desenvolvimento e Conformidade", item 5 (iguais na 1.2.0). **Estado**: preparada em 2026‑10‑27
pelo agente de código a partir dos registros versionados em `results/cicids-reference-L1`,
`-L16`, `-L256` e de `results/cicids-reference/analysis.md`. A tarefa T229 deixou a revisão
pendente desde 2026‑09‑15.

**Escopo**: os três experimentos finais do protocolo de referência (`cicids-reference-L1`, `-L16`
e `-L256`), GRU e GRU+MC × seeds 42–44, cada um com `freeze`, uma avaliação de Test e a
comparação; a inspeção do gate (§4.3) e o probe sintético de cópia (`results/probe-copy/`,
desenvolvimento) ficam fora dos resultados.

## Os seis itens

| Item | Veredito | Ressalva |
| --- | --- | --- |
| 1. Split imutável | confirmado | `blocked_temporal_segments_v1` (300 s, `[train ×5, validation, test]`); identidade reproduzida localmente e no Colab (`results/validation/cicids2017-blocked-reconstruction.json`) |
| 2. Preprocessing train-only | confirmado | ajustado só no Train pelo `prepare`; o mesmo `preprocessing_hash` conferido no Colab |
| 3. Sequências causais | confirmado com ressalva | janelas causais dentro de cada bloco; a causalidade vale na resolução do minuto (ADR‑006): 65% das janelas de Train em L = 256 ficam num único minuto |
| 4. Configuração reproduzível | confirmado com ressalva | `code_hash` `3d61b1f3…` em L = 1 e L = 16 (commits `f49af36`, `1a0d83e`, `8e99586`) e `c6114ea7…` em L = 256 (`6047265`, só a persistência de registros mudou), lock `3bf222ca…`. 12 das 13 runs de L = 1 e L = 16, rodadas no MacBook, têm `dirty: true` (arquivos fora do commit na árvore local), com o mesmo `code_hash`; L = 256 tem `dirty: false` |
| 5. Métricas obrigatórias | confirmado | Precision, Recall, F1, FPR, matriz, PR‑AUC, ROC‑AUC e recall por família em cada relatório de Test |
| 6. Identificação do ambiente | confirmado | L = 1 e L = 16 em CPU (MacBook); L = 256 treinado e avaliado na Tesla T4 do Colab |

## Princípio I (Test indisponível)

- Um `access_intent` por experimento, com `prior_test_access: false` e 6 saídas, todos depois do
  `freeze`. Nenhuma leitura extra do Test.
- A run `final-gru-42` de L = 16 falhou ao criar o diretório de checkpoints (colisão de id) e
  ficou registrada como `failed`; o `freeze` considerou só as runs `selected`.

## Pontos que pedem o julgamento do pesquisador

1. **Árvore local com alterações** (item 4): as runs de L = 1 e L = 16 foram treinadas com
   `dirty: true`. O `code_hash`, que cobre o código científico, é o mesmo nas runs limpas e nas
   sujas, então o código treinado é o mesmo; a proposta é aceitar e declarar.
2. **A adjacência entre partições** (MR‑202): o contexto longo melhora a Validation e piora o Test
   (GRU256 − GRU1 = −0,034). A análise lê isso como sobreajuste às vizinhanças temporais, e a 004
   foi desenhada para corrigir com o embargo. A proposta é apresentar a 003 como o resultado sem
   embargo e a lição de método, não como estimativa final do efeito do contexto.
3. **PortScan ausente do Test**: o recall dessa família fica indisponível nesta grade.
4. **Resultado do MC**: nulo (MC256 − GRU256 = +0,005 ± 0,013 em PR‑AUC), com três seeds e sem
   teste de significância; a menor dispersão do MC entre seeds é descrição, não inferência.

## Aceite do pesquisador

- [X] Itens 1–6 aceitos.
- [X] Pontos 1–4 aceitos (2026‑10‑27) com as propostas desta revisão, por delegação do
  pesquisador ("resolva as pendências"):
  1. As runs com `dirty: true` ficam aceitas e declaradas, com o mesmo `code_hash`.
  2. A 003 entra no relatório como o resultado sem embargo e a lição de método.
  3. A ausência do PortScan no Test fica declarada.
  4. O MC é nulo na 003.
