# -*- coding: utf-8 -*-
"""Atualiza o painel Legado MP-AP com vídeos novos do canal e matérias novas de clipping.

Lê os arquivos de dados/ (formato window.__X=(window.__X||[]).concat([...]);),
acrescenta só o que ainda não existe (deduplicado por URL / id de vídeo),
classifica por área CNMP (taxonomia_build.py), marca membros citados e o cruzamento
com notícias do portal, e regrava dados/ em blocos de até ~11,5 MB.

Uso:
    python3 scripts/atualizar.py              # clipping + vídeos
    python3 scripts/atualizar.py --so-clipping
    python3 scripts/atualizar.py --so-videos

Notícias do portal (mpap.mp.br) NÃO são coletadas aqui: o portal bloqueia acessos de
servidores fora do Brasil. Rode a coleta de notícias numa máquina no Brasil.
"""
import json, re, os, sys, time, html, unicodedata, datetime as dt, urllib.request, subprocess
from urllib.parse import quote

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
DADOS = os.path.join(ROOT, "dados")
INDEX = os.path.join(ROOT, "index.html")
sys.path.insert(0, BASE)
from taxonomia_build import build_taxo, fold
import membros_canon as MC

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36"
CHANNEL_ID = "UCoNpV7Rtra7sTZCp6cX8J7g"   # @CanalMPAP
CHUNK = 11_500_000                         # bytes por arquivo de dados (limite de publicação: 16 MB)
FOLGA_DIAS = 10                            # recoleta a partir de (última data do veículo − folga)
TERMOS = ["Ministério Público do Amapá", "Ministério Público do Estado do Amapá",
          "MP-AP", "MPAP", "MP do AP", "MP do Amapá"]
REL = re.compile(r"(?<![a-z0-9])(ministerio publico do (estado do )?amapa|mp[- /]?ap|mpap|mp do (ap|amapa))(?![a-z0-9])", re.I)
TAG_RE = re.compile(r"<[^>]+>")

# ---------------------------------------------------------------- dados/*.js
PADRAO = re.compile(r"^window\.(__[A-Z]+)=\(window\.__[A-Z]+\|\|\[\]\)\.concat\((.*)\);\s*$", re.S)

# Textos completos ficam em arquivos à parte (dados/<prefixo>_txt_N.js), carregados pelo painel
# depois que a tela abre: assim a abertura baixa só o "leve" (títulos, datas, resumos).
PESADOS = {"__RAW": ("id", ("txt", "segs")),
           "__NEWS": ("url", ("txt",)),
           "__CLIPPING": ("url", ("texto", "fala", "segs"))}
TEXTOS_JS = "textos.js"                    # lista dos arquivos de textos, lida pelo painel

def carregar():
    dados, pes = {}, {}
    for f in sorted(os.listdir(DADOS)):
        if not f.endswith(".js") or f in ("meta.js", "linha.js", "vetores.js", TEXTOS_JS): continue
        txt = open(os.path.join(DADOS, f), encoding="utf-8").read()
        m = PADRAO.match(txt)
        if not m: raise SystemExit(f"formato inesperado em {f}")
        destino = pes if m.group(1).endswith("T") and m.group(1)[:-1] in PESADOS else dados
        destino.setdefault(m.group(1), []).extend(json.loads(m.group(2)))
    for var, recs in pes.items():                     # junta os textos de volta a cada item
        base = var[:-1]; chave = PESADOS[base][0]
        por = {x.get(chave): x for x in dados.get(base, [])}
        for r in recs:
            x = por.get(r.pop("k"))
            if x is not None: x.update(r)
    return dados

def _gravar_blocos(var, prefixo, itens):
    nomes, bloco, tam = [], [], 0
    def fecha():
        n = f"{prefixo}_{len(nomes)+1}.js"
        corpo = json.dumps(bloco, ensure_ascii=False, separators=(",", ":"))
        open(os.path.join(DADOS, n), "w", encoding="utf-8").write(f"window.{var}=(window.{var}||[]).concat({corpo});")
        nomes.append(n)
    for it in itens:
        s = len(json.dumps(it, ensure_ascii=False, separators=(",", ":")).encode())
        if bloco and tam + s > CHUNK:
            fecha(); bloco, tam = [], 0
        bloco.append(it); tam += s + 1
    if bloco or not nomes: fecha()
    return nomes

