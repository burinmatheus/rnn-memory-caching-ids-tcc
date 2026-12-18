# Análise da feature 016 — intervenção causal no cache da GRU+MC

**Status**: pré‑registro (T1610), escrito em 2026‑10‑22 antes de qualquer número da 016. Os
números entraram em 2026‑10‑23 (T1613), a partir de `probe016-export.tar.xz` (sha256
`c132f514…`), sem mudar nenhuma regra. O que não estava pré‑registrado está marcado como
descritivo ou como achado depois dos números.

## §1 Identidade

- **Modelos**: os 12 checkpoints `best_ref` das runs `probe013-L{1024,4096}-gru_mc-{42..47}`,
  conferidos pelo sha256 do `run.json` selado da 013. O resumo da 013 é `b6aacb49…`.
- **Probe**: o probe exato da 007 em L = 1 024 (`dd65096b…`) e 4 096 (`8045dfa0…`), gerado pelo
  `build-probe` do commit `85d4300` e conferido array a array pelas identidades instaladas em
  `results/probe013/`. A preparação é `a8a81832…`.
- **Condições** (spec, Clarifications 2026‑10‑22):
  - `original`;
  - `swap_final`: o estado final vem da janela par, e o cache antigo é o da janela;
  - `swap_cache`: o cache antigo vem do par, e o estado final é o da janela.
- **Partição**: só Validation, 4 096 pares por L. O Test não é lido.
- **Commit e GPU**: as 12 pontuações rodaram no commit `47d3af0`, árvore limpa, numa NVIDIA L4
  (lock `3bf222ca…`), em 2026‑10‑23, das 03:35 às 03:48 UTC. A preparação restaurada é idêntica à
  da 005.
- **Reprodução (FR‑1606)**: nas 12 runs, a PR‑AUC da condição original é igual à registrada na
  epoch selecionada da 013, com diferença 0.
- **Conferência `swap_all`**: trocar todos os estados reproduz exatamente os logits da janela par,
  com diferença máxima 0.
- **Resumo**: o selado no Colab é `d4ac55bc…`. Recalculado localmente a partir dos registros, dá o
  mesmo conteúdo.
- **Execução**: a pontuação de L = 4 096 falhou na primeira tentativa por um defeito do notebook. Um
  laço usava `run` como nome de variável e sobrescrevia a função `run`. A célula foi corrigida no
  Colab e rodada de novo; os registros de L = 1 024, já selados, só foram reconferidos. A correção
  está no notebook do repositório, com um teste.

## §2 Referência (013)

As 12 runs da GRU+MC aprenderam (≥ 0,9 de PR‑AUC de Validation): 6 de 6 em L = 1 024 (epoch
mediana 14,5) e 6 de 6 em L = 4 096 (epoch mediana 22). O gate da 007 ficou perto do uniforme.

## §3 PR‑AUC de Validation por condição

Por L e seed: `original`, `swap_final`, `swap_cache`, Δ_F e Δ_C com o IC 95% (bootstrap pareado
sobre os pares, 2 000 reamostragens, seed 16016) e a classe.

| L | Seed | Original | `swap_final` | `swap_cache` | Δ_F [IC 95%] | Δ_C [IC 95%] | Classe |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 024 | 42 | 0,9999 | 0,925 | 0,320 | 0,075 [0,070; 0,080] | 0,679 [0,678; 0,681] | A |
| 1 024 | 43 | 1,0000 | 0,538 | 0,473 | 0,462 [0,455; 0,468] | 0,527 [0,520; 0,535] | A |
| 1 024 | 44 | 0,9999 | 0,547 | 0,461 | 0,453 [0,447; 0,459] | 0,539 [0,535; 0,543] | A |
| 1 024 | 45 | 0,9999 | 0,559 | 0,453 | 0,441 [0,435; 0,447] | 0,547 [0,543; 0,551] | A |
| 1 024 | 46 | 0,9998 | 0,723 | 0,359 | 0,276 [0,266; 0,286] | 0,640 [0,636; 0,644] | A |
| 1 024 | 47 | 0,9999 | 0,682 | 0,428 | 0,318 [0,308; 0,329] | 0,572 [0,565; 0,578] | A |
| 4 096 | 42 | 1,0000 | 0,797 | 0,351 | 0,203 [0,193; 0,213] | 0,649 [0,646; 0,651] | A |
| 4 096 | 43 | 0,9999 | 0,669 | 0,389 | 0,331 [0,325; 0,336] | 0,611 [0,608; 0,614] | A |
| 4 096 | 44 | 0,9999 | 0,886 | 0,333 | 0,114 [0,109; 0,119] | 0,667 [0,665; 0,668] | A |
| 4 096 | 45 | 0,9999 | 0,837 | 0,326 | 0,163 [0,153; 0,173] | 0,674 [0,672; 0,676] | A |
| 4 096 | 46 | 0,9998 | 0,499 | 0,521 | 0,500 [0,492; 0,507] | 0,479 [0,471; 0,486] | A |
| 4 096 | 47 | 0,9998 | 0,620 | 0,418 | 0,380 [0,371; 0,387] | 0,582 [0,576; 0,587] | A |

