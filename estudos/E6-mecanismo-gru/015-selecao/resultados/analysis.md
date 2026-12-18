# Análise da feature 015 — probe intercalado, memória seletiva da GRU com e sem cache

**Status**: pré‑registro (T1513), escrito em 2026‑10‑19 antes de qualquer número da 015. Os
números entraram em 2026‑10‑22 (T1516), a partir de `probe015-export.tar.xz` (sha256
`c8a9b237…`), sem mudar nenhuma regra. O que não estava pré‑registrado está marcado como
descritivo.

## §1 Identidade

- **Base**: o probe exato da 007 em L = 256 (`probe-identity-L256.json`, `07d56d34…`), gerado pelo
  `build-probe` do commit `85d4300` e instalado pelo `install-probe`; preparação `a8a81832…`;
  resumo da 007 `fe3ad1df…`.
- **Intercalação** (spec, Clarifications 2026‑10‑19): D = 256, K ∈ {1, 4, 16}, seed 15015,
  distratores positivos com probabilidade 0,5, de outros pares da mesma partição (outro host
  quando há), em permutação semeada que preserva a ordem de cada host e põe o alvo por último; a
  coluna `is_target_host` marca o alvo.
- **Perfis**: o `probe007-L256` com o orçamento da 013 (GRU e GRU+MC, lr 1e‑3, 60 epochs, seeds
  42–47, ≥ 4 de 6) e o bloco `interleave`.
- **Commit e GPU**: as 36 runs e as duas retomadas rodaram no commit `4798257`, árvore limpa, numa
  NVIDIA L4 (lock `3bf222ca…`), de 2026‑10‑19 17:31 a 2026‑10‑22 19:39 UTC. A grade parou duas
  vezes por incidentes do Drive (ver Registros).
- **Identidades intercaladas** (seladas): `interleave-identity-K1.json` `7a7f8f44…`,
  `-K4.json` `04cd3edf…` e `-K16.json` `1f25d08c…`. Reconstruídas num runtime novo em 2026‑10‑22,
  conferiram com as seladas. Em nenhuma partição há distrator do mesmo host (`same_host_fraction`
  0,0). A fração de distratores positivos é:

  | K | Train | Validation | Test |
  | --- | --- | --- | --- |
  | 4 | 0,500 | 0,505 | 0,502 |
  | 16 | 0,502 | 0,499 | 0,500 |

- **Registros**: 134 registros selados e 39 ponteiros, todos íntegros. Os protocolos congelados são
  `554cb9f9…` (K = 1), `83950183…` (K = 4) e `34961db4…` (K = 16). Cada experimento tem um único
  `access_intent`, depois do congelamento. O resumo selado é `4a4054c4…`.
- **Incidentes do Drive**, sem falha numérica e sem mudança de protocolo
  (`deviations/T1515-drive-record-incidents.json`, selado; nota de execução em `tasks.md`):
  - `K4-gru-43` perdeu o runtime e foi retomada como `-r1`;
  - `K16-gru-45` falhou ao gravar a epoch 56 e foi retomada como `-r1`; as linhas 54 e 55 da
    história se perderam;
  - `K16-gru_mc-42` perdeu os dois últimos eventos de estado, reconstruídos sem retreino por
    decisão do pesquisador.

  O resumo lê cada run pela linhagem inteira. As únicas epochs ausentes são as 54–56 de
  `K16-gru-45`, que aprendeu na epoch 33.

## §2 Referência (013, probe sem distratores, 60 epochs, 6 seeds)

| Modelo | L = 1 024 | L = 4 096 | Epoch mediana (1 024 / 4 096) |
| --- | --- | --- | --- |
| GRU | 6 de 6 | 4 de 6 | 30,5 / 37 |
| GRU+MC | 6 de 6 | 6 de 6 | 14,5 / 22 |

Na 007, os dois modelos aprendiam em L = 256 em 3 de 3 seeds.

## §3 Aprendizado por K

Para cada modelo e K, por seed:
- a epoch de aprendizado (PR‑AUC de Validation > 0,9) ou "—", e a contagem pela história quando a
  run falha;
- se a run termina a epoch 60 acima de 0,9 (estável);
- quantas seeds aprendem até a epoch 30 e até a 60, a epoch mediana e as seeds estáveis.

Epoch de aprendizado por seed ("—" = não aprende em 60 epochs). Toda run que aprende termina a
epoch 60 acima de 0,9 (estável):