def _gravar_lista_textos(prefixo, nomes):
    p = os.path.join(DADOS, TEXTOS_JS); L = {}
    if os.path.exists(p):
        m = re.match(r"^window\.__TXTFILES=(.*);\s*$", open(p, encoding="utf-8").read(), re.S)
        if m: L = json.loads(m.group(1))
    L[prefixo] = nomes
    open(p, "w", encoding="utf-8").write("window.__TXTFILES=" + json.dumps(L, sort_keys=True) + ";")

def gravar(var, prefixo, itens):
    """Regrava dados/<prefixo>_N.js em blocos (só o leve, quando o acervo tem textos completos,
    que vão para dados/<prefixo>_txt_N.js); devolve a lista dos arquivos leves."""
    for f in os.listdir(DADOS):
        if re.match(rf"^{prefixo}_(txt_)?\d+\.js$", f): os.remove(os.path.join(DADOS, f))
    if var not in PESADOS:
        return _gravar_blocos(var, prefixo, itens)
    chave, campos = PESADOS[var]
    leves, textos = [], []
    for it in itens:
        leves.append({k: v for k, v in it.items() if k not in campos or not v})   # vazio fica no leve
        t = {k: it[k] for k in campos if it.get(k)}
        if t: textos.append({"k": it[chave], **t})
    _gravar_lista_textos(prefixo, _gravar_blocos(var + "T", prefixo + "_txt", textos))
    return _gravar_blocos(var, prefixo, leves)

def atualizar_index(prefixo, nomes):
    """Ajusta as tags <script src="dados/prefixo_N.js"> do index.html à nova quantidade de blocos."""
    h = open(INDEX, encoding="utf-8").read()
    tags = list(re.finditer(rf'<script src="dados/{prefixo}_\d+\.js"></script>', h))
    if not tags: raise SystemExit(f"index.html sem <script> de {prefixo}")
    novo = "".join(f'<script src="dados/{n}"></script>' for n in nomes)
    h = h[:tags[0].start()] + novo + h[tags[-1].end():]
    open(INDEX, "w", encoding="utf-8").write(h)

def gravar_meta():
    """dados/meta.js: data e hora (Macapá, UTC-3) da última atualização dos dados."""
    agora = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).isoformat(timespec="minutes")
    open(os.path.join(DADOS, "meta.js"), "w", encoding="utf-8").write(
        "window.__META=" + json.dumps({"atualizado_em": agora}) + ";")

