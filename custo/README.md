# Custo de treino dos experimentos

Tempo de treino de cada execução final dos 13 experimentos e o custo equivalente em nuvem. Os
números do Apêndice A e da seção de custo do artigo saem daqui.

**Calculado em**: 2026‑11‑19, a partir de `results/`.

| Arquivo | Conteúdo |
| --- | --- |
| `extrair_tempos.py` | lê `run.json` e `history.jsonl` de cada execução e gera o CSV |
| `custo-treino-por-execucao.csv` | uma linha por execução: modelo, semente, GPU, estado, épocas, tempo |
| `custo.py` | agrega por experimento, separa falhas, compara pares casados e o tempo por época |
| `resultado.txt` | a saída de `custo.py` |

## Como o tempo foi medido

O tempo de cada execução vai do início do treino ao fim da última época, com a validação de cada
época incluída. Entram as execuções `final` dos 13 experimentos do artigo e a ablação por *host* de
origem do exp. 2 (`cicids-entity-source-ablation`, 6 execuções de desenvolvimento em L4), que
sustenta o atalho de identidade no texto. Os *smoke tests* ficam de fora (0,44 h).

**Escopo** (conferido em 2026‑11‑19 contra o mapa de experimentos do `README.md` da raiz): cada grupo de execuções
bate com o desenho do experimento (3 sementes por célula, 6 nos exp. 7 e 11, mais as refeitas).
Ficam de fora as pastas de experimentos que não estão no artigo (001, 002, 008, 012, 014) e os
*probes* sintéticos da 003 (`probe-copy-L*`, `temporal-probe`), que rodaram em CPU e não aparecem no
texto. Os exp. 12 e 13 (016 e 017) não têm execuções de treino.

A análise da 004 diz que a ablação rodou em T4, mas o `run.json` das seis execuções registra uma L4
(24 GB). A tabela usa o registro. Ficam de fora também a preparação dos dados, a avaliação no teste, o benchmark de vazão e o
tempo ocioso das sessões do Colab.

**Validação dos tempos** (2026‑11‑19):

- O CSV, extraído de novo de `results/`, é idêntico ao da primeira extração.
- O tempo de relógio fica entre 1,00× e 1,52× a soma do tempo de treino e de validação registrado
  por época (mediana 1,045×). Os casos acima de 1,25× são execuções curtas com L = 1, nas quais a
  preparação inicial pesa mais. Nenhuma execução tem retomada que infle o tempo.
- Nos experimentos com `budget.json` (5 a 11), o tempo medido ficou abaixo do teto estimado.

## Preço

O treino rodou no Google Colab. O custo é o equivalente sob demanda na AWS, em us‑east‑1, Linux,
pela instância de uma GPU de cada tipo, e não um gasto real:

| GPU | Instância | US$/h |
| --- | --- | --- |
| NVIDIA T4 | g4dn.xlarge | 0,5260 |
| NVIDIA L4 | g6.xlarge | 0,8048 |

Os dois preços foram conferidos em 2026‑11‑19 no arquivo de preços sob demanda que a página oficial
de preços do EC2 carrega (`b0.p.awsstatic.com/pricing/2.0/meteredUnitMaps/ec2/.../US East (N.
Virginia)/Linux`, publicado em 2026‑11‑18). A equivalência é só da GPU: essas instâncias têm 16 GiB
de RAM, menos que o ambiente do Colab.

## Resultado

| | Horas de GPU | US$ |
| --- | --- | --- |
| Todas as execuções em GPU (294) | 77,0 | 60,70 |
| Sem MC (131, 5 falhas) | 35,8 | 28,25 |
| Com MC (130, 2 falhas) | 35,5 | 27,92 |
| Auxiliares, sem par (33) | 5,6 | 4,53 |

Mais 13 execuções em CPU local (exp. 1, L = 1 e 16), com 1,28 h, sem custo de nuvem. Os exp. 12 e
13 não treinam rede.

**Comparação com e sem MC**, em 124 pares casados (mesma configuração, célula, semente e GPU, as
duas execuções válidas): US$ 26,37 sem MC e US$ 26,59 com MC (+0,8%), com 1,0% mais épocas.

**Tempo por época**: o MC custa de 1% a 35% a mais por época (mediana 11%). Fica perto de 2% a 3%
em L = 4 096 e passa de 25% em janelas curtas (L = 1 a 256). No E2 (exp. 3 e 4), a parada
antecipada encerrou o MC antes (113 contra 136 e 131 contra 161 épocas), e por isso o MC custou
menos ali (−19% e −8%).

**Falhas** (contam no total e ficam fora dos pares):

- Exp. 1: GRU com L = 16, em CPU, sem época completa.
- Exp. 2: GRU com MC, interrompida.
- Exp. 5: RNN com MC, L = 4 096.
- Exp. 7: GRU, L = 4 096.
- Exp. 8: duas RNN que divergiram.
- Exp. 11: duas GRU, refeitas.
