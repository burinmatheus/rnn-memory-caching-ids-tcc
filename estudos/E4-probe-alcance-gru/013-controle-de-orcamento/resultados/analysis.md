# Análise da feature 013 — controle de orçamento e de seeds da GRU no probe da 007

**Status**: pré‑registro (T1311), escrito em 2026‑10‑16 antes de qualquer número da 013. Os
números entraram em 2026‑10‑17 (T1314), a partir de `probe013-export.tar.xz` (sha256
`86ca3d78…`), sem mudar nenhuma regra.

## §1 Identidade

- **Probe**: o probe da 007, reconstruído e comparado com os registros selados:
  - `probe-identity-L1024.json`: `dd65096b…`;
  - `probe-identity-L4096.json`: `8045dfa0…`;
  - preparação: `a8a81832…`;
  - resumo da 007: `fe3ad1df…`.
- **Perfis**: os da 007, mudando só `models` (`gru`, `gru_mc`), 60 epochs, seeds 42–47 e ≥ 4 de 6
  seeds para "aprende".
- **Commit e GPU**: as 24 runs rodaram no commit `ac2356f`, numa NVIDIA L4, de 2026‑10‑16 22:47 a
  2026‑10‑17 09:57 UTC (cerca de 11 h; o smoke estimou até 16,1 h).
- **Registros**: 78 registros selados e 25 ponteiros, todos íntegros. Os protocolos congelados são
  `a4b574af…` (L = 1 024) e `d92fc9f4…` (L = 4 096). O resumo selado é `eff54882…`.
- **Identidade do probe**: os arrays vieram do `build-probe` do commit `85d4300`, e o
  `install-probe` conferiu cada um pelo hash do registro selado da 007. Cada run registra o
  `probe-identity.json` da 007 (`8045dfa0…` em L = 4 096, `dd65096b…` em L = 1 024).

## §2 Referência da 007 (30 epochs, 3 seeds)

| Modelo | L = 1 024 | L = 4 096 | L\* |
| --- | --- | --- | --- |
| GRU | 1 de 3 (seed 44, epoch 9) | 1 de 3 (seed 42, epoch 25) | 256 |
| GRU+MC | 3 de 3 | 3 de 3 | 4 096 |

As seeds da GRU que falharam ficaram em loss ≈ ln 2 e PR‑AUC ≈ 0,50 nas 30 epochs.

## §3 Aprendizado com 60 epochs e 6 seeds

Para cada modelo e L, por seed:
- a epoch de aprendizado (PR‑AUC de Validation > 0,9) ou "—";
- quantas seeds aprendem até a epoch 30 e até a 60;
- a epoch mediana de aprendizado.

Epoch de aprendizado por seed (42 a 47); "—" é "não aprende":

| Modelo | L | 42 | 43 | 44 | 45 | 46 | 47 | Até a 30 | Até a 60 | Mediana |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GRU | 1 024 | 31 | 34 | 9 | 38 | 30 | 27 | 3 | **6** | 30,5 |
| GRU | 4 096 | — (falha numérica; passou 0,9 na epoch 25) | 45 | 36 | — | 38 | 23 | 1 | **4** | 37 |
| GRU+MC | 1 024 | 10 | 15 | 15 | 20 | 14 | 6 | 6 | **6** | 14,5 |
| GRU+MC | 4 096 | 23 | 18 | 21 | 24 | 27 | 11 | 6 | **6** | 22 |

Curva "aprendeu até a epoch e" (seeds de 6, pela primeira epoch com PR‑AUC de Validation > 0,9 no
`history.jsonl`, contando a seed 42 da GRU em L = 4 096 pela história):

| Modelo | L | e = 10 | 20 | 30 | 40 | 50 | 60 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GRU | 1 024 | 1 | 1 | 3 | 6 | 6 | 6 |
| GRU | 4 096 | 0 | 0 | 2 | 4 | 5 | 5 |
| GRU+MC | 1 024 | 2 | 6 | 6 | 6 | 6 | 6 |
| GRU+MC | 4 096 | 0 | 2 | 6 | 6 | 6 | 6 |

Observações:
1. **A falha numérica da GRU seed 42 em L = 4 096.** A run passou de 0,9 na epoch 25 (a mesma da
   007), chegou a 0,99998 na epoch 50 e, na epoch 58, o gradiente ficou não finito
   (`non_finite`, `run.json` em estado `failed`). Pela spec (Edge Cases), falha numérica conta
   como "não aprende", e o resumo selado a conta assim. Por isso as contagens oficiais são 1 até a
   epoch 30 e 4 até a 60, contra 2 e 5 na curva acima.
2. **A seed 45 da GRU em L = 4 096** ficou no acaso as 60 epochs (máximo 0,502).
3. **O que muda entre 30 e 60 epochs**: só a GRU muda. Em L = 1 024 ela vai de 3 para 6 seeds; em
   L = 4 096, de 1 (2 pela história) para 4 (5 pela história). A GRU+MC já tinha 6 de 6 na epoch
   30 nos dois L.

## §4 Resultado (regra pré‑registrada)

Um modelo aprende num L quando ≥ 4 de 6 seeds aprendem.