| Modelo | K (L) | 42 | 43 | 44 | 45 | 46 | 47 | Até 30 | Até 60 | Mediana |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GRU | 1 (256) | 14 | 19 | 13 | 14 | 22 | 15 | 6 | 6 | 14,5 |
| GRU | 4 (1 024) | 31 | 31¹ | 31 | 32 | 40 | 30 | 1 | 6 | 31 |
| GRU | 16 (4 096) | — | — | 48 | 33² | — | 44 | 0 | 3 | 44 |
| GRU+MC | 1 (256) | 5 | 7 | 11 | 8 | 9 | 12 | 6 | 6 | 8,5 |
| GRU+MC | 4 (1 024) | 35 | 25 | 23 | 23 | 37 | 36 | 3 | 6 | 30 |
| GRU+MC | 16 (4 096) | 52 | — | — | 45 | 44 | — | 0 | 3 | 45 |

¹ Retomada como `-r1` depois da epoch 27; aprendeu na tentativa retomada.
² Retomada como `-r1` do checkpoint da epoch 56; aprendeu na tentativa original.

As runs que não aprendem ficam no acaso nas 60 epochs: a PR‑AUC máxima de Validation fica entre
0,500 e 0,502. Nenhuma run falhou por motivo numérico.

**Descritivo, comparado com a 013** (mesmo L, sem distratores):
- Em L = 1 024, a GRU mantém a mediana (31 contra 30,5). A GRU+MC passa de 14,5 para 30, e a
  vantagem de velocidade que tinha na 013 desaparece.
- Em L = 4 096, a GRU cai de 4 de 6 para 3 de 6, e a GRU+MC de 6 de 6 para 3 de 6.

Os distratores custam mais à GRU+MC que à GRU.

## §4 Resultado (regra pré‑registrada)

Um modelo aprende num K quando ≥ 4 de 6 seeds aprendem. K\* é o maior K ∈ {1, 4, 16} em que
aprende, ou nenhum.

| Resultado | Condição | Leitura |
| --- | --- | --- |
| inconclusivo | nenhum dos dois aprende em K = 1 | a base com o marcador não reproduz o probe da 007 |
| H‑S | K\*_GRU+MC > K\*_GRU | o cache ajuda a selecionar a evidência do alvo |
| H‑T | K\*_GRU+MC = K\*_GRU | o cache não muda a seleção |
| H‑N | K\*_GRU+MC < K\*_GRU | o cache atrapalha |

**Resultado**: **H‑T**. Os dois modelos aprendem em K = 1 e K = 4 (6 de 6 seeds) e nenhum aprende
em K = 16 (3 de 6, abaixo dos 4 exigidos), então K\*_GRU = K\*_GRU+MC = 4. Como os dois aprendem
em K = 1, o resultado não é inconclusivo: a base com o marcador do alvo reproduz o probe da 007.

## §5 Gate da GRU+MC (H‑G)

Nas runs da GRU+MC que aprendem, nas janelas positivas de Validation: o peso médio do segmento com o
gatilho do alvo, dos segmentos com gatilhos de distratores (sem o do alvo), do último segmento, o
uniforme 1/N e a fração de janelas em que os dois coincidem. "Seletivo" é peso no alvo ≥ 0,5 e
maior que nos distratores. Uma H‑S com o gate seletivo se lê "o cache recupera a evidência certa";
uma H‑S sem ele, "o cache ajuda por outro caminho".

Peso médio do segmento do gatilho do alvo nas janelas positivas de Validation (512 por run), com
o uniforme 1/N ao lado:

| K | N | Uniforme | Por seed (42–47) | Leitura |
| --- | --- | --- | --- | --- |
| 1 | 4 | 0,250 | 0,265; 0,329; 0,267; 0,250; 0,373; 0,219 | outra em 6 de 6 |
| 4 | 16 | 0,063 | 0,080; 0,115; 0,126; 0,114; 0,078; 0,042 | outra em 6 de 6 |
| 16 | 64 | 0,016 | 0,017; (0,016); (0,017); 0,007; 0,124; (0,016) | outra nas 3 que aprendem |

Os valores entre parênteses são de runs que não aprendem e ficam fora da leitura. Nenhuma run
chega perto de 0,5: a maior fração de janelas com peso ≥ 0,5 no alvo é 7,0% (K = 4, seed 44). O
gate fica perto do uniforme. Algumas runs dão ao segmento do alvo um peso de 1,3 a 8 vezes o
uniforme, mas nunca concentram o cache nele.

**Limite do diagnóstico, não previsto no pré‑registro.**
- O gatilho do alvo cai no segmento 0 em quase todas as janelas.
- A intercalação preserva a ordem de cada host e põe o primeiro fluxo de todo stream perto do
  início. Em K = 16, a posição esperada do primeiro fluxo é cerca de 4 096/257 ≈ 16, dentro dos
  64 de um segmento.
- Por isso os gatilhos dos distratores positivos caem no mesmo segmento do alvo:
  - em K = 4, isso vale para todos os distratores positivos (coincidência em 86,5% das janelas,
    praticamente o 1 − 0,5³ = 87,5% esperado). Não sobra segmento só de distrator, e a média dos
    distratores fica indefinida;
  - em K = 16, coincide em 98,8% das janelas, e só 59 de 512 têm algum gatilho de distrator fora
    do segmento 0.
