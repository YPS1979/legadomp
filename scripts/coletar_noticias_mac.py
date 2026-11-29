# -*- coding: utf-8 -*-
"""Coleta as notícias novas do portal mpap.mp.br — para rodar no Mac (ou em qualquer
computador no Brasil; o portal bloqueia acessos de fora).

Não precisa instalar nada: usa só o Python e o curl que já vêm no macOS.

Uso, no Terminal:
    python3 ~/Downloads/coletar_noticias_mac.py              # desde 18/11/2026
    python3 ~/Downloads/coletar_noticias_mac.py 01/11/2026   # desde outra data
    python3 coletar_noticias_mac.py --dias 7 --saida arq.json  # últimos 7 dias (usado pela rotina diária)

Gera o arquivo  ~/Desktop/noticias_novas.json  — envie esse arquivo na conversa com o Claude.
"""
import json, re, sys, os, html, time, subprocess, datetime, urllib.parse

DESDE_PADRAO = "18/11/2026"   # última notícia que já está no painel
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36")
SAIDA = os.path.expanduser("~/Desktop/noticias_novas.json")


def get(url):
    r = subprocess.run(["curl", "-s", "--compressed", "-L", "--max-time", "60", url,
                        "-H", f"User-Agent: {UA}",
                        "-H", "Accept: text/html,application/json,*/*;q=0.8",
                        "-H", "Accept-Language: pt-BR,pt;q=0.9"],
                       capture_output=True, timeout=90)
    return r.stdout.decode("utf-8", "replace")


def listar(start, length=50):
    q = {"draw": "1", "columns[0][data]": "created_at", "order[0][column]": "0",
         "order[0][dir]": "desc", "start": str(start), "length": str(length), "search[value]": ""}
    txt = get("https://www.mpap.mp.br/noticias/todas/dt?" + urllib.parse.urlencode(q))
    try:
        return json.loads(txt).get("data", [])
    except Exception:
        print("\nO portal não devolveu a lista de notícias. Início da resposta:\n", txt[:300])
        sys.exit(1)


def data_lista(r):
    """Data da notícia como aparece na lista (DD/MM/AAAA), se houver."""
    c = r.get("created_at")
    s = c.get("display", "") if isinstance(c, dict) else str(c or "")
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", s) or re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if not m: return None
    a, b, c3 = m.groups()
    return datetime.date(int(c3), int(b), int(a)) if len(a) == 2 else datetime.date(int(a), int(b), int(c3))


def categoria(r):
    for k in ("categoria", "category", "assunto", "cat", "tag"):
        v = r.get(k)
        if isinstance(v, dict): v = v.get("nome") or v.get("name") or v.get("titulo") or v.get("display")
        if isinstance(v, str) and v.strip(): return re.sub(r"<[^>]+>", "", v).strip()
    return ""


def corpo(page):
    """Texto da notícia: o que vem depois de 'Publicado em DD/MM/AAAA', sem menus do site."""
    m = re.search(r"<article[^>]*>(.*?)</article>", page, re.S)
    art = m.group(1) if m else page
    art = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", art, flags=re.S)
    txt = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", art))).strip()
    pm = re.search(r"Publicado em:?\s*(\d{2}/\d{2}/\d{4})(?:\s+\d{2}:\d{2}(?::\d{2})?)?\.?", txt)
    data = ""
    if pm:
        data, txt = pm.group(1), txt[pm.end():]
    for mk in (" Pular para o conteúdo", " INTRANET (abre", " Menu Completo",
               " Feed RSS (abre", " LGPD Comunicação - RTV"):
        i = txt.find(mk, 200)
        if i > 0: txt = txt[:i]
    return data, txt.strip()


def main():
    global SAIDA
    args = sys.argv[1:]
    desde_s = DESDE_PADRAO
    while args:
        a0 = args.pop(0)
        if a0 == "--dias":
            desde_s = (datetime.date.today() - datetime.timedelta(days=int(args.pop(0)))).strftime("%d/%m/%Y")
        elif a0 == "--saida":
            SAIDA = os.path.expanduser(args.pop(0))
        else:
            desde_s = a0
    d, m, a = desde_s.split("/")
    desde = datetime.date(int(a), int(m), int(d))
    print(f"Buscando notícias do portal publicadas desde {desde_s}…\n")

    novas, erros, start, fim = [], 0, 0, False
    while not fim and start < 2000:
        rows = listar(start)
        if not rows: break
        for r in rows:
            dl = data_lista(r)
            if dl and dl < desde:
                fim = True; break
            slug = r.get("alias") or ""
            if not slug: continue
            titulo = html.unescape(re.sub(r"<[^>]+>", "", r.get("titulo") or "")).strip()
            url = "https://www.mpap.mp.br/noticia/" + urllib.parse.quote(slug)
            try:
                data, txt = corpo(get(url))
            except Exception as e:
                erros += 1; print("  erro ao abrir:", titulo[:70], type(e).__name__); continue
            if len(txt) < 150:
                erros += 1; print("  sem texto:", titulo[:70]); continue
            if not data and dl: data = dl.strftime("%d/%m/%Y")
            novas.append({"titulo": titulo, "url": url, "data": data, "txt": txt, "cat": categoria(r)})
            print(f"  + {data}  {titulo[:80]}")
            time.sleep(0.4)
        start += len(rows)

    json.dump({"coletado_em": datetime.datetime.now().isoformat(timespec="seconds"),
               "desde": desde_s, "noticias": novas},
              open(SAIDA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"\nPronto: {len(novas)} notícias ({erros} com problema).")
    print(f"Arquivo salvo na Mesa: {SAIDA}")
    print("Envie esse arquivo na conversa com o Claude.")


if __name__ == "__main__":
    main()
