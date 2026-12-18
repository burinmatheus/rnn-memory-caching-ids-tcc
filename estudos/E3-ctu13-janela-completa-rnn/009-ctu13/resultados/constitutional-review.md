# Revisão constitucional (gate 5) — feature 009

**Constituição**: 1.2.0 na época da grade. **Estado**: preparada em 2026‑10‑09 pelo agente de
código a partir das saídas do Colab e da spec, e **reconferida em 2026‑10‑27 contra os registros
selados** importados para `results/ctu009/` (`ctu009-export.tar.xz`, sha256 `94932651…`; T945).
Na conferência, 104 registros estão com selo íntegro, assim como 1 decisão e 3 protocolos; os 20
ponteiros, os 190 artefatos de run e os 17 `predictions.npy` conferem. **Aceita pelo pesquisador
em 2026‑10‑27.**

**Escopo**:
- admissão, partição, rótulos, alvos e distâncias;
- teto com a GRU (5 L × 3 seeds, sem acesso ao Test) e gate;
- etapa 2: RNN e RNN+MC em L = 256, 1 024 e 4 096, com 18 runs e três aberturas do Test, uma por
  experimento;
- resumo.

## Os seis itens

| Item | Veredito | Ressalva |
| --- | --- | --- |
| 1. Split imutável | confirmado | partição por cenário selada antes dos rótulos (`6a320205…`), refeita igual após a revisão do mapa de rótulos |
| 2. Preprocessing train-only | confirmado | vocabulário e `Preprocessor` só nos cenários de Train (`908350c7…`) |
| 3. Sequências causais | confirmado | janelas por `(cenário, endereço)`, sem atravessar cenários |
| 4. Configuração reproduzível | confirmado com ressalva | o runtime foi atualizado por bundles incrementais, todos commits limpos (`dirty: false`) e verificados por sha256; o teto rodou em `dc0f362` (`code_hash` `d17ca27e…`) e a etapa 2 em `34fc82e` (`013e06dc…`) |
| 5. Métricas obrigatórias | confirmado | Precision, Recall, F1, FPR, matriz, PR‑AUC e ROC‑AUC por run, por cenário e no conjunto do gate, conferidos nos registros |
| 6. Identificação do ambiente | confirmado | NVIDIA L4, commit, `uv.lock` e `code_hash` em cada run |

## Princípio I (Test indisponível)

- Os experimentos de teto nunca abriram o Test: estado `draft`, sem `test-access.jsonl`.
- Cada experimento da etapa 2 tem um `access_intent`, depois do `freeze`, com 6 saídas (5 em
  L = 4 096, onde a run com falha numérica não foi avaliada).

## Pontos que pedem o julgamento do pesquisador

1. **Mapa de rótulos revisto depois do selo** (três prefixos de fundo como contexto). Ele foi lido
   só nos cenários de desenvolvimento e é neutro para positivos, evidência e negativos.
2. **Par da etapa 2 trocado e critério revisto.** O par passou da GRU para a RNN, e "aprende"
   passou de > 0,9 para ≥ 0,99. As duas mudanças vieram depois do teto e antes de qualquer treino
   da etapa 2 e de qualquer acesso ao Test.
3. **RNN+MC seed 44 em L = 4 096 `failed`**: `reason: non_finite` na epoch 28, conferido no
   registro. O experimento ficou com 5 de 6 runs avaliados; a falha conta como "não aprende".
4. **Exposição parcial** pela tabela publicada (limitação 6).
5. **Conferência da importação.** Os números da análise prévia batem com os registros. Foram
   corrigidos o tempo real do teto (3,4 h, não 3,8 h) e a identificação do hash da decisão (o
   `e93888e4…` citado é o sha256 do arquivo). A queda da RNN+MC seed 44 em L = 1 024 (0,911 no
   Test) fica explicada pelos recortes por cenário: ela está toda no cenário 13.

## Aceite do pesquisador

- [X] Itens 1–6 aceitos.
- [X] Pontos 1–5 aceitos (2026‑10‑27), por delegação do pesquisador ("resolva as pendências"):
  1. O mapa de rótulos revisto fica aceito.
  2. A troca do par e o critério revisto ficam aceitos, decididos antes da etapa 2.
  3. A falha numérica conta como "não aprende".
  4. A exposição parcial fica declarada.
  5. A análise deixa de ser prévia.
- [X] Importação dos registros (T945) feita e números da análise conferidos.

Sob a constituição 1.3.0, a RNN da 009 responde à pergunta central, ao lado da GRU.
