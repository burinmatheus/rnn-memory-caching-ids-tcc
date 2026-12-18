# Revisão constitucional (gate 5) — feature 018

**Constituição**: 1.2.0. **Estado**: preparada em 2026‑10‑27 pelo agente de código a partir dos
registros selados importados para `results/ctu018/` (`ctu018-export.tar.xz`, sha256
`a3391736…`). Há 73 registros com selo íntegro, 6 protocolos, 18 ponteiros que conferem com o
registro apontado, 105 artefatos de run e 18 `predictions.npy` que conferem com os seus
descritores. **Aceita pelo pesquisador em 2026‑10‑27.**

**Escopo**: a RNN+MC da 010 em duas receitas (`lr3e-4`, `lr1e-4`), em 6 experimentos e 18 runs
`final`, com `freeze`, uma abertura do Test por experimento, a comparação por seed com a RNN selada
da 011 da mesma receita e o resumo. Mais o smoke de orçamento (3 runs `development`, fora dos
resultados). Experimento secundário mecanístico do princípio III.

## Os seis itens

| Item | Veredito | Ressalva |
| --- | --- | --- |
| 1. Split imutável | confirmado | admissão da 009 reutilizada sem mudança (partition `6a320205…`, labels `58ed095d…`), conferida no notebook contra os registros da 009 |
| 2. Preprocessing train-only | confirmado | `Preprocessor` da 009 (`908350c7…`) |
| 3. Sequências causais | confirmado | visão `cc_only` da 010, reconstruída com o mesmo hash (`024b6b88…`) e conferida por `reference` e em cada `train` e `freeze` |
| 4. Configuração reproduzível | confirmado | as 18 runs em `a8afc2d` (`dirty: false`), `code_hash` `9665ad51…`, lock `3bf222ca…` (o da 010 e da 011). Os perfis diferem do `grid010` só em `models` e na taxa, e do `stab011` só no modelo e no cache, conferidos na carga. O resumo refeito localmente é idêntico ao do Colab |
| 5. Métricas obrigatórias | confirmado | Precision, Recall, F1, FPR, matriz, PR‑AUC e ROC‑AUC por run avaliada, no Test e no conjunto do gate de Validation |
| 6. Identificação do ambiente | confirmado | NVIDIA L4, CUDA 13.0, torch `2.13.0+cu130`, commit, `uv.lock` e `code_hash` em cada run |

## Conferências da importação

- **Referências**: a decisão `b5b3852d…` aprovada, a visão `8f4bcbc5…` e o resumo `61f6df15…` da
  010; o resumo `29bf3323…` (arquivo `b4516f48…`) e os seis experimentos da 011. Conferidos antes
  de qualquer treino e de novo em cada `freeze`, `compare` e `summary`. Os Tests da 010 e da 011
  não foram reabertos.
- **Test**: um `access_intent` por experimento, todos depois do `freeze` e com
  `prior_test_access: false`. As 18 runs foram avaliadas.
- **Falhas**: nenhuma nas duas receitas.
- **Resumo**: o record `377f5041…` dá o desfecho **misto**, com as três condições falsas. Os
  números da análise batem com os registros.

## Pontos que pedem o julgamento do pesquisador

1. **O desfecho pré‑registrado é misto.** E(`lr3e-4`, 256) vale (a RNN+MC aprende em 3 de 3, a RNN
   em 0 de 3, e o Test da RNN+MC é maior nas 3 seeds); E(`lr1e-4`, 256) não vale por uma seed (a 43,
   −0,013 no Test, em que a RNN da 011 aprendeu). L\* = 4 096 para os dois modelos nas duas
   receitas.
2. **A frase "a vantagem da 010 vinha da otimização, e não do cache" precisa ser corrigida.** Ela
   continua certa para o alcance (L\*), mas não para L = 256: com a mesma receita, a RNN+MC aprende
   em 6 de 6 seeds e a RNN em 1 de 6, e a RNN+MC fica igual ou acima no Test em 16 dos 18 pares. A
   regra, porém, não dá "melhora". A proposta é a formulação de §7 da análise: o cache não aumenta
   o alcance; em L curto e com a mesma receita ele faz a RNN aprender e acelera o aprendizado, mas
   o efeito não cumpre o critério pré‑registrado nas duas receitas.
3. **Observações feitas depois dos números (§7 da análise)**: o cache acelera o aprendizado com a
   mesma receita (epoch 1 em L ≥ 1 024 com `lr1e-4`), não reduz a oscilação entre epochs, e a
   RNN+MC com `lr1e-4` é a configuração mais estável do desenho 3 (Test entre 0,962 e 1,000). Nada
   disso muda o desfecho.
4. **O desfecho depende de uma seed** (limitação 3). Com 3 seeds e a condição "nas 3 seeds", isso
   era previsto; a análise o declara.
5. **A síntese 007–017 precisa de uma nota sobre a 018**, num arquivo novo (as sínteses anteriores
   não mudam): a linha "a vantagem da 010 vinha da otimização" e o item "a cabeça de leitura (012)"
   em aberto, porque a ablação "RNN com a cabeça do MC e um único segmento" não existe (com um
   segmento, a RNN+MC é a RNN).

## Aceite do pesquisador

- [X] Itens 1–6 aceitos.
- [X] Pontos 1–5 aceitos (2026‑10‑27), com as propostas da revisão:
  1. O desfecho é misto: E(`lr3e-4`, 256) vale, E(`lr1e-4`, 256) não vale por uma seed, e
     L\* = 4 096 para os dois modelos nas duas receitas.
  2. A frase "a vantagem da 010 vinha da otimização, e não do cache" vale só para o alcance. Em
     L = 256 fica a formulação de §7 da análise: o cache não aumenta o alcance; em L curto e com a
     mesma receita ele faz a RNN aprender e acelera o aprendizado, mas o efeito não cumpre o
     critério pré‑registrado nas duas receitas.
  3. As observações de §7 (aceleração, oscilação igual, estabilidade com `lr1e-4`) ficam como
     descrição e não mudam o desfecho.
  4. A dependência de uma seed fica declarada como limitação.
  5. A síntese ganha uma nota sobre a 018 num arquivo novo; as sínteses anteriores não mudam.
