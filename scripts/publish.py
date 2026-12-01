#!/usr/bin/env python3
"""Publica o conteúdo do dia no Instagram pela API oficial (Instagram API with Instagram Login).

Uso (no GitHub Actions):
  python3 scripts/publish.py --slot evangelho  # 6h BRT: Evangelho do dia (evangelho_01.jpg + evangelho_02.jpg, feed)
  python3 scripts/publish.py --slot manha      # 7h BRT: story da manhã ("Hoje na Igreja")
  python3 scripts/publish.py --slot carrossel  # 12h BRT: carrossel do dia (card_*.jpg) + hashtags
  python3 scripts/publish.py --slot tarde      # 13h BRT: story da tarde
  python3 scripts/publish.py --slot reel       # 18h BRT: reel do dia (posts/<dia>/reel.mp4)
  python3 scripts/publish.py --slot noite      # 20h BRT: story da noite + novena do dia (novena_<id>_*.jpg), se houver
  python3 scripts/publish.py --slot gatilho # slot lido de gatilho/publicar.txt (tarefas agendadas do Cowork)
  python3 scripts/publish.py --slot auto    # decide pelo horário UTC
  python3 scripts/publish.py --refresh-token

Variáveis de ambiente (Secrets do repositório):
  IG_ACCESS_TOKEN  token: de usuário do Instagram (60 dias, host graph.instagram.com) OU de usuário do sistema
                   do portfólio empresarial (não expira, host graph.facebook.com)
  IG_USER_ID       ID numérico da conta profissional do Instagram
  IG_API_HOST      opcional: "graph.instagram.com" (padrão) ou "graph.facebook.com" (token de usuário do sistema)
  PAGES_BASE       ex.: https://actadei.github.io/acta-dei   (URL pública do GitHub Pages)
  HASHTAGS_COMENTARIO  opcional: "true" publica as hashtags no primeiro comentário (exige a permissão
                   instagram_manage_comments no token). Padrão: hashtags no fim da legenda.

Regras: nunca publica duas vezes a mesma peça do mesmo dia (confere meta.json); cada execução publica o slot
pedido e o que ficou pendente dos slots anteriores do dia (ordem: evangelho → manha → carrossel → tarde → reel → noite);
peças sem arquivo (sem evangelho_*.jpg, sem reel.mp4) são puladas; espera as imagens estarem acessíveis no Pages;
tenta até 3 vezes com 5 min de intervalo; antes de publicar no feed, confere se um post com a mesma legenda já saiu
nas últimas 12 h (trava contra duplicata); grava tudo em log/publicacoes.csv.
"""
import argparse, csv, datetime as dt, json, os, re, sys, time
from pathlib import Path
from zoneinfo import ZoneInfo
import requests

HOST = os.environ.get("IG_API_HOST", "graph.instagram.com").strip()
API = f"https://{HOST}/v21.0"
RAIZ = Path(__file__).resolve().parent.parent
BRT = ZoneInfo("America/Sao_Paulo")
TOKEN = os.environ.get("IG_ACCESS_TOKEN", "")
USER = os.environ.get("IG_USER_ID", "")
BASE = os.environ.get("PAGES_BASE", "").rstrip("/")
# Repetir no story cada post do feed (story_evangelho.jpg, story_feed.jpg, story_reel.mp4). Desligado em 17/11/2026:
# o Pedro reposta manualmente pelo app. Para religar, troque para True.
STORIES_DIVULGACAO = False
# Stories do dia (manhã, tarde e noite). Desligados em 20/11/2026, depois da suspensão do perfil em 19/11: por ora só
# saem Evangelho (6h), carrossel (12h) e Reel (18h), inclusive nos horários de reserva. Para religar, troque para True.
STORIES = False
# Novena do dia (carrossel extra às 20h). Desligada até o Pedro decidir se entra no ritmo reduzido.
NOVENAS = False


def log(slot, tipo, ig_id, status, erro=""):
    agora = dt.datetime.now(BRT)
    with open(RAIZ / "log/publicacoes.csv", "a", newline="") as f:
        csv.writer(f).writerow([agora.date().isoformat(), agora.strftime("%H:%M"), slot, tipo, ig_id, status, erro[:200]])