Todos os Δ passam muito do limiar de 0,01, com o limite inferior do IC longe de zero.

## §4 Resultado (regra pré‑registrada)

Uma intervenção **muda** o desempenho quando Δ ≥ 0,01 e o limite inferior do IC > 0.

| Classe | Δ_F muda | Δ_C muda | Leitura |
| --- | --- | --- | --- |
| R — cache redundante | sim | não | o classificador depende do estado final; o cache antigo não é usado |
| C — só o cache | não | sim | o classificador recupera a evidência do cache antigo |
| A — os dois necessários | sim | sim | a decisão combina o estado final e o cache antigo |
| Q — qualquer um basta | não | não | o cache antigo recupera a evidência quando o estado final não a tem |

O resultado de um L é a classe de ≥ 4 das 6 seeds, senão **misto**.

**Resultado**: L = 1 024: **A** (6 de 6). L = 4 096: **A** (6 de 6).

**Achado depois dos números: as duas intervenções não são independentes.**
- Em todas as runs, o logit de `swap_cache` numa janela é exatamente o de `swap_final` na janela
  par (diferença máxima 0). A acurácia pareada de uma é exatamente 1 menos a da outra.
- O motivo é a construção. Cada par só gera dois híbridos:
  - **H1**: o cache antigo do negativo com o estado final do positivo, ou seja, o gatilho só no
    estado final;
  - **H2**: o cache antigo do positivo com o estado final do negativo, ou seja, o gatilho só no
    cache.

  `swap_final` rotula H2 como positivo e H1 como negativo, e `swap_cache` usa os mesmos híbridos
  com os rótulos trocados. A consulta é a mesma, porque o último flow é idêntico no par.
- **Consequências para a regra pré‑registrada:**
  - Δ_F e Δ_C medem a mesma coisa vista dos dois lados: em quantos pares o modelo pontua H2 acima
    de H1.
  - A classe **Q** é impossível. Se Δ_F não muda, o modelo pontua H2 acima de H1 em quase todos os
    pares, e então Δ_C muda.
  - As classes R, A e C viram um espectro de qual caminho vence quando os dois discordam:
    - **R**: o estado final vence sempre;
    - **C**: o cache vence sempre;
    - **A**: nenhum dos dois vence sempre.
- **O que continua válido**: a predição registrada era R, o cache antigo redundante. Sob R, o
  estado final venceria sempre e Δ_C ficaria perto de 0. Δ_C ficou entre 0,48 e 0,68 em todas as
  runs, então a R está rejeitada com folga.

## §5 Medidas secundárias (só reportadas)

Por condição: a acurácia pareada (fração dos pares com o logit do positivo maior que o do
negativo), as médias dos logits por classe, o ROC‑AUC e o peso médio do gate no segmento 0 e no
último segmento, por classe.

**Fração dos pares em que o cache vence** (descritivo): é a acurácia pareada de `swap_final`, a
fração dos pares com H2 (gatilho só no cache) acima de H1 (gatilho só no estado final). A de
`swap_cache` é o complemento.

| L | 42 | 43 | 44 | 45 | 46 | 47 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 024 | 0,857 | 0,741 | 0,584 | 0,628 | 0,871 | 0,487 |
| 4 096 | 0,928 | 0,875 | 0,991 | 0,915 | 0,400 | 0,742 |

