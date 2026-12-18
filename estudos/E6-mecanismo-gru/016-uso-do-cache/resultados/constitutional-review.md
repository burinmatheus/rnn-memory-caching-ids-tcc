# Revisão constitucional (gate 5) — feature 016

**Constituição**: 1.2.0. **Estado**: preparada em 2026‑10‑23 pelo agente de código a partir dos
registros selados importados para `results/probe016/` (`probe016-export.tar.xz`, sha256
`c132f514…`). Os 12 registros de intervenção e o resumo estão com o selo íntegro, e os 12
`logits.npy` conferem com os hashes selados. **Aceita pelo pesquisador em 2026‑10‑23.**

**Escopo**: os 12 checkpoints selados da GRU+MC da 013 (L = 1 024 e 4 096, seeds 42–47), pontuados
na Validation do probe da 007 em três condições: original, troca do estado final e troca do cache
antigo. Nenhum treino e nenhuma leitura do Test.

## Os seis itens

| Item | Veredito | Ressalva |
| --- | --- | --- |
| 1. Split imutável | confirmado | a preparação da 005, restaurada idêntica (`9385b74d…`); só Validation |
| 2. Preprocessing train-only | confirmado | o da 007, sem mudança |
| 3. Sequências causais | confirmado | o probe da 007 gerado pelo commit `85d4300` e conferido array a array pelas identidades instaladas na 013 |
| 4. Configuração reproduzível | confirmado | commit `47d3af0`, árvore limpa, L4, lock `3bf222ca…`. As 12 runs reproduzem a PR‑AUC registrada da 013 com diferença 0 |
| 5. Métricas obrigatórias | confirmado | PR‑AUC e ROC‑AUC pelo cálculo do projeto; o bootstrap pareado é o pré‑registrado |
| 6. Identificação do ambiente | confirmado | NVIDIA L4 em todas as pontuações |

## Conferências

- **Referência**: os pins da 007, o resumo da 013 (`b6aacb49…`) e as identidades do probe em L =
  1 024 e 4 096 conferiram (`reference`, `status: verified`).
- **Construção**: `swap_all` reproduz exatamente os logits da janela par, com diferença máxima 0.
- **Resumo** `d4ac55bc…`: classe A em 12 de 12 runs. Recalculado localmente a partir dos
  registros, dá o mesmo conteúdo.
- **Execução**: a primeira tentativa de L = 4 096 falhou por um defeito do notebook, uma variável
  de laço que sobrescrevia a função `run`. A célula foi corrigida no Colab, e o notebook do
  repositório tem a correção e um teste. Os registros de L = 1 024 foram só reconferidos, sem
  mudança.

## Pontos que pedem o julgamento do pesquisador

1. **O resultado pré‑registrado é A em 12 de 12 runs**, e todos os Δ estão muito acima de 0,01:
   - Δ_F vai de 0,08 a 0,50;
   - Δ_C vai de 0,48 a 0,68.
2. **A predição registrada (R, cache redundante) é falsa.** Na inferência, a GRU+MC usa os
   estados antigos do cache. Quando só o cache tem o gatilho, o modelo pontua essa janela acima da
   que tem o gatilho só no estado final em 49% a 99% dos pares, e em 10 das 12 runs o cache vence
   na maioria. É o primeiro resultado da linha com dependência funcional da memória.
3. **Defeito do desenho, visto depois dos números.** As duas intervenções produzem os mesmos dois
   híbridos por par, com os rótulos trocados: o logit de `swap_cache` é exatamente o de `swap_final`
   na janela par.
   - Por isso a classe Q é impossível, e as classes R, A e C medem qual caminho vence no conflito,
     não dois testes independentes.
   - A rejeição da R continua válida.
   - Proposta: registrar como limitação 6 e usar a fração "cache vence" como medida descritiva
     principal, sem mudar a classificação pré‑registrada.
4. **Os híbridos estão fora da distribuição de treino.** Eles mostram que o cache pesa na decisão
   quando discorda do estado final, não que ele recupera a evidência sozinho.
5. **A 016 não contradiz a 013 nem a 015.** O cache é usado, mas usá‑lo não amplia o alcance, já
   que a GRU sem cache chega ao mesmo L\* (013), nem ajuda a selecionar entre distratores (015).
   Ela mostra como a GRU+MC resolve o probe, não que o cache seja necessário.
6. **Candidato à 017**: comparar com a GRU da 013. A pergunta é se o estado final da GRU+MC carrega
   menos o gatilho que o de uma GRU sem cache, o que indicaria que o cache substitui a memória do
   estado em vez de acrescentar.

## Aceite do pesquisador

- [X] Itens 1–6 aceitos.
- [X] Pontos 1–6 aceitos (2026‑10‑23), com a proposta do ponto 3:
  1. O resultado pré‑registrado é a classe A em 12 de 12 runs.
  2. A predição registrada (R, cache redundante) é falsa: na inferência, a GRU+MC usa os estados
     antigos do cache.
  3. As duas intervenções são os mesmos híbridos com os rótulos trocados. Isso fica como a
     limitação 6 da análise; a fração "cache vence" é a medida descritiva principal, e a
     classificação pré‑registrada não muda.
  4. Os híbridos estão fora da distribuição de treino. Eles mostram que o cache pesa na decisão,
     não que ele recupera a evidência sozinho.
  5. A 016 não contradiz a 013 nem a 015: o cache é usado, mas não amplia o alcance nem ajuda a
     selecionar.
  6. A comparação com a GRU da 013 fica como candidata à 017.
