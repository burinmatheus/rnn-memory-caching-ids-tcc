# Análise da feature 017 — sonda do estado final da GRU e da GRU+MC

**Status**: pré‑registro (T1710), escrito em 2026‑10‑23 antes de qualquer número da 017. Os
números entraram em 2026‑10‑24 (T1713), a partir de `probe017-export.tar.xz` (sha256
`900f74c4…`), sem mudar nenhuma regra. O que não estava pré‑registrado está marcado como
descritivo.

## §1 Identidade

- **Modelos**: os 24 checkpoints `best_ref` das runs
  `probe013-L{1024,4096}-{gru,gru_mc}-{42..47}`, conferidos pelo sha256 do `run.json` selado. O
  resumo da 013 é `b6aacb49…`.
  - A GRU seed 42 em L = 4 096 falhou na epoch 58 e entra com o `best_ref` da epoch 50.
  - A GRU seed 45 em L = 4 096 não aprendeu e entra marcada.
- **Probe**: o da 007 em L = 1 024 (`dd65096b…`) e 4 096 (`8045dfa0…`), pelo commit `85d4300`,
  conferido pelas identidades instaladas em `results/probe013/`.
- **Estados**: a saída da GRU na última posição (estado final) e na posição 63 (fim do segmento 0).
- **Sonda**: regressão logística (C = 1, lbfgs, até 2 000 iterações, tol 1e‑6) sobre os estados
  padronizados pela média e pelo desvio do Train, ajustada em todas as janelas do Train e medida em
  PR‑AUC em todas as da Validation. O Test não é lido.
- **Commit e GPU**: as 24 sondas rodaram no commit `7296a0f`, árvore limpa, numa NVIDIA L4 (lock
  `3bf222ca…`), em 2026‑10‑23, das 22:37 às 23:18 UTC. A preparação restaurada é idêntica à da 005.
- **Reprodução**: nas 24 runs, a PR‑AUC de Validation do próprio modelo é igual à registrada na
  epoch selecionada da 013, com diferença 0.
- **Sondas**: as 48 convergiram, entre 30 e 1 228 iterações.
- **Resumo**: o selado no Colab é `2495dff2…`. Recalculado localmente a partir dos registros, dá o
  mesmo conteúdo.

## §2 Referência (013 e 016)

- **013**: a GRU aprende em 6 de 6 seeds em L = 1 024 e em 4 de 6 em L = 4 096. A GRU+MC aprende
  em 6 de 6 nos dois.
- **016**: na inferência, a GRU+MC usa os estados antigos do cache. Quando os dois caminhos
  discordam, o cache vence o estado final em 49% a 99% dos pares.

## §3 PR‑AUC da sonda do estado final

Por L e seed: a PR‑AUC da sonda na GRU e na GRU+MC, Δ = GRU − GRU+MC com o IC 95% (bootstrap pareado
sobre os pares, 2 000 reamostragens, seed 17017) e se a seed conta para H‑SUB ou H‑INV.

| L | Seed | GRU | GRU+MC | Δ [IC 95%] | Conta |
| --- | --- | --- | --- | --- | --- |
| 1 024 | 42 | 0,9997 | 0,9998 | −0,0001 [−0,0006; 0,0004] | — |
| 1 024 | 43 | 0,9998 | 0,9999 | −0,0002 [−0,0005; 0,0000] | — |
| 1 024 | 44 | 0,9990 | 0,9999 | −0,0009 [−0,0025; −0,0000] | — |
| 1 024 | 45 | 0,9981 | 0,9999 | −0,0018 [−0,0048; −0,0000] | — |
| 1 024 | 46 | 0,9994 | 0,9991 | 0,0003 [−0,0006; 0,0014] | — |
| 1 024 | 47 | 0,9997 | 0,9994 | 0,0003 [−0,0002; 0,0007] | — |
| 4 096 | 42 | 0,9999 | 0,9999 | −0,0001 [−0,0003; 0,0001] | — |
| 4 096 | 43 | 0,9995 | 0,9995 | −0,0000 [−0,0005; 0,0004] | — |
| 4 096 | 44 | 0,9998 | 0,9998 | 0,0000 [−0,0001; 0,0003] | — |
| 4 096 | 45 | 0,5017¹ | 0,9999 | −0,4982 [−0,4993; −0,4965] | H‑INV |
| 4 096 | 46 | 0,9997 | 0,9994 | 0,0003 [−0,0002; 0,0008] | — |
| 4 096 | 47 | 0,9996 | 0,9994 | 0,0002 [−0,0003; 0,0005] | — |

