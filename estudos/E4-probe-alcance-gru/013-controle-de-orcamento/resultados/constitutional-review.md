# Revisão constitucional (gate 5) — feature 013

**Constituição**: 1.2.0. **Estado**: preparada em 2026‑10‑17 pelo agente de código a partir dos
registros selados importados para `results/probe013/` (`probe013-export.tar.xz`, sha256
`86ca3d78…`), com 78 registros de selo íntegro e 25 ponteiros conferidos contra os alvos.
**Aceita pelo pesquisador em 2026‑10‑23.**

**Escopo**: a GRU e a GRU+MC da 007 no probe exato da 007, em L = 1 024 e 4 096, com 60 epochs e
seeds 42–47 (24 runs), o `freeze`, uma leitura do Test do probe por experimento, a comparação, a
inspeção do gate e o resumo pela regra pré‑registrada.

## Os seis itens

| Item | Veredito | Ressalva |
| --- | --- | --- |
| 1. Split imutável | confirmado | a preparação da 005 usada pela 007, conferida pelo sha256 fixado (`a8a81832…`) |
| 2. Preprocessing train-only | confirmado | o da 007, sem mudança |
| 3. Sequências causais | confirmado | o probe da 007, gerado pelo `build-probe` do commit `85d4300` e conferido array a array pelo `install-probe` contra `probe-identity-L<L>.json` |
| 4. Configuração reproduzível | confirmado | commit `ac2356f` na L4, lock `3bf222ca…`. As epochs 1–30 das seeds 42–44 repetem a 007 exatamente (diferença 0,0) nas 12 runs comparáveis |
| 5. Métricas obrigatórias | confirmado | as da 007 no Test do probe: Precision, Recall, F1, FPR, matriz, PR‑AUC e ROC‑AUC |
| 6. Identificação do ambiente | confirmado | NVIDIA L4 em todas as runs, CUDA 13.0, torch 2.13.0, algoritmos determinísticos |

## Conferências

- **Referência da 007**: a preparação, os probes e o resumo da 007 conferiram pelos sha256 fixados.
- **Perfis**: diferem dos `probe007-L<L>` só nos campos de R‑02, conferido na carga.
- **Test do probe**: um `access_intent` por experimento, depois do protocolo congelado
  (`a4b574af…` e `d92fc9f4…`). A reutilização do Test já lido pela 007 é a declarada na spec.
- **Resumo** `eff54882…`: H‑O.

## Pontos que pedem o julgamento do pesquisador

1. **O resultado pré‑registrado é H‑O**: L\*_GRU = L\*_GRU+MC = 4 096. Com 60 epochs e 6 seeds, a
   GRU aprende em L = 1 024 (6 de 6) e em L = 4 096 (4 de 6). O H‑B da 007 era efeito do orçamento
   e das seeds.
2. **Uma falha numérica conta como "não aprende"** (a spec, Edge Cases). A GRU seed 42 em
   L = 4 096 passou de 0,9 na epoch 25, chegou a 0,99998 e teve gradiente não finito na epoch 58.
   Contando‑a pela história, seriam 5 de 6. O resultado é H‑O nas duas contagens.
3. **A margem em L = 4 096 é de uma seed.** Com uma seed a menos aprendendo, o resultado seria
   H‑O parcial.
4. **O cache acelera, sem estender o alcance.** A GRU+MC aprende em 6 de 6 seeds até a epoch 30, com
   mediana nas epochs 14,5 e 22, contra 30,5 e 37 da GRU. Isso é descritivo e não foi
   pré‑registrado como regra.
5. **A evidência positiva pela regra da 007 não vale** em nenhum L. No Test do probe, as diferenças
   pareadas ficam no teto (cerca de 1e‑4), com sinal misto, exceto na seed 45 de L = 4 096, em que a
   GRU ficou no acaso.
6. **A síntese 007–012**: pela leitura pré‑registrada, ela passa a dizer que nenhum resultado da
   linha mostra o cache estendendo o L\*. A atualização ficaria num arquivo novo.

## Aceite do pesquisador

- [X] Itens 1–6 aceitos.
- [X] Pontos 1–6 aceitos (2026‑10‑23), sem ressalva:
  1. O resultado é H‑O: L\*_GRU = L\*_GRU+MC = 4 096. O H‑B da 007 era efeito do orçamento e das
     seeds.
  2. A falha numérica da GRU seed 42 em L = 4 096 conta como "não aprende", como na spec. O
     resultado é H‑O nas duas contagens.
  3. A margem de uma seed em L = 4 096 fica registrada.
  4. O cache acelera o aprendizado sem estender o alcance; é uma leitura descritiva.
  5. A evidência positiva pela regra da 007 não vale em nenhum L.
  6. A síntese passa a dizer que nenhum resultado da linha mostra o cache estendendo o L\*. A
     atualização fica num arquivo novo.
