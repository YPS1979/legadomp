# -*- coding: utf-8 -*-
"""Atualiza as visualizações dos vídeos na aba Analytics (objeto METRICS embutido no index.html)
com os números públicos do canal @CanalMPAP, lidos pelo yt-dlp (sem chave de API).

Com a chave da YouTube Data API v3 cadastrada como "network secret" do ambiente (host
www.googleapis.com, cabeçalho X-Goog-Api-Key), também lê curtidas, comentários e inscritos.
O script manda um valor provisório no cabeçalho; o proxy do ambiente troca pela chave real.
Sem a chave, curtidas, comentários e inscritos ficam com a última leitura (campo gerado_em) e,
para o engajamento continuar coerente, cada vídeo guarda em "vl" as visualizações dessa data.

    python3 scripts/atualizar_metricas.py
"""
import json, os, re, subprocess, datetime as dt, urllib.request, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "index.html")
CANAL = "https://www.youtube.com/channel/UCoNpV7Rtra7sTZCp6cX8J7g/videos"
RE_MET = re.compile(r"const METRICS=(\{.*?\});\n", re.S)


API = "https://www.googleapis.com/youtube/v3/"
CANAL_ID = "UCoNpV7Rtra7sTZCp6cX8J7g"


def api(recurso, **params):
    url = API + recurso + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"X-Goog-Api-Key": os.environ.get("YOUTUBE_API_KEY", "chave-no-proxy")})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def ler_api(ids):
    """{id: {v,l,c}} e estatísticas do canal pela YouTube Data API; None se a chave não estiver disponível."""
    try:
        canal = api("channels", part="statistics", id=CANAL_ID)["items"][0]["statistics"]
    except Exception as e:
        print(f"YouTube Data API indisponível ({e}); curtidas e inscritos ficam como estavam")
        return None, None
    m = {}
    ids = list(ids)
    for i in range(0, len(ids), 50):
        for it in api("videos", part="statistics", id=",".join(ids[i:i + 50]), maxResults=50).get("items", []):
            st = it.get("statistics", {})
            m[it["id"]] = {"v": int(st.get("viewCount", 0)), "l": int(st.get("likeCount", 0)),
                           "c": int(st.get("commentCount", 0))}
    return m, {"inscritos": int(canal.get("subscriberCount", 0)), "views_canal": int(canal.get("viewCount", 0)),
               "videos_canal": int(canal.get("videoCount", 0))}


def main():
    out = subprocess.run(["yt-dlp", "-J", "--flat-playlist", "--extractor-args", "youtube:lang=pt", CANAL],
                         capture_output=True, text=True, timeout=900).stdout
    entradas = json.loads(out).get("entries") or []
    views = {e["id"]: e["view_count"] for e in entradas if e.get("view_count") is not None}
    if len(views) < 100:
        raise SystemExit(f"listagem do canal veio incompleta ({len(views)} vídeos); nada alterado")

    s = open(INDEX, encoding="utf-8").read()
    m = RE_MET.search(s)
    M = json.loads(m.group(1))
    hoje = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).strftime("%d/%m/%Y")
    for vid, v in views.items():
        reg = M["m"].setdefault(vid, {"v": 0, "l": 0, "c": 0})
        if "vl" not in reg and reg.get("l") is not None:
            reg["vl"] = reg.get("v", 0)        # visualizações da data das curtidas (API)
        reg["v"] = v
    M["views_em"] = hoje
    tot = sum(views.values())
    ent = {"data": hoje, "v": tot}
    porvid, canal = ler_api(views.keys())
    if porvid:
        for vid, st in porvid.items():
            M["m"][vid] = {"v": st["v"], "l": st["l"], "c": st["c"], "vl": st["v"]}   # tudo da mesma data
        M["canal"], M["gerado_em"] = canal, hoje
        ent.update(l=sum(x["l"] for x in porvid.values()), inscritos=canal["inscritos"])
        print(f"API: {len(porvid)} vídeos · {canal['inscritos']} inscritos · {ent['l']} curtidas")
    hist = [h for h in M.get("hist", []) if h.get("data") != hoje]
    M["hist"] = hist + [ent]
    s = s[:m.start(1)] + json.dumps(M, ensure_ascii=False) + s[m.end(1):]
    open(INDEX, "w", encoding="utf-8").write(s)
    print(f"visualizações atualizadas: {len(views)} vídeos · total {tot:,} ({hoje})".replace(",", "."))


if __name__ == "__main__":
    main()
