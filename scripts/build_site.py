#!/usr/bin/env python3
"""Gera o site actadei.com.br a partir dos dados do repositório.

Entradas
  data/paginas/<slug>.json     página completa de um milagre, santo ou celebração
  data/evangelho/AAAA-MM-DD.json  Evangelho do dia (texto Figueiredo com ortografia atualizada)
  site/estilo.css              folha de estilo (aprovada na prévia de 01/12/2026)

Saídas (na raiz, servidas pelo GitHub Pages)
  index.html, milagres/, santos/, evangelho/, assets/estilo.css, sitemap.xml, robots.txt, mapa/index.html

Formato de data/paginas/<slug>.json
  slug, tipo ("milagre" | "santo" | "celebracao"), data (AAAA-MM-DD da 1ª publicação),
  titulo, selo, sub, descricao, resumo, cartao {meta, texto}, capa {img, credito, pos (opcional, ex. "center 15%")},
  secoes [{id, titulo, html}], decisao (html), decisao_extra (html),
  linha [[quando, texto]], galeria [{img, alt, credito}], videos [{id, titulo, canal}],
  visitar {html, lat, lon, maps}, faq [[pergunta, resposta]], fontes [html],
  ficha [[rótulo, valor]], relacionados [slug], id_milagre (liga ao mapa)

Formato de data/evangelho/AAAA-MM-DD.json
  data, referencia ("Lucas 10,21-24"), livro ("Lucas"), ref_curta ("Lc 10,21-24"), celebracao,
  leituras, destaque (frase do cartão), versiculos [[n, texto]], fato [parágrafos], fato_fontes,
  santo (slug da página do santo do dia, opcional), santo_nome, santo_meta
"""
import html, json, re
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SITE = "https://actadei.com.br"
BRT = timezone(timedelta(hours=-3))
MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()
SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
PASTA = {"milagre": "milagres", "santo": "santos", "celebracao": "santos"}
SELO = {"milagre": "Milagre", "santo": "Santo", "celebracao": "Celebração"}
e = html.escape


def data_extenso(iso, semana=True):
    d = datetime.strptime(iso, "%Y-%m-%d")
    dia = "1º" if d.day == 1 else str(d.day)
    s = f"{dia} de {MESES[d.month - 1]} de {d.year}"
    return f"{SEMANA[d.weekday()]}, {s}" if semana else s


