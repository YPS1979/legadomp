#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Clipping G1 — busca notícias do G1 (busca.globo.com) que envolvam o MPAP.
Termos: "Ministério Público do Amapá" e "MP-AP". Recorte: desde 01/01/2013.
Gera clipping_g1.json (lista de itens dedupe por URL, mais recente primeiro).
"""
import json, time, unicodedata, urllib.request, re, html
from pathlib import Path

BASE = Path(__file__).parent
OUT = BASE / "clipping_g1.json"
CUTOFF = "2013-01-01"
TERMS = ['"Ministério Público do Amapá"', '"Ministério Público do Estado do Amapá"',
         '"MP-AP"', '"MPAP"', '"MP do AP"', '"MP do Amapá"']
API = "https://busca.globo.com/v1/search"
HEADERS = {
    "Content-Type": "application/json",
    "X-Tenant-Id": "g1",
    "X-Track-Urls": "false",
    "Origin": "https://g1.globo.com",
    "Referer": "https://g1.globo.com/",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36",
}
# padrões que confirmam que a matéria fala do MPAP (evita MPF, MPRJ etc.)
# exige palavra inteira: evita casar "MPAP" dentro de "empapada", "Ivinimpapa" etc.
REL = re.compile(r"(?<![a-z0-9])(ministerio publico do (estado do )?amapa|mp[- ]?ap|mpap|mp do amapa)(?![a-z0-9])", re.I)

def norm(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()


# linhas de serviço/chamada do portal — descartadas sempre
BOILER = re.compile(r"(?i)^("
                    r"baixe o app do g1|agora no g1|veja o plant[ãa]o|v[íi]deos? com as not[íi]cias|"
                    r"assista\b|siga o g1|compartilhe|inscreva-se|receba as not[íi]cias|"
                    r"para ler mais not[íi]cias|acesse o g1|clique aqui|"
                    r"confira abaixo|veja abaixo"
                    r")")
# início de bloco de manchetes relacionadas — descarta a marca e as manchetes seguintes
LEIA = re.compile(r"(?i)^("
                  r"leia\s+tamb[ée]m|leia\s+mais|leia\s+ainda|veja\s+tamb[ée]m|"
                  r"saiba\s+mais|entenda\s+o\s+caso|relembre\s+o\s+caso|"
                  r"mais\s+not[íi]cias|outras\s+not[íi]cias|not[íi]cias\s+relacionadas"
                  r")\b")

def limpar_corpo(body):
    """Remove chamadas do portal (LEIA TAMBÉM, apps, plantão) que geram falso positivo na busca."""
    out, pulando = [], False
    for linha in (body or "").split("\n"):
        l = re.sub(r"[ \t\u00a0]+", " ", linha).strip(" :-—•")
        if not l:
            continue
        if LEIA.match(l):
            pulando = True          # começa o bloco de manchetes relacionadas
            continue
        if BOILER.match(l):
            continue
        if pulando:
            # manchetes não terminam em pontuação; o texto da matéria volta quando ela reaparece
            if re.search(r"[.!?…\"]$", l) or len(l) > 160:
                pulando = False
            else:
                continue
        out.append(l)
    txt = re.sub(r"\s+", " ", " ".join(out)).strip()
    # marcas soltas no meio do parágrafo ("… à agente. Leia mais. A Justiça concedeu …")
    txt = re.sub(r"(?i)\s*\b(leia|saiba|veja)\s+mais\s*(abaixo|aqui)?\s*[.:]", "", txt)
    return re.sub(r"\s+", " ", txt).strip()

def search(term, frm, size=10):
    body = json.dumps([{
        "search_profile": "sp_g1_globo_com",
        "query": "g1.info_query_recency",
        "params": {"q": term, "from": frm, "size": size},
    }]).encode()
    req = urllib.request.Request(API, data=body, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode())
    return data[0]["result"]["hits"]["hits"]

items = {}
for term in TERMS:
    frm = 0
    while frm < 5000:  # trava de segurança
        try:
            hits = search(term, frm)
        except Exception as e:
            print(f"  erro em {term} from={frm}: {e}; tentando de novo…")
            time.sleep(5)
            try:
                hits = search(term, frm)
            except Exception as e2:
                print(f"  desisti: {e2}")
                break
        if not hits:
            break
        old = 0
        for h in hits:
            s = h.get("_source", {})
            issued = (s.get("issued") or "")[:10]
            if issued and issued < CUTOFF:
                old += 1
                continue
            url = s.get("url") or ""
            if not url or url in items:
                continue
            corpo = limpar_corpo(s.get("body"))
            texto = norm(" ".join([s.get("title",""), s.get("caption",""), corpo]))
            if not REL.search(texto):
                continue  # não menciona o MPAP de fato
            items[url] = {
                "url": url,
                "titulo": s.get("title", ""),
                "resumo": s.get("caption") or corpo[:280],
                "texto": corpo,
                "data": issued,
                "veiculo": s.get("publisher") or "G1",
                "secao": s.get("section") or [],
                "tipo": s.get("species") or "",
                "thumb": s.get("thumbnail") or "",
                "termo": term.strip('"'),
            }
        print(f"{term} from={frm}: acumulado {len(items)}")
        if old == len(hits):
            break
        frm += 10
        time.sleep(1)

lst = sorted(items.values(), key=lambda x: x["data"], reverse=True)
OUT.write_text(json.dumps(lst, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"\nOK: {len(lst)} itens desde {CUTOFF} -> {OUT.name}")

# ---------------- Portais WordPress (REST API aberta) ----------------
TAG_RE = re.compile(r"<[^>]+>")
# portais pequenos: varre o arquivo inteiro em vez de usar o "search" do WordPress
WP_VARRER = set()

WP_SITES = [
    ("Diário do Amapá", "https://www.diariodoamapa.com.br/wp-json/wp/v2/posts", "clipping_da.json"),
    ("SelesNafes.com", "https://selesnafes.com/wp-json/wp/v2/posts", "clipping_sn.json"),
    ("A Gazeta do Amapá", "https://agazetadoamapa.com.br/wp-json/wp/v2/posts", "clipping_gz.json"),
]

def wp_page(api, term, page, tentativas=4):
    from urllib.parse import quote
    url = f"{api}?search={quote(term)}&per_page=50&page={page}&after={CUTOFF}T00:00:00&orderby=date&order=desc"
    req = urllib.request.Request(url, headers={"User-Agent": HEADERS["User-Agent"]})
    ultimo = None
    for i in range(tentativas):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            ultimo = e
            if "HTTP Error 400" in str(e):   # passou da última página: não insistir
                raise
            time.sleep(3 * (i + 1))
    raise ultimo

def carregar(nome):
    """Itens já coletados antes — nunca perder acervo por falha de rede."""
    try:
        return {x["url"]: x for x in json.load(open(BASE / nome, encoding="utf-8"))}
    except Exception:
        return {}

def wp_todas(api, page):
    url = f"{api}?per_page=100&page={page}&orderby=date&order=desc"
    req = urllib.request.Request(url, headers={"User-Agent": HEADERS["User-Agent"]})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            if "HTTP Error 400" in str(e): raise
            time.sleep(3 * (i + 1))
    raise RuntimeError("falhou")

def registrar(wp_items, p, veiculo, termo):
    url = p.get("link") or ""
    if not url or url in wp_items: return False
    titulo = TAG_RE.sub("", p.get("title", {}).get("rendered", ""))
    resumo = TAG_RE.sub("", p.get("excerpt", {}).get("rendered", "")).replace("&hellip;", "…").strip()
    _raw = re.sub(r"(?i)</(p|div|h[1-6]|li)>", "\n", p.get("content", {}).get("rendered", ""))
    corpo = limpar_corpo(html.unescape(TAG_RE.sub(" ", _raw)))
    if not REL.search(norm(titulo + " " + resumo + " " + corpo)): return False
    wp_items[url] = {"url": url, "titulo": titulo, "resumo": (resumo or corpo[:280])[:280],
                     "texto": corpo, "data": (p.get("date") or "")[:10], "veiculo": veiculo,
                     "secao": [], "tipo": "Matéria", "thumb": "", "termo": termo}
    return True

for veiculo, api, outname in WP_SITES:
    wp_items = carregar(outname)
    antes = len(wp_items)
    if veiculo in WP_VARRER:
        page = 1
        while page <= 120:
            try:
                posts = wp_todas(api, page)
            except Exception as e:
                if "400" not in str(e): print(f"  {veiculo} varredura p{page}: {e}")
                break
            if not posts: break
            for p_ in posts:
                if (p_.get("date") or "")[:10] >= CUTOFF: registrar(wp_items, p_, veiculo, "varredura")
            print(f"{veiculo} varredura p{page}: acumulado {len(wp_items)}", flush=True)
            page += 1
            time.sleep(0.6)
        lst2 = sorted(wp_items.values(), key=lambda x: x["data"], reverse=True)
        (BASE / outname).write_text(json.dumps(lst2, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\nOK: {len(lst2)} itens ({len(lst2)-antes:+d}) por varredura -> {outname}", flush=True)
        continue
    for term in ["Ministério Público do Amapá", "Ministério Público do Estado do Amapá",
                 "MP-AP", "MPAP", "MP do AP", "MP do Amapá"]:
        page = 1
        while page <= 40:
            try:
                posts = wp_page(api, term, page)
            except Exception as e:
                if "400" in str(e):  # passou da última página
                    break
                print(f"  {veiculo} erro {term} p{page}: {e}")
                break
            if not posts:
                break
            for p in posts:
                url = p.get("link") or ""
                if not url or url in wp_items:
                    continue
                titulo = TAG_RE.sub("", p.get("title", {}).get("rendered", ""))
                resumo = TAG_RE.sub("", p.get("excerpt", {}).get("rendered", "")).replace("&hellip;", "…").strip()
                _raw = re.sub(r"(?i)</(p|div|h[1-6]|li)>", "\\n", p.get("content", {}).get("rendered", ""))
                corpo = limpar_corpo(html.unescape(TAG_RE.sub(" ", _raw)))
                if not REL.search(norm(titulo + " " + resumo + " " + corpo)):
                    continue
                wp_items[url] = {
                    "url": url,
                    "titulo": titulo,
                    "resumo": (resumo or corpo[:280])[:280],
                    "texto": corpo,
                    "data": (p.get("date") or "")[:10],
                    "veiculo": veiculo,
                    "secao": [],
                    "tipo": "Matéria",
                    "thumb": "",
                    "termo": term,
                }
            print(f"{veiculo} {term} p{page}: acumulado {len(wp_items)}")
            page += 1
            time.sleep(1)
    lst2 = sorted(wp_items.values(), key=lambda x: x["data"], reverse=True)
    (BASE / outname).write_text(json.dumps(lst2, ensure_ascii=False, indent=1), encoding="utf-8")
    ctx = sum(1 for x in lst2 if x.get("texto"))
    print(f"\nOK: {len(lst2)} itens ({len(lst2)-antes:+d}) · com texto: {ctx} -> {outname}")
