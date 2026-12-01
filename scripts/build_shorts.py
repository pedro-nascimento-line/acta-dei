#!/usr/bin/env python3
"""Central dos Shorts: actadei.com.br/assets/shorts/ (fora do Google).

Lista todos os vídeos prontos (posts/AAAA-MM-DD/reel.mp4), do mais novo ao mais antigo, com:
o vídeo, o botão de baixar, o título, a descrição e as tags prontos para copiar, e a marcação
"já postei" (fica guardada no aparelho de quem marcou).

Textos: posts/AAAA-MM-DD/youtube.txt (escrito pela tarefa diária). Para os vídeos antigos, sem
youtube.txt, os textos saem do post.json. O link da descrição aponta para a página completa do
tema quando ela já existe; senão, para o início do site.

Chamado por build_site.py (main(pubs)); também roda sozinho.
"""
import html, json, re
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SITE = "https://actadei.com.br"
BRT = timezone(timedelta(hours=-3))
PASTA = {"milagre": "milagres", "santo": "santos", "celebracao": "santos"}
e = html.escape

TAGS = {
    "milagre": "milagre, milagres, Santa Igreja Católica, igreja católica, fé católica, catolicismo, santos católicos, história da Igreja, Acta Dei",
    "santo": "santo do dia, santos católicos, vida dos santos, Santa Igreja Católica, igreja católica, fé católica, catolicismo, história da Igreja, Acta Dei",
}
# Vídeos da fase Instagram que NÃO vão para o YouTube (revisão de 01/12/2026):
# antes de 12/11 as imagens não eram escolhidas por cena (ex.: Santarém com fotos de Lanciano);
# nos demais, alguma cena saiu preta ou fora do tema.
INICIO = "2026-11-12"
FORA = {
    "2026-11-22": "cena 2 com uma pintura de Nossa Senhora fora do tema",
    "2026-11-24": "cena 2 sem imagem (tela preta)",
    "2026-11-29": "cena 2 com desenho genérico",
    "2026-12-01": "cenas com prédios e murais sem relação direta",
}
HASH = {"milagre": "#Shorts #milagre #igrejacatolica #fecatolica", "santo": "#Shorts #santododia #igrejacatolica #fecatolica"}


def ler_youtube(txt):
    """TÍTULO: … / DESCRIÇÃO: (linhas) / TAGS: … / AO PUBLICAR: …"""
    t = {"titulo": "", "descricao": "", "tags": ""}
    atual = None
    for linha in txt.splitlines():
        m = re.match(r"^\s*(T[ÍI]TULO|DESCRI[ÇC][ÃA]O|TAGS|AO PUBLICAR)\s*:\s*(.*)$", linha, re.I)
        if m:
            chave = m.group(1).upper()
            atual = "titulo" if chave.startswith("T") and "TAG" not in chave else "descricao" if chave.startswith("D") else "tags" if chave.startswith("TAG") else None
            if atual and m.group(2).strip():
                t[atual] += m.group(2).strip()
            continue
        if atual == "descricao":
            t["descricao"] += ("\n" if t["descricao"] else "") + linha.rstrip()
    t["descricao"] = t["descricao"].strip()
    return t


def gerar_textos(post, pag=None):
    tipo = "milagre" if post.get("tipo") == "milagre" else "santo"
    titulo = post.get("titulo", "Acta Dei")
    if pag:  # o resumo da página completa
        corpo = pag["resumo"]
    elif post.get("cards"):  # o 1º parágrafo do 1º card do Instagram (escrito com números, não por extenso)
        corpo = post["cards"][0].get("texto", "").split("\n\n")[0].strip()
    else:
        cenas = [(c.get("texto") if isinstance(c, dict) else c) for c in (post.get("reel") or [])]
        corpo = " ".join(c.strip() for c in cenas[:3] if c) or post.get("subtitulo", "")
    desc = f"{corpo}\nHistória completa, fotos e fontes: {SITE}/\nNarração com voz sintética. Imagens do Wikimedia Commons (créditos no site).\n{HASH[tipo]}"
    nome = re.split(r"[:,]", titulo)[0].strip()
    extra = "milagre eucarístico, Eucaristia, " if re.search(r"Eucar|h[óo]stia|ostens", titulo + " " + corpo, re.I) else ""
    return {"titulo": f"{titulo} #Shorts"[:100], "descricao": desc, "tags": f"{nome}, {extra}{TAGS[tipo]}"}