def cab(titulo, desc, ativo="", url="/", img=None, jsonld=None):
    menu = [("Hoje", "/"), ("Milagres", "/milagres/"), ("Santos", "/santos/"), ("Evangelho", "/evangelho/"), ("Mapa", "/mapa/")]
    nav = "".join(f'<a href="{h}"{" class=on" if t == ativo else ""}>{t}</a>' for t, h in menu)
    og = f'<meta property="og:image" content="{SITE}{img}">' if img else ""
    ld = f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>' if jsonld else ""
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(titulo)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{SITE}{url}">
<meta property="og:title" content="{e(titulo)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{SITE}{url}"><meta property="og:type" content="article">{og}
<meta name="theme-color" content="#26221E"><link rel="icon" href="/brand/logo_avatar_claro_1080.png"><link rel="stylesheet" href="/assets/estilo.css">{ld}</head><body>
<header class="top"><div class="in"><a class="marca" href="/"><img src="/brand/logo_avatar_claro_1080.png" alt=""><div><b>ACTA DEI</b><span>Mistérios da fé, documentados</span></div></a><nav class="menu">{nav}</nav></div></header><main>"""


ROD = """</main><footer class="rod"><div class="in"><div><b>ACTA DEI</b>Mysterium Fidei · Milagres reconhecidos pela Santa Igreja Católica, o santo do dia e o Evangelho.<br><a href="https://www.youtube.com/@ActaDei">YouTube · @ActaDei</a></div>
<div>Imagens do Wikimedia Commons com licença livre e crédito ao autor.<br>Textos bíblicos: tradução do Pe. Antônio Pereira de Figueiredo (domínio público), ortografia atualizada.</div></div></footer></body></html>"""


def url_pagina(p):
    return f"/{PASTA[p['tipo']]}/{p['slug']}.html"


def cartao(p, selo=None):
    img = p["capa"]["img"]
    return (f'<a class="card" href="{url_pagina(p)}"><div class="foto" style="background-image:url(\'{img}\')"><span class="selo">{e(selo or SELO[p["tipo"]])}</span></div>'
            f'<div class="tx"><h3>{e(p["titulo"])}</h3><div class="meta">{e(p["cartao"]["meta"])}</div><p>{e(p["cartao"]["texto"])}</p>'
            f'<span class="ler">Ler a história completa →</span></div></a>')


def cartao_ev(ev):
    return (f'<a class="card ev" href="/evangelho/{ev["data"]}.html"><div class="foto"><span class="selo ev">Evangelho do dia</span><q>{e(ev["destaque"])}</q></div>'
            f'<div class="tx"><h3>{e(ev["ref_curta"].replace("Lc", "Lucas").replace("Mt", "Mateus").replace("Mc", "Marcos").replace("Jo", "João"))}</h3>'
            f'<div class="meta">{e(ev["celebracao"])}</div><p>{e(ev.get("resumo") or "Texto completo dos versículos e narração.")}</p><span class="ler">Ler e ouvir →</span></div></a>')


def pagina(p, todas):
    secs = list(p.get("secoes", []))
    toc = [(s["id"], s["titulo"]) for s in secs]
    corpo = [f'<p class="resumo"><span class="cz">Em resumo</span>{e(p["resumo"])}</p>']
    for s in secs:
        corpo.append(f'<h2 id="{s["id"]}">{e(s["titulo"])}</h2>\n{s["html"]}')
    if p.get("decisao"):
        t = "O que a Santa Igreja Católica decidiu" if p["tipo"] == "milagre" else "Reconhecimento da Santa Igreja Católica"
        corpo.append(f'<h2 id="decisao">{t}</h2>\n<div class="decisao"><p>{p["decisao"]}</p></div>\n{p.get("decisao_extra", "")}')
        toc.append(("decisao", "O que a Igreja decidiu" if p["tipo"] == "milagre" else "Reconhecimento"))
    if p.get("linha"):
        corpo.append('<h2 id="linha">Linha do tempo</h2>\n<ul class="tl">' + "".join(f"<li><b>{e(a)}</b>{e(b)}</li>" for a, b in p["linha"]) + "</ul>")
        toc.append(("linha", "Linha do tempo"))
    if p.get("galeria"):
        corpo.append('<h2 id="fotos">Fotos</h2>\n<div class="galeria">' + "".join(
            f'<figure><img src="{g["img"]}" alt="{e(g["alt"])}" loading="lazy"><figcaption>{e(g["credito"])}</figcaption></figure>' for g in p["galeria"]) + "</div>")
        toc.append(("fotos", "Fotos"))
    if p.get("videos"):
        corpo.append('<h2 id="videos">Vídeos</h2>\n<div class="vids">' + "".join(
            f'<a class="vid" href="https://www.youtube.com/watch?v={v["id"]}" target="_blank" rel="noopener"><div class="th" style="background-image:url(\'https://i.ytimg.com/vi/{v["id"]}/hqdefault.jpg\')"></div><b>{e(v["titulo"])}</b><i>{e(v["canal"])} · YouTube</i></a>'
            for v in p["videos"]) + '</div>\n<p class="nota">Vídeos públicos de canais de terceiros. Abrem no YouTube.</p>')
        toc.append(("videos", "Vídeos"))
    vis = p.get("visitar")
    if vis:
        corpo.append(f'<h2 id="visitar">Como visitar</h2>\n{vis["html"]}' + ('<div id="mini"></div>' if vis.get("lat") else "")
                     + (f'<a class="btn sec" href="https://www.google.com/maps/search/?api=1&query={e(vis["maps"])}" target="_blank" rel="noopener">Abrir no Google Maps</a>' if vis.get("maps") else ""))
        toc.append(("visitar", "Como visitar"))
    if p.get("faq"):
        corpo.append('<h2 id="perguntas">Perguntas frequentes</h2>\n' + "".join(f"<details><summary>{e(q)}</summary><p>{a}</p></details>" for q, a in p["faq"]))
        toc.append(("perguntas", "Perguntas frequentes"))
    corpo.append('<h2 id="fontes">Fontes</h2>\n<ol class="fontes">' + "".join(f"<li>{f}</li>" for f in p["fontes"]) + "</ol>")
    toc.append(("fontes", "Fontes"))

    ficha = "".join(f"<dt>{e(a)}</dt><dd>{e(b)}</dd>" for a, b in p.get("ficha", []))
    mapa_btn = '<a class="btn" href="/mapa/" style="width:100%;text-align:center">Ver no mapa dos milagres</a>' if p["tipo"] == "milagre" else ""
    aside = (f'<aside class="ficha"><div class="box"><h4>Ficha</h4><dl>{ficha}</dl></div>'
             f'<div class="box"><h4>Nesta página</h4><ol>' + "".join(f'<li><a href="#{i}">{e(t)}</a></li>' for i, t in toc) + f"</ol></div>{mapa_btn}</aside>")

    rel = [todas[s] for s in p.get("relacionados", []) if s in todas and s != p["slug"]]
    if len(rel) < 3:
        rel += [q for q in sorted(todas.values(), key=lambda q: q["data"], reverse=True) if q["slug"] != p["slug"] and q not in rel][: 3 - len(rel)]
    leia = '<section class="leia"><div class="secao-t"><h2>Leia também</h2></div><div class="grade tres">' + "".join(cartao(q) for q in rel[:3]) + "</div></section>"

    mapa_js = ""
    if vis and vis.get("lat"):
        la, lo = vis["lat"], vis["lon"]
        mapa_js = ('<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"><script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>'
                   f"<script>var m=L.map('mini',{{scrollWheelZoom:false}}).setView([{la},{lo}],15);L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png',{{attribution:'&copy; OpenStreetMap'}}).addTo(m);L.marker([{la},{lo}]).addTo(m);</script>")

    ld = {"@context": "https://schema.org", "@type": "Article", "headline": p["titulo"], "description": p["descricao"],
          "image": SITE + p["capa"]["img"], "datePublished": p["data"], "dateModified": p.get("atualizado", p["data"]),
          "inLanguage": "pt-BR", "author": {"@type": "Organization", "name": "Acta Dei"},
          "publisher": {"@type": "Organization", "name": "Acta Dei", "logo": {"@type": "ImageObject", "url": SITE + "/brand/logo_avatar_claro_1080.png"}},
          "mainEntityOfPage": SITE + url_pagina(p)}
    ativo = "Milagres" if p["tipo"] == "milagre" else "Santos"
    return (cab(f'{p["titulo"]} · Acta Dei', p["descricao"], ativo, url_pagina(p), p["capa"]["img"], ld)
            + f'\n<section class="hero" style="background-image:url(\'{p["capa"]["img"]}\');background-position:{p["capa"].get("pos", "center")}"><div class="in"><span class="status">{e(p["selo"])}</span>'
            f'<h1>{e(p["titulo"])}</h1><div class="sub">{e(p["sub"])}</div></div><small>{e(p["capa"]["credito"])}</small></section>\n'
            f'<div class="artigo"><div class="corpo">\n' + "\n\n".join(corpo) + f"\n</div>\n{aside}</div>\n{leia}\n{mapa_js}\n" + ROD)


def pagina_ev(ev, todas, anterior, proximo):
    vers = " ".join(f'<span class="v">{n}</span>{e(t)}' for n, t in ev["versiculos"])
    mp3 = RAIZ / "evangelho" / f'{ev["data"]}.mp3'
    if mp3.exists():
        player = (f'<div class="player"><div class="box"><button class="play" type="button" aria-label="Ouvir o Evangelho" style="border:0;cursor:pointer" onclick="var a=this.parentNode.querySelector(`audio`);a.paused?a.play():a.pause()">▶</button><div style="flex:1"><b>Ouvir o Evangelho narrado</b>'
                  f'<i>Narração completa dos versículos · voz sintética</i><audio controls preload="none" src="/evangelho/{ev["data"]}.mp3"></audio></div></div></div>')
    else:
        player = ""
    santo = todas.get(ev.get("santo") or "")
    hoje = f'<h2>Hoje na Igreja</h2>\n<div class="grade" style="padding-top:6px">{cartao(santo, "Santo do dia")}</div>' if santo else ""
    nav = '<p style="text-align:center;margin-top:20px">'
    if anterior:
        nav += f'<a class="btn sec" href="/evangelho/{anterior}.html">← Evangelho de {data_extenso(anterior, False)}</a> &nbsp; '
    if proximo:
        nav += f'<a class="btn sec" href="/evangelho/{proximo}.html">Evangelho de {data_extenso(proximo, False)} →</a>'
    nav += "</p>"
    titulo = f'Evangelho de {data_extenso(ev["data"], False)} · {ev["ref_curta"]}'
    desc = f'Evangelho do dia, {ev["celebracao"].lower()}: {ev["referencia"]}, texto completo e narração.'
    fato = "".join(f"<p>{e(x)}</p>" for x in ev["fato"])
    return (cab(f"{titulo} · Acta Dei", desc, "Evangelho", f'/evangelho/{ev["data"]}.html')
            + f'\n<section class="ev-cab"><div class="k">Evangelho do dia · {data_extenso(ev["data"])}</div><h1>{e(ev["referencia"])}</h1>'
            f'<div class="sub">{e(ev["celebracao"])}</div><div class="leit">Leituras do dia: {e(ev["leituras"])}</div></section>\n'
            f'{player}\n<div class="texto-ev"><p>{vers}</p>\n<p class="ev-ref">Palavra da Salvação</p></div>\n'
            f'<div class="ev-bloco">\n<h2>O fato por trás do texto</h2>\n{fato}\n<p class="nota">Fontes: {e(ev["fato_fontes"])}</p>\n'
            '<h2>Sobre esta tradução</h2>\n<p>O texto acima é da tradução católica do Pe. Antônio Pereira de Figueiredo, do século XVIII, em domínio público, com a ortografia atualizada e as palavras do tradutor mantidas. '
            'Nas Missas no Brasil, a leitura usa o Lecionário da CNBB, que você encontra na <a href="https://liturgia.cnbb.org.br/" target="_blank" rel="noopener">liturgia diária da CNBB</a>.</p>\n'
            f"{hoje}\n{nav}\n</div>\n" + ROD)


def main():
    todas = {}
    for f in sorted((RAIZ / "data/paginas").glob("*.json")):
        p = json.loads(f.read_text())
        todas[p["slug"]] = p
    evs = {}
    for f in sorted((RAIZ / "data/evangelho").glob("*.json")):
        ev = json.loads(f.read_text())
        evs[ev["data"]] = ev

    hoje = datetime.now(BRT).strftime("%Y-%m-%d")
    pubs = {s: p for s, p in todas.items() if p["data"] <= hoje}
    urls = [("/", hoje)]

    for p in pubs.values():
        destino = RAIZ / url_pagina(p).lstrip("/")
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(pagina(p, pubs))
        urls.append((url_pagina(p), p.get("atualizado", p["data"])))

    datas = sorted(d for d in evs if d <= hoje)
    for i, d in enumerate(datas):
        (RAIZ / "evangelho").mkdir(exist_ok=True)
        (RAIZ / "evangelho" / f"{d}.html").write_text(pagina_ev(evs[d], pubs, datas[i - 1] if i else None, datas[i + 1] if i + 1 < len(datas) else None))
        urls.append((f"/evangelho/{d}.html", d))

    # listas
    def lista(tipos, titulo, sub, ativo, pasta):
        itens = sorted([p for p in pubs.values() if p["tipo"] in tipos], key=lambda p: p["data"], reverse=True)
        doc = (cab(f"{titulo} · Acta Dei", sub, ativo, f"/{pasta}/") + f'<div class="wrap"><section class="lista-cab"><h1>{titulo}</h1><p>{e(sub)}</p></section>'
               f'<div class="grade">{"".join(cartao(p) for p in itens)}</div></div>' + ROD)
        (RAIZ / pasta).mkdir(exist_ok=True)
        (RAIZ / pasta / "index.html").write_text(doc)
        urls.append((f"/{pasta}/", hoje))

    lista({"milagre"}, "Milagres", "Milagres reconhecidos pela Santa Igreja Católica, com a decisão oficial, as investigações e as fontes.", "Milagres", "milagres")
    lista({"santo", "celebracao"}, "Santos e celebrações", "A vida dos santos e as festas da Santa Igreja Católica, com fontes.", "Santos", "santos")
    lis = "".join(f'<li><a href="/evangelho/{d}.html">{e(evs[d]["referencia"])}</a><span>{data_extenso(d)} · {e(evs[d]["celebracao"])}</span></li>' for d in reversed(datas))
    (RAIZ / "evangelho" / "index.html").write_text(cab("Evangelho do dia · Acta Dei", "O Evangelho de cada dia, com o texto completo dos versículos e narração.", "Evangelho", "/evangelho/")
                                                   + f'<div class="wrap"><section class="lista-cab"><h1>Evangelho do dia</h1><p>Texto completo dos versículos e narração.</p></section><ul class="lista-ev">{lis}</ul></div>' + ROD)
    urls.append(("/evangelho/", hoje))

    # início
    ev = evs[datas[-1]] if datas else None
    cards = []
    if ev:
        cards.append(cartao_ev(ev))
        if ev.get("santo") in pubs:
            cards.append(cartao(pubs[ev["santo"]], "Santo do dia"))
    ordem = sorted(pubs.values(), key=lambda p: p["data"], reverse=True)
    usados = {ev.get("santo")} if ev else set()
    milagre = next((p for p in ordem if p["tipo"] == "milagre" and p["slug"] not in usados), None)
    if milagre:
        cards.append(cartao(milagre)); usados.add(milagre["slug"])
    while len(cards) < 3 and ordem:
        q = next((p for p in ordem if p["slug"] not in usados), None)
        if not q:
            break
        cards.append(cartao(q)); usados.add(q["slug"])
    recentes = [p for p in ordem if p["slug"] not in usados][:6]
    dia = data_extenso(ev["data"]) if ev else data_extenso(hoje)
    cel = f' · {ev["celebracao"].split(" da ")[-1] if ev else ""}' if ev and "semana" in ev["celebracao"] else ""
    home = (cab("Acta Dei · Milagres, santos e o Evangelho do dia", "Milagres reconhecidos pela Santa Igreja Católica, o santo do dia e o Evangelho do dia, com fontes.", "Hoje", "/", "/brand/logo_avatar_claro_1080.png",
                {"@context": "https://schema.org", "@type": "WebSite", "name": "Acta Dei", "url": SITE + "/", "inLanguage": "pt-BR"})
            + f'<div class="wrap"><section class="hoje-cab"><div class="k">{e(dia.capitalize())}{e(cel)}</div><h1>Hoje na Igreja</h1><p>O Evangelho, o santo do dia e um milagre documentado, com fontes.</p></section>'
            f'<div class="grade">{"".join(cards)}</div>'
            '<a class="faixa-mapa" href="/mapa/"><div class="im" style="background-image:url(\'/posts/2026-11-05/principal.jpg\')"></div><div class="tx"><div class="k" style="font:600 12px Inter,sans-serif;letter-spacing:.2em;color:#E7A3AA">MAPA DOS MILAGRES</div><h3>Uma cruz a cada milagre</h3><p>Todos os milagres publicados no Acta Dei, no mapa, com a decisão da Santa Igreja Católica, fontes e como visitar.</p><span class="btn">Abrir o mapa</span></div></a>'
            + (f'<div class="secao-t"><h2>Mais recentes</h2><a href="/milagres/">Ver todos</a></div><div class="grade">{"".join(cartao(p) for p in recentes)}</div>' if recentes else "")
            + '<div style="height:30px"></div></div>' + ROD)
    (RAIZ / "index.html").write_text(home)

    (RAIZ / "assets").mkdir(exist_ok=True)
    (RAIZ / "assets/estilo.css").write_text((RAIZ / "site/estilo.css").read_text())
    (RAIZ / "mapa").mkdir(exist_ok=True)
    (RAIZ / "mapa/index.html").write_text(
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        '<title>Mapa dos milagres · Acta Dei</title><meta name="description" content="Os milagres reconhecidos pela Santa Igreja Católica publicados pelo Acta Dei, no mapa. Uma nova cruz a cada milagre.">'
        f'<link rel="canonical" href="{SITE}/mapa/"><meta name="theme-color" content="#26221E"><link rel="icon" href="/brand/logo_avatar_claro_1080.png">'
        '<style>html,body{margin:0;height:100%;background:#26221E;overflow:hidden}iframe{position:fixed;inset:0;width:100%;height:100%;height:100dvh;border:0;display:block}</style></head>'
        '<body><iframe src="/posts/mapa/" title="Mapa dos milagres" allow="fullscreen"></iframe><noscript><a href="/posts/mapa/" style="color:#F7F2E8">Abrir o mapa dos milagres</a></noscript></body></html>')
    urls.append(("/mapa/", hoje))
    (RAIZ / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      + "".join(f"<url><loc>{SITE}{u}</loc><lastmod>{d}</lastmod></url>\n" for u, d in urls) + "</urlset>\n")
    (RAIZ / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /previa/\nDisallow: /assets/shorts/\nSitemap: {SITE}/sitemap.xml\n")
    print(f"site: {len(pubs)} páginas, {len(datas)} Evangelhos, {len(urls)} endereços no sitemap")
    try:  # central dos Shorts (actadei.com.br/assets/shorts/)
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import build_shorts
        build_shorts.main(pubs)
    except Exception as erro:
        print("shorts falhou:", erro)


if __name__ == "__main__":
    main()