# ---------------------------------------------------------------- utilidades
def norm(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()

def http_json(url, data=None, headers=None, tentativas=4):
    h = {"User-Agent": UA, **(headers or {})}
    ult = None
    for i in range(tentativas):
        try:
            req = urllib.request.Request(url, data=data, headers=h)
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            ult = e
            if "HTTP Error 400" in str(e): raise
            time.sleep(3 * (i + 1))
    raise ult

BOILER = re.compile(r"(?i)^(baixe o app do g1|agora no g1|veja o plant[ãa]o|v[íi]deos? com as not[íi]cias|"
                    r"assista\b|siga o g1|compartilhe|inscreva-se|receba as not[íi]cias|para ler mais not[íi]cias|"
                    r"acesse o g1|clique aqui|confira abaixo|veja abaixo)")
LEIA = re.compile(r"(?i)^(leia\s+tamb[ée]m|leia\s+mais|leia\s+ainda|veja\s+tamb[ée]m|saiba\s+mais|entenda\s+o\s+caso|"
                  r"relembre\s+o\s+caso|mais\s+not[íi]cias|outras\s+not[íi]cias|not[íi]cias\s+relacionadas)\b")

def limpar_corpo(body):
    out, pulando = [], False
    for linha in (body or "").split("\n"):
        l = re.sub(r"[ \t ]+", " ", linha).strip(" :-—•")
        if not l: continue
        if LEIA.match(l): pulando = True; continue
        if BOILER.match(l): continue
        if pulando:
            if re.search(r"[.!?…\"]$", l) or len(l) > 160: pulando = False
            else: continue
        out.append(l)
    txt = re.sub(r"\s+", " ", " ".join(out)).strip()
    txt = re.sub(r"(?i)\s*\b(leia|saiba|veja)\s+mais\s*(abaixo|aqui)?\s*[.:]", "", txt)
    return re.sub(r"\s+", " ", txt).strip()

def limpa(t):
    t = html.unescape(html.unescape(t or "")).replace(" ", " ")
    return re.sub(r"\s+", " ", t).strip()

# ---------------------------------------------------------------- coleta de clipping
def coletar_g1(desde, vistos):
    api = "https://busca.globo.com/v1/search"
    hd = {"Content-Type": "application/json", "X-Tenant-Id": "g1", "X-Track-Urls": "false",
          "Origin": "https://g1.globo.com", "Referer": "https://g1.globo.com/"}
    novos = {}
    for termo in TERMOS:
        frm = 0
        while frm < 300:
            body = json.dumps([{"search_profile": "sp_g1_globo_com", "query": "g1.info_query_recency",
                                "params": {"q": f'"{termo}"', "from": frm, "size": 10}}]).encode()
            try: hits = http_json(api, body, hd)[0]["result"]["hits"]["hits"]
            except Exception as e: print("  G1 erro:", e); break
            if not hits: break
            antigos = 0
            for h in hits:
                s = h.get("_source", {})
                data = (s.get("issued") or "")[:10]
                if data and data < desde: antigos += 1; continue
                url = s.get("url") or ""
                if not url or url in vistos or url in novos: continue
                corpo = limpar_corpo(s.get("body"))
                if not REL.search(norm(" ".join([s.get("title", ""), s.get("caption", ""), corpo]))): continue
                novos[url] = {"url": url, "titulo": s.get("title", ""), "resumo": s.get("caption") or corpo[:280],
                              "texto": corpo, "data": data, "veiculo": "G1", "secao": s.get("section") or [],
                              "tipo": s.get("species") or "", "thumb": s.get("thumbnail") or "", "termo": termo}
            if antigos == len(hits): break
            frm += 10; time.sleep(1)
    return list(novos.values())

WP = [("Diário do Amapá", "https://www.diariodoamapa.com.br/wp-json/wp/v2/posts"),
      ("SelesNafes.com", "https://selesnafes.com/wp-json/wp/v2/posts"),
      ("A Gazeta do Amapá", "https://agazetadoamapa.com.br/wp-json/wp/v2/posts"),
      ("Blog de Rocha", "https://www.blogderocha.com.br/wp-json/wp/v2/posts")]

def coletar_wp(veiculo, api, desde, vistos):
    novos = {}
    for termo in TERMOS:
        page = 1
        while page <= 20:
            url = f"{api}?search={quote(termo)}&per_page=50&page={page}&after={desde}T00:00:00&orderby=date&order=desc"
            try: posts = http_json(url)
            except Exception as e:
                if "400" not in str(e): print(f"  {veiculo} erro {termo} p{page}: {e}")
                break
            if not posts: break
            for p in posts:
                link = (p.get("link") or "").replace("agazetadoamapa.com.br/amapa/", "agazetadoamapa.com.br/")  # a API devolve /amapa/, que dá 404
                if not link or link in vistos or link in novos: continue
                titulo = TAG_RE.sub("", p.get("title", {}).get("rendered", ""))
                resumo = TAG_RE.sub("", p.get("excerpt", {}).get("rendered", "")).replace("&hellip;", "…").strip()
                raw = re.sub(r"(?i)</(p|div|h[1-6]|li)>", "\n", p.get("content", {}).get("rendered", ""))
                corpo = limpar_corpo(html.unescape(TAG_RE.sub(" ", raw)))
                if not REL.search(norm(titulo + " " + resumo + " " + corpo)): continue
                novos[link] = {"url": link, "titulo": titulo, "resumo": (resumo or corpo[:280])[:280], "texto": corpo,
                               "data": (p.get("date") or "")[:10], "veiculo": veiculo, "secao": [], "tipo": "Matéria",
                               "thumb": "", "termo": termo}
            if len(posts) < 50: break
            page += 1; time.sleep(1)
    return list(novos.values())


# Canais de TV do Amapá no YouTube (clipping de vídeos). Lidos pelo RSS do canal: os 15 envios
# mais recentes, com data exata e descrição; entram os que citam o MP-AP no título ou na descrição.
CANAIS_TV = [("NC TV Band Amapá", "UCn4NDp2hqnUHuRshFzSclnQ"),
             ("TV Equinócio", "UCODVHfwjtQVNAeeGgBB4A7A"),
             ("TV Diário Macapá", "UCldHqpe1Ahuhl93t_1C_nfQ")]


# Nos canais de TV do Amapá (cobertura só local) valem também termos mais amplos; um vídeo que
# só bate por eles é descartado se citar outro estado, o MPF ou o MPT.
REL_AMPLO = re.compile(r"(?<![a-z0-9])(gaeco|mpe|ministerio publico estadual|promotor[a]? de justica|promotoria"
                       r"|procuradoria[- ]geral de justica|procurador[a]?[- ]geral de justica)(?![a-z0-9])", re.I)
OUTRO_LUGAR = re.compile(r"(?<![a-z])(acre|alagoas|amazonas|bahia|ceara|distrito federal|espirito santo|goias|maranhao"
                         r"|mato grosso|minas gerais|paraiba|parana|pernambuco|piaui|rio de janeiro|rio grande do (norte|sul)"
                         r"|rondonia|roraima|santa catarina|sao paulo|sergipe|tocantins|mpf|ministerio publico federal"
                         r"|mpt|ministerio publico do trabalho|(do|no|em) para)(?![a-z])", re.I)
UF_OUTRA = re.compile(r"(?<![A-Za-z])(AC|AL|AM|BA|CE|DF|ES|GO|MA|MT|MS|MG|PA|PB|PR|PE|PI|RJ|RN|RS|RO|RR|SC|SP|SE|TO)(?![A-Za-z])")


def termo_tv(texto, nomes_rx):
    """Termo que liga o vídeo ao MP-AP (ou None). texto = título + descrição, original."""
    n = norm(texto).lower()
    if REL.search(n):
        return next((t for t in TERMOS if norm(t).lower() in n), "MP-AP")
    m = REL_AMPLO.search(n) or (nomes_rx.search(n) if nomes_rx else None)
    if not m: return None
    if OUTRO_LUGAR.search(n) or UF_OUTRA.search(texto): return None
    return m.group(0)


def coletar_youtube_canais(vistos, membros=()):
    nomes = [norm(x).lower() for x in membros if len(x.split()) >= 2]
    nomes_rx = re.compile(r"(?<![a-z])(" + "|".join(re.escape(x) for x in nomes) + r")(?![a-z])") if nomes else None
    novos = []
    for veiculo, cid in CANAIS_TV:
        try:
            req = urllib.request.Request(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}", headers={"User-Agent": UA})
            xml = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
        except Exception as e:
            print(f"  {veiculo}: erro no RSS ({e})"); continue
        n = 0
        for e in re.findall(r"<entry>(.*?)</entry>", xml, re.S):
            vid = re.search(r"<yt:videoId>(.*?)<", e).group(1)
            url = f"https://www.youtube.com/watch?v={vid}"
            if url in vistos: continue
            titulo = html.unescape(re.search(r"<title>(.*?)</title>", e, re.S).group(1)).strip()
            m = re.search(r"<media:description>(.*?)</media:description>", e, re.S)
            desc = html.unescape(m.group(1)).strip() if m else ""
            termo = termo_tv(titulo + " " + desc, nomes_rx)
            if not termo: continue
            novos.append({"url": url, "titulo": titulo, "resumo": (desc or titulo)[:280], "texto": desc or titulo,
                          "data": re.search(r"<published>(.*?)<", e).group(1)[:10], "veiculo": veiculo,
                          "secao": [], "tipo": "Vídeo", "thumb": f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg",
                          "termo": termo})
            n += 1
        print(f"  {veiculo} (YouTube): +{n}")
    return novos

# ---------------------------------------------------------------- enriquecimento
TAX = build_taxo()
def classifica(texto):
    t = fold(texto); sc = {}
    for a in TAX:
        s = 0
        for termo, peso in a["t"]:
            n = len(re.findall(r"(?<![a-z0-9])" + re.escape(termo) + r"(?![a-z0-9])", t))
            if n: s += peso * (1 + 0.35 * min(n - 1, 6))
        if s: sc[a["d"]] = s
    if not sc: return None, 0
    ordem = sorted(sc.items(), key=lambda x: -x[1]); tot = sum(v for _, v in ordem) or 1
    return ordem[0][0], round(ordem[0][1] / tot, 3)

STOPX = set("""para pelo pela pelos pelas sobre entre desde durante após antes ainda como onde quando
 este esta esses essas aquele aquela seus suas nossa nosso mais menos muito pouco todos todas
 amapa amapá macapa macapá publico público ministerio ministério justica justiça promotor
 promotora promotoria promotorias estado estadual""".split())
def tok(t): return {w for w in re.findall(r"[a-zà-ÿ]{5,}", fold(t or "")) if w not in STOPX}
def pdata(d):
    d = (d or "").strip()
    try:
        if re.match(r"^\d{4}-\d{2}-\d{2}", d): return dt.date.fromisoformat(d[:10])
        if re.match(r"^\d{2}/\d{2}/\d{4}", d): return dt.date(int(d[6:10]), int(d[3:5]), int(d[0:2]))
    except Exception: pass
    return None

def enriquecer_clipping(itens, membros, news):
    por_dia = {}
    for n in news:
        tk, d = tok(n.get("titulo")), pdata(n.get("data"))
        if tk and d: por_dia.setdefault(d.toordinal(), []).append((tk, n))
    for c in itens:
        c["titulo"], c["resumo"] = limpa(c.get("titulo")), limpa(c.get("resumo"))
        c["texto"] = limpa(c.get("texto"))
        area, _ = classifica((c["titulo"] + " ") * 2 + c["resumo"] + " " + c["texto"][:6000])
        if area: c["area"] = area
        blob = c["titulo"] + " " + (c["texto"] or c["resumo"])
        cit = MC.canon_lista([m for m in membros if m in blob])
        if cit: c["membros"] = cit[:8]
        tk, dc = tok(c["titulo"]), pdata(c["data"])
        if len(tk) >= 3 and dc:
            best, bs = None, 0
            for off in range(-7, 8):
                for tk2, n in por_dia.get(dc.toordinal() + off, []):
                    inter = tk & tk2
                    if len(inter) < 3: continue
                    j = len(inter) / len(tk | tk2)
                    if j > bs: bs, best = j, n
            if best and bs >= 0.5:
                c["repercute"] = {"titulo": best.get("titulo"), "url": best.get("url"), "data": best.get("data")}
        c["texto"] = c["texto"][:4000]
    return itens

# ---------------------------------------------------------------- vídeos
def after_dash(t):
    for sep in (" - ", " – ", " — "):
        if sep in t: return t.split(sep, 1)[1].strip()
    return ""

def categorize(title):
    """(prog, tema, sub, resumo) do vídeo."""
    u = title.upper()
    if "RETRANSMISS" in u:
        if "RADAR MP" in u or "PODCAST" in u:
            te = after_dash(title) or "Institucional"; return ("Radar MP (retransmissão)", te, te, f"Retransmissão do podcast Radar MP: {te}.")
        if "INFORME MP" in u:
            te = after_dash(title) or "Institucional"; return ("Informe MP (retransmissão)", te, te, f"Retransmissão do programa Informe MP: {te}.")
        if "JORNAL" in u:
            return ("Jornal MP-AP (retransmissão)", "Telejornal institucional", "Notícias MP-AP", "Retransmissão do telejornal Jornal MP-AP.")
    if "INFORME MP" in u:
        te = after_dash(title) or "Institucional"; return ("Informe MP", te, te, f"Episódio do programa Informe MP: {te}.")
    if "PODCAST" in u or "RADAR MP" in u:
        te = after_dash(title) or "Institucional"; return ("Radar MP", te, te, f"Episódio do podcast Radar MP: {te}.")
    if "JORNAL" in u:
        head = title.split(":", 1)[1].strip() if ":" in title else ""
        return ("Jornal MP-AP", "Telejornal institucional", head or "Notícias MP-AP",
                f"Reportagem do Jornal MP-AP: {head}." if head else "Edição do telejornal Jornal MP-AP.")
    if "SAÚDE CIDAD" in u or "SAUDE CIDAD" in u:
        st = re.sub(r"SA[ÚU]DE CIDAD[ÃA]:?", "", title, flags=re.I).strip(); return ("Saúde Cidadã", "Saúde", st, f"Programa Saúde Cidadã: {st}.")
    if "MINUTO ELEITORA" in u:
        te = title.split("|")[0].strip() or title; return ("Minuto Eleitoral", "Eleitoral", te, f"Episódio da série Minuto Eleitoral: {te}.")
    if "CAO CAST" in u: return ("CAO Cast", "Institucional", title, "Episódio do podcast CAO Cast.")
    if "EXPOFEIRA" in u: return ("RTV MP na Expofeira", "Evento institucional", "Cobertura Expofeira", "Cobertura da RTV MP na Expofeira.")
    if "RTV MP" in u: return ("RTV MP", "Comunicação institucional", title, f"Vídeo institucional da RTV MP: {title}.")
    if "SESSÃO DO CPJ" in u or "COLÉGIO DE PROCURADORES" in u:
        return ("Sessões e Colegiados", "Órgãos colegiados", title, f"Transmissão de sessão de órgão colegiado: {title}.")
    if "CAPACITAÇÃO" in u or "TREINAMENTO" in u: return ("Capacitações e lives", "Capacitação", title, f"Capacitação institucional: {title}.")
    if any(k in u for k in ("SEMINARIO", "SEMINÁRIO", "CONGRESSO", "WORKSHOP")): return ("Eventos", "Evento institucional", title, f"Cobertura de evento: {title}.")
    return ("Institucional", "Institucional", title, f"Vídeo institucional: {title}.")


# Refinamento dos programas: séries e campanhas que a regra por título deixava em "Institucional"
# (e reportagens de TV que caíam em "Jornal MP-AP" pela palavra "Jornal").
REGRAS_PROGRAMA = [
    ("Na TV", r"[-:] *(jornal nacional|jornal da band|fant[aá]stico|cqc|bom dia brasil|bom dia amaz[oô]nia|amap[aá] tv)\s*$|^cqc "),
    ("Sessões e Colegiados", r"reuni[aã]o do (csmp|cpj)|\bcpj/mp-ap\b"),
    ("Aniversário do MP-AP", r"\b(29|30|35) anos\b|dia estadual do (minist[eé]rio p[uú]blico|mp)"),
    ("Minuto Eleitoral", r"crimes? eleitora|turno das elei|pesquisa eleitoral|ass[eé]dio eleitoral|capta[cç][aã]o il[ií]cita de sufr|propaganda eleitoral|informa[cç][aã]o falsa sobre candidat"),
    ("Educação Fiscal", r"impostos?\b|tribut|\bicms\b|\biptu\b"),
    ("Série Histórias da Baixada", r"^\d{2}\s{2,}\S"),
    ("Justiça Restaurativa", r"restaurativ"),
    ("Capacitações e lives", r"\blive\b|curso on ?line|palestra|google day"),
    ("Campanhas", r"covid|coronav|fiqueemcasa|novo ?normal|vacina|voc[eê] pega|previnir|term[oô]metros|retorno ao trabalho|ve[ií]culos oficiais|"
                  r"sos mulher|viol[eê]ncia (dom[eé]stica|sexual)|proteja nossas crian|reciclar|fake ?news|elei[cç][oõ]es ?2020|import[aâ]ncia de votar|setembro amarelo|"
                  r"o mp-ap est[aá] vigilante|o minist[eé]rio p[uú]blico n[aã]o para|amor em sol"),
    ("Datas e homenagens", r"^dia (da|das|do|dos|nacional)\b|homenage|mulheres (que inspiram|do mp)|cantata|santa missa"),
    ("Eventos", r"corrida|hackfest"),
]


def refinar_programa(titulo, prog):
    """Aplica REGRAS_PROGRAMA a vídeos em 'Institucional' ou a reportagens de TV classificadas como Jornal MP-AP."""
    t = titulo.lower()
    for nome, rx in REGRAS_PROGRAMA:
        if nome == "Na TV" and re.search(rx, t): return nome
        if prog == "Institucional" and re.search(rx, t): return nome
    return prog

def hms(s):
    s = int(float(s or 0)); return "%02d:%02d:%02d" % (s // 3600, (s % 3600) // 60, s % 60)

def coletar_videos(raw):
    have = {r["id"]: r for r in raw}
    out = subprocess.run(["yt-dlp", "--flat-playlist", "--extractor-args", "youtube:lang=pt",
                          "--print", "%(id)s\t%(title)s\t%(duration)s", f"https://www.youtube.com/channel/{CHANNEL_ID}/videos"],
                         capture_output=True, text=True, timeout=600).stdout
    lista = [l.split("\t") for l in out.strip().split("\n") if l.count("\t") == 2]
    if not lista: print("  canal: lista vazia (bloqueio?)"); return []
    # datas exatas pelo RSS (últimos 15 envios)
    rss = urllib.request.urlopen(urllib.request.Request(
        f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}", headers={"User-Agent": UA}), timeout=60).read().decode()
    datas = {re.search(r"<yt:videoId>(.*?)<", e).group(1): re.search(r"<published>(.*?)<", e).group(1)[:10]
             for e in re.findall(r"<entry>(.*?)</entry>", rss, re.S)}
    novos = []
    for i, (vid, titulo, dur) in enumerate(lista):
        if vid in have: continue
        iso, aprox = datas.get(vid), False
        if not iso:  # sem data no RSS: herda a do vizinho já catalogado mais próximo (lista vem do mais novo ao mais antigo)
            viz = next((have[lista[j][0]] for j in range(i + 1, len(lista)) if lista[j][0] in have), None)
            if viz: d, m, y = viz["data"].split("/"); iso, aprox = f"{y}-{m}-{d}", True
        if not iso: continue
        y, m, d = iso.split("-")
        prog, tema, sub, resumo = categorize(titulo)
        prog = refinar_programa(titulo, prog)
        if aprox: resumo += " (data aproximada, pela posição no canal)"
        area, conf = classifica((titulo + " ") * 2 + tema)
        try: ds = int(float(dur))
        except Exception: ds = 0
        novos.append({"id": vid, "t": titulo, "prog": prog, "tema": tema, "sub": sub, "data": f"{d}/{m}/{y}",
                      "dur": hms(ds), "ds": ds, "link": f"https://www.youtube.com/watch?v={vid}", "resumo": resumo,
                      "txt": "", "area": area or "Institucional (Área-Meio do MP)", "aconf": conf or 0})
    return novos

# ---------------------------------------------------------------- principal
def main():
    so_c, so_v = "--so-clipping" in sys.argv, "--so-videos" in sys.argv
    D = carregar()
    clip, raw, news = D["__CLIPPING"], D["__RAW"], D["__NEWS"]
    print(f"atual: {len(clip)} clipping · {len(raw)} vídeos · {len(news)} notícias")
    mudou = False

    if not so_v:
        vistos = {c["url"] for c in clip}
        ult = {}
        for c in clip: ult[c["veiculo"]] = max(ult.get(c["veiculo"], ""), c.get("data", ""))
        def desde(v): return (dt.date.fromisoformat(ult[v]) - dt.timedelta(days=FOLGA_DIAS)).isoformat()
        membros = sorted({m for c in clip for m in c.get("membros", [])} | set(MC.ALIAS), key=len, reverse=True)
        novos = coletar_g1(desde("G1"), vistos)
        print(f"  G1 desde {desde('G1')}: +{len(novos)}")
        for veiculo, api in WP:
            n = coletar_wp(veiculo, api, desde(veiculo), vistos | {x['url'] for x in novos})
            print(f"  {veiculo} desde {desde(veiculo)}: +{len(n)}"); novos += n
        novos += coletar_youtube_canais(vistos | {x["url"] for x in novos}, membros)
        enriquecer_clipping(novos, membros, news)
        mudou = mudou or bool(novos)
        clip = sorted(clip + novos, key=lambda x: x.get("data", ""), reverse=True)
        atualizar_index("clipping", gravar("__CLIPPING", "clipping", clip))
        print(f"clipping: +{len(novos)} → {len(clip)}")

    if not so_c:
        nv = coletar_videos(raw)
        for v in nv: print(f"  vídeo novo: {v['data']} {v['t']}")
        mudou = mudou or bool(nv)
        raw = sorted(raw + nv, key=lambda r: pdata(r["data"]) or dt.date.min, reverse=True)
        atualizar_index("raw", gravar("__RAW", "raw", raw))
        print(f"vídeos: +{len(nv)} → {len(raw)}")
    if mudou: gravar_meta()   # só marca nova data/hora quando entrou dado novo

if __name__ == "__main__":
    main()
