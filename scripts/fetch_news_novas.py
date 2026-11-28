# -*- coding: utf-8 -*-
"""Baixa notícias novas do portal mpap.mp.br (lista via API DataTables) para ../raw/<slug>.md"""
import os, re, json, html, time, datetime, subprocess, urllib.parse

BASE = os.path.dirname(os.path.abspath(__file__))
RAW  = os.path.join(os.path.dirname(BASE), "raw")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36")
HDRS = ["-H", f"User-Agent: {UA}",
        "-H", "Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "-H", "Accept-Language: pt-BR,pt;q=0.9,en;q=0.8"]

def get(url):
    r = subprocess.run(["curl","-s","--compressed",url,*HDRS], capture_output=True, timeout=60)
    return r.stdout.decode("utf-8","replace")

def listar(start, length=100):
    q = {"draw":"1","columns[0][data]":"created_at","order[0][column]":"0",
         "order[0][dir]":"desc","start":str(start),"length":str(length),"search[value]":""}
    url = "https://www.mpap.mp.br/noticias/todas/dt?" + urllib.parse.urlencode(q)
    return json.loads(get(url)).get("data", [])

def texto(page):
    m = re.search(r"<article[^>]*>(.*?)</article>", page, re.S)
    art = m.group(1) if m else page
    art = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", art, flags=re.S)
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", art))).strip()

now = datetime.datetime.now(datetime.timezone.utc).isoformat()
ok = skip = err = 0
for start in range(0, 600, 100):
    rows = listar(start)
    if not rows: break
    parou = False
    for r in rows:
        slug = r["alias"]
        titulo = re.sub(r"<[^>]+>", "", r["titulo"]).strip().replace('"', "'")
        path = os.path.join(RAW, f"www_mpap_mp_br_noticia_{slug}.md")
        if os.path.exists(path):
            skip += 1
            if skip > 40: parou = True; break   # já alcançou o acervo existente
            continue
        try:
            txt = texto(get("https://www.mpap.mp.br/noticia/" + slug))
            if "Publicado em" not in txt or len(txt) < 200:
                err += 1; print("SEM CORPO:", slug, flush=True); continue
            md = ("---\n" f'source_url: "https://www.mpap.mp.br/noticia/{slug}"\n' "type: webpage\n"
                  f'title: "{titulo}"\n' f"captured_at: {now}\n" 'contributor: "andersonbsouza"\n' "---\n\n"
                  f"# {titulo}\n\nSource: https://www.mpap.mp.br/noticia/{slug}\n\n---\n\n{txt}\n")
            open(path, "w", encoding="utf-8").write(md); ok += 1
            print("+", r["created_at"]["display"], titulo[:60], flush=True)
        except Exception as e:
            err += 1; print("ERRO", type(e).__name__, slug, flush=True)
        time.sleep(0.4)
    if parou: break
print(f"CONCLUIDO: novas={ok} ja_existiam={skip} erros={err}")