- **Quem vence**: o cache vence em mais da metade dos pares em 10 das 12 runs, e em pelo menos 74%
  em 5 das 6 runs de L = 4 096. As exceções são a seed 47 em L = 1 024 (0,487) e a 46 em
  L = 4 096 (0,400).
- **Logits**: na condição original, a média é de cerca de −10 nos negativos e de cerca de +11 nos
  positivos. Nos híbridos, os logits ficam entre esses extremos e, em várias runs, os dois
  híbridos ficam do mesmo lado de zero (por exemplo, a seed 44 em L = 4 096, com +11,4 e +13,2).
  O classificador não trata o conflito como um dos dois casos limpos.
- **Gate**: nas janelas positivas originais, o peso no último segmento é baixo (0,004 a 0,11). O
  segmento 0 não se destaca, ficando entre 0,006 e 0,24. Nos híbridos, o peso no último segmento
  sobe muito em várias runs, chegando a 0,96 (a seed 44 em L = 4 096, nos híbridos com o gatilho só
  no estado final). Com o gatilho num só caminho, o gate passa a pesar mais o último segmento.

## §6 Leitura

**A predição registrada (R, cache redundante) é falsa.** Na inferência, a GRU+MC da 013 usa o
conteúdo dos estados antigos do cache.
- Quando só o cache tem o gatilho, o modelo pontua a janela acima da que tem o gatilho só no estado
  final em 49% a 99% dos pares, conforme a seed. Em 10 das 12 runs, o cache vence na maioria dos
  pares.
- É o primeiro resultado da linha 007–016 com dependência funcional da memória na inferência.
- Ele não contradiz a 013 nem a 015:
  - na 013, a GRU sem cache chega ao mesmo L\* com mais epochs, então usar o cache não amplia o
    alcance;
  - na 015, ele não ajuda a selecionar entre distratores.
- O que a 016 mostra é como a GRU+MC resolve o probe, não que o cache seja necessário para
  resolvê‑lo.

Ressalvas:
- A classe pré‑registrada (A em 12 de 12) não discrimina como planejado (§4). A leitura acima vem
  da fração descritiva e da rejeição da R, que vale mesmo com o defeito.
- Os híbridos são combinações que o modelo nunca viu no treino. Eles mostram que o cache antigo pesa
  na decisão quando discorda do estado final; não mostram que o cache recupera a evidência sozinho.
- Os estados antigos e o estado final vêm da mesma passada contínua da GRU. O estado final da
  GRU+MC pode carregar menos o gatilho que o de uma GRU sem cache, porque o treino tinha o cache
  como atalho. A 016 não compara com a GRU.

O que cada resultado implicaria (pré‑registrado):
- **R**: na inferência, a GRU+MC se comporta como uma GRU que lê o estado final. O efeito do cache
  na 013 (aprender mais rápido) fica atribuído ao treino, como sugeria a 003. É o candidato a
  encerrar a hipótese de recuperação na linha.
- **C ou A**: o cache antigo é usado na inferência. É o primeiro resultado da linha com dependência
  funcional da memória, e abre a questão de por que ele não estendeu o alcance (013) nem ajudou a
  selecionar (015).
- **Q**: o cache antigo consegue recuperar a evidência sozinho, mas é redundante com o estado
  final nos dados originais. Mostra capacidade de memória sem necessidade dela neste probe.
- **Misto**: o uso do cache depende da seed; o mecanismo não é uma propriedade do modelo.

## §7 Limitações

1. As da 007 e da 013.
2. Um único probe construído, com o gatilho sempre na primeira posição.
3. A Validation é a mesma que selecionou os checkpoints da 013.
4. A troca cruzada mede dependência do conteúdo dos estados na inferência; o efeito de treino fica
   inferido, não medido (candidato à 017).
5. O desenho foi escolhido depois da 013 e da 015.
6. As duas intervenções são os mesmos híbridos com os rótulos trocados (§4). A classe Q é
   impossível, e as classes R, A e C medem qual caminho vence no conflito, não dois testes
   independentes. Isso só foi visto depois dos números.
7. Os híbridos estão fora da distribuição de treino.
8. O estado final da GRU+MC não é o de uma GRU sem cache; a comparação com a GRU da 013 fica fora
   do escopo.