¹ A GRU seed 45 em L = 4 096 não aprendeu na 013 (PR‑AUC do modelo 0,502). A GRU seed 42 em
L = 4 096 entra pelo `best_ref` da epoch 50, de antes da falha numérica, e o modelo tem PR‑AUC
1,0000.

Fora a seed 45, |Δ| < 0,002 em todas as seeds, muito abaixo do limiar de 0,01.

## §4 Resultado (regra pré‑registrada)

| Resultado | Condição (por L) | Leitura |
| --- | --- | --- |
| H‑SUB | Δ ≥ 0,01 e limite inferior > 0 em ≥ 4 de 6 seeds | o cache substitui a memória do estado |
| H‑INV | Δ ≤ −0,01 e limite superior < 0 em ≥ 4 de 6 seeds | o estado final da GRU+MC carrega mais o gatilho |
| H‑EQ | qualquer outro caso | o estado final carrega o gatilho como o da GRU; o cache é um caminho redundante |

Uma seed com uma run que não reproduziu a sua PR‑AUC não conta para nenhum lado.

**Resultado**: L = 1 024: **H‑EQ** (0 seeds para H‑SUB, 0 para H‑INV). L = 4 096: **H‑EQ** (0 para
H‑SUB, 1 para H‑INV, a da GRU que não aprendeu).

## §5 Medidas secundárias (só reportadas)

A sonda do segmento 0 nos dois modelos, com o mesmo Δ e IC; a PR‑AUC de Validation de cada modelo;
as iterações e a convergência de cada sonda.

- **Segmento 0**: a sonda chega a 0,998 ou mais nos dois modelos, em todas as runs que aprenderam.
  O Δ do segmento 0 fica abaixo de 0,002 em valor absoluto, fora a seed 45 em L = 4 096 (−0,214).
- **GRU seed 45 em L = 4 096** (descritivo): a sonda lê o gatilho no fim do segmento 0 (0,786), mas
  não no estado final (0,502). Na GRU que não aprendeu, a evidência entra no estado e se perde ao
  longo dos 4 096 passos.
- **Convergência**: as 48 sondas convergiram.

## §6 Leitura

**H‑EQ nos dois L: o cache não substitui a memória do estado.**
- O estado final da GRU+MC carrega o gatilho tanto quanto o da GRU: uma sonda linear o lê com
  PR‑AUC de 0,999 ou mais nos dois modelos, em L = 1 024 e 4 096.
- Junto com a 016, o quadro fica assim:
  - a GRU+MC guarda o gatilho no estado final, como a GRU;
  - mesmo assim, quando estado final e cache discordam, ela tende a seguir o cache (016);
  - o cache é, portanto, um segundo caminho redundante: a cabeça da GRU+MC aprendeu a lê‑lo, mas
    ele não carrega informação que o estado final não tenha.
- Isso é coerente com a 013: usar o cache não amplia o alcance, porque a informação que ele leva já
  está no estado.
- A explicação "o cache substitui o estado" para o uso sem ganho de alcance não se sustenta. A
  leitura que resta é que o cache muda por onde a cabeça lê a evidência, não quanta evidência o
  modelo guarda.

Ressalva: com as duas sondas no teto, a 017 não detecta uma substituição parcial pequena, abaixo
de 0,01 de PR‑AUC. O pré‑registro previa esse caso (Edge Cases), e o resultado se lê como "o estado
final carrega o gatilho nos dois".

O que cada resultado implicaria (pré‑registrado):
- **H‑SUB**: o treino com o cache deixa o estado final carregar menos o gatilho. Isso explica por
  que a GRU+MC usa o cache (016) sem aprender mais longe que a GRU (013): o cache troca o caminho da
  memória, sem somar capacidade.
- **H‑EQ**: o estado final da GRU+MC carrega o gatilho como o da GRU. O cache é um segundo caminho
  redundante, e a falta de ganho de alcance fica sem essa explicação.
- **H‑INV**: o estado final da GRU+MC carrega mais o gatilho. O cache não substitui e talvez ajude
  o estado a guardá‑lo.

## §7 Limitações

1. As da 007, 013 e 016.
2. Uma sonda linear mede informação linearmente acessível, não toda a informação do estado.
3. O Train e a Validation são os mesmos do treino e da seleção da 013.
4. Os dois modelos têm cabeças diferentes, mas a sonda é a mesma, e por isso não depende delas.
5. O desenho foi escolhido depois da 016.
6. As sondas estão no teto: diferenças menores que cerca de 0,002 não são resolvidas.
