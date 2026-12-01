#!/usr/bin/env python3
"""Gera a narração (MP3) de cada Evangelho em data/evangelho/ que ainda não tem áudio.

Roda no GitHub Actions (edge-tts não é acessível de fora). Saída: evangelho/AAAA-MM-DD.mp3
Uso: python scripts/narrar_evangelho.py [AAAA-MM-DD ...]   (sem argumento: todos os que faltam)
"""
import asyncio, json, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VOZ = "pt-BR-AntonioNeural"
SEGUNDO = {"Mateus": "São Mateus", "Marcos": "São Marcos", "Lucas": "São Lucas", "João": "São João"}


def roteiro(ev):
    corpo = " ".join(t for _, t in ev["versiculos"])
    return f"Evangelho de Nosso Senhor Jesus Cristo segundo {SEGUNDO.get(ev['livro'], ev['livro'])}. {corpo} Palavra da Salvação."


async def narrar(ev, destino):
    import edge_tts
    await edge_tts.Communicate(roteiro(ev), VOZ, rate="-6%").save(str(destino))


def main():
    pasta = RAIZ / "evangelho"
    pasta.mkdir(exist_ok=True)
    pedidos = set(sys.argv[1:])
    for f in sorted((RAIZ / "data/evangelho").glob("*.json")):
        ev = json.loads(f.read_text())
        destino = pasta / f"{ev['data']}.mp3"
        if pedidos and ev["data"] not in pedidos:
            continue
        if destino.exists() and not pedidos:
            continue
        try:
            asyncio.run(narrar(ev, destino))
            print("narração:", destino.name, destino.stat().st_size, "bytes")
        except Exception as erro:
            print("narração falhou em", ev["data"], erro)


if __name__ == "__main__":
    main()
