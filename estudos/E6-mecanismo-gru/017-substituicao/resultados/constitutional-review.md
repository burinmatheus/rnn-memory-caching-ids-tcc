# Revisão constitucional (gate 5) — feature 017

**Constituição**: 1.2.0. **Estado**: preparada em 2026‑10‑24 pelo agente de código a partir dos
registros selados importados para `results/probe017/` (`probe017-export.tar.xz`, sha256
`900f74c4…`). Os 24 registros de sonda e o resumo estão com o selo íntegro, e os 24 `scores.npy`
conferem com os hashes selados. **Aceita pelo pesquisador em 2026‑10‑24.**

**Escopo**: os 24 checkpoints selados da 013 (GRU e GRU+MC, L = 1 024 e 4 096, seeds 42–47). Uma
sonda logística sobre o estado final e outra sobre o fim do segmento 0, ajustadas no Train do probe
e medidas na Validation. Nenhum modelo foi treinado, e o Test não foi lido.

## Os seis itens

| Item | Veredito | Ressalva |
| --- | --- | --- |
| 1. Split imutável | confirmado | a preparação da 005, restaurada idêntica (`9385b74d…`); o Train ajusta e a Validation mede |
| 2. Preprocessing train-only | confirmado | o da 007; a padronização da sonda usa só o Train |
| 3. Sequências causais | confirmado | o probe da 007 pelo commit `85d4300`, conferido array a array pelas identidades instaladas na 013 |
| 4. Configuração reproduzível | confirmado | commit `7296a0f`, árvore limpa, L4, lock `3bf222ca…`. As 24 runs reproduzem a PR‑AUC registrada com diferença 0, e as sondas são determinísticas |
| 5. Métricas obrigatórias | confirmado | PR‑AUC e ROC‑AUC; o bootstrap pareado é o pré‑registrado |
| 6. Identificação do ambiente | confirmado | NVIDIA L4 em todas as runs |

## Conferências

- **Referência**: os pins da 007, o resumo da 013 e as identidades do probe conferiram, e as 24 runs
  foram listadas.
- **Sondas**: as 48 convergiram, entre 30 e 1 228 iterações.
- **Resumo** `2495dff2…`: H‑EQ nos dois L. Recalculado localmente a partir dos registros, dá o mesmo
  conteúdo.

## Pontos que pedem o julgamento do pesquisador

1. **O resultado pré‑registrado é H‑EQ em L = 1 024 e 4 096.** Fora a GRU seed 45 em L = 4 096,
   |Δ| < 0,002 em todas as seeds. Nenhuma seed conta para H‑SUB.
2. **O cache não substitui a memória do estado.** O estado final da GRU+MC carrega o gatilho tanto
   quanto o da GRU, e uma sonda linear o lê com PR‑AUC ≥ 0,999 nos dois. Junto com a 016, o cache é
   um segundo caminho redundante: a cabeça da GRU+MC o lê, mas ele não leva informação que o estado
   final não tenha.
3. **As sondas estão no teto.** Uma substituição parcial menor que cerca de 0,002 de PR‑AUC não é
   resolvida. O pré‑registro previa o caso, e a leitura é "o estado final carrega o gatilho nos
   dois".
4. **A GRU seed 45 em L = 4 096**, que não aprendeu na 013, conta para H‑INV (Δ = −0,498) e não
   muda o resultado. A sonda lê o gatilho no segmento 0 (0,786), mas não no estado final (0,502): a
   evidência se perde ao longo da janela.
5. **A síntese**: a pergunta "o cache substitui ou acrescenta?", deixada em aberto na síntese
   007–016, fica respondida por "nem um nem outro: ele duplica o caminho". A atualização entraria
   num arquivo novo.

## Aceite do pesquisador

- [X] Itens 1–6 aceitos.
- [X] Pontos 1–5 aceitos (2026‑10‑24), sem ressalva:
  1. O resultado é H‑EQ em L = 1 024 e 4 096.
  2. O cache não substitui a memória do estado. Com a 016, ele é um segundo caminho redundante, que
     a cabeça da GRU+MC lê.
  3. As sondas no teto não resolvem uma substituição parcial menor que cerca de 0,002; a leitura é
     "o estado final carrega o gatilho nos dois".
  4. A GRU seed 45 em L = 4 096, que não aprendeu, conta para H‑INV e não muda o resultado.
  5. A síntese passa a dizer que o cache nem substitui nem acrescenta: ele duplica o caminho. A
     atualização fica num arquivo novo.
