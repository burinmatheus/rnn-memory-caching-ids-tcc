# Implementation Plan: Probe intercalado — memória seletiva da GRU com e sem cache

**Branch**: `main` | **Date**: 2026-10-19 | **Spec**: [spec.md](spec.md)

**Note**: plano copiado à mão do template, sem `setup-plan.sh` nem o hook de contexto (FR‑1501).

## Summary

A 015 cria um pacote novo, `src/ids_probe_interleave_experiment/`. A base é o probe exato da 007
em L = 256, instalado como na 014. Por cima dela, a 015 constrói, para cada K e partição, três
arrays pequenos:
- os K − 1 pares distratores de cada par;
- se cada distrator é positivo;
- o fluxo (host) de cada posição da janela de K·256 flows.

As janelas intercaladas são montadas no dispositivo, batch a batch, a partir dos arrays da 007, sem
materializar janelas de até 4 096 flows. O trainer, o avaliador, o `freeze`, a comparação e os
modelos da 007 não mudam: durante cada chamada, a 015 troca nos módulos da 007 a classe do perfil,
o carregador do probe e os batches (o desenho da 013). A inspeção do gate é nova, porque a posição
do gatilho do alvo varia por janela.

## Technical Context

- **Linguagem e dependências**: as da 007, sem dependência nova.
- **Dados**: a preparação da 005 e o probe da 007 em L = 256 (`probe-identity-L256.json`, sha256
  `07d56d34…`), gerado pelo commit `85d4300` e instalado pelo `install-probe`.
- **Experimentos**: `probe015-K1`, `probe015-K4` e `probe015-K16`, com `gru` e `gru_mc`, seeds
  42–47, 60 epochs e lr 1e‑3. São 36 runs.
- **Execução**: Colab L4, pelo notebook `notebooks/probe015/run_probe015.ipynb`, como na 014.
- **Custo**: cerca de 11 h de L4, confirmado pelo smoke (para acima de 20 h).
- **Testes**: `tests/probe015/`, com a fixture de probe da 007 em CPU e os seis invariantes de
  construção de US‑063.

## Constitution Check

- [x] **I / XVIII**: regra, construção, limiar e seeds fixados antes de qualquer número.
- [x] **II**: cada partição do probe intercalado usa só os pares da mesma partição; o Test é lido
      depois do `freeze`, uma vez por experimento, e a reutilização dos pares fica declarada.
- [x] **III**: GRU e GRU+MC com a mesma receita, orçamento, seeds e conjuntos.
- [x] **IV**: o cache não muda; a entrada ganha uma coluna, igual para os dois modelos.
- [x] **V / XIII**: os registros e a retomada da 007; a construção tem identidade selada.
- [x] **VI / XVI**: o smoke é `development`.
- [x] **IX**: as métricas da 007.
- [x] **XIV**: só arquivos novos.

Não há violação.

## Project Structure

```text
src/ids_probe_interleave_experiment/
├── __init__.py  __main__.py  cli.py
├── config.py      # perfil (bloco `interleave`), nomes probe015-K<K>, pins da 007 (R-01, R-02)
├── interleave.py  # construção, identidade selada e carga dos arrays intercalados (R-03)
├── loader.py      # tensores e batches intercalados no dispositivo (R-04)
├── stages.py      # install-probe, build-interleave e as etapas da 007 com as trocas (R-05)
├── inspection.py  # gate por segmento do gatilho do alvo e dos distratores (R-06)
└── summary.py     # K*, resultado, H-G, estabilidade (R-07)

configs/probe015/final/probe015-K{1,4,16}.json
configs/probe015/development/probe015-smoke.json
notebooks/probe015/run_probe015.ipynb
tests/probe015/{unit,integration}/
results/probe015/analysis.md
```

## Phase 0 / Phase 1

Ver [research.md](research.md), [data-model.md](data-model.md),
[contracts/cli.md](contracts/cli.md) e [quickstart.md](quickstart.md).

**Constitution Check depois do desenho**: continua sem violação.