| Resultado | Condição | Leitura |
| --- | --- | --- |
| H‑O | a GRU aprende em L = 4 096, e a GRU+MC nos dois L | o H‑B da 007 era efeito de orçamento ou de seed |
| H‑O parcial | a GRU aprende em L = 1 024, mas não em 4 096 | o orçamento explica parte; em L = 4 096 o cache ainda separa |
| H‑M | a GRU não aprende em L = 1 024 | o H‑B da 007 é efeito do cache |
| inconclusivo | a GRU+MC não aprende em algum L | — |

**Resultado**: **H‑O**. L\*_GRU = L\*_GRU+MC = 4 096: a GRU aprende em L = 1 024 (6 de 6) e em
L = 4 096 (4 de 6), e a GRU+MC aprende nos dois (6 de 6).

O resultado não depende da contagem da falha numérica: contando a seed 42 pela história, a GRU tem
5 de 6 em L = 4 096. Depende, porém, de uma seed: com uma seed a menos aprendendo em L = 4 096, o
resultado seria H‑O parcial.

## §5 Test do probe e evidência positiva (só reportados)

A PR‑AUC do Test do probe por seed, no checkpoint selecionado, e a diferença pareada GRU+MC −
GRU:

| Seed | GRU L = 1 024 | GRU+MC L = 1 024 | Δ | GRU L = 4 096 | GRU+MC L = 4 096 | Δ |
| --- | --- | --- | --- | --- | --- | --- |
| 42 | 0,9998 | 0,9996 | −0,00012 | — (falha) | 0,9992 | — |
| 43 | 0,9997 | 0,9998 | +0,00011 | 1,0000 | 0,9999 | −0,00004 |
| 44 | 0,9997 | 0,9997 | +0,00009 | 0,9999 | 0,9999 | +0,00003 |
| 45 | 0,9996 | 0,9998 | +0,00017 | 0,5009 | 1,0000 | +0,49909 |
| 46 | 0,9992 | 0,9983 | −0,00098 | 0,9998 | 0,9999 | +0,00006 |
| 47 | 0,9998 | 0,9996 | −0,00020 | 0,9999 | 0,9999 | +0,00003 |
| Média (desvio) | 0,99963 (0,00020) | 0,99947 (0,00060) | | — (n = 5) | 0,99982 (0,00029) | |

- A **evidência positiva** pela regra da 007 (a GRU+MC acima da GRU no Test em todas as seeds
  pareadas, com a GRU falhando) **não vale** em nenhum L. Em L = 1 024, a GRU+MC fica abaixo em 3
  de 6 seeds. Em L = 4 096, fica abaixo na seed 43, e a seed 42 não tem par.
- Fora da seed 45 de L = 4 096, em que a GRU ficou no acaso, as diferenças são de 1e‑4 ou menos,
  no teto.
- O registro de acesso tem um `access_intent` por experimento, depois do protocolo congelado. A
  reutilização do Test do probe da 007 é a declarada na spec.

## §6 Reprodutibilidade das epochs 1 a 30 (seeds 42–44)

A maior diferença absoluta de PR‑AUC de Validation contra a 007, e se as 30 epochs coincidem
dentro de 1e‑6:

**Todas as 12 runs (2 modelos × 2 L × seeds 42–44) repetem a 007 exatamente**: diferença máxima
0,0 e `identical: true`. As primeiras 30 epochs da 013 são as runs da 007; a 013 só acrescenta as
epochs 31 a 60 e as seeds 45 a 47. Isso confirma o probe exato da 007 (commit `85d4300`) e o
determinismo do treino na L4.

## §7 Leitura

**Resultado H‑O.** Com o orçamento dobrado e o dobro de seeds, a GRU sem cache aprende o probe
em L = 4 096. O L\*_GRU = 256 da 007 era efeito do corte em 30 epochs e das 3 seeds: a GRU escapa
do acaso tarde (mediana nas epochs 30,5 e 37), e na maioria das seeds depois da epoch 30.

O que o cache ainda faz no probe é **acelerar**: a GRU+MC aprende em todas as seeds, com mediana
nas epochs 14,5 e 22, e nunca ficou presa no acaso. Esse efeito é real nestes dados, mas é de
velocidade e confiabilidade da otimização sob um orçamento fixo, e não de alcance. A regra
pré‑registrada mede alcance (L\*), e por ela o cache não muda nada.

Leitura pré‑registrada de cada resultado para a síntese 007–012:
- **H‑O**: o único resultado positivo do cache na linha (o H‑B do probe) também se explica pelo
  modelo de comparação. A síntese passa a dizer que nenhum resultado da linha mostra o cache
  estendendo o L\*.
- **H‑O parcial**: em L = 1 024 era orçamento. Em L = 4 096, com o dobro do orçamento, a GRU ainda
  não aprende e o cache sim.
- **H‑M**: o H‑B da 007 se sustenta sob orçamento igual e mais seeds. O cache estende o L\* da GRU
  no probe, e não estende o da RNN no CTU‑13.

## §8 Limitações

1. As da 007.
2. O controle foi escolhido depois da síntese 007–012.
3. Seis seeds ainda são poucas para estimar a probabilidade de escape do acaso.
4. 60 epochs ainda é um orçamento fixo: "não aprende" quer dizer "não aprende em 60 epochs".
5. O Test do probe já foi lido pela 007.
6. A margem em L = 4 096 é de uma seed (4 de 6 pela contagem oficial). Uma falha numérica, como a
   da seed 42, pode mudar o resultado de uma réplica.
7. A comparação de velocidade (as epochs medianas) é descritiva e não foi pré‑registrada como
   regra.
