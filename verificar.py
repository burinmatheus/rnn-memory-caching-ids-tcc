"""Confere a integridade do material: os hashes do MANIFEST e a cadeia de decisões dos gates.

Uso (na raiz deste repositório):  python3 verificar.py

1. Cada arquivo listado em MANIFEST.tsv existe e tem o sha256 registrado no momento da cópia.
2. Cada perfil em configs/ que declara `gate.decision_sha256` aponta para um gate-decision.json
   presente em estudos/ com esse hash, e o `evidence_sha256` dessa decisão aponta para o
   gate-evidence.json ao lado dela.

Os hashes de identidade dos dados (admission, split, preprocessor, portable_identity) só podem ser
conferidos com os conjuntos de dados baixados, rodando o código de admissão; não entram aqui.
Sai com código 1 se algo não bater.
"""

import csv
import hashlib
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent


def sha256(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


def main() -> int:
    erros = []

    with open(RAIZ / "MANIFEST.tsv", newline="", encoding="utf-8") as f:
        linhas = list(csv.DictReader(f, delimiter="\t"))
    for linha in linhas:
        arquivo = RAIZ / linha["destino"]
        if not arquivo.is_file():
            erros.append(f"ausente: {linha['destino']}")
        elif sha256(arquivo) != linha["sha256"]:
            erros.append(f"hash diferente: {linha['destino']}")
    print(f"MANIFEST: {len(linhas)} arquivos conferidos")

    decisoes = {sha256(p): p for p in RAIZ.glob("estudos/**/gate-decision.json")}
    perfis = 0
    for perfil in sorted(RAIZ.glob("configs/**/*.json")):
        gate = json.loads(perfil.read_text(encoding="utf-8")).get("gate") or {}
        esperado = gate.get("decision_sha256")
        if not esperado:
            continue
        perfis += 1
        decisao = decisoes.get(esperado)
        if decisao is None:
            erros.append(f"{perfil.relative_to(RAIZ)}: nenhuma gate-decision.json com {esperado[:12]}…")
            continue
        evidencia = decisao.with_name("gate-evidence.json")
        hash_evidencia = json.loads(decisao.read_text(encoding="utf-8"))["evidence_sha256"]
        if not evidencia.is_file() or sha256(evidencia) != hash_evidencia:
            erros.append(f"{decisao.relative_to(RAIZ)}: evidência ausente ou com hash diferente")
    print(f"Gates: {perfis} perfis com decisão selada, {len(decisoes)} decisões conferidas")

    for erro in erros:
        print("ERRO:", erro)
    print("OK" if not erros else f"{len(erros)} erro(s)")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
