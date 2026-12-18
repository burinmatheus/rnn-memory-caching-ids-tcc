# Memory Caching em redes neurais recorrentes para detecção de intrusões em redes

**Memória de longo alcance ou treino mais fácil?**

Material complementar do artigo de Trabalho de Conclusão de Curso de Matheus Marcelino Burin
(Ciência da Computação, UNIJUÍ, Santa Rosa/RS, 2026), sob orientação do Me. Mauricio dos Santos
Dessuy. Aqui estão as especificações, as análises seladas, o código e as configurações dos
experimentos que sustentam os resultados do artigo.

## Contexto

Um ataque em rede raramente está num único fluxo: varreduras, força bruta e botnets se espalham
por muitos fluxos ao longo do tempo. Redes neurais recorrentes (RNN) leem uma janela de fluxos em
ordem e, em princípio, podem usar esse histórico. Na prática, o estado de tamanho fixo de uma RNN
tem dificuldade com dependências longas, e mesmo células com portas, como a GRU, perdem informação
distante.

O **Memory Caching** (MC), proposto por Behrouz et al. (2026,
[arXiv:2602.24281](https://arxiv.org/abs/2602.24281)), ataca esse limite guardando os estados da
recorrência no fim de cada segmento da sequência e deixando o modelo consultar esse cache por
atenção. Este trabalho adapta o MC a uma RNN simples e a uma GRU, que classificam o fluxo mais
recente de uma janela, e pergunta:

> **O Memory Caching, adaptado a redes neurais recorrentes (RNN simples e GRU), melhora a detecção
> de intrusões em fluxos de rede? E, quando parece melhorar, o ganho vem de memória de longo
> alcance ou de um treino mais fácil?**

A pergunta se divide em três:

- **P1**: o MC melhora a detecção em dados reais de IDS?
- **P2**: o MC aumenta o alcance da memória, isto é, o maior comprimento de janela L em que o
  modelo ainda aprende uma dependência distante?
- **P3**: quando parece melhorar, o ganho é de memória ou de treino?

## Resposta curta

O MC **não melhorou a detecção** nos três conjuntos de dados reais testados (CICIDS2017,
CSE‑CIC‑IDS2018 corrigido e CTU‑13). Em dois casos o MC pareceu aumentar o alcance da memória, mas
o ganho sumiu quando o modelo sem MC recebeu mais orçamento de treino ou uma taxa de aprendizado
estável: até o maior L testado (4 096 fluxos), os dois modelos chegam ao mesmo alcance. O que o MC
muda é o treino: o modelo aprende mais rápido e, com a RNN simples, diverge menos. Os experimentos
de mecanismo mostram que o cache é usado na inferência, mas duplica o que o estado final já guarda.

## Os seis estudos

| Estudo | Pergunta | Célula | Dados | Resultado |
| --- | --- | --- | --- | --- |
| E1 | P1 | GRU | CICIDS2017 | efeito nulo |
| E2 | P1 | GRU e RNN | CSE‑CIC‑IDS2018 corrigido | ligeiramente pior, com o dataset no teto |
| E3 | P1 | RNN | CTU‑13, janela completa | os dois modelos saturam |
| E4 | P2 e P3 | GRU | *probe* de dependência plantada em tráfego benigno real | alcance igual até L = 4 096; o MC só acelera |
| E5 | P2 e P3 | RNN | CTU‑13, com o C&C como única pista distante | alcance igual até L = 4 096; com a mesma receita, desfecho misto e treino mais confiável |
| E6 | P3 | GRU | *probe* | o cache é usado, mas duplica o estado final |

Em cada experimento, o modelo base e o modelo com MC usam os mesmos dados, janelas, sementes,
pesos iniciais, lotes, função de perda, seleção e avaliação; a única diferença é o cache. As
hipóteses e a regra de decisão foram registradas na especificação antes dos resultados, e o
conjunto de teste foi lido uma vez, depois de congelado o protocolo.

## Numeração dos experimentos

No artigo, os experimentos são numerados de 1 a 13, na ordem dos estudos (Apêndice A). As pastas
mantêm o número da especificação no repositório de desenvolvimento:

| Estudo | Exp. no artigo | Pasta |
| --- | --- | --- |
| E1 | 1 | `estudos/E1-cicids2017-gru/003-protocolo-referencia` |
| E1 | 2 | `estudos/E1-cicids2017-gru/004-sequencias-por-host-e-embargo` |
| E2 | 3 | `estudos/E2-cicids2018-gru-e-rnn/005-gru` |
| E2 | 4 | `estudos/E2-cicids2018-gru-e-rnn/006-rnn` |
| E3 | 5 | `estudos/E3-ctu13-janela-completa-rnn/009-ctu13` |
| E4 | 6 | `estudos/E4-probe-alcance-gru/007-probe-plantado` |
| E4 | 7 | `estudos/E4-probe-alcance-gru/013-controle-de-orcamento` |
| E5 | 8 | `estudos/E5-ctu13-cc-rnn/010-so-o-cc` |
| E5 | 9 | `estudos/E5-ctu13-cc-rnn/011-rnn-estavel` |
| E5 | 10 | `estudos/E5-ctu13-cc-rnn/018-mesma-receita` |
| E6 | 11 | `estudos/E6-mecanismo-gru/015-selecao` |
| E6 | 12 | `estudos/E6-mecanismo-gru/016-uso-do-cache` |
| E6 | 13 | `estudos/E6-mecanismo-gru/017-substituicao` |

## Estrutura

| Caminho | Conteúdo |
| --- | --- |
| `estudos/E*/NNN-*/spec/` | especificação de cada experimento: pergunta, hipóteses, regra de decisão, plano e modelo de dados |
| `estudos/E*/NNN-*/resultados/` | análise, revisão final de conformidade (gate 5) e resumos selados (CSV e JSON) |
| `codigo/` | código científico dos experimentos (Python e PyTorch) |
| `configs/` | perfis finais de cada grade de execução |
| `referencias/` | princípios do projeto (`constituicao.md`), adaptação do MC (`memory-caching-adaptation.md`), decisões de arquitetura (`adr/`) e documentação dos datasets (`datasets/`) |
| `custo/` | tempo de treino de cada execução final e custo equivalente na AWS |
| `MANIFEST.tsv` | cada arquivo copiado, com o caminho de origem e o sha256 |
| `verificar.py` | conferência da integridade (abaixo) |
| `LICENSE` | licença MIT |

As especificações e as análises foram escritas durante a pesquisa e mantêm os termos de trabalho
(por exemplo, *flow*, *seed*, *Train*, *Validation* e *Test*).

## Verificar a integridade

Este material é uma cópia do repositório de desenvolvimento. Cada arquivo copiado está em
`MANIFEST.tsv`, com o caminho de origem e o sha256 no momento da cópia. Para conferir:

```bash
python3 verificar.py
```

O script usa só a biblioteca padrão do Python e confere:

1. os 345 hashes do `MANIFEST.tsv`;
2. a cadeia das decisões seladas: cada perfil em `configs/` que declara `gate.decision_sha256`
   aponta para um `gate-decision.json` em `estudos/` com esse hash, e o `evidence_sha256` da
   decisão aponta para o `gate-evidence.json` ao lado.

Os hashes de identidade dos dados (admissão, partição e pré‑processamento) só se conferem com os
conjuntos de dados baixados, rodando o código de admissão.

## Dados

Os conjuntos de dados não estão aqui, pelo tamanho e pelas licenças. São públicos:

- **CICIDS2017** e **CSE‑CIC‑IDS2018** (versão corrigida de Liu et al., IEEE CNS 2022): fontes e
  versões em `referencias/datasets/`;
- **CTU‑13**: fonte, cenários e rótulos em
  `estudos/E3-ctu13-janela-completa-rnn/009-ctu13/spec/research.md` e em
  `configs/ctu009/admission.json`.

Também não estão aqui os registros completos das execuções (checkpoints, históricos e predições).

## Código

`codigo/` é o código como foi executado, com Python ≥ 3.12; as dependências estão em
`requirements.txt`. As grades finais rodaram no Google Colab, em GPUs T4 e L4. Os pacotes dependem
uns dos outros, então rodam juntos, com `codigo/` no `PYTHONPATH`:

```bash
pip install -r requirements.txt
PYTHONPATH=codigo python3 -c "import ids_experiment.models.gru_memory_caching"
```

| Pacote | Uso |
| --- | --- |
| `ids_experiment` | base: dados, janelas, GRU e GRU+MC, treino, avaliação e registros (E1 e E2) |
| `ids_rnn_experiment` | RNN e RNN+MC (E2 e os estudos com RNN) |
| `ids_ctu13_experiment`, `ids_ctu13_sparse_experiment`, `ids_ctu13_stability_experiment`, `ids_ctu13_mc_recipe_experiment` | CTU‑13 (E3 e E5) |
| `ids_unraveled_experiment` | admissão, partição, carregamento, gate e treino por *host*, reutilizados pelos pacotes do CTU‑13 (criado para um conjunto de dados descartado na pesquisa) |
| `ids_probe_experiment`, `ids_probe_budget_experiment` | *probe* de dependência plantada (E4) |
| `ids_probe_interleave_experiment`, `ids_cache_intervention_experiment`, `ids_state_probe_experiment` | mecanismo do cache (E6) |

Os módulos `experiments/tracking*.py` e `mlflow_transport.py` só projetam os registros já gravados
num servidor MLflow local (127.0.0.1) e não entram no resultado científico.

Limitação conhecida: a PR‑AUC, a ROC‑AUC e o limiar de F1 máximo são calculados sobre a sigmoid
dos logits, que satura em 1,0 acima de logit ≈ 36,7 em float64. Isso não afetou os resultados: o
maior logit nas predições de teste é 22,48.

## Licença

[MIT](LICENSE). Os conjuntos de dados citados não fazem parte deste repositório e seguem as
licenças das suas fontes.
