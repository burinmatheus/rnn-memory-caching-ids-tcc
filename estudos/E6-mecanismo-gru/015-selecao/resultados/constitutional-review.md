# Revisão constitucional (gate 5) — feature 015

**Constituição**: 1.2.0. **Estado**: preparada em 2026‑10‑22 pelo agente de código a partir dos
registros selados importados para `results/probe015/` (`probe015-export.tar.xz`, sha256
`c8a9b237…`). Os 134 registros selados estão íntegros, e os 39 ponteiros foram conferidos contra os
alvos. **Aceita pelo pesquisador em 2026‑10‑23.**

**Escopo**: a GRU e a GRU+MC no probe intercalado sobre o probe exato da 007 em L = 256, com
K ∈ {1, 4, 16} (L = 256, 1 024 e 4 096). A receita é a da 013: lr 1e‑3, 60 epochs, seeds 42–47, 36
runs e duas retomadas. Inclui o `freeze`, uma leitura do Test intercalado por experimento, a
comparação, a inspeção do gate e o resumo pela regra pré‑registrada.

## Os seis itens

| Item | Veredito | Ressalva |
| --- | --- | --- |
| 1. Split imutável | confirmado | a preparação da 005 usada pela 007, conferida pelo sha256 fixado (`a8a81832…`), e restaurada idêntica num runtime novo em 2026‑10‑22. Os distratores vêm da mesma partição do alvo |
| 2. Preprocessing train-only | confirmado | o da 007, sem mudança |
| 3. Sequências causais | confirmado | o probe da 007, gerado pelo `build-probe` do commit `85d4300` e conferido array a array pelo `install-probe`. A intercalação preserva a ordem de cada host e põe o alvo por último. As identidades `interleave-identity-K<K>.json` foram reconstruídas e conferidas depois do runtime perdido |
| 4. Configuração reproduzível | confirmado | as 38 tentativas rodaram no commit `4798257`, árvore limpa, na L4, com o lock `3bf222ca…`. Duas runs foram retomadas de checkpoint, e o resumo as lê pela linhagem |
| 5. Métricas obrigatórias | confirmado | as da 007 no Test intercalado. Nenhuma avaliação inválida |
| 6. Identificação do ambiente | confirmado | NVIDIA L4 em todas as tentativas |

## Conferências

- **Referência da 007**: a preparação, o probe L = 256 e o resumo da 007 conferiram pelos sha256
  fixados (`reference`, `status: verified`).
- **Test intercalado**: um `access_intent` por experimento, depois do protocolo congelado, e 12
  `access_outcome` em cada um (`554cb9f9…`, `83950183…`, `34961db4…`). A reutilização dos pares do
  Test já lidos pela 007, 013 e 014 é a declarada na spec.
- **Resumo** `4a4054c4…`, calculado localmente com o `summary.py` corrigido, ainda sem commit. O
  `summary.py` do bundle `4798257` não segue a linhagem de uma run retomada, então o resumo do
  notebook não foi executado no Colab.
- **Incidentes do Drive**: `deviations/T1515-drive-record-incidents.json`, selado, com a nota de
  execução em `tasks.md`.

## Pontos que pedem o julgamento do pesquisador

1. **O resultado pré‑registrado é H‑T.** K\*_GRU = K\*_GRU+MC = 4. Os dois modelos aprendem em 6 de
   6 seeds em K = 1 e em K = 4. Em K = 16, cada um aprende em 3 de 6, um a menos que o critério.
2. **O gate não é seletivo em nenhuma run que aprende.** O peso no segmento do gatilho do alvo
   fica perto do uniforme, com máximo de 0,373 em K = 1 e de 0,126 em K = 4 e K = 16, sempre abaixo
   de 0,5.
3. **O diagnóstico H‑G não separa o alvo dos distratores**, e isso só foi visto depois dos números.
   A intercalação põe o primeiro fluxo de todo stream no segmento 0. Em K = 4, todo gatilho de
   distrator positivo coincide com o do alvo. Em K = 16, isso vale em 98,8% das janelas. O H‑G
   mede só se o cache concentra peso no segmento dos gatilhos; a seletividade entre alvo e
   distratores fica sem teste. Proposta: registrar como limitação 7 da análise, sem mudar a
   leitura pré‑registrada.
4. **Descritivo**: os distratores custam mais à GRU+MC. Comparada com a 013 no mesmo L:
   - em L = 1 024, a mediana da GRU+MC passa de 14,5 para 30, a mesma da GRU (31);
   - em L = 4 096, a GRU+MC cai de 6 de 6 para 3 de 6, e a GRU de 4 de 6 para 3 de 6.

   Em K = 16, os dois modelos acertam seeds diferentes: 42 e 46 só a GRU+MC, 44 e 47 só a GRU, a
   45 os dois. Isso sugere que, nesse K, quem aprende depende mais da seed que do cache.
5. **Três incidentes de registro do Drive**:
   - dois foram retomados de checkpoint (`K4-gru-43`, `K16-gru-45`);
   - os dois eventos de estado perdidos de `K16-gru_mc-42` foram reconstruídos sem retreino, por
     decisão do pesquisador de 2026‑10‑20;
   - as linhas 54–55 da história de `K16-gru-45` se perderam.

   Nenhum incidente muda uma epoch de aprendizado ou o resultado.
6. **A síntese 007–015**: o cache não estende o alcance (013) nem muda a seleção sob distratores
   (015). Nestes probes, ele só acelera o aprendizado sem distratores, e essa vantagem desaparece
   com eles. O mecanismo de seleção do gate não foi testado de fato (ponto 3).

## Aceite do pesquisador

- [X] Itens 1–6 aceitos.
- [X] Pontos 1–6 aceitos (2026‑10‑23), com a proposta do ponto 3:
  1. O resultado é H‑T: K\*_GRU = K\*_GRU+MC = 4.
  2. O gate não é seletivo em nenhuma run que aprende.
  3. O diagnóstico H‑G não separa o gatilho do alvo dos gatilhos dos distratores, porque a
     intercalação põe todos no segmento 0. Isso fica como a limitação 7 da análise, e a leitura
     pré‑registrada não muda.
  4. A perda da vantagem de velocidade da GRU+MC com distratores fica como leitura descritiva.
  5. Os três incidentes de registro do Drive, inclusive a reconstrução dos eventos de
     `K16-gru_mc-42`, ficam aceitos como documentados no registro de desvio selado.
  6. A síntese passa a dizer que o cache não estende o alcance (013) nem muda a seleção sob
     distratores (015), e que o mecanismo de seleção do gate não foi testado de fato.