- O H‑G, como construído, só pode medir se o gate concentra peso no segmento dos gatilhos. Não
  pode medir se o gate separa o gatilho do alvo dos gatilhos dos distratores.

A leitura "outra" vale como "o cache não concentra peso no segmento dos gatilhos". A seletividade
entre alvo e distratores fica sem teste.

## §6 Test intercalado e evidência positiva (só reportados)

A PR‑AUC do Test por seed, as diferenças pareadas GRU+MC − GRU, as avaliações inválidas e a regra
de evidência positiva da 007.

PR‑AUC do Test intercalado:

| K | Modelo | 42 | 43 | 44 | 45 | 46 | 47 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | GRU | 0,9999 | 0,9999 | 0,9998 | 0,9998 | 1,0000 | 0,9999 |
| 1 | GRU+MC | 0,9999 | 0,9998 | 0,9998 | 0,9999 | 0,9999 | 0,9992 |
| 4 | GRU | 0,9998 | 0,9995 | 0,9997 | 0,9996 | 0,9996 | 0,9996 |
| 4 | GRU+MC | 0,9997 | 0,9997 | 0,9998 | 0,9998 | 0,9996 | 0,9997 |
| 16 | GRU | 0,5007 | 0,5021 | 0,9985 | 0,9994 | 0,5001 | 0,9990 |
| 16 | GRU+MC | 0,9969 | 0,5003 | 0,5003 | 0,9992 | 0,9997 | 0,5003 |

- Diferença pareada GRU+MC − GRU:
  - em K = 1 e K = 4, menos de 0,001 em valor absoluto em todas as seeds;
  - em K = 16, ela só reflete qual modelo aprendeu em cada seed: +0,496 (42), −0,002 (43),
    −0,498 (44), −0,000 (45), +0,500 (46) e −0,499 (47).
- As duas seeds em que os dois aprendem são a 45, com os dois perto de 0,999, e a 43, em que
  nenhum dos dois aprende.
- Nenhuma avaliação inválida.
- A regra de evidência positiva da 007 não vale em nenhum K. Em K = 1 e K = 4, a GRU não falha. Em
  K = 16, a GRU+MC não aprende.

## §7 Leitura

**H‑T, com o gate não seletivo**:
- O cache não muda a seleção. Com distratores, os dois modelos param no mesmo K, e a GRU+MC perde
  a vantagem de velocidade que tinha na 013.
- Em K = 16, cada modelo aprende em 3 das 6 seeds. Os dois juntos acertam 5 seeds, mas só na 45
  ambos aprendem. Isso sugere que, nesse K, aprender ou não depende mais da inicialização que do
  modelo.
- O gate não concentra peso nos gatilhos. O diagnóstico não separa alvo de distratores (§5),
  então a 015 não testa o mecanismo de seleção do cache. Ela mostra só que, onde a GRU+MC aprende,
  isso não passa por um gate concentrado no segmento dos gatilhos.

O que cada resultado implicaria para a linha 007–015:
- **H‑S com gate seletivo**: o primeiro resultado da linha em que o cache faz algo além de
  acelerar: lembra seletivamente a evidência do alvo no meio de distratores, e o gate mostra o
  mecanismo. Ainda num probe construído, sem implicar o mesmo em tráfego real.
- **H‑S sem gate seletivo**: o cache sustenta mais distratores, mas não pelo caminho previsto.
- **H‑T**: o cache não muda nem o alcance (013) nem a seleção. A linha fecha sem efeito do cache
  sobre a memória nestes dados.
- **H‑N**: o cache atrapalha a seleção.
- **Inconclusivo**: o marcador ou a intercalação mudaram a tarefa de K = 1, e a pergunta fica sem
  base.

## §8 Limitações

1. As da 007.
2. O desenho foi escolhido depois da 013 e da 014.
3. A intercalação é artificial e não reproduz a ordem real entre hosts.
4. O marcador do alvo é uma feature construída; um detector real o tiraria da chave do fluxo.
5. Uma única receita, seis seeds e 60 epochs.
6. Os pares do Test intercalado são os do Test do probe da 007, já lido pela 007, 013 e 014.
7. O diagnóstico do gate (H‑G) não separa o gatilho do alvo dos gatilhos dos distratores, porque
   a intercalação põe todos no primeiro segmento (§5). Isso foi visto só depois dos números.
8. Em K = 16, 3 de 6 seeds fica a uma seed do critério nos dois modelos. A fronteira de K\* cai
   entre K = 4 e K = 16, e a 015 não a localiza.
9. Três incidentes de registro no Drive, documentados e selados. Nenhum muda uma epoch de
   aprendizado.