def main(pubs=None):
    if pubs is None:
        pubs = {}
        for f in (RAIZ / "data/paginas").glob("*.json"):
            p = json.loads(f.read_text())
            pubs[p["slug"]] = p
    por_data = {p["data"]: p for p in pubs.values()}
    hoje = datetime.now(BRT).strftime("%Y-%m-%d")
    itens = []
    for pasta in sorted((RAIZ / "posts").glob("????-??-??"), reverse=True):
        if pasta.name > hoje or pasta.name < INICIO or pasta.name in FORA:
            continue
        if not (pasta / "reel.mp4").exists() or not (pasta / "post.json").exists():
            continue
        post = json.loads((pasta / "post.json").read_text())
        pag = por_data.get(pasta.name)
        yt = pasta / "youtube.txt"
        t = ler_youtube(yt.read_text()) if yt.exists() else gerar_textos(post, pag)
        link = f"{SITE}/{PASTA[pag['tipo']]}/{pag['slug']}.html" if pag else f"{SITE}/"
        t["descricao"] = re.sub(r"(Hist[óo]ria completa[^:]*:\s*)\S+", lambda m: m.group(1) + link, t["descricao"])
        if link not in t["descricao"]:
            t["descricao"] += f"\nMais no site: {link}"
        capa = f"/posts/{pasta.name}/reel_capa.jpg" if (pasta / "reel_capa.jpg").exists() else ""
        itens.append((pasta.name, post.get("titulo", ""), t, capa))

    blocos = []
    for dia, tit, t, capa in itens:
        d = datetime.strptime(dia, "%Y-%m-%d").strftime("%d/%m/%Y")
        poster = f' poster="{capa}"' if capa else ""
        blocos.append(f"""<article class="sh" data-id="{dia}">
<div class="sh-v"><video controls preload="none"{poster} src="/posts/{dia}/reel.mp4"></video></div>
<div class="sh-t"><div class="sh-cab"><span class="sh-d">{d}</span><label class="sh-ok"><input type="checkbox"> já postei</label></div>
<h3>{e(tit)}</h3>
<a class="btn" href="/posts/{dia}/reel.mp4" download="actadei-{dia}.mp4">Baixar o vídeo</a>
<div class="campo"><b>Título</b><button type="button" class="cp">Copiar</button><textarea readonly rows="2">{e(t['titulo'])}</textarea></div>
<div class="campo"><b>Descrição</b><button type="button" class="cp">Copiar</button><textarea readonly rows="6">{e(t['descricao'])}</textarea></div>
<div class="campo"><b>Tags</b><button type="button" class="cp">Copiar</button><textarea readonly rows="2">{e(t['tags'])}</textarea></div>
</div></article>""")

    doc = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>Central dos Shorts · Acta Dei</title><link rel="icon" href="/brand/logo_avatar_claro_1080.png"><link rel="stylesheet" href="/assets/estilo.css">
<style>
.sh{{display:grid;grid-template-columns:260px 1fr;gap:26px;background:var(--paper);border:1px solid var(--line);border-radius:8px;padding:20px;margin:0 0 22px}}
.sh.feito{{opacity:.55}}.sh-v video{{width:100%;aspect-ratio:9/16;background:#000;border-radius:6px}}
.sh-cab{{display:flex;justify-content:space-between;align-items:center;font:600 13px Inter,sans-serif;color:var(--grey)}}
.sh-ok{{cursor:pointer;color:var(--char)}}.sh-ok input{{width:18px;height:18px;vertical-align:-3px;margin-right:6px}}
.sh h3{{font:700 22px/1.25 Cinzel,serif;margin:8px 0 14px}}
.campo{{margin-top:16px;position:relative}}.campo b{{font:600 12px Inter,sans-serif;letter-spacing:.1em;text-transform:uppercase;color:var(--red)}}
.campo textarea{{display:block;width:100%;margin-top:6px;font:400 14px/1.5 Inter,sans-serif;border:1px solid var(--line);border-radius:4px;padding:10px;background:#fff;resize:vertical}}
.cp{{position:absolute;right:0;top:-4px;font:600 11px Inter,sans-serif;letter-spacing:.08em;text-transform:uppercase;background:var(--char);color:#fff;border:0;border-radius:4px;padding:6px 10px;cursor:pointer}}
.guia{{background:#EFE6D6;border-radius:8px;padding:18px 24px;margin:26px 0;font:400 15px/1.6 Inter,sans-serif}}.guia ol{{margin:8px 0 0;padding-left:20px}}
@media(max-width:700px){{.sh{{grid-template-columns:1fr}}.sh-v video{{max-height:70vh}}}}
</style></head><body>
<header class="top"><div class="in"><a class="marca" href="/"><img src="/brand/logo_avatar_claro_1080.png" alt=""><div><b>ACTA DEI</b><span>Central dos Shorts</span></div></a></div></header><main><div class="wrap">
<section class="lista-cab"><h1>Central dos Shorts</h1><p>{len(itens)} vídeos prontos para o YouTube · página fora do Google</p></section>
<div class="guia"><b>Como postar</b><ol>
<li>Toque em <b>Baixar o vídeo</b>.</li>
<li>No YouTube (app ou Studio), toque em <b>+ › Criar Short › Enviar</b> e escolha o vídeo baixado.</li>
<li>Cole o <b>título</b>, a <b>descrição</b> e as <b>tags</b> com os botões Copiar.</li>
<li>Marque <b>Conteúdo alterado ou sintético: Sim</b> (a narração é voz sintética) e <b>Não é conteúdo para crianças</b>.</li>
<li>Publique ou programe e volte aqui para marcar <b>já postei</b>.</li></ol></div>
{''.join(blocos)}
</div></main>
<script>
var K='actadei-shorts';var feitos={{}};try{{feitos=JSON.parse(localStorage.getItem(K)||'{{}}')}}catch(e){{}}
document.querySelectorAll('.sh').forEach(function(a){{var c=a.querySelector('input'),id=a.dataset.id;c.checked=!!feitos[id];a.classList.toggle('feito',c.checked);
c.addEventListener('change',function(){{feitos[id]=c.checked;a.classList.toggle('feito',c.checked);try{{localStorage.setItem(K,JSON.stringify(feitos))}}catch(e){{}}}});}});
document.querySelectorAll('.cp').forEach(function(b){{b.addEventListener('click',function(){{var t=b.parentNode.querySelector('textarea');t.select();
(navigator.clipboard?navigator.clipboard.writeText(t.value):Promise.reject()).catch(function(){{document.execCommand('copy')}});b.textContent='Copiado';setTimeout(function(){{b.textContent='Copiar'}},1500);}});}});
</script></body></html>"""
    (RAIZ / "assets/shorts").mkdir(parents=True, exist_ok=True)
    (RAIZ / "assets/shorts/index.html").write_text(doc)
    print(f"shorts: {len(itens)} vídeos na central")


if __name__ == "__main__":
    main()