def api(method, path, **params):
    params["access_token"] = TOKEN
    r = requests.request(method, f"{API}/{path}", params=params, timeout=60)
    try:
        data = r.json()
    except ValueError:
        data = {"raw": r.text}
    if r.status_code >= 400 or "error" in data:
        raise RuntimeError(f"{path}: {data.get('error', data)}")
    return data


def esperar_container(cid, timeout=300):
    """Espera o container ficar FINISHED (a Meta baixa e processa a imagem)."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = api("GET", cid, fields="status_code,status")
        if st.get("status_code") == "FINISHED":
            return True
        if st.get("status_code") == "ERROR":
            raise RuntimeError(f"container {cid} com erro: {st.get('status')}")
        time.sleep(8)
    raise RuntimeError(f"container {cid} não finalizou em {timeout}s")


def url_ok(url, tentativas=30, intervalo=30):
    """Confere se o Pages já está servindo o arquivo (até 15 min)."""
    for _ in range(tentativas):
        try:
            if requests.head(url, timeout=20).status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(intervalo)
    return False


def ja_publicado(legenda, meta, chave, slot, tipo, video=False):
    """Trava contra duplicata: se um post com a mesma legenda saiu nas últimas 12 h (por exemplo, a API publicou mas a
    resposta falhou e a execução tentou de novo), reaproveita o id em vez de publicar outra vez. Só compara com posts do
    mesmo formato (vídeo com vídeo, imagem com imagem): o Reel pode ter a mesma legenda do carrossel do dia."""
    try:
        d = api("GET", f"{USER}/media", fields="id,caption,timestamp,media_type", limit="10")
    except Exception as e:
        print(f"  não deu para conferir os posts recentes: {e}")
        return None
    inicio = legenda.strip()[:120]
    limite = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=12)
    for m in d.get("data", []):
        try:
            quando = dt.datetime.strptime(m.get("timestamp", ""), "%Y-%m-%dT%H:%M:%S%z")
        except ValueError:
            continue
        if (m.get("media_type") == "VIDEO") != video:
            continue
        if quando >= limite and (m.get("caption") or "").strip()[:120] == inicio:
            meta[chave] = m["id"]
            log(slot, tipo, m["id"], "ja_publicado")
            return m["id"]
    return None


def publicar_carrossel(dia, pasta, meta):
    return publicar_imagens(dia, pasta, meta, "card_*.jpg", "legenda.txt", "hashtags.txt", "feed_id", "carrossel", "carrossel")


def publicar_evangelho(dia, pasta, meta):
    return publicar_imagens(dia, pasta, meta, "evangelho_*.jpg", "legenda_evangelho.txt", "hashtags_evangelho.txt",
                            "evangelho_id", "evangelho", "evangelho")


def publicar_imagens(dia, pasta, meta, padrao, legenda_arq, hashtags_arq, chave, slot, tipo):
    """Publica no feed um conjunto de imagens (1 = foto única; 2+ = carrossel) com legenda e hashtags."""
    cards = sorted(p.name for p in pasta.glob(padrao))
    if not cards:
        raise RuntimeError(f"nenhum {padrao} na pasta do post")
    legenda = (pasta / legenda_arq).read_text().strip()
    hashtags_p = pasta / hashtags_arq
    hashtags = hashtags_p.read_text().strip() if hashtags_p.exists() else ""
    no_comentario = os.environ.get("HASHTAGS_COMENTARIO", "").lower() == "true"
    if hashtags and not no_comentario:
        # hashtags no fim da legenda; se estourar 2.200, corta as últimas
        tags = hashtags.split()
        while tags and len(legenda) + 4 + len(" ".join(tags)) > 2200:
            tags.pop()
        if tags:
            legenda = legenda + "\n\n·\n" + " ".join(tags)
    if len(legenda) > 2200:
        raise RuntimeError(f"legenda com {len(legenda)} caracteres (limite 2200)")
    if ja_publicado(legenda, meta, chave, slot, tipo):
        return meta[chave]
    urls = [f"{BASE}/posts/{dia}/{c}" for c in cards]
    for u in urls:
        if not url_ok(u):
            raise RuntimeError(f"imagem não acessível no Pages: {u}")
    filhos = []
    for u in urls:
        c = api("POST", f"{USER}/media", image_url=u, is_carousel_item="true")
        esperar_container(c["id"]); filhos.append(c["id"])
    if len(filhos) == 1:
        cont = api("POST", f"{USER}/media", image_url=urls[0], caption=legenda)
    else:
        cont = api("POST", f"{USER}/media", media_type="CAROUSEL", children=",".join(filhos), caption=legenda)
    esperar_container(cont["id"])
    pub = api("POST", f"{USER}/media_publish", creation_id=cont["id"])
    meta[chave] = pub["id"]
    log(slot, tipo, pub["id"], "ok")
    if hashtags and no_comentario:
        try:
            com = api("POST", f"{pub['id']}/comments", message=hashtags)
            meta[f"{chave}_comentario"] = com["id"]; log(slot, "comentario", com["id"], "ok")
        except Exception as e:  # o post já saiu; o comentário não é crítico
            log(slot, "comentario", "", "falha", str(e))
    return pub["id"]


def publicar_story(dia, pasta, meta, slot):
    arq = pasta / f"story_{slot}.jpg"
    if not arq.exists():
        raise RuntimeError(f"{arq.name} não existe")
    u = f"{BASE}/posts/{dia}/{arq.name}"
    if not url_ok(u):
        raise RuntimeError(f"story não acessível no Pages: {u}")
    c = api("POST", f"{USER}/media", image_url=u, media_type="STORIES")
    esperar_container(c["id"])
    pub = api("POST", f"{USER}/media_publish", creation_id=c["id"])
    meta[f"story_{slot}_id"] = pub["id"]
    log(slot, "story", pub["id"], "ok")
    return pub["id"]


def publicar_story_divulgacao(dia, pasta, meta, arq_nome, chave, slot):
    """Repete o post do feed no story (story_evangelho.jpg, story_feed.jpg, story_reel.mp4), para ficar no arquivo
    de stories e poder ir para os destaques. Falha aqui não derruba o post do feed: fica registrada e a próxima
    execução do dia tenta de novo."""
    arq = pasta / arq_nome
    if not STORIES_DIVULGACAO or meta.get(chave) or not arq.exists():
        return None
    try:
        u = f"{BASE}/posts/{dia}/{arq_nome}"
        if not url_ok(u, tentativas=10):
            raise RuntimeError(f"não acessível no Pages: {u}")
        if arq.suffix == ".mp4":
            c = api("POST", f"{USER}/media", media_type="STORIES", video_url=u)
            esperar_container(c["id"], timeout=900)
        else:
            c = api("POST", f"{USER}/media", media_type="STORIES", image_url=u)
            esperar_container(c["id"])
        pub = api("POST", f"{USER}/media_publish", creation_id=c["id"])
        meta[chave] = pub["id"]
        log(slot, "story_divulgacao", pub["id"], "ok")
        return pub["id"]
    except Exception as e:
        log(slot, "story_divulgacao", "", "falha", str(e))
        print(f"  story de divulgação falhou ({arq_nome}): {e}")
        return None


def publicar_reel(dia, pasta, meta):
    arq = pasta / "reel.mp4"
    if not arq.exists():
        raise RuntimeError("reel.mp4 não existe")
    u = f"{BASE}/posts/{dia}/reel.mp4"
    if not url_ok(u):
        raise RuntimeError(f"reel não acessível no Pages: {u}")
    leg_p = pasta / "legenda_reel.txt"
    legenda = leg_p.read_text().strip() if leg_p.exists() else (pasta / "legenda.txt").read_text().strip()
    hashtags_p = pasta / "hashtags.txt"
    hashtags = hashtags_p.read_text().strip() if hashtags_p.exists() else ""
    if hashtags:
        tags = hashtags.split()
        while tags and len(legenda) + 4 + len(" ".join(tags)) > 2200:
            tags.pop()
        if tags:
            legenda = legenda + "\n\n·\n" + " ".join(tags)
    extra = {"thumb_offset": "1500"}
    capa = pasta / "reel_capa.jpg"
    if capa.exists():
        cu = f"{BASE}/posts/{dia}/reel_capa.jpg"
        if url_ok(cu, tentativas=4):
            extra = {"cover_url": cu}
    if ja_publicado(legenda[:2200], meta, "reel_id", "reel", "reel", video=True):
        return meta["reel_id"]
    c = api("POST", f"{USER}/media", media_type="REELS", video_url=u, caption=legenda[:2200],
            share_to_feed="true", **extra)
    esperar_container(c["id"], timeout=900)  # vídeo: a Meta transcodifica antes de liberar
    pub = api("POST", f"{USER}/media_publish", creation_id=c["id"])
    meta["reel_id"] = pub["id"]
    log("reel", "reel", pub["id"], "ok")
    return pub["id"]


def publicar_slot(s, dia, pasta, meta):
    """Publica as peças de um slot que ainda não têm id no meta.json (nada sai duas vezes)."""
    if s == "evangelho":
        if not meta.get("evangelho_id"):
            if list(pasta.glob("evangelho_*.jpg")):
                publicar_evangelho(dia, pasta, meta)
            else:
                print("  sem evangelho_*.jpg hoje; pulando o Evangelho")
        if meta.get("evangelho_id"):
            publicar_story_divulgacao(dia, pasta, meta, "story_evangelho.jpg", "story_evangelho_id", s)
    elif s == "carrossel":
        if not meta.get("feed_id"):
            publicar_carrossel(dia, pasta, meta)
        publicar_story_divulgacao(dia, pasta, meta, "story_feed.jpg", "story_feed_id", s)
    elif s == "reel":
        if not meta.get("reel_id"):
            if (pasta / "reel.mp4").exists():
                publicar_reel(dia, pasta, meta)
            else:
                print("  sem reel.mp4 hoje; pulando o reel")
        if meta.get("reel_id"):
            publicar_story_divulgacao(dia, pasta, meta, "story_reel.mp4", "story_reel_id", s)
    elif s == "noite":
        if STORIES and not meta.get("story_noite_id"):
            publicar_story(dia, pasta, meta, s)
        for nid in (novenas_do_dia(pasta) if NOVENAS else []):   # novena(s) do dia: carrossel no feed, logo depois do story
            if not meta.get(f"novena_{nid}_id"):
                publicar_imagens(dia, pasta, meta, f"novena_{nid}_*.jpg", f"legenda_novena_{nid}.txt",
                                 f"hashtags_novena_{nid}.txt", f"novena_{nid}_id", "noite", "novena")
    elif STORIES and not meta.get(f"story_{s}_id"):
        publicar_story(dia, pasta, meta, s)


def novenas_do_dia(pasta):
    """ids das novenas com cards gerados para o dia (novena_<id>_01.jpg), na ordem alfabética."""
    return sorted(p.name[len("novena_"):-len("_01.jpg")] for p in pasta.glob("novena_*_01.jpg"))


ORDEM = ["evangelho", "manha", "carrossel", "tarde", "reel", "noite"]
PECAS = {"evangelho": ["evangelho_id", "story_evangelho_id"], "manha": ["story_manha_id"],
         "carrossel": ["feed_id", "story_feed_id"], "tarde": ["story_tarde_id"],
         "reel": ["reel_id", "story_reel_id"], "noite": ["story_noite_id"]}


def permalink(media_id):
    """Link público do post (para o mapa e o índice do site). Falha silenciosa: não é crítico."""
    try:
        return api("GET", media_id, fields="permalink").get("permalink")
    except Exception as e:
        print(f"  permalink de {media_id} indisponível: {e}")
        return None


def completar_permalinks(hoje, limite=10):
    """Preenche feed_permalink nos meta.json de dias anteriores que ainda não têm (posts antigos)."""
    n = 0
    for mp in sorted((RAIZ / "posts").glob("????-??-??/meta.json"), reverse=True):
        if n >= limite or mp.parent.name == hoje:
            continue
        try:
            m = json.loads(mp.read_text())
        except Exception:
            continue
        if m.get("feed_id") and not m.get("feed_permalink"):
            link = permalink(m["feed_id"])
            if link:
                m["feed_permalink"] = link
                mp.write_text(json.dumps(m, ensure_ascii=False, indent=2)); n += 1


def slot_auto():
    h = dt.datetime.now(BRT).hour
    return ("evangelho" if h < 7 else "manha" if h < 11 else "carrossel" if h < 13 else
            "tarde" if h < 16 else "reel" if h < 19 else "noite")


def slot_gatilho():
    """Slot escrito pelo gatilho (gatilho/publicar.txt: '... slot manha ...'); 'apenas' desliga a recuperação."""
    g = RAIZ / "gatilho/publicar.txt"
    txt = g.read_text() if g.exists() else ""
    m = re.search(r"slot\s+(" + "|".join(ORDEM) + r")\b", txt)
    return (m.group(1) if m else slot_auto()), ("apenas" in txt)


def refresh_token():
    if HOST != "graph.instagram.com":
        print(TOKEN); return  # token de usuário do sistema não expira: devolve o mesmo
    d = requests.get("https://graph.instagram.com/refresh_access_token",
                     params={"grant_type": "ig_refresh_token", "access_token": TOKEN}, timeout=60).json()
    if "access_token" not in d:
        raise RuntimeError(f"refresh falhou: {d}")
    print(d["access_token"])  # o workflow grava no secret via gh


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", default="auto")
    ap.add_argument("--dia", default=dt.datetime.now(BRT).date().isoformat())
    ap.add_argument("--refresh-token", action="store_true")
    a = ap.parse_args()
    if a.refresh_token:
        return refresh_token()
    if (RAIZ / "PAUSADO").exists():
        # Perfil desativado pelo Instagram em 01/12/2026: o projeto virou site (actadei.com.br). Nada é publicado
        # enquanto o arquivo PAUSADO existir na raiz do repositório; apagar o arquivo religa a publicação.
        print("publicação pausada (arquivo PAUSADO na raiz do repositório): nada a fazer"); return
    if not (TOKEN and USER and BASE):
        sys.exit("faltam IG_ACCESS_TOKEN, IG_USER_ID ou PAGES_BASE")
    apenas = False
    if a.slot == "gatilho":
        slot, apenas = slot_gatilho()
    else:
        slot = slot_auto() if a.slot == "auto" else a.slot
    pasta = RAIZ / "posts" / a.dia
    if not pasta.exists():
        log(slot, "-", "", "sem_post", f"pasta posts/{a.dia} não existe"); sys.exit("sem post para hoje")
    meta_p = pasta / "meta.json"
    meta = json.loads(meta_p.read_text()) if meta_p.exists() else {}
    # cada execução publica o slot pedido E o que ficou pendente dos slots anteriores do dia
    # (se o disparo do meio-dia atrasar ou falhar, o das 13h publica o carrossel antes do story da tarde).
    # Peças sem arquivo (sem evangelho_*.jpg ou sem reel.mp4) não contam como pendentes.
    alvo = [slot] if apenas else ORDEM[: ORDEM.index(slot) + 1]
    existe = {"evangelho_id": bool(list(pasta.glob("evangelho_*.jpg"))), "reel_id": (pasta / "reel.mp4").exists(),
              "story_evangelho_id": STORIES_DIVULGACAO and (pasta / "story_evangelho.jpg").exists(),
              "story_feed_id": STORIES_DIVULGACAO and (pasta / "story_feed.jpg").exists(),
              "story_reel_id": STORIES_DIVULGACAO and (pasta / "story_reel.mp4").exists(),
              "story_manha_id": STORIES, "story_tarde_id": STORIES, "story_noite_id": STORIES}
    pendentes = [k for s_ in alvo for k in PECAS[s_] if not meta.get(k) and existe.get(k, True)]
    if "noite" in alvo and NOVENAS:
        pendentes += [f"novena_{n}_id" for n in novenas_do_dia(pasta) if not meta.get(f"novena_{n}_id")]
    if not pendentes:
        print(f"{slot}: tudo já publicado"); return
    print(f"{slot}: pendente -> {', '.join(pendentes)}")
    erro = ""
    for tentativa in range(1, 4):
        try:
            for s_ in alvo:
                publicar_slot(s_, a.dia, pasta, meta)
            erro = ""; break
        except Exception as e:
            erro = str(e); log(slot, "-", "", f"tentativa_{tentativa}", erro)
            time.sleep(300)
    if meta.get("feed_id") and not meta.get("feed_permalink"):
        meta["feed_permalink"] = permalink(meta["feed_id"]) or ""
    meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    completar_permalinks(a.dia)
    if erro:
        sys.exit(f"falhou após 3 tentativas: {erro}")


if __name__ == "__main__":
    main()
