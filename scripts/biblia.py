#!/usr/bin/env python3
"""Evangelhos na tradução do Pe. Antônio Pereira de Figueiredo (domínio público).

Fonte: OCR da edição de Londres, 1828 (archive.org, santabibliaconte00pere), em
data/biblia/figueiredo_1828.txt (ou na raiz do repositório). O OCR tem grafia antiga,
sem acentos e com erros de leitura: este script só separa os versículos. A tarefa diária
atualiza a ortografia e corrige o OCR à mão, sem trocar palavras do tradutor.

Uso:
  python scripts/biblia.py "Lc 10,21-24"          → versículos (texto do OCR, limpo)
  python scripts/biblia.py "Mt 9,35-10,1.5-8" --json
  python scripts/biblia.py --gerar                 → grava data/biblia/evangelhos_figueiredo.json
"""
import json, re, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "data/biblia/evangelhos_figueiredo.json"
LIVROS = [("Mt", "MATTHEUS"), ("Mc", "MARCOS"), ("Lc", "LUCAS"), ("Jo", "JOAO")]
NOMES = {"Mt": "Mateus", "Mc": "Marcos", "Lc": "Lucas", "Jo": "João"}
ROMANOS = {r: i for i, r in enumerate("I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX XXI XXII XXIII XXIV XXV XXVI XXVII XXVIII".split(), 1)}


def fonte():
    for p in (RAIZ / "data/biblia/figueiredo_1828.txt", RAIZ / "figueiredo_1828.txt"):
        if p.exists():
            return p
    sys.exit("figueiredo_1828.txt não encontrado")


def limpar(t):
    t = t.replace("¬", "-")
    t = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", t)          # hifenização no fim da linha
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\s+([:;,.?!])", r"\1", t)
    return t.strip()


def gerar():
    linhas = fonte().read_text(encoding="utf-8", errors="replace").split("\n")
    # início de cada Evangelho: "O SANTO EVANGELHO" seguido, em até 6 linhas, de "SEGUNDO S. <NOME>"
    inicios = []
    for i, l in enumerate(linhas):
        if "SANTO" in l and "EVANGELHO" in l:
            bloco = " ".join(linhas[i:i + 6]).upper()
            for sig, nome in LIVROS:
                if "SEGUNDO" in bloco and nome in bloco.replace("Ã", "A"):
                    if not any(s == sig for s, _ in inicios):
                        inicios.append((sig, i))
    fim = next(i for i, l in enumerate(linhas) if l.strip().startswith("ACTOS") and i > inicios[-1][1])
    limites = [(s, a, (inicios[k + 1][1] if k + 1 < len(inicios) else fim)) for k, (s, a) in enumerate(inicios)]
    biblia = {}
    for sig, a, b in limites:
        caps, atual, buf = {}, None, []
        for l in linhas[a:b]:
            if re.match(r"^\s*CAP[I1l]TULO\b", l):          # o OCR às vezes lê CAP1TULO, XE, x:
                if atual:
                    caps[atual] = buf
                atual, buf = (atual or 0) + 1, []
                continue
            if atual:
                buf.append(l)
        if atual:
            caps[atual] = buf
        livro = {}
        for c, ls in caps.items():
            texto = "\n".join(ls)
            # números de versículo lidos com letras ou separados ("lO", "1O", "3 1")
            def _num(m):
                d = m.group(1).replace("l", "1").replace("I", "1").replace("O", "0").replace(" ", "")
                return "\n" + d + "  "
            texto = re.sub(r"\n\s*((?=[0-9lIO ]*[0-9])[0-9lIO] ?[0-9lIO]?)\s{2,}(?=\S)", _num, "\n" + texto)
            # cabeçalhos de página e números soltos
            texto = re.sub(r"\n\s*(S\.\s*(MATTHEUS|MARCOS|LUCAS|JO[AÃ]O)|CAP\.?\s*[IVXL]+\.?)[^\n]*", "\n", texto)
            partes = re.split(r"\n\s*(\d{1,2})\s{1,3}(?=[A-Z0-9ÁÉÍÓÚÂÊÔÃÕÇa-z])", "\n" + texto)
            vers, esperado = {}, 2
            corpo1 = partes[0]
            # versículo 1: depois do sumário do capítulo (primeiro parágrafo) vem o texto
            pars = [p for p in re.split(r"\n\s*\n", corpo1.strip()) if p.strip()]
            v1 = " ".join(pars[1:]) if len(pars) > 1 else (pars[0] if pars else "")
            vers[1] = limpar(v1)
            resto = partes[1:]
            atualv, acc = None, []
            for k in range(0, len(resto), 2):
                n, t = int(resto[k]), resto[k + 1]
                if esperado <= n <= esperado + 3:
                    if atualv:
                        vers[atualv] = limpar("\n".join(acc))
                    atualv, acc, esperado = n, [t], n + 1
                elif atualv:
                    acc.append(f"{n} {t}")
            if atualv:
                vers[atualv] = limpar("\n".join(acc))
            livro[str(c)] = {str(k): v for k, v in vers.items()}
        biblia[sig] = livro
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(biblia, ensure_ascii=False, indent=0))
    for sig in biblia:
        print(sig, len(biblia[sig]), "capítulos", sum(len(v) for v in biblia[sig].values()), "versículos")


def carregar():
    if not SAIDA.exists():
        gerar()
    return json.loads(SAIDA.read_text())


def intervalo(ref):
    """'Lc 10,21-24' | 'Mt 9,35-10,1.5-8' | 'Jo 1,1-5.9-14' → (sigla, [(cap, vers), ...])"""
    ref = ref.replace("–", "-").replace(" ", "", 1).strip()
    m = re.match(r"^([1-3]?[A-Za-zÀ-ú]+)\s*(.+)$", ref)
    sig = {"Mt": "Mt", "Mc": "Mc", "Lc": "Lc", "Jo": "Jo"}.get(m.group(1)[:2].capitalize())
    if not sig:
        sys.exit(f"só os quatro Evangelhos: {ref}")
    corpo, saida, cap = m.group(2).replace(" ", ""), [], None
    for peca in corpo.split("."):
        peca = re.sub(r"(\d)[a-d]\b", r"\1", peca)
        if "-" in peca:
            ini, fim_ = peca.split("-", 1)
        else:
            ini, fim_ = peca, peca
        if "," in ini:
            cap, ini = ini.split(",")
        c_ini, v_ini = int(cap), int(ini)
        if "," in fim_:
            c_fim, v_fim = map(int, fim_.split(","))
        else:
            c_fim, v_fim = c_ini, int(fim_)
        c, v = c_ini, v_ini
        while (c, v) <= (c_fim, v_fim):
            saida.append((c, v))
            v += 1
            if c < c_fim and str(v) not in BIBLIA[sig].get(str(c), {}):
                c, v = c + 1, 1
        cap = str(c_fim)
    return sig, saida


if __name__ == "__main__":
    if "--gerar" in sys.argv:
        gerar(); sys.exit()
    BIBLIA = carregar()
    ref = next(a for a in sys.argv[1:] if not a.startswith("--"))
    sig, lista = intervalo(ref)
    vs = [{"cap": c, "v": v, "texto": BIBLIA[sig].get(str(c), {}).get(str(v), "[versículo não encontrado no OCR]")} for c, v in lista]
    if "--json" in sys.argv:
        print(json.dumps({"livro": NOMES[sig], "ref": ref, "versiculos": vs}, ensure_ascii=False, indent=1))
    else:
        for x in vs:
            print(f"{x['cap']},{x['v']} {x['texto']}")
