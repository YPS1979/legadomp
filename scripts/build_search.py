# -*- coding: utf-8 -*-
import os, csv, json, base64

BASE=os.path.dirname(__file__)

CSVF=os.path.join(BASE,"Indexacao_PODCAST_INFORMEMP.csv")
TDIR=os.path.join(BASE,"transcricoes")
TSDIR=os.path.join(BASE,"transcricoes_ts")  # opcional: JSON com timestamps

def read_file_retry(p,retries=4,delay=6):
    import time
    for i in range(retries):
        try: return open(p,encoding="utf-8").read()
        except (TimeoutError,OSError):
            if i<retries-1: time.sleep(delay)
    return ""

def dsec(h):
    try:
        p=[int(x) for x in h.split(":")]
        if len(p)==3: return p[0]*3600+p[1]*60+p[2]
        if len(p)==2: return p[0]*60+p[1]
    except: pass
    return 0

recs=[]
for r in list(csv.reader(open(CSVF,encoding="utf-8-sig")))[1:]:
    link=r[5]; vid=link.split("v=")[1] if "v=" in link else ""
    txt=""; segs=None
    ref=r[14]
    tsp=os.path.join(TSDIR,vid+".json")
    if os.path.exists(tsp):
        try:
            arr=json.load(open(tsp,encoding="utf-8"))
            segs=[[round(float(a["start"]),1), a["text"]] for a in arr if a.get("text")]
            txt=" ".join(s[1] for s in segs)
        except: segs=None
    if not txt and ref.startswith("transcricoes/"):
        p=os.path.join(BASE,ref)
        if os.path.exists(p):
            c=read_file_retry(p).strip()
            if c and c!="__SEM_LEGENDA__": txt=c
    rec={"id":vid,"t":r[1],"prog":r[4],"tema":r[7],"sub":r[8],
         "data":r[6],"dur":r[13],"ds":dsec(r[13]),"link":link,"resumo":r[11],"txt":txt}
    if segs: rec["segs"]=segs
    recs.append(rec)

DATA=json.dumps(recs,ensure_ascii=False)

# --- Notícias (aba Buscar): texto integral de ../raw/*.md (type: webpage) ---
def load_news():
    import glob, re, html as _html
    out=[]
    for p in sorted(glob.glob(os.path.join(BASE,"..","raw","*.md"))):
        raw=read_file_retry(p)
        if not raw or "type: webpage" not in raw[:400]: continue
        m=re.match(r"^---\n(.*?)\n---\n", raw, re.S)
        if not m: continue
        fm=m.group(1)
        def fv(k):
            mm=re.search(r'^'+k+r':\s*"?(.*?)"?\s*$', fm, re.M)
            return mm.group(1) if mm else ""
        titulo=_html.unescape(fv("title")); url=fv("source_url")
        body=raw[m.end():]
        # conteúdo real começa em "Publicado em DD/MM/AAAA [HH:MM:SS]."; antes é menu do site
        # (em parte dos arquivos o corpo é uma linha única — não usar [^\n]*)
        pm=re.search(r"Publicado em:?\s*(\d{2}/\d{2}/\d{4})(?:\s+\d{2}:\d{2}(?::\d{2})?)?\.?", body)
        data=""
        if pm:
            data=pm.group(1); body=body[pm.end():]
        else:
            # fallback: corta até o 1º parágrafo longo após o título
            body=re.sub(r"^.*?\n---\n", "", body, count=1, flags=re.S)
        # corta menu de rodapé (quando repetido depois do texto)
        for mk in (" Pular para o conteúdo"," INTRANET (abre"," Menu Completo",
                   " Feed RSS (abre"," LGPD Comunicação - RTV"):
            i=body.find(mk,200)
            if i>0: body=body[:i]
        txt=_html.unescape(re.sub(r"\s+"," ",body)).strip()
        if not txt or not titulo: continue
        out.append({"titulo":titulo,"url":url,"data":data,"txt":txt})
    return out
NEWS_LIST=load_news()
# categoria/assunto de cada notícia (dados abertos do endpoint do portal; cache local)
_ncp=os.path.join(BASE,"news_categorias.json")
if os.path.exists(_ncp):
    try:
        _nc=json.loads(read_file_retry(_ncp))
        for n in NEWS_LIST: n["cat"]=_nc.get(n["url"],"")
    except Exception: pass
NEWS=json.dumps(NEWS_LIST,ensure_ascii=False)

# métricas públicas do YouTube (coletadas por build_metrics.py com a chave LOCAL;
# somente os DADOS são embutidos — a chave nunca entra no HTML)
MET={"m":{},"canal":{},"hist":[],"gerado_em":""}
_mp=os.path.join(BASE,"metricas.json")
if os.path.exists(_mp):
    try: MET=json.loads(read_file_retry(_mp))
    except Exception: pass
METRICS=json.dumps(MET,ensure_ascii=False)

# --- Cobertura cruzada vídeo <-> notícia (similaridade TF-IDF, no build) ---
def cross_coverage(recs, news):
    import re, unicodedata
    from collections import defaultdict
    from math import log, sqrt
    STOPW=set(("de da do das dos e em no na nos nas um uma os as que com por para ao aos sobre entre "
        "sua seu suas seus foi ser sao tem mais como pelo pela dia mpap ministerio publico amapa "
        "promotor promotora justica estado noticia sao dos das dias dessa desse dele dela dos").split())
    def toks(s):
        s=unicodedata.normalize("NFD",(s or "").lower())
        s="".join(c for c in s if not unicodedata.combining(c))
        return [w for w in re.findall(r"[a-z]{4,}", s) if w not in STOPW]
    vtok=[toks(r["t"]+" "+r.get("tema","")+" "+r.get("txt","")) for r in recs]
    ntok=[toks(n["titulo"]+" "+n["titulo"]+" "+n["txt"]) for n in news]
    alltok=vtok+ntok; N=len(alltok)
    df=defaultdict(int)
    for tk in alltok:
        for w in set(tk): df[w]+=1
    idf={w: log(1+N/df[w]) for w in df}
    def vec(tk):
        tf=defaultdict(int)
        for w in tk: tf[w]+=1
        v={w:(1+log(tf[w]))*idf[w] for w in tf}
        top=sorted(v.items(), key=lambda x:-x[1])[:25]
        nrm=sqrt(sum(w*w for _,w in top)) or 1.0
        return {w:wt/nrm for w,wt in top}
    vv=[vec(t) for t in vtok]; nv=[vec(t) for t in ntok]
    inv=defaultdict(list)
    for ni,v in enumerate(nv):
        for w,wt in v.items(): inv[w].append((ni,wt))
    byv=defaultdict(list); byn=defaultdict(list)
    for vi,v in enumerate(vv):
        acc=defaultdict(float)
        for w,wt in v.items():
            for ni,nwt in inv.get(w,()): acc[ni]+=wt*nwt
        for ni,sc in acc.items():
            if sc>=0.12:
                byv[recs[vi]["id"]].append((sc,news[ni]["url"]))
                byn[news[ni]["url"]].append((sc,recs[vi]["id"]))
    XV={k:[u for _,u in sorted(l,reverse=True)[:3]] for k,l in byv.items()}
    XN={k:[v for _,v in sorted(l,reverse=True)[:3]] for k,l in byn.items()}
    return XV, XN
XV_MAP, XN_MAP = cross_coverage(recs, NEWS_LIST)
XV=json.dumps(XV_MAP,ensure_ascii=False)
XN=json.dumps(XN_MAP,ensure_ascii=False)

# --- Classificação por área da Tabela Unificada do CNMP (níveis altos) ---
def classificar_acervo(recs, news):
    try:
        import sys; sys.path.insert(0, BASE)
        from taxonomia_build import build_taxo, fold
    except Exception as e:
        print("taxonomia indisponível:", e); return {}, 0
    TAX = build_taxo()
    import re as _re
    def _wcount(t, termo):
        # conta ocorrências como palavra/expressão inteira (evita "rio" dentro de "ministerio")
        return len(_re.findall(r"(?<![a-z0-9])"+_re.escape(termo)+r"(?![a-z0-9])", t))
    def classifica(texto):
        t = fold(texto); sc = {}
        for a in TAX:
            s = 0
            for termo, peso in a["t"]:
                n = _wcount(t, termo)
                if n: s += peso * (1 + 0.35 * min(n - 1, 6))
            if s: sc[a["d"]] = s
        if not sc: return None, 0
        ordem = sorted(sc.items(), key=lambda x: -x[1])
        tot = sum(v for _, v in ordem) or 1
        return ordem[0][0], round(ordem[0][1] / tot, 3)
    n_ok = 0
    for r in recs:
        area, conf = classifica((r.get("t","")+" ")*2 + (r.get("tema","") or "") + " " + (r.get("txt","") or "")[:6000])
        if area: r["area"] = area; r["aconf"] = conf; n_ok += 1
    for n in news:
        area, conf = classifica((n.get("titulo","")+" ")*2 + (n.get("txt","") or "")[:6000])
        if area: n["area"] = area; n["aconf"] = conf; n_ok += 1
    areas = [a["d"] for a in TAX]
    return areas, n_ok
AREAS_LIST, N_CLASS = classificar_acervo(recs, NEWS_LIST)
AREAS=json.dumps(AREAS_LIST,ensure_ascii=False)
DATA=json.dumps(recs,ensure_ascii=False)      # regenera com o campo 'area'
NEWS=json.dumps(NEWS_LIST,ensure_ascii=False)

# --- Clipping (gerado por fetch_clipping.py -> clipping_g1.json + clipping_da.json) ---
CLIP_LIST=[]
for _cf in ("clipping_g1.json","clipping_da.json","clipping_sn.json","clipping_gz.json"):
    try:
        CLIP_LIST+=json.load(open(os.path.join(BASE,_cf),encoding="utf-8"))
    except Exception:
        pass
for _c in CLIP_LIST:  # unifica selos da Globo sob "G1"
    if _c.get("veiculo") in ("GloboVideos","Globo","g1"): _c["veiculo"]="G1"
CLIP_LIST.sort(key=lambda x:x.get("data",""),reverse=True)
# classifica o clipping por área de atuação (mesma taxonomia CNMP)
try:
    import sys; sys.path.insert(0, BASE)
    from taxonomia_build import build_taxo, fold
    import re as _re2
    _TAXC = build_taxo(); _nclip = 0
    for _c in CLIP_LIST:
        _t = fold((_c.get("titulo","")+" ")*2 + (_c.get("resumo","") or "") + " " + (_c.get("texto","") or "")[:6000])
        _sc = {}
        for _a in _TAXC:
            _s = 0
            for _termo,_peso in _a["t"]:
                _n = len(_re2.findall(r"(?<![a-z0-9])"+_re2.escape(_termo)+r"(?![a-z0-9])", _t))
                if _n: _s += _peso*(1+0.35*min(_n-1,6))
            if _s: _sc[_a["d"]] = _s
        if _sc:
            _c["area"] = max(_sc.items(), key=lambda x:x[1])[0]; _nclip += 1
    print("clipping classificado por área:", _nclip, "/", len(CLIP_LIST))
except Exception as _e:
    print("taxonomia clipping indisponível:", _e)
_CLIP_CAP = 4000   # caracteres de texto integral embutidos por matéria (busca)
import html as _html, re as _re3
def _limpa(t):
    t = _html.unescape(_html.unescape(t or ""))
    t = t.replace("\u00a0", " ")
    return _re3.sub(r"\s+", " ", t).strip()
_semtxt = 0
for _c in CLIP_LIST:
    _c["titulo"] = _limpa(_c.get("titulo"))
    _c["resumo"] = _limpa(_c.get("resumo"))
    _c["texto"]  = _limpa(_c.get("texto"))
    _tx = (_c.get("texto") or "").strip()
    if not _tx: _semtxt += 1
    _c["texto"] = _tx[:_CLIP_CAP]
print("clipping com texto integral:", len(CLIP_LIST)-_semtxt, "/", len(CLIP_LIST))
# membros citados, tom da menção e cruzamento com o acervo próprio
import re
try:
    _MJ=json.load(open(os.path.join(BASE,"membros.json"),encoding="utf-8"))
    _MEMBROS=[m["nome"] for m in _MJ]
    _MEMBROS_V=[(m["nome"], [m["nome"]]+list(m.get("variantes") or [])) for m in _MJ]
except Exception:
    _MEMBROS=[]; _MEMBROS_V=[]
_NEWS_IDX={}
for _n in NEWS_LIST:
    _k=" ".join(sorted(set(re.findall(r"[a-zà-ÿ]{5,}", (_n.get("titulo") or "").lower()))))
    _NEWS_IDX.setdefault(_k[:120], _n)
import difflib as _dl
_titmap=[( (n.get("titulo") or "").lower(), n) for n in NEWS_LIST if n.get("titulo")]
_ncit=_ncross=0
for _c in CLIP_LIST:
    _blob=(_c.get("titulo","")+" "+(_c.get("texto") or _c.get("resumo") or ""))
    _cit=[m for m,_vs in _MEMBROS_V if any(v in _blob for v in _vs)]
    if _cit: _c["membros"]=_cit[:8]; _ncit+=1
# cruzamento: matéria da imprensa que repercute DIRETAMENTE uma notícia do portal
import datetime as _dt
_STOPX = set("""para pelo pela pelos pelas sobre entre desde durante após antes ainda como onde quando
              este esta esses essas aquele aquela seus suas nossa nosso mais menos muito pouco todos todas
              amapa amapá macapa macapá publico público ministerio ministério justica justiça promotor
              promotora promotoria promotorias estado estadual""".split())
def _tok(t):
    return {w for w in re.findall(r"[a-zà-ÿ]{5,}", fold(t or "")) if w not in _STOPX}
def _data(d):
    d = (d or "").strip()
    try:
        if re.match(r"^\d{4}-\d{2}-\d{2}", d): return _dt.date.fromisoformat(d[:10])
        if re.match(r"^\d{2}/\d{2}/\d{4}", d): return _dt.date(int(d[6:10]), int(d[3:5]), int(d[0:2]))
    except Exception: pass
    return None
_news_ok = [(_tok(n.get("titulo")), _data(n.get("data")), n) for n in NEWS_LIST if n.get("titulo")]
_news_ok = [x for x in _news_ok if x[0] and x[1]]
_por_dia = {}
for _tk, _dd2, _n in _news_ok:
    _por_dia.setdefault(_dd2.toordinal(), []).append((_tk, _n))
for _c in CLIP_LIST:
    _tk = _tok(_c.get("titulo")); _dc = _data(_c.get("data"))
    if len(_tk) < 3 or not _dc: continue
    _best, _bs = None, 0
    for _off in range(-7, 8):                       # até uma semana de diferença
        for _tk2, _n in _por_dia.get(_dc.toordinal() + _off, []):
            _inter = _tk & _tk2
            if len(_inter) < 3: continue            # ao menos 3 palavras fortes em comum
            _j = len(_inter) / len(_tk | _tk2)
            if _j > _bs: _bs, _best = _j, _n
    if _best and _bs >= 0.5:                        # metade do vocabulário do título em comum
        _c["repercute"] = {"titulo": _best.get("titulo"), "url": _best.get("url"), "data": _best.get("data")}
        _ncross += 1
print("clipping com membros citados:", _ncit, "| repercussão do portal:", _ncross)
GZLOGO="data:image/png;base64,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"
CLIP=json.dumps(CLIP_LIST,ensure_ascii=False)
MEMBROS=json.dumps(_MEMBROS,ensure_ascii=False)

BRAND="Assessoria de Comunicação do Ministério Público do Amapá"
import base64
LOGO=""
lp=os.path.join(BASE,"mpap-logo.png")
if os.path.exists(lp):
    LOGO="data:image/png;base64,"+base64.b64encode(open(lp,"rb").read()).decode()

TPL=r"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Acervo da Comunicação — MP-AP</title>
<style>
:root{
 --blue:#0b3d66;--blue-d:#082d4c;--green:#1f7a4d;--gold:#b8860b;
 --tx:#1c2733;--mut:#5b6774;--bg:#f2f5f8;--card:#ffffff;--bd:#dbe3ea;--mark:#ffe9a6;
 --bluec:#e8f1f9;
}
*{box-sizing:border-box}
html,body{margin:0}
/* movimento: curva Apple + entrada suave dos resultados */
.card,.kpi,.sec,.chip,.snip,.abtn,.rbtn,.thumb,#themeToggle,#pbtn,#fbtn,#lbtn,#sbtn,#slbtn,#sdbtn,.sfsrc{
 transition-timing-function:cubic-bezier(.22,1,.36,1)}
@keyframes glassIn{from{opacity:0;transform:translateY(10px) scale(.99)}to{opacity:1;transform:none}}
#sres .card,#results .card{animation:glassIn .42s cubic-bezier(.22,1,.36,1) both}
#sres .card:nth-child(1){animation-delay:.02s}#sres .card:nth-child(2){animation-delay:.05s}
#sres .card:nth-child(3){animation-delay:.08s}#sres .card:nth-child(4){animation-delay:.11s}
#sres .card:nth-child(5){animation-delay:.14s}#sres .card:nth-child(n+6){animation-delay:.16s}
.panel.on>*{animation:glassIn .45s cubic-bezier(.22,1,.36,1) both}
.panel.on>*:nth-child(2){animation-delay:.06s}.panel.on>*:nth-child(3){animation-delay:.12s}
.resumobox,.pane-sinopse{animation:glassIn .35s cubic-bezier(.22,1,.36,1) both}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;color:var(--tx);
 font-size:11.8px;line-height:1.5;background:var(--bg);min-height:100vh}
body::before{content:'';position:fixed;inset:0;z-index:-1;background-color:var(--bg);
 background-image:radial-gradient(640px 440px at 8% 4%,rgba(11,61,102,.16),transparent 70%),
  radial-gradient(540px 400px at 94% 16%,rgba(31,122,77,.13),transparent 70%),
  radial-gradient(500px 380px at 16% 84%,rgba(184,134,11,.11),transparent 70%),
  radial-gradient(580px 440px at 84% 94%,rgba(11,61,102,.13),transparent 70%)}
.shell{display:flex;align-items:flex-start;width:100%;min-height:100vh}

/* ---- Manual do usuário (visual moderno) ---- */
.man{display:flex;flex-direction:column;gap:14px;margin-top:6px}
.man-hero{border-radius:16px;padding:20px 22px;color:#fff;
 background:linear-gradient(135deg,#0070b0 0%,#00588c 55%,#007030 100%)}
.man-kicker{font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;opacity:.85;font-weight:700}
.man-hero h2{margin:7px 0 6px;font-size:22px;line-height:1.2;color:#fff}
.man-hero p{margin:0;font-size:13.5px;line-height:1.55;opacity:.94;max-width:70ch}
.man-nums{display:flex;flex-wrap:wrap;gap:22px;margin-top:14px}
.man-nums div{display:flex;flex-direction:column}
.man-nums b{font-size:19px;font-weight:800;line-height:1.1}
.man-nums span{font-size:10.5px;text-transform:uppercase;letter-spacing:.07em;opacity:.85}
.man-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:11px}
.man-card{border-radius:14px;padding:14px 15px;background:rgba(0,112,176,.06);
 border:1px solid rgba(0,112,176,.14)}
.man-ic{font-size:20px;line-height:1;margin-bottom:7px}
.man-card h3{margin:0 0 5px;font-size:14px;color:var(--blue-d)}
.man-card p{margin:0;font-size:12.5px;line-height:1.5;color:var(--mut)}
.man-sec{border-radius:14px;padding:15px 17px;background:rgba(255,255,255,.55);
 border:1px solid rgba(0,0,0,.06)}
.man-sec h3{margin:0 0 8px;font-size:15px;color:var(--blue-d);display:flex;align-items:center;gap:9px}
.man-n{display:inline-flex;align-items:center;justify-content:center;width:23px;height:23px;
 border-radius:50%;background:var(--blue);color:#fff;font-size:12px;font-weight:800;flex:none}
.man-sec p{margin:0 0 8px;font-size:13px;line-height:1.55}
.man-list{margin:0;padding-left:19px;font-size:13px;line-height:1.6}
.man-list li{margin-bottom:4px}
.man-tip{margin-top:9px !important;padding:9px 12px;border-radius:10px;
 background:rgba(240,192,0,.13);border-left:3px solid var(--gold,#f0c000);font-size:12.5px !important}
.man-sec-alt{background:rgba(0,112,48,.05);border-color:rgba(0,112,48,.15)}
.man-why{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:11px}
.man-why div{display:flex;flex-direction:column;gap:3px}
.man-why b{font-size:13px;color:var(--green,#007030)}
.man-why span{font-size:12.5px;line-height:1.5;color:var(--mut)}
.man-foot{font-size:12.5px;line-height:1.55;color:var(--mut)}
.man-foot p{margin:0 0 7px}
body.dark .man-card{background:rgba(0,112,176,.13);border-color:rgba(120,180,220,.2)}
body.dark .man-sec{background:rgba(24,38,54,.55);border-color:rgba(255,255,255,.07)}
body.dark .man-sec-alt{background:rgba(0,112,48,.14);border-color:rgba(90,180,130,.2)}
@media print{.man-hero{background:#0070b0 !important;-webkit-print-color-adjust:exact;print-color-adjust:exact}}

/* ---- Botões liquid glass (Clipping) ---- */
.btn-glass{
 position:relative;border:1px solid rgba(150,208,245,.55);
 background:linear-gradient(140deg,rgba(222,242,255,.72),rgba(180,222,250,.4) 45%,rgba(255,255,255,.66));
 color:#12688f;font-weight:650;letter-spacing:.01em;
 backdrop-filter:blur(9px) saturate(160%);-webkit-backdrop-filter:blur(9px) saturate(160%);
 border-radius:12px;padding:8px 15px;font-size:12.5px;cursor:pointer;
 box-shadow:0 1px 0 rgba(255,255,255,.95) inset,0 -1px 0 rgba(0,110,170,.07) inset,
            0 3px 10px rgba(70,160,210,.16);
 transition:transform .16s cubic-bezier(.22,1,.36,1),box-shadow .16s,background .16s}
.btn-glass::after{content:"";position:absolute;inset:1px 1px 55% 1px;border-radius:11px 11px 40% 40%/11px 11px 100% 100%;
 background:linear-gradient(180deg,rgba(255,255,255,.55),rgba(255,255,255,0));pointer-events:none}
.btn-glass:hover{transform:translateY(-1px);
 background:linear-gradient(140deg,rgba(236,249,255,.85),rgba(196,232,252,.5) 45%,rgba(255,255,255,.75));
 box-shadow:0 1px 0 rgba(255,255,255,.9) inset,0 -1px 0 rgba(0,80,140,.1) inset,0 6px 16px rgba(0,90,150,.2)}
.btn-glass:active{transform:translateY(0);box-shadow:0 1px 4px rgba(0,90,150,.18) inset}
body.dark .btn-glass{border-color:rgba(120,190,240,.3);color:#d6ecff;
 background:linear-gradient(140deg,rgba(90,160,215,.34),rgba(40,95,145,.26) 45%,rgba(150,205,245,.16));
 box-shadow:0 1px 0 rgba(255,255,255,.14) inset,0 3px 12px rgba(0,0,0,.28)}
body.dark .btn-glass:hover{background:linear-gradient(140deg,rgba(110,180,235,.44),rgba(50,110,165,.32) 45%,rgba(170,215,250,.2))}
.clipres{backdrop-filter:blur(8px) saturate(150%);-webkit-backdrop-filter:blur(8px) saturate(150%)}

/* ---- Clipping: timeline, favoritos, tom ---- */
.cliptl{display:flex;min-width:0;align-items:flex-end;gap:2px;height:64px;margin:4px 0 12px;padding:6px 8px;
 border-radius:12px;background:linear-gradient(140deg,rgba(190,228,255,.35),rgba(255,255,255,.3));
 border:1px solid rgba(120,190,240,.28);overflow-x:auto}
.cliptl .bar{flex:1 0 6px;min-width:5px;border-radius:3px 3px 0 0;cursor:pointer;
 background:linear-gradient(180deg,rgba(90,170,225,.95),rgba(0,112,176,.75));transition:filter .15s,transform .15s}
.cliptl .bar:hover{filter:brightness(1.2);transform:scaleY(1.04)}
.cliptl .bar.on{background:linear-gradient(180deg,#f0c000,#d8a800)}
.clipstar{background:none;border:0;font-size:16px;line-height:1;cursor:pointer;color:#c9d4dd;padding:0 2px;transition:transform .15s,color .15s}
.clipstar:hover{transform:scale(1.18)}
.clipstar.on{color:#f0c000;text-shadow:0 1px 3px rgba(200,150,0,.35)}
.clipmemb{margin-top:5px;font-size:11.5px}
.clipmemb b{color:var(--blue-d)}
body.dark .cliptl{background:rgba(24,38,54,.5);border-color:rgba(120,190,240,.2)}

/* aba Buscar: o bloco verde acompanha a largura do conteúdo (sem folga nas laterais) */
/* aba Buscar: bloco verde ocupa toda a largura, como no Clipping */
#p-buscar.on{display:block}
#p-buscar>.grupo{max-width:none;margin:0 0 34px}
#p-buscar>.grupo>.sec{margin-bottom:6px}
#p-buscar .wrap{max-width:none;width:auto;margin:0}
#p-buscar .wrap .sbox,#p-buscar .wrap .srow,#p-buscar .wrap .chips,
#p-buscar .wrap #sres,#p-buscar .wrap #sstats{max-width:none}
#p-buscar #sres .card{margin-left:0;margin-right:0}

/* botão Resumo do Clipping — vidro cinza (Apple glass) */
.btn-glass.btn-gray{
 border:1px solid rgba(140,155,170,.62);color:#41505f;
 background:linear-gradient(140deg,rgba(248,250,252,.78),rgba(214,222,230,.42) 45%,rgba(255,255,255,.7));
 box-shadow:0 1px 0 rgba(255,255,255,.95) inset,0 -1px 0 rgba(90,110,130,.08) inset,
            0 3px 10px rgba(90,110,130,.15)}
.btn-glass.btn-gray:hover{
 background:linear-gradient(140deg,rgba(255,255,255,.9),rgba(228,235,242,.55) 45%,rgba(255,255,255,.8));
 box-shadow:0 1px 0 rgba(255,255,255,1) inset,0 -1px 0 rgba(90,110,130,.09) inset,0 6px 16px rgba(90,110,130,.2)}
body.dark .btn-glass.btn-gray{
 border-color:rgba(160,180,200,.24);color:#dbe5ee;
 background:linear-gradient(140deg,rgba(150,168,186,.26),rgba(70,86,102,.22) 45%,rgba(190,205,220,.14));
 box-shadow:0 1px 0 rgba(255,255,255,.12) inset,0 3px 12px rgba(0,0,0,.26)}
body.dark .btn-glass.btn-gray:hover{background:linear-gradient(140deg,rgba(170,188,206,.34),rgba(85,102,120,.28) 45%,rgba(205,220,235,.18))}

/* aba Buscar: controles e contadores alinhados à esquerda */
#p-buscar .wrap .srow,#p-buscar .wrap .chips{justify-content:flex-start}
#p-buscar .wrap #sstats,#p-buscar .wrap #stats{text-align:left}
#p-buscar #sdl{text-align:left !important}
#p-buscar>.grupo>.sec>.wrap>div[style*="text-align:center"]{text-align:left !important}

/* botão Resumo do Clipping — compacto */
.btn-glass.btn-mini{padding:5px 11px;font-size:11.2px;border-radius:10px}
.btn-glass.btn-mini::after{border-radius:9px 9px 40% 40%/9px 9px 100% 100%}
/* sidebar */
.side{position:sticky;top:0;height:100vh;width:210px;flex:none;padding:15px 13px;
 background:linear-gradient(165deg,rgba(18,78,124,.78),rgba(8,45,76,.88));
 -webkit-backdrop-filter:blur(30px) saturate(200%);backdrop-filter:blur(30px) saturate(200%);
 border-right:1px solid rgba(255,255,255,.18);display:flex;flex-direction:column;gap:5px;
 box-shadow:inset 1px 0 0 rgba(255,255,255,.14),inset -1px 0 0 rgba(255,255,255,.06),6px 0 30px rgba(3,20,36,.22);
 position:sticky;overflow:hidden}
.side::before{content:'';position:absolute;inset:0 0 auto;height:34%;pointer-events:none;
 background:linear-gradient(180deg,rgba(255,255,255,.14),transparent)}
.side>*{position:relative;z-index:1}
.side .logo{background:rgba(255,255,255,.94);border:1px solid rgba(255,255,255,.6);border-radius:14px;padding:10px 8px 8px;text-align:center;display:flex;flex-direction:column;align-items:center;gap:6px;
 box-shadow:0 6px 20px rgba(3,20,36,.20),inset 0 1px 0 rgba(255,255,255,.9);transition:transform .3s cubic-bezier(.22,1,.36,1),box-shadow .3s}
.side .logo:hover{transform:translateY(-2px) scale(1.015);box-shadow:0 10px 28px rgba(3,20,36,.28),inset 0 1px 0 #fff}
.side .logo img{width:100%;max-width:164px;height:auto;display:block}
.side .sysname{margin-top:10px;text-align:center;font-size:13.8px;font-weight:700;letter-spacing:.2px;color:#fff;line-height:1.25;text-shadow:0 1px 8px rgba(0,0,0,.25)}
.side .logo-setor{font-size:9.7px;font-weight:600;color:rgba(255,255,255,.75);line-height:1.4;text-align:center;padding:5px 5px 2px}
.side .unit{display:none}
.nav{display:flex;flex-direction:column;gap:6px;margin-top:22px}
.tab{position:relative;display:flex;align-items:center;gap:8px;padding:8px 10px;border-radius:12px;font-size:13.1px;font-weight:600;
 color:#c9dcec;cursor:pointer;user-select:none;overflow:hidden;border:1px solid transparent;
 transition:background .28s,color .28s,transform .28s cubic-bezier(.22,1,.36,1),box-shadow .28s,border-color .28s}
.tab svg{width:17px;height:17px;flex:none;transition:transform .28s cubic-bezier(.22,1,.36,1)}
.tab:hover{background:linear-gradient(180deg,rgba(255,255,255,.18),rgba(255,255,255,.08));
 border-color:rgba(255,255,255,.22);color:#fff;transform:translateX(3px);
 box-shadow:0 4px 14px rgba(3,20,36,.22),inset 0 1px 0 rgba(255,255,255,.25)}
.tab:hover svg{transform:scale(1.12)}
.tab:active{transform:translateX(3px) scale(.97)}
.tab.active{background:linear-gradient(180deg,rgba(255,255,255,.28),rgba(255,255,255,.14));color:#fff;
 border-color:rgba(255,255,255,.3);box-shadow:0 6px 18px rgba(3,20,36,.26),inset 0 1px 0 rgba(255,255,255,.4)}
.tab.active::after{content:'';position:absolute;left:0;top:22%;bottom:22%;width:3px;border-radius:0 3px 3px 0;background:rgba(255,255,255,.85)}
.side .foot{margin-top:auto;font-size:9.7px;color:rgba(255,255,255,.55);padding:10px 6px 2px;border-top:1px solid rgba(255,255,255,.15);line-height:1.5}
.side .foot .dev{display:block}
.side .foot .dev b{color:inherit;font-size:10px;font-weight:400}
.side .foot .ver{margin-top:12px;padding-top:10px;border-top:1px dashed rgba(255,255,255,.2);
 font-size:9.4px;font-weight:600;letter-spacing:.4px;text-transform:uppercase;color:rgba(255,255,255,.45)}
/* aba Buscar (busca semântica) */
.sfsrc.on{background:var(--blue);color:#fff;border-color:var(--blue)}
body.dark .sfsrc.on{background:var(--blue);color:#fff}
.stype{font-size:10px;font-weight:700;letter-spacing:.4px;text-transform:uppercase;border-radius:5px;padding:2px 6px}
.stype.v{background:#fdeaea;color:#a33}
.stype.n{background:#e7f3ec;color:var(--green)}
body.dark .stype.v{background:rgba(200,80,80,.18);color:#e8a0a0}
body.dark .stype.n{background:rgba(60,160,110,.18);color:#8fd4b0}
/* botão tema flutuante */
#themeToggle{position:fixed;top:12px;right:16px;z-index:999;background:rgba(255,255,255,.15);
 border:1px solid rgba(255,255,255,.25);border-radius:50%;width:36px;height:36px;cursor:pointer;
 display:flex;align-items:center;justify-content:center;color:#fff;backdrop-filter:blur(8px);
 -webkit-backdrop-filter:blur(8px);transition:background .2s}
#themeToggle:hover{background:rgba(255,255,255,.28);transform:rotate(18deg) scale(1.12);box-shadow:0 6px 18px rgba(11,61,102,.22)}
#themeToggle:active{transform:rotate(18deg) scale(.94)}
body.dark #themeToggle{background:rgba(255,255,255,.1);border-color:rgba(255,255,255,.2)}
/* main */
.main{flex:1;min-width:0;padding:26px 30px 77px;max-width:1800px;margin:0 auto;width:100%}
#sres,#results{margin-top:10px}
#sres .card:first-child,#results .card:first-child{margin-top:6px}
.panel{display:none}.panel.on{display:block}
.subnav{display:none;gap:7px;margin:0 0 16px;flex-wrap:wrap}
.subtab{padding:7px 14px;border-radius:10px;font-size:13.1px;font-weight:600;cursor:pointer;border:1px solid var(--bd);
 background:rgba(255,255,255,.6);color:var(--mut);-webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px)}
.subtab:hover{border-color:var(--blue);color:var(--blue)}
.subtab.active{background:var(--blue);color:#fff;border-color:var(--blue)}
body.dark .subtab{background:rgba(26,42,58,.6);color:#c6d6e4;border-color:rgba(255,255,255,.12)}
body.dark .subtab.active{background:var(--blue);color:#fff}
/* aba Buscar: tudo alinhado e centralizado na mesma largura */
.wrap{max-width:1000px;margin:0 auto;width:100%}
.wrap .sbox,.wrap .srow,.wrap .chips,.wrap #sres,.wrap #results,.wrap #sstats,.wrap #stats{
 width:100%;max-width:1000px;margin-left:auto;margin-right:auto;align-self:stretch}
.wrap .srow,.wrap .chips{justify-content:center}
.wrap #sstats,.wrap #stats{text-align:center}
.wrap .bhero{text-align:center}
/* também centraliza os blocos internos dos resultados */
#sres .card{margin-left:0;margin-right:0}
#p-buscar{display:none}
#p-buscar.on{display:block}
#p-buscar.on .wrap{margin-left:0;margin-right:0}
/* busca */
.sbox{position:relative}
.sbox>svg{position:absolute;left:16px;top:50%;transform:translateY(-50%);width:18px;height:18px;color:var(--mut);pointer-events:none}
#q,#sq{width:100%;padding:13px 18px 13px 43px;font-size:15.9px;border:1px solid rgba(255,255,255,.8);border-radius:999px;outline:none;
 background:rgba(255,255,255,.65);-webkit-backdrop-filter:blur(16px) saturate(170%);backdrop-filter:blur(16px) saturate(170%);
 box-shadow:0 4px 18px rgba(11,61,102,.1),inset 0 1px 0 rgba(255,255,255,.9);font-family:inherit;color:var(--tx)}
#q:focus,#sq:focus{border-color:var(--blue);box-shadow:0 0 0 4px rgba(11,61,102,.13),0 10px 30px rgba(11,61,102,.16);transform:translateY(-1px)}
#q,#sq{transition:border-color .25s,box-shadow .3s,transform .3s cubic-bezier(.22,1,.36,1)}
.srow{display:flex;align-items:center;gap:10px;margin:12px 6px 0;flex-wrap:wrap}
#pbtn,#fbtn,#lbtn,#sbtn,#slbtn,#sdbtn,.sfsrc{display:inline-flex;align-items:center;gap:6px;padding:6px 13px;border-radius:999px;border:1px solid rgba(255,255,255,.7);
 background:linear-gradient(180deg,rgba(255,255,255,.75),rgba(255,255,255,.45));
 -webkit-backdrop-filter:blur(16px) saturate(180%);backdrop-filter:blur(16px) saturate(180%);
 box-shadow:0 3px 12px rgba(11,61,102,.10),inset 0 1px 0 rgba(255,255,255,.9);font:inherit;font-size:12.3px;font-weight:600;color:#33465c;cursor:pointer;transition:.18s}
#pbtn:hover,#fbtn:hover,#lbtn:hover,#sbtn:hover,#slbtn:hover,#sdbtn:hover,.sfsrc:hover{border-color:var(--blue);color:var(--blue-d);
 transform:translateY(-2px);box-shadow:0 8px 20px rgba(11,61,102,.20),inset 0 1px 0 rgba(255,255,255,.95)}
/* caixa suspensa em pílula (filtro de programa) */
/* caixa suspensa: aparência nativa do sistema (previsível em qualquer navegador),
   com cores e borda alinhadas aos botões-pílula da barra */
.selpill{padding:6px 9px;border-radius:999px;border:1px solid rgba(255,255,255,.7);
 background-color:rgba(255,255,255,.62);
 box-shadow:0 3px 12px rgba(11,61,102,.10),inset 0 1px 0 rgba(255,255,255,.9);
 font:inherit;font-size:12.3px;font-weight:600;color:#33465c;cursor:pointer;max-width:210px;
 transition:background-color .18s,border-color .18s,color .18s,transform .18s cubic-bezier(.22,1,.36,1),box-shadow .18s}
.selpill:hover{border-color:var(--blue);color:var(--blue-d);transform:translateY(-2px);box-shadow:0 8px 20px rgba(11,61,102,.20)}
.selpill.has{background-color:var(--blue);color:#fff;border-color:var(--blue)}
.selpill.has:hover{color:#fff}
.selpill option{color:var(--tx);background:#fff}
body.dark .selpill{background-color:rgba(24,38,54,.7);border-color:rgba(255,255,255,.16);color:#c9dcec;color-scheme:dark}
body.dark .selpill.has{background-color:var(--blue);color:#fff;border-color:var(--blue)}
body.dark .selpill option{color:#e8f1f9;background:#16283a}
#pbtn:active,#fbtn:active,#lbtn:active,#sbtn:active,#slbtn:active,#sdbtn:active,.sfsrc:active{transform:translateY(0) scale(.95);box-shadow:0 2px 8px rgba(11,61,102,.16)}
#pbtn svg,#fbtn svg,#lbtn svg,#sbtn svg,#slbtn svg,#sdbtn svg{width:15px;height:15px}
#fbtn .fct{display:none;background:var(--blue);color:#fff;font-size:11.2px;font-weight:700;border-radius:999px;padding:1px 6px}
#fbtn.has .fct{display:inline}
#sdbtn .dct{display:none;background:var(--blue);color:#fff;font-size:11.2px;font-weight:700;border-radius:999px;padding:1px 6px}
#sdbtn.has .dct{display:inline}
#sdbtn.has{background:var(--blue);color:#fff;border-color:var(--blue)}
body.dark #sdbtn.has{background:var(--blue);color:#fff}
/* painel de período (aba Buscar) */
.dpanel{margin:12px auto 0;max-width:980px;background:linear-gradient(135deg,rgba(255,255,255,.7),rgba(255,255,255,.45));
 -webkit-backdrop-filter:blur(18px) saturate(170%);backdrop-filter:blur(18px) saturate(170%);
 border:1px solid rgba(255,255,255,.75);border-radius:16px;padding:10px 13px;
 box-shadow:0 6px 22px rgba(11,61,102,.1),inset 0 1px 0 rgba(255,255,255,.9);
 display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:center}
.dpanel[hidden]{display:none}
body.dark .dpanel{background:linear-gradient(135deg,rgba(30,46,64,.7),rgba(22,36,52,.5));border-color:rgba(255,255,255,.14)}
.dgrp{display:inline-flex;align-items:center;gap:6px}
.dlab{font-size:11.3px;font-weight:700;color:var(--blue-d);text-transform:uppercase;letter-spacing:.3px}
.dinp{padding:6px 8px;border:1px solid rgba(255,255,255,.8);border-radius:9px;background:rgba(255,255,255,.6);
 font-size:12.3px;font-family:inherit;color:var(--tx);cursor:pointer}
.dinp:focus{outline:none;border-color:var(--blue);box-shadow:0 0 0 3px rgba(11,61,102,.12)}
.dsep{font-size:11.3px;color:var(--mut);font-style:italic;padding:0 2px}
body.dark .dlab{color:#9ac6ea}
body.dark .dinp{background:rgba(24,38,54,.7);border-color:rgba(255,255,255,.16);color:#cfe0ee;color-scheme:dark}
/* botão "mostrar mais" */
#smore .btn{font-size:12.3px}
.stats{font-size:11.8px;color:var(--mut)}
.fpanel{margin:10px 0 0;background:linear-gradient(135deg,rgba(255,255,255,.7),rgba(255,255,255,.45));
 -webkit-backdrop-filter:blur(18px) saturate(170%);backdrop-filter:blur(18px) saturate(170%);
 border:1px solid rgba(255,255,255,.75);border-radius:16px;padding:10px 13px;
 box-shadow:0 6px 22px rgba(11,61,102,.1),inset 0 1px 0 rgba(255,255,255,.9);
 display:flex;gap:7px;flex-wrap:wrap;align-items:center}
.fpanel[hidden]{display:none}
select,.chk{padding:7px 8px;border:1px solid rgba(255,255,255,.8);border-radius:9px;background:rgba(255,255,255,.6);font-size:13.1px;font-family:inherit;color:var(--tx)}
.chk{display:inline-flex;align-items:center;gap:6px;color:var(--mut)}
.fpanel .hint{width:100%;margin-top:2px}
.hint{font-size:11.2px;color:var(--mut)}
/* landing */
.bhero{display:none;text-align:center;font-size:19.7px;font-weight:700;color:var(--blue-d);margin:0 0 24px}
.wrap.center{display:flex;flex-direction:column;justify-content:flex-start;padding-top:10vh;min-height:calc(100vh - 170px)}
.wrap.center .srow{justify-content:center}
.chips{display:flex;gap:7px;flex-wrap:wrap;justify-content:center;margin-top:18px}
#p-buscar .chips{flex-wrap:nowrap;overflow-x:auto;justify-content:center;justify-content:safe center;padding-bottom:4px}
#p-buscar .chips .chip{flex:none}
.chip{background:linear-gradient(180deg,rgba(255,255,255,.75),rgba(255,255,255,.45));-webkit-backdrop-filter:blur(16px) saturate(180%);backdrop-filter:blur(16px) saturate(180%);border:1px solid rgba(255,255,255,.7);color:var(--blue-d);padding:6px 13px;border-radius:999px;font-size:12.3px;cursor:pointer;transition:.18s;box-shadow:0 3px 12px rgba(11,61,102,.10),inset 0 1px 0 rgba(255,255,255,.9)}
.chip:hover{background:var(--blue);color:#fff;border-color:var(--blue);transform:translateY(-2px) scale(1.03);box-shadow:0 8px 20px rgba(11,61,102,.26)}
.chip:active{transform:translateY(0) scale(.96)}
/* cards de resultado — liquid glass */
.card{position:relative;background:linear-gradient(140deg,rgba(255,255,255,.72),rgba(255,255,255,.42));
 -webkit-backdrop-filter:blur(22px) saturate(180%);backdrop-filter:blur(22px) saturate(180%);
 border:1px solid rgba(255,255,255,.65);border-radius:17px;padding:13px;margin:14px 0;overflow:hidden;
 box-shadow:0 8px 28px rgba(11,61,102,.10),inset 0 1px 0 rgba(255,255,255,.85),inset 0 -1px 0 rgba(255,255,255,.35);
 transition:box-shadow .25s,transform .25s,border-color .25s}
.card::before{content:'';position:absolute;inset:0 0 auto;height:42%;pointer-events:none;
 background:linear-gradient(180deg,rgba(255,255,255,.5),transparent)}
.card:hover{box-shadow:0 16px 42px rgba(11,61,102,.18),inset 0 1px 0 rgba(255,255,255,.95);border-color:rgba(255,255,255,.9);transform:translateY(-3px)}
.card:active{transform:translateY(-1px) scale(.995)}
.card .thumb{transition:transform .35s cubic-bezier(.22,1,.36,1)}
.card:hover .thumb{transform:scale(1.03)}
.crow{display:flex;gap:13px;position:relative;z-index:1}
.card>.cbody{position:relative;z-index:1}
.thumb{position:relative;flex:none;width:158px;border-radius:10px;overflow:hidden;background:#e8eef4;align-self:flex-start}
.thumb img{display:block;width:100%;aspect-ratio:16/9;object-fit:cover}
.thumb.off{display:none}
.tdur{position:absolute;right:6px;bottom:6px;background:rgba(0,0,0,.75);color:#fff;font-size:11.2px;padding:1px 6px;border-radius:5px}
.cbody{flex:1;min-width:0}
.card h3{margin:0 0 6px;font-size:13.8px;line-height:1.35}
.card h3 a{color:var(--blue-d);text-decoration:none}
.card h3 a:hover{text-decoration:underline}
.meta{font-size:11.2px;color:var(--mut);display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px}
.badge{background:rgba(11,61,102,.08);color:var(--blue);border:1px solid rgba(11,61,102,.2);padding:2px 8px;border-radius:999px;font-weight:700;font-size:11.2px}
.badge.g{background:rgba(31,122,77,.08);color:var(--green);border-color:rgba(31,122,77,.24)}
.snip{font-size:11.8px;line-height:1.55;color:#24384c;background:rgba(226,238,248,.5);
 -webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px);border-left:3px solid var(--green);
 border-top:1px solid rgba(255,255,255,.5);border-right:1px solid rgba(255,255,255,.4);border-bottom:1px solid rgba(255,255,255,.4);
 padding:6px 8px;border-radius:0 12px 12px 0;margin:6px 0;cursor:pointer;transition:.18s}
.snip:hover{background:#dcebf7;transform:translateX(3px);box-shadow:0 4px 14px rgba(11,61,102,.12)}
.snip:active{transform:translateX(1px) scale(.995)}
.snip .go{color:var(--green);font-weight:700;font-size:11.8px;white-space:nowrap}
.xcov{margin-top:8px;font-size:11.8px;line-height:1.5;color:var(--mut);border-top:1px dashed var(--bd);padding-top:7px}
.xcov b{color:var(--blue-d);font-weight:700}
.xcov a{color:var(--blue);text-decoration:none}.xcov a:hover{text-decoration:underline}
.xcov .xd{color:var(--mut)}
.rbtn{margin-left:auto;font-size:11.2px;font-weight:700;color:var(--blue-d);background:rgba(11,61,102,.06);border:1px solid rgba(11,61,102,.18);border-radius:999px;padding:3px 8px;cursor:pointer;font-family:inherit;white-space:nowrap}
.rbtn:hover{background:rgba(11,61,102,.12)}
.resumobox{margin-top:8px;background:rgba(226,238,248,.55);border:1px solid var(--bd);border-radius:12px;padding:8px 10px}
.resumobox .rlab{font-size:10.4px;font-weight:700;text-transform:uppercase;letter-spacing:.4px;color:var(--blue-d);margin-bottom:5px}
.resumobox .rtxt{font-size:13.1px;line-height:1.6;color:#24384c}
.resumobox .rtop{margin-top:7px}
.resumobox .topico{display:inline-block;background:rgba(11,61,102,.08);color:var(--blue);border-radius:999px;padding:2px 8px;font-size:11.7px;margin:2px 5px 2px 0;font-weight:600}
body.dark .xcov b{color:#9ac6ea}body.dark .xcov a{color:#7db8e8}
body.dark .rbtn{background:rgba(120,180,230,.14);color:#9ac6ea;border-color:rgba(120,180,230,.3)}
body.dark .resumobox{background:rgba(30,48,66,.6);border-color:rgba(255,255,255,.12)}
body.dark .resumobox .rtxt{color:#cfe0ee}
body.dark .resumobox .topico{background:rgba(120,180,230,.15);color:#9ac6ea}
.resumo{font-size:13.1px;color:var(--mut)}
.abtn{position:relative;margin-top:8px;font-size:11.8px;font-weight:650;color:#41505f;
 border:1px solid rgba(140,155,170,.62);border-radius:12px;padding:7px 14px;cursor:pointer;font-family:inherit;
 background:linear-gradient(140deg,rgba(248,250,252,.78),rgba(214,222,230,.42) 45%,rgba(255,255,255,.7));
 backdrop-filter:blur(9px) saturate(160%);-webkit-backdrop-filter:blur(9px) saturate(160%);
 box-shadow:0 1px 0 rgba(255,255,255,.95) inset,0 -1px 0 rgba(90,110,130,.08) inset,0 3px 10px rgba(90,110,130,.15);
 transition:transform .16s cubic-bezier(.22,1,.36,1),box-shadow .16s,background .16s}
.abtn::after{content:"";position:absolute;inset:1px 1px 55% 1px;border-radius:11px 11px 40% 40%/11px 11px 100% 100%;
 background:linear-gradient(180deg,rgba(255,255,255,.55),rgba(255,255,255,0));pointer-events:none}
.abtn:hover{transform:translateY(-1px);
 background:linear-gradient(140deg,rgba(255,255,255,.9),rgba(228,235,242,.55) 45%,rgba(255,255,255,.8));
 box-shadow:0 1px 0 rgba(255,255,255,1) inset,0 -1px 0 rgba(90,110,130,.09) inset,0 6px 16px rgba(90,110,130,.2)}
body.dark .abtn{border-color:rgba(160,180,200,.24);color:#dbe5ee;
 background:linear-gradient(140deg,rgba(150,168,186,.26),rgba(70,86,102,.22) 45%,rgba(190,205,220,.14));
 box-shadow:0 1px 0 rgba(255,255,255,.12) inset,0 3px 12px rgba(0,0,0,.26)}
body.dark .abtn:hover{background:linear-gradient(140deg,rgba(170,188,206,.34),rgba(85,102,120,.28) 45%,rgba(205,220,235,.18))}
.abtn:active{transform:translateY(0);box-shadow:0 1px 4px rgba(90,110,130,.18) inset}
.airesumo{margin-top:10px;border:1px solid rgba(255,255,255,.75);border-radius:14px;padding:10px 13px;
 background:rgba(255,255,255,.55);-webkit-backdrop-filter:blur(8px);backdrop-filter:blur(8px)}
.airesumo .art{font-size:11.2px;font-weight:700;text-transform:uppercase;letter-spacing:.05em;color:var(--mut);margin:12px 0 5px}
.airesumo .art:first-child{margin-top:0}
.airesumo .sin{font-size:13.1px;color:#2a3c50;line-height:1.55}
.airesumo .topico{display:inline-block;background:rgba(11,61,102,.08);color:var(--blue);border-radius:999px;padding:3px 9px;font-size:11.8px;margin:2px 5px 2px 0;font-weight:600}
.cbtns{display:flex;gap:7px;flex-wrap:wrap}
.fres{margin-top:10px}
.fbtns{display:flex;gap:7px;flex-wrap:wrap}
.fdet>summary{cursor:pointer;font-size:11.8px;font-weight:700;color:var(--mut);list-style:none;user-select:none;
 display:inline-flex;align-items:center;gap:6px;margin-bottom:8px;padding:6px 10px;border:1px solid rgba(255,255,255,.8);border-radius:999px;background:rgba(255,255,255,.6)}
.fdet>summary::-webkit-details-marker{display:none}
.fdet>summary::before{content:'▾';font-size:11.2px;color:var(--mut)}
.fdet:not([open])>summary::before{content:'▸'}
.fdet>summary.ia{color:var(--green);border-color:rgba(31,122,77,.3)}
.fdet>summary:hover{border-color:var(--blue)}
.fout{font-size:13.1px;line-height:1.65;color:#2a3c50;background:rgba(255,255,255,.6);-webkit-backdrop-filter:blur(8px);backdrop-filter:blur(8px);
 border:1px solid rgba(255,255,255,.75);border-radius:14px;padding:13px 14px;margin-bottom:8px;max-height:520px;overflow:auto}
.fout p{margin:0 0 9px}
.fout p:last-child{margin-bottom:0}
.fout ul,.fout ol{margin:0 0 10px;padding-left:20px}
.fout li{margin:3px 0}
.fout .mh{font-weight:700;color:var(--blue-d);margin:14px 0 6px;font-size:13.5px}
.fout .mh:first-child{margin-top:0}
.fout a{color:var(--blue);word-break:break-all}
.fout hr{border:none;border-top:1px dashed var(--bd);margin:12px 0}
.fout b{color:#1c3247}
mark{background:var(--mark);padding:0 2px;border-radius:3px}
a.btn,button.btn,label.btn{display:inline-flex;align-items:center;margin-top:4px;font-size:13.1px;line-height:1.2;color:#fff;background:var(--blue);
 text-decoration:none;padding:7px 12px;border-radius:10px;border:none;cursor:pointer;font-weight:600;font-family:inherit}
a.btn:hover,button.btn:hover,label.btn:hover{background:var(--blue-d)}
.btn.ghost{background:rgba(255,255,255,.6);color:var(--blue-d);border:1px solid rgba(255,255,255,.85);box-shadow:0 2px 8px rgba(11,61,102,.07)}
.tmbtn{display:inline-flex;align-items:center}
.tmbtn.on{background:var(--blue);color:#fff;border-color:var(--blue)}
body.dark .tmbtn.on{background:var(--blue);color:#fff;border-color:var(--blue)}
a.btn.ghost:hover,button.btn.ghost:hover,label.btn.ghost:hover{background:var(--bluec);color:var(--blue-d);border-color:var(--blue)}
.pend{font-size:11.8px;color:#8a5a00;background:#fff6e0;border:1px solid #f0d68a;padding:5px 8px;border-radius:9px;display:inline-block;margin-top:4px}
.empty{text-align:center;color:var(--mut);padding:38px 0}
/* seções — liquid glass em toda a página */
.sec{position:relative;border-radius:18px;padding:15px 17px;margin-bottom:14px;
 background:linear-gradient(135deg,rgba(255,255,255,.72),rgba(255,255,255,.42));
 -webkit-backdrop-filter:blur(22px) saturate(180%);backdrop-filter:blur(22px) saturate(180%);
 border:1px solid rgba(255,255,255,.75);
 box-shadow:0 8px 32px rgba(11,61,102,.13),inset 0 1px 0 rgba(255,255,255,.9),inset 0 -1px 0 rgba(255,255,255,.3);
 transition:transform .2s ease,box-shadow .2s ease}
.sec:hover{transform:translateY(-2px);box-shadow:0 14px 40px rgba(11,61,102,.17),inset 0 1px 0 rgba(255,255,255,.9)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(126px,1fr));gap:10px}
/* Analytics: grupos temáticos com cabeçalho forte */
.grupo{position:relative;margin:0 0 34px;padding:15px 15px 6px;border-radius:26px;
 border:1px solid rgba(255,255,255,.5);box-shadow:0 10px 40px rgba(11,61,102,.10)}
.grupo .sec{background:rgba(255,255,255,.55)}
.gyt{background:linear-gradient(160deg,rgba(214,42,42,.10),rgba(255,255,255,.30) 55%);border-color:rgba(214,42,42,.22)}
.gpt{background:linear-gradient(160deg,rgba(31,122,77,.11),rgba(255,255,255,.30) 55%);border-color:rgba(31,122,77,.22)}
.gtx{background:linear-gradient(160deg,rgba(11,61,102,.12),rgba(255,255,255,.30) 55%);border-color:rgba(11,61,102,.22)}
.ghead{display:flex;align-items:center;gap:12px;padding:2px 5px 13px}
.gico{display:inline-flex;align-items:center;justify-content:center;width:42px;height:42px;flex:none;border-radius:13px;
 background:rgba(255,255,255,.75);box-shadow:0 4px 14px rgba(11,61,102,.14),inset 0 1px 0 #fff}
.gico svg{width:22px;height:22px}
.gyt .gico{color:#c22}.gpt .gico{color:var(--green)}.gtx .gico{color:var(--blue)}
.gtit{margin:0;font-size:18.8px;font-weight:800;letter-spacing:-.2px;line-height:1.15;color:var(--blue-d)}
.gsub{font-size:11.3px;font-weight:700;letter-spacing:1.1px;text-transform:uppercase;margin-top:3px;color:var(--mut)}
.gyt .gsub{color:#b13}.gpt .gsub{color:var(--green)}.gtx .gsub{color:var(--blue)}
body.dark .grupo{border-color:rgba(255,255,255,.12);box-shadow:0 10px 40px rgba(0,0,0,.30)}
body.dark .grupo .sec{background:rgba(24,38,54,.55)}
body.dark .gyt{background:linear-gradient(160deg,rgba(214,60,60,.16),rgba(20,32,46,.25) 55%)}
body.dark .gpt{background:linear-gradient(160deg,rgba(40,160,110,.16),rgba(20,32,46,.25) 55%)}
body.dark .gtx{background:linear-gradient(160deg,rgba(90,150,210,.16),rgba(20,32,46,.25) 55%)}
body.dark .gico{background:rgba(255,255,255,.10)}
body.dark .gtit{color:#eaf3fb}
body.dark .gyt .gsub{color:#f0a0a0}body.dark .gpt .gsub{color:#8fd4b0}body.dark .gtx .gsub{color:#9ac6ea}
@media(max-width:760px){.grupo{padding:13px 10px 5px;border-radius:20px}.gtit{font-size:16px}}
.stack{display:flex;height:100%;border-radius:999px;overflow:hidden}
.stack .seg{display:block;height:100%}
.lgd{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:4px;vertical-align:middle}
/* ---- Início: cabeçalho de destaque ---- */
.hero{position:relative;overflow:hidden;border-radius:18px;margin:2px 0 11px;padding:25px 25px 22px;
 background:linear-gradient(135deg,rgba(11,61,102,.95),rgba(16,86,140,.88) 45%,rgba(31,122,77,.85));
 box-shadow:0 18px 50px rgba(11,61,102,.28),inset 0 1px 0 rgba(255,255,255,.22)}
.hero::before{content:'';position:absolute;width:560px;height:560px;right:-160px;top:-260px;border-radius:50%;
 background:radial-gradient(circle,rgba(255,255,255,.16),transparent 62%);pointer-events:none}
.hero::after{content:'';position:absolute;width:420px;height:420px;left:-140px;bottom:-240px;border-radius:50%;
 background:radial-gradient(circle,rgba(120,220,180,.16),transparent 62%);pointer-events:none}
.hero-in{position:relative;z-index:1;max-width:840px}
.hero-tag{display:inline-block;font-size:9.4px;font-weight:700;letter-spacing:1.4px;text-transform:uppercase;
 color:rgba(255,255,255,.82);background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.22);
 padding:6px 12px;border-radius:999px;margin-bottom:14px}
.hero-t{margin:0;font-size:23.6px;line-height:1.08;font-weight:800;letter-spacing:-.8px;color:#fff;
 text-shadow:0 2px 18px rgba(0,0,0,.22)}
.hero-s{margin:9px 0 0;font-size:13px;line-height:1.55;color:rgba(255,255,255,.88);max-width:560px}
.hero-nums{display:flex;flex-wrap:wrap;gap:18px;margin:17px 0 2px}
.hero-num{min-width:96px}
.hero-num b{display:block;font-size:18.3px;font-weight:800;color:#fff;line-height:1.1;letter-spacing:-.5px}
.hero-num span{font-size:10.4px;font-weight:600;letter-spacing:.7px;text-transform:uppercase;color:rgba(255,255,255,.7)}
@media(max-width:760px){.hero{padding:26px 17px 22px;border-radius:22px}.hero-t{font-size:26.7px}
 .hero-nums{gap:15px}.hero-num b{font-size:21.7px}}
/* últimas publicações */
.topgap{height:22px}
@media(max-width:760px){.topgap{height:24px}}
.qa2{display:grid;grid-template-columns:1fr 1fr;gap:13px;margin-bottom:11px}
.qa2 .qacard{margin-bottom:0}
.qa2 .qq{margin:0 0 8px;font-size:15.9px;font-weight:700;line-height:1.3;color:var(--blue-d)}
.qa2 .qacard p{margin:0;font-size:11.3px;line-height:1.6;color:var(--tx)}
.qa2 .qacard b{color:var(--blue-d)}
.qlist{margin:0;padding-left:15px;font-size:11.3px;line-height:1.6;color:var(--tx)}
.qlist li{margin-bottom:9px}
.qlist li:last-child{margin-bottom:0}
.qlist li::marker{color:var(--blue)}
body.dark .qa2 .qq,body.dark .qa2 .qacard b{color:#8fc4ea}
@media(max-width:720px){.qa2{grid-template-columns:1fr}}
.grafo-explica{margin-top:16px;font-size:13.5px;line-height:1.7;color:var(--tx)}
.grafo-explica p{margin:0 0 10px}
.grafo-explica ul{margin:4px 0 10px;padding-left:20px}
.grafo-explica li{margin-bottom:5px}
.grafo-explica strong{color:var(--blue-d)}
.grafo-explica em{font-style:italic}
.kpi{padding:13px;border-radius:18px;
 background:rgba(255,255,255,.55);
 -webkit-backdrop-filter:blur(18px) saturate(180%);backdrop-filter:blur(18px) saturate(180%);
 border:1px solid rgba(255,255,255,.8);
 box-shadow:0 6px 22px rgba(11,61,102,.12),inset 0 1px 0 rgba(255,255,255,.9),inset 0 -1px 0 rgba(255,255,255,.3);
 transition:transform .2s ease,box-shadow .2s ease}
.kpi:hover{transform:translateY(-4px) scale(1.02);box-shadow:0 14px 34px rgba(11,61,102,.20),inset 0 1px 0 rgba(255,255,255,.95)}
.kpi:active{transform:translateY(-1px) scale(.99)}
.kpi .n{transition:transform .3s cubic-bezier(.22,1,.36,1)}
.kpi:hover .n{transform:scale(1.06)}
.kpi .n{font-size:17.7px;font-weight:800;color:#051a2e}
.kpi .n.sm{font-size:13.8px;line-height:1.3;padding:6px 0 5px}
.kpi .l{font-size:10.6px;color:#2c3f52;font-weight:600;margin-top:2px}
.bar{display:flex;align-items:center;gap:7px;margin:5px 0;font-size:11.8px}
.bar .lb{width:150px;flex:none;color:var(--mut);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* Analytics: rótulos longos (títulos de vídeos/assuntos) ganham bem mais espaço */
#p-analytics .bar .lb{width:460px}
@media(max-width:1100px){#p-analytics .bar .lb{width:260px}}
@media(max-width:760px){#p-analytics .bar .lb{width:150px}}
.bar .tr{flex:1;background:rgba(226,238,248,.7);border-radius:7px;height:14px;overflow:hidden}
.bar .fl{height:100%;border-radius:7px;
 background:linear-gradient(90deg,#0b3d66 0%,#2a7fb8 50%,#2fae76 100%);
 box-shadow:inset 0 1px 0 rgba(255,255,255,.4)}
.bar .vv{width:34px;text-align:right;color:var(--mut)}
.lchart{width:100%;height:auto;display:block}
.lchart text{font-size:10px;fill:var(--mut)}
.lchart .lv{font-size:10px;font-weight:700;fill:var(--blue-d)}
.lchart .larea{opacity:0;animation:lfade .9s .5s ease forwards}
.lchart .lpath{fill:none;stroke-width:2.5;stroke-linecap:round;stroke-linejoin:round;
 stroke-dasharray:1800;stroke-dashoffset:1800;animation:ldash 1.3s ease forwards}
.lchart circle{fill:#fff;stroke:var(--blue);stroke-width:2;cursor:pointer;opacity:0;animation:lfade .4s .9s ease forwards;transition:r .15s,stroke-width .15s}
.lchart circle:hover{r:6;stroke-width:3}
@keyframes ldash{to{stroke-dashoffset:0}}
@keyframes lfade{to{opacity:1}}
label.f{display:block;font-size:11.8px;color:var(--mut);margin:10px 0 4px;font-weight:600}
.inp{width:100%;padding:8px 10px;border:1px solid rgba(255,255,255,.8);border-radius:10px;background:rgba(255,255,255,.6);font-size:13.8px;font-family:inherit;color:var(--tx)}
textarea.inp{min-height:64px;resize:vertical}
textarea.pta{min-height:92px;font-size:11.8px;line-height:1.5}
.row2{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.tag{font-size:11.8px;color:var(--mut)}
h2.s{font-size:14.4px;margin:2px 0 8px;color:var(--blue-d)}
/* Início mais compacto */
#p-relatorios h2.s{font-size:13.2px;margin:1px 0 6px}
#p-relatorios>.sec{padding:14px 16px;margin-bottom:11px}
#p-relatorios .kpi{padding:10px 12px}
details.sec>summary{cursor:pointer;font-size:14.4px;font-weight:700;color:var(--blue-d);list-style:none;
 display:flex;align-items:center;justify-content:space-between;user-select:none}
details.sec>summary::-webkit-details-marker{display:none}
details.sec>summary::after{content:'▸';font-size:13.8px;color:var(--mut);transition:transform .15s}
details.sec[open]>summary::after{transform:rotate(90deg)}
details.sec[open]>summary{margin-bottom:10px}
.li{font-size:13.1px;line-height:1.6;color:#2a3c50}
.ok{color:var(--green);font-size:13.1px;margin-top:8px}
/* tema escuro (liquid glass) */
body.dark{--tx:#e6edf3;--mut:#9db0c2;--bd:rgba(255,255,255,.14);--bg:#0c141d;--blue-d:#9ac6ea;--green:#5fcf9b}
body.dark::before{background-color:#0c141d;background-image:
 radial-gradient(640px 440px at 8% 4%,rgba(64,130,190,.22),transparent 70%),
 radial-gradient(540px 400px at 94% 16%,rgba(46,160,110,.16),transparent 70%),
 radial-gradient(500px 380px at 16% 84%,rgba(190,150,50,.12),transparent 70%),
 radial-gradient(580px 440px at 84% 94%,rgba(64,130,190,.16),transparent 70%)}
body.dark .side{background:linear-gradient(165deg,rgba(10,38,62,.94),rgba(5,22,38,.97));border-right-color:rgba(255,255,255,.1)}
body.dark .tab.active{background:rgba(255,255,255,.18);color:#fff}
body.dark .sec,body.dark .fpanel{background:linear-gradient(135deg,rgba(26,40,56,.72),rgba(16,26,38,.5));
 border-color:rgba(255,255,255,.12);box-shadow:0 8px 32px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.08)}
body.dark .sec:hover{box-shadow:0 14px 40px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.08)}
body.dark .card{background:linear-gradient(140deg,rgba(26,40,56,.68),rgba(16,26,38,.46));
 border-color:rgba(255,255,255,.13);box-shadow:0 8px 28px rgba(0,0,0,.34),inset 0 1px 0 rgba(255,255,255,.08)}
body.dark .card::before{background:linear-gradient(180deg,rgba(255,255,255,.07),transparent)}
body.dark .card:hover{box-shadow:0 14px 38px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.1);border-color:rgba(255,255,255,.2)}
body.dark .kpi{background:rgba(26,42,58,.6);
 border-color:rgba(255,255,255,.12);box-shadow:0 6px 22px rgba(0,0,0,.3),inset 0 1px 0 rgba(255,255,255,.08)}
body.dark .kpi:hover{box-shadow:0 10px 30px rgba(0,0,0,.4)}
body.dark .kpi .n{color:#eaf3fb}
body.dark .kpi .l{color:#a9bccd}
body.dark #q,body.dark .inp,body.dark select,body.dark .chk{background:rgba(20,32,46,.7);border-color:rgba(255,255,255,.14);color:var(--tx)}
body.dark #q{box-shadow:0 4px 18px rgba(0,0,0,.3),inset 0 1px 0 rgba(255,255,255,.06)}
body.dark .chip,body.dark #pbtn,body.dark #fbtn,body.dark #lbtn,body.dark #sbtn,body.dark #slbtn,body.dark #sdbtn,body.dark .sfsrc,body.dark .abtn,body.dark .btn.ghost,body.dark .fdet>summary{
 background:rgba(24,38,54,.7);border-color:rgba(255,255,255,.16);color:#c9dcec}
body.dark .chip:hover{background:var(--blue);border-color:var(--blue);color:#fff}
body.dark #pbtn:hover,body.dark #fbtn:hover,body.dark #lbtn:hover,body.dark #sbtn:hover,body.dark #slbtn:hover,body.dark #sdbtn:hover,body.dark .sfsrc:hover{color:#eaf3fb}
body.dark a.btn.ghost:hover,body.dark button.btn.ghost:hover,body.dark label.btn.ghost:hover{
 background:rgba(64,130,190,.25);color:#eaf3fb;border-color:rgba(120,180,230,.5)}
body.dark .snip{background:rgba(30,48,66,.65);color:#cfe0ee}
body.dark .snip:hover{background:rgba(40,62,84,.75)}
body.dark .airesumo,body.dark .fout{background:rgba(20,32,46,.6);border-color:rgba(255,255,255,.12);color:#cfe0ee}
body.dark .fout b{color:#eaf3fb}
body.dark .fout a{color:#7db8e8}
body.dark .airesumo .topico{background:rgba(120,180,230,.15);color:#9ac6ea}
body.dark .sin,body.dark .li{color:#c6d6e4}
body.dark .badge{background:rgba(120,180,230,.15);color:#9ac6ea;border-color:rgba(120,180,230,.3)}
body.dark .badge.g{background:rgba(95,207,155,.12);color:#5fcf9b;border-color:rgba(95,207,155,.3)}
body.dark .bar .tr{background:rgba(255,255,255,.08)}
body.dark .lchart line{stroke:rgba(157,176,194,.25)}
body.dark .lchart .larea{fill:url(#lgad)}
body.dark .lchart .lpath{stroke:url(#lgld)}
body.dark .lchart circle{fill:#101a24;stroke:#6db3e8}
body.dark mark{background:#7a5b00;color:#fff}
body.dark .pend{background:rgba(240,214,138,.12);color:#e8c766;border-color:rgba(240,214,138,.3)}
body.dark .thumb{background:#1a2836}
/* tablets */
@media(max-width:1024px){
 .side{width:188px;padding:13px 8px}
 .main{padding:20px 15px 61px}
 .kpis{grid-template-columns:repeat(auto-fit,minmax(135px,1fr))}
}
/* celulares */
@media(max-width:760px){
 .shell{flex-direction:column}
 .side{position:sticky;top:0;z-index:50;height:auto;width:100%;flex-direction:row;flex-wrap:nowrap;align-items:center;
  border-right:none;border-bottom:1px solid var(--bd);gap:6px;padding:7px 8px;overflow-x:auto;-webkit-overflow-scrolling:touch}
 .side .logo{padding:0;margin-right:4px;flex:none;width:94px}
 .side .unit,.side .foot{display:none}
 .nav{flex-direction:row;flex-wrap:nowrap;gap:2px}
 .tab{padding:7px 8px;font-size:13.1px;white-space:nowrap;flex:none}
 .tab svg{width:16px;height:16px}
 .main{padding:14px 10px 48px}
 .wrap.center{min-height:calc(100vh - 220px)}
 .bhero{font-size:18.1px;margin-bottom:18px}
 #q,.inp,select,textarea.inp{font-size:16px}
 #q{padding:10px 14px 10px 38px}
 .fpanel select{flex:1 1 46%;min-width:0}
 .srow{gap:7px}
 .crow{flex-direction:column}.thumb{width:100%}
 .card{padding:10px 13px}
 .sec,#p-ferramentas .sec{padding:13px}
 .row2{grid-template-columns:1fr}
 .kpis{grid-template-columns:repeat(auto-fit,minmax(125px,1fr))}
 .bar .lb{width:92px}
 .cbtns .abtn,.fbtns .btn{flex:1 1 auto;text-align:center;justify-content:center}
 .fout{max-height:60vh}
}
</style></head><body>
<button id="themeToggle" title="Alternar tema" aria-label="Alternar tema claro/escuro">
 <svg id="iconSun" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
 <svg id="iconMoon" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="display:none"><path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8z"/></svg>
</button>
<div class="shell">
<aside class="side">
 <div class="logo">
  <img src="__LOGO__" alt="MP-AP">
 </div>
 <div class="sysname">Acervo da Comunicação</div>
 <div class="logo-setor">Assessoria de Comunicação<br>do Ministério Público do Amapá</div>
 <div class="unit" id="unitName">__BRAND__</div>
 <nav class="nav" id="tabs">
  <div class="tab active" data-t="relatorios"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/></svg> Início</div>
  <div class="tab" data-t="buscar"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg> Buscar</div>
  <div class="tab" data-t="clipping"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4M9 12h7M9 16h7M9 8h3"/></svg> Clipping</div>
  <div class="tab" data-t="analytics"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg> Analytics</div>
  <div class="tab" data-t="config"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 8h8M19 8h1M4 16h1M12 16h8"/><circle cx="15" cy="8" r="2.6"/><circle cx="8" cy="16" r="2.6"/></svg> Documentação</div>
 </nav>
 <div class="foot">
  <span class="dev">Desenvolvido por<br><b>Anderson Batista de Souza</b><br>Promotor de Justiça</span>
  <div class="ver">Versão 1.0</div>
 </div>
</aside>
<main class="main">
<div class="panel on" id="p-relatorios">
 <div class="hero">
  <div class="hero-in">
   <h1 class="hero-t">Acervo da Comunicação</h1>
   <p class="hero-s">Tudo o que o Ministério Público do Amapá comunicou publicamente — e o que a imprensa publicou sobre ele — reunido e pesquisável num só lugar.</p>
   <div class="hero-nums" id="heroNums"></div>
  </div>
 </div>

 <div class="sec"><h2 class="s">Repositório Canal Youtube</h2><div class="kpis" id="kpis"></div></div>
 <div class="sec"><h2 class="s">Repositório mpap.mp.br</h2><div class="kpis" id="kpisNews"></div></div>
 <div class="sec"><h2 class="s">Repositório Clipping</h2><div class="kpis" id="kpisClip"></div></div>
</div>


<div class="panel" id="p-buscar"><div class="grupo gpt">
 <div class="ghead"><span class="gico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg></span>
  <div><h2 class="gtit">Buscar no acervo</h2><div class="gsub" id="buscasub"></div></div></div>
 <div class="sec"><div class="wrap" id="bwrap2">
 <div class="bhero" id="bhero2">Buscar no Acervo</div>
 <div class="sbox">
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg>
  <input id="sq" autofocus placeholder="ex.: proteção da criança e adolescente" onkeydown="if(event.key==='Enter')semSearch()">
 </div>
 <div class="srow">
  <button id="sbtn" type="button" onclick="semSearch()"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg> Pesquisar</button>
  <button id="slbtn" type="button" onclick="limparBusca()"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg> Limpar</button>
  <button class="sfsrc on" type="button" data-src="" onclick="semSrc(this)">Tudo</button>
  <button class="sfsrc" type="button" data-src="v" onclick="semSrc(this)">Vídeos</button>
  <button class="sfsrc" type="button" data-src="n" onclick="semSrc(this)">Notícias</button>
  <button id="sdbtn" type="button" onclick="togglePeriodo()"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M8 3v4M16 3v4M3 10h18"/></svg> Período <span class="dct">0</span></button>
  <select id="fprogB" class="selpill" title="Filtrar por programa do canal"><option value="">Programa: todos</option></select>
 </div>
 <div class="dpanel" id="dpanel" hidden>
  <div class="dgrp"><label class="dlab" for="dini">De</label><input type="date" id="dini" class="dinp"></div>
  <div class="dgrp"><label class="dlab" for="dfim">Até</label><input type="date" id="dfim" class="dinp"></div>
  <span class="dsep">ou</span>
  <select id="fdia"><option value="">Dia: todos</option></select>
  <select id="fmesB"><option value="">Mês: todos</option></select>
  <select id="fanoB"><option value="">Ano: todos</option></select>
  <button class="btn ghost" type="button" onclick="limparPeriodo()">Limpar período</button>
  <div class="hint" style="width:100%;margin-top:2px">Informe um intervalo em <b>De/Até</b>, ou escolha ano, mês e/ou dia. Sem termo de busca, lista tudo o que foi publicado no período.</div>
 </div>
 <div style="text-align:center;margin-top:8px"><span class="stats" id="sstats"></span></div>
 <div id="sdl" style="text-align:center;margin:8px 0 2px"></div>
 <div id="stl" class="cliptl" style="display:none"></div>
 <div id="sres"></div>
 <div id="smore" style="text-align:center;margin:6px 0 10px"></div>
</div></div></div></div>

<div class="panel" id="p-analytics">
 <div class="grupo gyt">
  <div class="ghead"><span class="gico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2.5" y="6" width="19" height="12" rx="3"/><path d="M10.2 9.3l4.8 2.7-4.8 2.7z" fill="currentColor" stroke="none"/></svg></span>
   <div><h2 class="gtit">Canal Youtube</h2><div class="gsub">Desempenho</div></div></div>
  <div class="sec"><div class="tag" id="ainfo"></div><div class="kpis" id="akpis" style="margin-top:10px"></div></div>
  <div class="sec"><h2 class="s">Os 10 vídeos mais vistos</h2><div id="atop"></div></div>
  <div class="sec"><h2 class="s">Audiência por programa — média de visualizações por vídeo</h2><div id="aprog"></div></div>
  <div class="sec"><h2 class="s">Maior engajamento — curtidas por visualização</h2><div id="aeng"></div></div>
  <div class="sec"><h2 class="s">Vídeos por área de atuação (CNMP)</h2><div id="avcat"></div></div>
 </div>

 <div class="grupo gpt">
  <div class="ghead"><span class="gico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16v14H4z"/><path d="M7 9h7M7 12h10M7 15h6"/></svg></span>
   <div><h2 class="gtit">Portal mpap.mp.br</h2><div class="gsub">Produção editorial</div></div></div>
  <div class="sec"><div class="tag">O portal não divulga publicamente o número de acessos por notícia; os indicadores abaixo usam os dados abertos disponíveis (datas e assuntos das publicações).</div>
   <div class="kpis" id="ankpis" style="margin-top:10px"></div></div>
  <div class="sec"><h2 class="s">Notícias por área de atuação (CNMP)</h2><div id="acat"></div></div>
 </div>

 <div class="grupo gpt">
  <div class="ghead"><span class="gico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4M9 12h7M9 16h7M9 8h3"/></svg></span>
   <div><h2 class="gtit">Clipping</h2><div class="gsub">Presença do MP-AP na imprensa</div></div></div>
  <div class="sec"><div class="kpis" id="ackpis"></div></div>
  <div class="sec"><h2 class="s">Clipping por área de atuação (CNMP)</h2><div id="accat"></div></div>
  <div class="sec"><h2 class="s">Clipping por fonte</h2><div id="acfonte"></div></div>
  <div class="sec"><h2 class="s">Membros mais citados na imprensa</h2><div id="acmemb"></div></div>
  <div class="sec"><h2 class="s">Eficácia da assessoria</h2><div id="acrep"></div></div>
 </div>

</div>

<div class="panel" id="p-clipping">
 <div class="grupo gpt">
  <div class="ghead"><span class="gico"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4M9 12h7M9 16h7M9 8h3"/></svg></span>
   <div><h2 class="gtit">Clipping</h2><div class="gsub" id="clipsub"></div></div></div>
  <div class="sec">
   <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:10px">
    <input id="clipq" type="search" placeholder="Filtrar por palavra…" style="flex:1;min-width:180px;padding:8px 12px;border-radius:10px;border:1px solid rgba(0,0,0,.15);font:inherit">
    <select id="clipfonte" style="padding:8px 10px;border-radius:10px;border:1px solid rgba(0,0,0,.15);font:inherit"></select>
    <select id="clipano" style="padding:8px 10px;border-radius:10px;border:1px solid rgba(0,0,0,.15);font:inherit"></select>
    <select id="cliparea" style="padding:8px 10px;border-radius:10px;border:1px solid rgba(0,0,0,.15);font:inherit;max-width:220px"></select>
    <select id="clipmembro" style="padding:8px 10px;border-radius:10px;border:1px solid rgba(0,0,0,.15);font:inherit;max-width:210px"></select>
    <label class="tag" style="display:flex;align-items:center;gap:5px;cursor:pointer"><input type="checkbox" id="clipfav"> só favoritos ★</label>
    <button class="btn btn-glass" id="clipLimpar" title="Limpar todos os filtros">Limpar</button>
    <label class="tag" style="display:flex;align-items:center;gap:5px">De <input id="clipini" type="date" style="padding:7px 9px;border-radius:10px;border:1px solid rgba(0,0,0,.15);font:inherit"></label>
    <label class="tag" style="display:flex;align-items:center;gap:5px">Até <input id="clipfim" type="date" style="padding:7px 9px;border-radius:10px;border:1px solid rgba(0,0,0,.15);font:inherit"></label>
   </div>
   <div class="tag" id="clipinfo" style="margin-bottom:8px"></div>
   <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
    <button class="btn btn-glass" id="clipDlRes">Baixar resumos .txt</button>
    <button class="btn btn-glass" id="clipDlTxt">Baixar textos completos .txt</button>
    <button class="btn btn-glass" id="clipBoletim">Boletim em PDF</button>
    <button class="btn btn-glass" id="clipCitacoes">Índice de citações</button>
   </div>
   <div id="cliptl" class="cliptl"></div>
   <div id="cliplist" style="margin-top:10px"></div>
   <div id="clipmais" style="margin:10px 0 4px"></div>
  </div>
 </div>
</div>

<div class="panel" id="p-config">
 <details class="sec" id="manualBox" open><summary>Manual do usuário</summary>
  <div class="man">
   <div class="man-hero">
    <div class="man-kicker">Guia rápido · Assessoria de Comunicação · MP-AP</div>
    <h2>Como usar o Acervo da Comunicação</h2>
    <p>Um único arquivo, sem instalação e sem internet, que reúne e torna pesquisável tudo o que o Ministério Público do Amapá comunicou publicamente — e tudo o que a imprensa publicou sobre ele.</p>
    <div class="man-nums" id="manNums"></div>
   </div>

   <div class="man-grid">
    <div class="man-card">
     <div class="man-ic">🎬</div>
     <h3>Vídeos do canal</h3>
     <p>Os vídeos do <b>@CanalMPAP</b> com a transcrição de cada fala. A busca encontra a frase e o clique abre o YouTube <b>no minuto exato</b> da declaração.</p>
    </div>
    <div class="man-card">
     <div class="man-ic">📰</div>
     <h3>Notícias do portal</h3>
     <p>As notícias do <b>mpap.mp.br</b> com o texto integral indexado, do primeiro registro de 2013 até a publicação mais recente.</p>
    </div>
    <div class="man-card">
     <div class="man-ic">📋</div>
     <h3>Clipping da imprensa</h3>
     <p>O que <b>G1</b>, <b>Diário do Amapá</b>, <b>SelesNafes.com</b> e <b>A Gazeta do Amapá</b> publicaram citando o MP-AP, com o texto da matéria e link para a fonte.</p>
    </div>
   </div>

   <div class="man-sec">
    <h3><span class="man-n">1</span> Início — o panorama</h3>
    <p>Mostra o tamanho e o alcance do acervo: total de itens, anos de memória cobertos e horas de conteúdo. Abaixo, um cartão para cada repositório — <b>Canal YouTube</b>, <b>portal mpap.mp.br</b> e <b>Clipping</b> — com quantidade, cobertura e período de cada um.</p>
   </div>

   <div class="man-sec">
    <h3><span class="man-n">2</span> Buscar — o coração do sistema</h3>
    <p>Pesquisa <b>nos dois acervos ao mesmo tempo</b>, vídeos e notícias. Digite uma ou mais palavras: o resultado precisa conter todas elas, acentos são ignorados e a ordem não importa.</p>
    <ul class="man-list">
     <li><b>Fonte</b> — os botões Tudo, Vídeos e Notícias restringem o tipo de conteúdo.</li>
     <li><b>Período</b> — filtra por intervalo De/Até ou pela combinação de ano, mês e dia. Sem termo digitado, lista tudo o que saiu no período.</li>
     <li><b>Programa</b> — filtra por programa do canal (Jornal MP-AP, Informe MP, Radar MP, Saúde Cidadã e outros), com a contagem de episódios.</li>
     <li><b>Limpar</b> — zera termo, fonte, período e programa de uma vez.</li>
    </ul>
    <p class="man-tip"><b>No resultado:</b> o trecho onde o termo aparece vem destacado; <b>Resumo</b> revela as frases-chave e os tópicos, calculados no próprio computador; e os blocos <b>Vídeos relacionados no acervo</b> e <b>Clipping relacionado</b> ligam a notícia ao vídeo e às matérias da imprensa que trataram do mesmo fato.</p>
   </div>

   <div class="man-sec">
    <h3><span class="man-n">3</span> Clipping — o MP-AP na imprensa</h3>
    <p>Reúne as matérias dos veículos monitorados que citam o Ministério Público do Amapá, da mais recente para a mais antiga.</p>
    <ul class="man-list">
     <li><b>Linha do tempo</b> — o gráfico de barras mostra o volume de menções por mês. Clique numa barra para ver só aquele mês; clique de novo para soltar.</li>
     <li><b>Filtros</b> — palavra (busca dentro do texto da matéria), fonte, ano, área de atuação (CNMP), membro citado, favoritos e período De/Até.</li>
     <li><b>Favoritos ★</b> — a estrela ao lado do título marca a matéria; o filtro <b>só favoritos</b> monta a seleção para um relatório. Fica salvo neste computador.</li>
     <li><b>Resumo</b> — abre as frases-chave e os tópicos da matéria, calculados no próprio computador.</li>
     <li><b>Citados</b> — os membros do MP-AP mencionados na matéria aparecem sob o resumo.</li>
     <li><b>Repercutiu</b> — quando a matéria repercute uma notícia publicada antes no portal, o link para ela aparece no card.</li>
     <li><b>Boletim em PDF</b> — gera um clipping formatado, agrupado por veículo, pronto para circular.</li>
     <li><b>Índice de citações</b> — tabela de quem foi citado, em quantas matérias e em quais veículos.</li>
     <li><b>Downloads</b> — <b>Baixar resumos .txt</b> e <b>Baixar textos completos .txt</b>, sempre com todas as matérias do filtro atual.</li>
    </ul>
   </div>

   <div class="man-sec">
    <h3><span class="man-n">4</span> Analytics — os números</h3>
    <ul class="man-list">
     <li><b>Canal YouTube</b> — inscritos, visualizações, curtidas, engajamento médio, os 10 vídeos mais vistos, audiência por programa e vídeos por área de atuação.</li>
     <li><b>Portal mpap.mp.br</b> — produção editorial por área de atuação e por mês. O portal não divulga acessos por notícia, por isso esse dado não consta.</li>
     <li><b>Clipping</b> — volume de matérias, fontes, período, distribuição por área e por veículo, membros mais citados e a taxa de matérias que repercutem notícias do portal.</li>
    </ul>
   </div>

   <div class="man-sec">
    <h3><span class="man-n">5</span> Levar o conteúdo para fora</h3>
    <p>Nas abas Buscar e Clipping, dois botões geram arquivos de texto com <b>todos</b> os itens encontrados, não apenas os visíveis na tela:</p>
    <ul class="man-list">
     <li><b>Baixar resumos .txt</b> — título, data, área, link e tópicos de cada item. Para relatórios e levantamentos rápidos.</li>
     <li><b>Baixar textos completos .txt</b> — a transcrição integral dos vídeos (com o tempo de cada fala) e o texto integral das matérias. Para citação literal e análise de conteúdo.</li>
    </ul>
   </div>

   <div class="man-sec man-sec-alt">
    <h3>Por que o acervo importa</h3>
    <div class="man-why">
     <div><b>Preserva a memória</b><span>O que a instituição disse e publicou fica guardado e recuperável, mesmo com mudanças de equipe.</span></div>
     <div><b>Dá agilidade</b><span>Declarações, pautas e citações são localizadas em segundos, sem reassistir horas de vídeo.</span></div>
     <div><b>Garante transparência</b><span>Permite responder à imprensa com a fonte exata: o vídeo com data e minuto, ou o link da notícia.</span></div>
     <div><b>É independente</b><span>Funciona offline, sem senha, sem cadastro e sem enviar dados para fora do computador.</span></div>
    </div>
   </div>

   <div class="man-foot">
    <p><b>Tema claro e escuro:</b> o botão redondo no canto superior direito alterna entre os modos; a preferência fica salva neste computador.</p>
    <p><b>Como atualizar:</b> o arquivo é gerado pela ASCOM com o índice mais recente. Basta substituir o arquivo pela versão nova — nada precisa ser instalado. Alguns vídeos antigos não têm legenda no YouTube: constam com título, data e link, mas sem texto pesquisável.</p>
    <div class="fbtns"><button class="btn ghost" onclick="printOut(this)">Imprimir / salvar em PDF</button></div>
   </div>
  </div>
 </details>

</div>

<script>
const RAW=__DATA__;
const CLIPPING=__CLIP__;
const MEMBROS=__MEMBROS__;
const GZLOGO="__GZLOGO__";
const BRAND_DEFAULT="__BRAND__";
const norm=s=>(s||"").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g,"");
const LS_ITEMS="ascom_items", LS_CFG="ascom_cfg";
let cfg=JSON.parse(localStorage.getItem(LS_CFG)||"{}");
let userItems=JSON.parse(localStorage.getItem(LS_ITEMS)||"[]");
let DATA=[];

function idFrom(link){const m=(link||"").match(/(?:v=|youtu\.be\/|embed\/)([\w-]{11})/);return m?m[1]:"";}
function dsec(h){const p=(h||"").split(":").map(Number);if(p.length===3)return p[0]*3600+p[1]*60+p[2];if(p.length===2)return p[0]*60+p[1];return 0;}
function build(){
 DATA=RAW.concat(userItems).map(d=>{
  const o=Object.assign({},d);
  if(APPDATA.txt[o.id]&&!o.txt){o.txt=APPDATA.txt[o.id];}
  if(APPDATA.segs[o.id]&&!o.segs){o.segs=APPDATA.segs[o.id];}
  o._t=norm(o.t);o._x=norm(o.txt||"");o._m=norm((o.t||"")+" "+(o.tema||"")+" "+(o.sub||"")+" "+(o.resumo||""));
  o._ano=(o.data||"").slice(-4);o._mes=(o.data||"").slice(3,10);
  if(o.segs){o._segoff=[];let acc=0;o.segs.forEach(s=>{o._segoff.push(acc);acc+=s[1].length+1;});}
  return o;
 });
}
const el=id=>document.getElementById(id);
// modo aplicativo (pywebview): dados em pasta compartilhada (Drive/OneDrive)
const APPDATA={txt:{},segs:{}};let APP_PASTA=null;
const esc=s=>(s||"").replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const mmss=s=>{s=Math.max(0,Math.floor(s));const h=Math.floor(s/3600),m=Math.floor(s%3600/60),x=s%60;return (h?h+":":"")+String(m).padStart(h?2:1,'0')+":"+String(x).padStart(2,'0');};

function secAt(d,charIdx){
 if(d.segs&&d._segoff){let lo=0,hi=d._segoff.length-1,r=0;while(lo<=hi){const mid=(lo+hi)>>1;if(d._segoff[mid]<=charIdx){r=mid;lo=mid+1;}else hi=mid-1;}return Math.max(0,Math.floor(d.segs[r][0])-5);}
 if(d.ds&&d.txt&&d.txt.length)return Math.max(0,Math.floor(charIdx/d.txt.length*d.ds)-3);
 return null;
}
function dlink(d,sec){return d.link+(sec!=null?(d.link.includes('?')?'&':'?')+'t='+sec+'s':'');}

function snippets(d,terms){
 if(!d.txt)return[];const raw=d.txt,low=d._x,used=[],res=[];
 for(const term of terms){let from=0,c=0;while(c<2){const i=low.indexOf(term,from);if(i<0)break;
   if(!used.some(([a,b])=>i>=a-40&&i<=b+40)){const st=Math.max(0,i-70),en=Math.min(raw.length,i+term.length+130);used.push([st,en]);res.push({st,en,i});c++;}from=i+term.length;}
   if(res.length>=3)break;}
 return res.slice(0,3).sort((a,b)=>a.st-b.st).map(s=>{
  const seg=raw.slice(s.st,s.en),segLow=norm(seg);let hits=[];
  terms.forEach(t=>{let f=0;while(true){const j=segLow.indexOf(t,f);if(j<0)break;hits.push([j,j+t.length]);f=j+t.length;}});
  hits.sort((a,b)=>a[0]-b[0]);let mg=[];hits.forEach(h=>{if(mg.length&&h[0]<=mg[mg.length-1][1])mg[mg.length-1][1]=Math.max(mg[mg.length-1][1],h[1]);else mg.push([...h]);});
  let html='',last=0;mg.forEach(([a,b])=>{html+=esc(seg.slice(last,a))+'<mark>'+esc(seg.slice(a,b))+'</mark>';last=b;});html+=esc(seg.slice(last));
  const sec=secAt(d,s.i);
  return {html:(s.st>0?'… ':'')+html+(s.en<raw.length?' …':''),sec};
 });
}

function landing(){
 const chips=['ECA digital','quilombola','tarifa social','feminicídio','saúde','infância','Rios de Direitos'];
 return '<div class="chips">'+chips.map(c=>'<span class="chip" onclick="setQ(\''+c+'\')">'+c+'</span>').join('')+'</div>';
}
window.setQ=v=>{el('q').value=v;el('q').focus();renderSearch();};

// --- Resumo automático (gerado localmente a partir da transcrição) ---
const STOP=new Set(('que,com,para,uma,umas,dos,das,nos,nas,por,mais,como,nao,este,esta,isto,isso,essa,esse,sao,'
 +'foi,ser,tem,seu,sua,seus,suas,aqui,hoje,agora,entao,tambem,muito,muita,muitos,muitas,pela,pelas,pelo,pelos,'
 +'sobre,entre,quando,onde,ainda,vamos,vai,ter,nos,voces,voce,gente,bom,dia,boa,tarde,noite,ola,todos,todas,'
 +'fazer,pode,podem,esta,estao,mas,mesmo,mesma,ano,anos,porque,assim,depois,antes,bem,ali,ele,ela,eles,elas,'
 +'dele,dela,deles,delas,aquele,aquela,neste,nesta,nesse,nessa,pra,pro,uns,outro,outra,outros,outras,cada,'
 +'qual,quais,sido,sendo,estar,temos,tinha,haver,eram,sera,serao,forma,parte,coisa,coisas,tudo,nada,algo,'
 +'alguem,ninguem,dessa,desse,desta,deste,disso,daqui,nossa,nosso,nossas,nossos,minha,meu,ate,foram,tinham,'
 +'importante,realmente,justamente,exatamente,realizada,realizado,dentro,fora,atraves,partir,relacao,questao,'
 +'ministerio,publico,amapa,promotor,promotora,justica,estado,musica,aplausos,risos,legenda,legendas').split(','));
function topWords(d,n){
 const words=(d._x.match(/[a-z]{4,}/g)||[]).filter(w=>!STOP.has(w));
 const freq={};words.forEach(w=>freq[w]=(freq[w]||0)+1);
 return Object.entries(freq).sort((a,b)=>b[1]-a[1]).slice(0,n||6).map(e=>e[0]);
}
function buildChunks(d){
 let chunks=[];
 if(d.segs){
  for(let i=0;i<d.segs.length;i++){
   let text=d.segs[i][1],j=i;
   while(text.length<90&&j+1<d.segs.length){j++;text+=' '+d.segs[j][1];}
   chunks.push({sec:Math.floor(d.segs[i][0]),text});i=j;
  }
 }else{
  const n=Math.max(120,Math.ceil(d.txt.length/12));
  for(let i=0;i<d.txt.length;i+=n)chunks.push({sec:secAt(d,i),text:d.txt.slice(i,i+Math.min(n,260))});
 }
 return chunks;
}
function bestChunks(d,top,n){
 const sc=c=>{const l=norm(c.text);let s=0;top.forEach((w,i)=>{if(l.includes(w))s+=(6-i);});return s+Math.min(c.text.length/80,2);};
 return buildChunks(d).map(c=>Object.assign({s:sc(c)},c)).sort((a,b)=>b.s-a.s).slice(0,n||3).sort((a,b)=>(a.sec||0)-(b.sec||0));
}
function sinopseHeur(d,top){
 const sents=d.txt.split(/(?<=[.?!])\s+/).filter(s=>s.length>40&&s.length<300);
 const sc=s=>{const l=norm(s);let n=0;top.forEach((w,i)=>{if(l.includes(w))n+=(6-i);});return n;};
 const best=sents.map((s,i)=>({s,i,n:sc(s)})).sort((a,b)=>b.n-a.n).slice(0,3).sort((a,b)=>a.i-b.i).map(x=>x.s);
 return best.join(' ')||d.resumo||(d.txt.slice(0,230).trim()+'…');
}
function paneToggle(btn,cls,label){
 const host=btn.closest('.cbody');const old=host.querySelector('.'+cls);
 if(old){old.remove();btn.textContent=label;return null;}
 const div=document.createElement('div');div.className='airesumo '+cls;host.appendChild(div);
 return div;
}
window.autoResumo=async(vid,btn)=>{
 const d=DATA.find(x=>x.id===vid);if(!d)return;
 const div=paneToggle(btn,'pane-sinopse','Resumo');if(!div)return;
 btn.textContent='Ocultar resumo';
 if(d.txt){
  const top=topWords(d,6);
  const corpo=`<div class="art">Tópicos</div><div>${top.map(t=>`<span class="topico">${esc(t)}</span>`).join('')}</div>`;
  div.innerHTML=`<div class="art">Resumo automático</div><div class="sin">${esc(sinopseHeur(d,top))}</div>`+corpo;
  return;
 }
 // vídeo sem legenda no YouTube: resume pela ficha de indexação
 const partes=[];
 if(d.prog)partes.push(`Episódio do programa <b>${esc(d.prog)}</b>`);
 if(d.tema)partes.push(`sobre <b>${esc(d.tema)}</b>`);
 if(d.data)partes.push(`publicado em ${esc(d.data)}`);
 if(d.dur)partes.push(`com duração de ${esc(d.dur)}`);
 const frase=(d.resumo&&d.resumo.trim())?esc(d.resumo.trim())
   :(partes.length?partes.join(', ').replace(/,([^,]*)$/, ' e$1')+'.':'Sem descrição disponível.');
 const subs=(d.sub||'').split(/[;,]/).map(x=>x.trim()).filter(Boolean).slice(0,8);
 const corpo=subs.length?`<div class="art">Tópicos</div><div>${subs.map(t=>`<span class="topico">${esc(t)}</span>`).join('')}</div>`:'';
 div.innerHTML=`<div class="art">Resumo automático</div><div class="sin">${frase}</div>`+corpo
  +`<div class="tag" style="margin-top:6px">Este vídeo não tem legenda no YouTube; o resumo usa a ficha de indexação${d.area?' · área: '+esc(d.area):''}.</div>`;
};
function pSec(t){const p=String(t||'').replace(/[^\d:]/g,'').split(':').map(Number);if(p.length===3)return p[0]*3600+p[1]*60+p[2];if(p.length===2)return p[0]*60+p[1];return +p[0]||0;}
function thumb(d){
 if(!d.id)return '';
 return `<a class="thumb" href="${d.link}" target="_blank" rel="noopener"><img loading="lazy" src="https://i.ytimg.com/vi/${d.id}/mqdefault.jpg" alt="" onerror="this.parentElement.classList.add('off')"><span class="tdur">${esc(d.dur)}</span></a>`;
}
function renderSearch(){
 if(!el('q'))return;  // aba Canal removida
 const q=norm(el('q').value.trim()).replace(/\s+/g,' ');
 const terms=q?[q]:[];  // busca por expressão exata: as palavras juntas, na ordem
 const fp=el('fprog').value,fa=el('fano').value,fm=el('fmes').value,fd=el('fdur').value,fo=el('ford').value,comtr=el('fcomtr').checked;
 if(!terms.length&&!fp&&!fa&&!fm&&!fd&&!comtr){el('stats').innerHTML=(DATA.map(d=>key(d)).filter(Boolean).length?'Repositório entre '+menorData()+' e '+maiorData()+'.':'');el('results').innerHTML=landing();el('bwrap').classList.add('center');el('bhero').style.display='block';return;}
 el('bwrap').classList.remove('center');el('bhero').style.display='none';
 const durOk=d=>fd===''||(fd==='c'&&d.ds<300)||(fd==='m'&&d.ds>=300&&d.ds<=1200)||(fd==='l'&&d.ds>1200);
 let rows=DATA.filter(d=>{
  if(fp&&d.prog!==fp)return false;if(fa&&d._ano!==fa)return false;if(fm&&d._mes!==fm)return false;
  if(!durOk(d))return false;if(comtr&&!d.txt)return false;
  if(!terms.length)return true;
  return terms.every(t=> d._m.includes(t)||d._x.includes(t));
 });
 if(terms.length&&fo==='rel'){rows.forEach(d=>{let sc=0;terms.forEach(t=>{sc+=(d._m.split(t).length-1)*5+(d._x.split(t).length-1);});d._sc=sc;});rows.sort((a,b)=>b._sc-a._sc||key(b)-key(a));}
 else{const dir=(fo==='ant')?1:-1;if(fo==='vis')rows.sort((a,b)=>(b.v||0)-(a.v||0));else if(fo==='lon')rows.sort((a,b)=>b.ds-a.ds);else if(fo==='cur')rows.sort((a,b)=>a.ds-b.ds);else rows.sort((a,b)=>(key(a)-key(b))*dir);}
 el('stats').innerHTML=(terms.length?'<b>'+rows.length+'</b> resultado(s)':rows.length+' vídeos');
 const per=parseInt(cfg.per||120);
 const out=el('results');
 if(!rows.length){out.innerHTML='<div class="sec empty">Nada encontrado. Ajuste os filtros ou tente outra palavra.</div>';return;}
 out.innerHTML=rows.slice(0,per).map(d=>{
  const snips=terms.length?snippets(d,terms):[];
  let body='';
  if(snips.length)body=snips.map(s=>`<div class="snip" onclick="window.open('${dlink(d,s.sec)}','_blank')">${s.html} <span class="go">▶ ${s.sec!=null?mmss(s.sec):'abrir'}</span></div>`).join('');
  else if(terms.length&&!d.txt)body='<div class="pend">transcrição pendente — achado por título/tema</div>';
  else if(!terms.length&&d.resumo)body='<div class="resumo">'+esc(d.resumo)+'</div>';
  const abtn=`<div class="cbtns"><button class="abtn" onclick="autoResumo('${d.id}',this)">Resumo</button></div>`;
  return `<div class="card"><div class="crow">${thumb(d)}<div class="cbody"><h3><a href="${d.link}" target="_blank" rel="noopener">${esc(d.t)}</a></h3>
   <div class="meta"><span class="badge">${esc(d.prog)}</span><span>${esc(d.data)}</span><span>${esc(d.dur)}</span>${d.segs?'<span class="badge g">tempo exato</span>':(d.txt?'<span class="badge g">transcrição</span>':'')}</div>
   ${body}${abtn}${relVideoHtml(d.id)}</div></div></div>`;
 }).join('')+(rows.length>per?`<div class="hint" style="text-align:center;margin-top:10px">Mostrando ${per} de ${rows.length}. Refine a busca.</div>`:'');
}
function key(d){const p=(d.data||'').split('/');return p.length===3?+(p[2]+p[1]+p[0]):0;}

function fcount(){
 if(!el('fprog'))return;
 let n=0;
 if(el('fprog').value)n++;if(el('fano').value)n++;if(el('fmes').value)n++;if(el('fdur').value)n++;
 if(el('fcomtr').checked)n++;
 const b=el('fbtn');b.classList.toggle('has',n>0);b.querySelector('.fct').textContent=n;
}

function fillFilters(){
 if(!el('fprog'))return;
 const progs=[...new Set(DATA.map(d=>d.prog))].sort();
 const anos=[...new Set(DATA.map(d=>d._ano))].filter(Boolean).sort().reverse();
 const meses=[...new Set(DATA.map(d=>d._mes))].filter(Boolean).sort().reverse();
 el('fprog').innerHTML='<option value="">Programa: todos</option>'+progs.map(p=>`<option>${esc(p)}</option>`).join('');
 el('fano').innerHTML='<option value="">Ano: todos</option>'+anos.map(a=>`<option>${a}</option>`).join('');
 el('fmes').innerHTML='<option value="">Mês: todos</option>'+meses.map(m=>`<option value="${m}">${m}</option>`).join('');
}

function renderReports(){
 const N=DATA.length,tr=DATA.filter(d=>d.txt).length,sec=DATA.reduce((a,d)=>a+(d.ds||0),0);
 const kp=[
  ['Vídeos indexados',N],
  ['Com transcrição',tr],
  ['Horas de conteúdo',(sec/3600).toFixed(1)+' h'],['Duração média',mmss(sec/N)],
  ['Período do repositório',(DATA.map(d=>key(d)).filter(Boolean).length?menorData()+' → '+maiorData():'-'),'sm']
 ];
 el('kpis').innerHTML=kp.map(k=>`<div class="kpi"><div class="n${k[2]?' sm':''}">${k[1]}</div><div class="l">${k[0]}</div></div>`).join('');
 renderNewsKpis();
 renderClipKpis();
 if(el('buscasub'))el('buscasub').textContent='Vídeos do canal @CanalMPAP com transcrição e notícias do portal mpap.mp.br · '+fmtN(DATA.length+NEWS.length)+' itens pesquisáveis';
 renderManualNums();
 renderHero();
}
function renderManualNums(){
 if(!el('manNums'))return;
 const horas=(DATA.reduce((a,d)=>a+(d.ds||0),0)/3600).toFixed(0);
 const todas=[...DATA.map(key),...NEWS.map(key)].filter(Boolean).sort();
 const anos=todas.length?(+String(todas[todas.length-1]).slice(0,4)-+String(todas[0]).slice(0,4)+1):0;
 el('manNums').innerHTML=[
  [fmtN(DATA.length),'vídeos'],
  [fmtN(NEWS.length),'notícias'],
  [fmtN(CLIPPING.length),'clipping'],
  [horas+' h','de conteúdo'],
  [anos+' anos','de memória']
 ].map(x=>`<div><b>${x[0]}</b><span>${x[1]}</span></div>`).join('');
}
function renderClipKpis(){
 if(!el('kpisClip'))return;
 const ds=CLIPPING.map(c=>c.data).filter(Boolean).sort();
 const fontes=new Set(CLIPPING.map(c=>c.veiculo||'G1'));
 const per=ds.length?fmtBR(ds[0])+' → '+fmtBR(ds[ds.length-1]):'-';
 const rep=CLIPPING.filter(c=>c.repercute).length;
 const kp=[
  ['Notícias na imprensa',CLIPPING.length],
  ['Fontes monitoradas',fontes.size],
  ['Repercutiram notícia do portal do mpap',rep],
  ['Período do clipping',per,'sm']
 ];
 el('kpisClip').innerHTML=kp.map(k=>`<div class="kpi"><div class="n${k[2]?' sm':''}">${k[1]}</div><div class="l">${k[0]}</div></div>`).join('');
}
// ---- Início: cabeçalho de destaque ----
function renderHero(){
 if(!el('heroNums'))return;
 const total=DATA.length+NEWS.length+CLIPPING.length;
 const anosClip=CLIPPING.map(c=>(c.data||'').replace(/-/g,'').slice(0,8)).filter(Boolean);
 const todas=[...DATA.map(key),...NEWS.map(key),...anosClip].filter(Boolean).sort();
 const a0=todas.length?String(todas[0]).slice(0,4):'';
 const a1=todas.length?String(todas[todas.length-1]).slice(0,4):'';
 const anos=(a0&&a1)?(+a1-+a0+1):0;
 const horas=(DATA.reduce((a,d)=>a+(d.ds||0),0)/3600).toFixed(0);
 el('heroNums').innerHTML=[
  [fmtN(total),'itens no acervo'],
  [anos+' anos','de memória'],
  [fmtN(DATA.length),'vídeos'],
  [fmtN(NEWS.length),'notícias'],
  [fmtN(CLIPPING.length),'clipping'],
  [horas+' h','de conteúdo']
 ].map(x=>`<div class="hero-num"><b>${x[0]}</b><span>${x[1]}</span></div>`).join('');
}
function renderNewsKpis(){
 const box=el('kpisNews');if(!box)return;
 const N=NEWS.length;
 const pal=NEWS.reduce((a,n)=>a+(n.txt?n.txt.split(/\s+/).length:0),0);
 const ks=NEWS.map(n=>{const p=(n.data||'').split('/');return p.length===3?+(p[2]+p[1]+p[0]):0;}).filter(Boolean).sort();
 const fk=k=>{const s=String(k);return s.slice(6,8)+'/'+s.slice(4,6)+'/'+s.slice(0,4);};
 const meses={};NEWS.forEach(n=>{const p=(n.data||'').split('/');if(p.length===3){const k=p[1]+'/'+p[2];meses[k]=(meses[k]||0)+1;}});
 const mAtivo=Object.entries(meses).sort((a,b)=>b[1]-a[1])[0];
 const kp=[
  ['Notícias indexadas',N],
  ['Palavras de texto',(pal/1000).toFixed(0)+' mil'],
  ['Mês mais ativo',mAtivo?mAtivo[0]+' ('+mAtivo[1]+')':'-','sm'],
  ['Período das notícias',ks.length?fk(ks[0])+' → '+fk(ks[ks.length-1]):'-','sm']
 ];
 box.innerHTML=kp.map(k=>`<div class="kpi"><div class="n${k[2]?' sm':''}">${k[1]}</div><div class="l">${k[0]}</div></div>`).join('');
}
function menorData(){let m=DATA.map(key).filter(Boolean).sort()[0]+'';return m.slice(6,8)+'/'+m.slice(4,6)+'/'+m.slice(0,4);}
function maiorData(){let a=DATA.map(key).filter(Boolean).sort();let m=a[a.length-1]+'';return m.slice(6,8)+'/'+m.slice(4,6)+'/'+m.slice(0,4);}
function countBy(fn){const m={};DATA.forEach(d=>{const k=fn(d)||'—';m[k]=(m[k]||0)+1;});return m;}
function bars(id,m,chrono,limit){let ent=Object.entries(m);ent.sort((a,b)=>chrono?a[0].localeCompare(b[0]):b[1]-a[1]);if(limit)ent=ent.slice(0,limit);
 const mx=Math.max(...ent.map(e=>e[1]),1);
 el(id).innerHTML=ent.map(e=>`<div class="bar"><div class="lb" title="${esc(e[0])}">${esc(e[0])}</div><div class="tr"><div class="fl" style="width:${e[1]/mx*100}%"></div></div><div class="vv">${e[1]}</div></div>`).join('');
}

// --- Analytics (dados públicos: YouTube Data API + dados abertos do portal) ---
function fmtN(n){n=+n||0;if(n>=1e6)return (n/1e6).toFixed(1).replace('.',',')+' mi';if(n>=1e3)return (n/1e3).toFixed(1).replace('.',',')+' mil';return String(n);}
function kpiHtml(kp){return kp.map(k=>`<div class="kpi"><div class="n${k[2]?' sm':''}">${k[1]}</div><div class="l">${k[0]}</div></div>`).join('');}
function barRowA(lb,pct,val,title){
 return `<div class="bar"><div class="lb" title="${esc(title||lb)}">${esc(lb)}</div>`
  +`<div class="tr"><div class="fl" style="width:${Math.max(1,pct).toFixed(1)}%"></div></div>`
  +`<div class="vv" style="width:70px">${val}</div></div>`;
}
let analyticsFeito=false;
function renderAnalytics(){
 if(analyticsFeito)return;analyticsFeito=true;
 const M=METRICS.m||{},C=METRICS.canal||{};
 const V=DATA.filter(d=>M[d.id]).map(d=>Object.assign({v:M[d.id].v||0,l:M[d.id].l||0,c:M[d.id].c||0},d));
 el('ainfo').textContent='Métricas públicas obtidas da YouTube Data API (atualizadas em '+(METRICS.gerado_em||'—')+'). Para atualizar: rode build_metrics.py e regenere o painel.';
 // KPIs do canal
 const tv=V.reduce((a,d)=>a+d.v,0), tl=V.reduce((a,d)=>a+d.l,0), tc=V.reduce((a,d)=>a+d.c,0);
 el('akpis').innerHTML=kpiHtml([
  ['Inscritos no canal',fmtN(C.inscritos)],
  ['Visualizações do canal',fmtN(C.views_canal)],
  ['Visualizações no acervo',fmtN(tv)],
  ['Curtidas',fmtN(tl)],
  ['Comentários',fmtN(tc)],
  ['Engajamento médio',(tv?(tl/tv*100):0).toFixed(1).replace('.',',')+'%']
 ]);
 // Top 10 mais vistos (barra com link)
 const top=V.slice().sort((a,b)=>b.v-a.v).slice(0,10);
 const mx=top.length?top[0].v:1;
 el('atop').innerHTML=top.map(d=>
  `<div class="bar"><div class="lb" title="${esc(d.t)}"><a href="${d.link}" target="_blank" rel="noopener" style="color:inherit;text-decoration:none">${esc(d.t)}</a></div>`
  +`<div class="tr"><div class="fl" style="width:${(d.v/mx*100).toFixed(1)}%"></div></div>`
  +`<div class="vv" style="width:70px">${fmtN(d.v)}</div></div>`).join('')||'<div class="tag">Sem métricas.</div>';
 // Audiência média por programa
 const pg={};V.forEach(d=>{(pg[d.prog]=pg[d.prog]||{s:0,n:0});pg[d.prog].s+=d.v;pg[d.prog].n++;});
 const pgArr=Object.keys(pg).map(k=>({k,m:pg[k].s/pg[k].n,n:pg[k].n})).sort((a,b)=>b.m-a.m);
 const mxP=pgArr.length?pgArr[0].m:1;
 el('aprog').innerHTML=pgArr.map(x=>barRowA(x.k+' ('+x.n+' vídeos)',x.m/mxP*100,Math.round(x.m)+'/vídeo',x.k)).join('');
 // Engajamento (mín. 30 views p/ evitar ruído)
 const eng=V.filter(d=>d.v>=30&&d.l).map(d=>({d,e:d.l/d.v*100})).sort((a,b)=>b.e-a.e).slice(0,8);
 const mxE=eng.length?eng[0].e:1;
 el('aeng').innerHTML=eng.map(x=>barRowA(x.d.t,x.e/mxE*100,x.e.toFixed(1).replace('.',',')+'%',x.d.t)).join('')||'<div class="tag">Ainda há poucos dados de curtidas.</div>';
 // Vídeos por área de atuação (Tabela Unificada do CNMP)
 const vcat={};DATA.forEach(d=>{if(d.area)vcat[d.area]=(vcat[d.area]||0)+1;});
 const vcArr=Object.entries(vcat).sort((a,b)=>b[1]-a[1]);
 const mxVC=vcArr.length?vcArr[0][1]:1;
 el('avcat').innerHTML=vcArr.map(([k,v])=>barRowA(k,v/mxVC*100,v,k)).join('')||'<div class="tag">Sem classificação disponível.</div>';
 // ---- Notícias (produção editorial) ----
 const meses={};NEWS.forEach(n=>{const p=(n.data||'').split('/');if(p.length===3){const k=p[2]+'-'+p[1];meses[k]=(meses[k]||0)+1;}});
 const mesArr=Object.entries(meses).sort((a,b)=>a[0].localeCompare(b[0]));
 const mAtivo=mesArr.slice().sort((a,b)=>b[1]-a[1])[0];
 const media=mesArr.length?Math.round(NEWS.length/mesArr.length):0;
 const cats={};NEWS.forEach(n=>{if(n.cat)cats[n.cat]=(cats[n.cat]||0)+1;});
 const catTop=Object.entries(cats).sort((a,b)=>b[1]-a[1])[0];
 el('ankpis').innerHTML=kpiHtml([
  ['Notícias publicadas',fmtN(NEWS.length)],
  ['Média por mês',media],
  ['Mês mais ativo',mAtivo?mAtivo[0].split('-').reverse().join('/')+' ('+mAtivo[1]+')':'-','sm'],
  catTop?['Assunto mais frequente',catTop[0]+' ('+catTop[1]+')','sm']:null
 ].filter(Boolean));
 // Notícias por área de atuação (Tabela Unificada do CNMP)
 const ncat={};NEWS.forEach(n=>{if(n.area)ncat[n.area]=(ncat[n.area]||0)+1;});
 const catArr=Object.entries(ncat).sort((a,b)=>b[1]-a[1]);
 const mxC=catArr.length?catArr[0][1]:1;
 el('acat').innerHTML=catArr.map(([k,v])=>barRowA(k,v/mxC*100,v,k)).join('')||'<div class="tag">Sem classificação disponível.</div>';
 // Clipping — imprensa
 if(el('accat')){
  const anosC=CLIPPING.map(c=>c.data).filter(Boolean).sort();
  el('ackpis').innerHTML=[
   ['Notícias na imprensa',CLIPPING.length],
   ['Fontes',new Set(CLIPPING.map(c=>c.veiculo||'G1')).size],
   ['Período',anosC.length?fmtBR(anosC[0])+' → '+fmtBR(anosC[anosC.length-1]):'-','sm']
  ].map(k=>`<div class="kpi"><div class="n${k[2]?' sm':''}">${k[1]}</div><div class="l">${k[0]}</div></div>`).join('');
  const ccat={};CLIPPING.forEach(c=>{if(c.area)ccat[c.area]=(ccat[c.area]||0)+1;});
  const ccArr=Object.entries(ccat).sort((a,b)=>b[1]-a[1]);
  const mxCC=ccArr.length?ccArr[0][1]:1;
  el('accat').innerHTML=ccArr.map(([k,v])=>barRowA(k,v/mxCC*100,v,k)).join('')||'<div class="tag">Sem classificação disponível.</div>';
  const mc={};CLIPPING.forEach(c=>(c.membros||[]).forEach(m=>mc[m]=(mc[m]||0)+1));
  const mcArr=Object.entries(mc).sort((a,b)=>b[1]-a[1]).slice(0,15);
  const mxM=mcArr.length?mcArr[0][1]:1;
  if(el('acmemb'))el('acmemb').innerHTML=mcArr.map(([k,v])=>barRowA(k,v/mxM*100,v,k)).join('')||'<div class="tag">Sem citações identificadas.</div>';
  const rep=CLIPPING.filter(c=>c.repercute).length;
  if(el('acrep'))el('acrep').innerHTML=barRowA('Repercutiram notícia do portal do mpap',rep/Math.max(CLIPPING.length,1)*100,rep+' de '+CLIPPING.length,'repercussão');
  const cf={};CLIPPING.forEach(c=>{const f=c.veiculo||'G1';cf[f]=(cf[f]||0)+1;});
  const cfArr=Object.entries(cf).sort((a,b)=>b[1]-a[1]);
  const mxCF=cfArr.length?cfArr[0][1]:1;
  el('acfonte').innerHTML=cfArr.map(([k,v])=>barRowA(k,v/mxCF*100,v,k)).join('');
 }
}

function save(){localStorage.setItem(LS_ITEMS,JSON.stringify(userItems));}

// --- Config ---
function applyCfg(){el('unitName').textContent=cfg.brand||BRAND_DEFAULT;}

// --- modo de visualização (claro/escuro) ---
function applyTheme(){
 const dark=cfg.theme==='dark';
 document.body.classList.toggle('dark',dark);
 const sun=el('iconSun'),moon=el('iconMoon');
 if(sun)sun.style.display=dark?'block':'none';
 if(moon)moon.style.display=dark?'none':'block';
}
function setTheme(t){cfg.theme=t;localStorage.setItem(LS_CFG,JSON.stringify(cfg));applyTheme();}
el('themeToggle').addEventListener('click',()=>setTheme(cfg.theme==='dark'?'light':'dark'));

// --- aba Buscar: busca semântica offline (BM25 + expansão pelo grafo) ---
const NEWS=__NEWS__;
const METRICS=__METRICS__;
const XV=__XV__, XN=__XN__;                 // cobertura cruzada: id vídeo->[url notícia], url notícia->[id vídeo]
const NEWSBYURL={};NEWS.forEach(n=>NEWSBYURL[n.url]=n);
const vById=id=>DATA.find(x=>x.id===id);
// resumo extrativo local (frases mais representativas do texto)
function extractSummary(txt,fallback){
 txt=String(txt||'');
 const words=(norm(txt).match(/[a-zà-ÿ]{4,}/g)||[]).filter(w=>!STOP.has(w));
 const freq={};words.forEach(w=>freq[w]=(freq[w]||0)+1);
 const top=Object.entries(freq).sort((a,b)=>b[1]-a[1]).slice(0,6).map(e=>e[0]);
 const sents=txt.split(/(?<=[.?!])\s+/).filter(s=>s.length>40&&s.length<320);
 const sc=s=>{const l=norm(s);let n=0;top.forEach((w,i)=>{if(l.includes(w))n+=(6-i);});return n;};
 const best=sents.map((s,i)=>({s,i,n:sc(s)})).sort((a,b)=>b.n-a.n).slice(0,3).sort((a,b)=>a.i-b.i).map(x=>x.s);
 return {resumo:best.join(' ')||fallback||(txt.slice(0,230).trim()+'…'), top};
}
// cobertura cruzada -> HTML
function relVideoHtml(id){
 const items=(XV[id]||[]).map(u=>NEWSBYURL[u]).filter(Boolean);
 if(!items.length)return '';
 return '<div class="xcov"><b>Cobertura relacionada:</b> '+items.map(n=>'<a href="'+n.url+'" target="_blank" rel="noopener">'+esc(n.titulo)+'</a>'+(n.data?' <span class="xd">('+esc(n.data)+')</span>':'')).join(' &nbsp;·&nbsp; ')+'</div>';
}
function relNewsHtml(url){
 const items=(XN[url]||[]).map(vById).filter(Boolean);
 let html='';
 if(items.length)
  html+='<div class="xcov"><b>Vídeos relacionados no acervo:</b> '+items.map(d=>'<a href="'+d.link+'" target="_blank" rel="noopener">'+esc(d.t)+'</a>'+(d.data?' <span class="xd">('+esc(d.data)+')</span>':'')).join(' &nbsp;·&nbsp; ')+'</div>';
 html+=relClipHtml(url);
 return html;
}
// clipping ligado DIRETAMENTE a esta notícia (a matéria repercutiu a publicação do portal)
let CLIPBYNEWS=null;
function relClipHtml(url){
 if(!CLIPBYNEWS){
  CLIPBYNEWS={};
  CLIPPING.forEach(c=>{ if(c.repercute&&c.repercute.url) (CLIPBYNEWS[c.repercute.url]=CLIPBYNEWS[c.repercute.url]||[]).push(c); });
 }
 const its=CLIPBYNEWS[url]||[];
 if(!its.length)return '';
 return '<div class="xcov"><b>Clipping relacionado:</b> '+its.map(c=>'<a href="'+c.url+'" target="_blank" rel="noopener">'+esc(c.titulo)+'</a> <span class="xd">('+esc(c.veiculo||'')+(c.data?', '+fmtBR(c.data):'')+')</span>').join(' &nbsp;·&nbsp; ')+'</div>';
}
// resumo expansível dentro de um card (delegado por data-attrs)
window.toggleResumo=(btn,tipo,ref)=>{
 const host=btn.closest('.cbody');let box=host.querySelector('.resumobox');
 if(box){box.remove();btn.textContent='＋ Resumo';return;}
 let txt='',fb='';
 if(tipo==='v'){const d=vById(ref);txt=d&&d.txt;fb=d&&d.resumo;}
 else{const n=NEWSBYURL[ref];txt=n&&n.txt;}
 if(!txt){return;}
 const r=extractSummary(txt,fb);
 box=document.createElement('div');box.className='resumobox';
 box.innerHTML='<div class="rlab">Resumo automático</div><div class="rtxt">'+esc(r.resumo)+'</div>'
  +'<div class="rtop">'+r.top.map(t=>'<span class="topico">'+esc(t)+'</span>').join('')+'</div>';
 host.appendChild(box);btn.textContent='− Resumo';
}
// tokenização simples: sem acento, palavras com 2+ caracteres
function bfold(s){return norm(s).replace(/[^a-z0-9à-ÿ ]/g,' ').replace(/\s+/g,' ').trim();}
let SIDX=null;
function semIndex(){
 if(SIDX)return SIDX;
 const docs=[];
 DATA.forEach(d=>{
  if(d.segs&&d.segs.length){
   for(let i=0;i<d.segs.length;i+=40){
    const seg=d.segs.slice(i,i+40);
    docs.push({k:'v',d,sec:seg[0][0],text:(i===0?d.t+' '+(d.tema||'')+' ':'')+seg.map(s=>s[1]).join(' ')});
   }
  }else docs.push({k:'v',d,sec:null,text:d.t+' '+(d.tema||'')+' '+(d.txt||d.resumo||'')});
 });
 NEWS.forEach(n=>{docs.push({k:'n',d:n,sec:null,text:n.titulo+' '+n.txt});});
 docs.forEach(doc=>{doc.f=bfold(doc.text);doc.ft=bfold((doc.k==='v'?doc.d.t:doc.d.titulo)||'');});
 SIDX={docs};
 return SIDX;
}
let semSrcCur='';
function semSrc(b){document.querySelectorAll('.sfsrc').forEach(x=>x.classList.remove('on'));b.classList.add('on');semSrcCur=b.dataset.src;semSearch();}
function landingB(){
 const chips=['criança e adolescente','violência doméstica','meio ambiente','saúde','educação','feminicídio'];
 return '<div class="chips">'+chips.map(c=>'<span class="chip" onclick="setSQ(\''+c+'\')">'+c+'</span>').join('')+'</div>';
}
window.setSQ=v=>{el('sq').value=v;el('sq').focus();semSearch();};
window.limparBusca=()=>{
 el('sq').value='';
 semSrcCur='';
 document.querySelectorAll('.sfsrc').forEach(x=>x.classList.toggle('on',x.dataset.src===''));
 limparPeriodo(true);
 if(el('fprogB')){el('fprogB').value='';pcount();}
 semSearch();el('sq').focus();
};
// --- filtro de período (dia / mês / ano) ---
const MESES=['janeiro','fevereiro','março','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro'];
function fillPeriodo(){
 const anos=new Set();
 DATA.forEach(d=>{const a=(d.data||'').slice(-4);if(a)anos.add(a);});
 NEWS.forEach(n=>{const a=(n.data||'').slice(-4);if(a)anos.add(a);});
 el('fanoB').innerHTML='<option value="">Ano: todos</option>'+[...anos].sort().reverse().map(a=>`<option value="${a}">${a}</option>`).join('');
 el('fmesB').innerHTML='<option value="">Mês: todos</option>'+MESES.map((m,i)=>`<option value="${String(i+1).padStart(2,'0')}">${m}</option>`).join('');
 el('fdia').innerHTML='<option value="">Dia: todos</option>'+Array.from({length:31},(_,i)=>String(i+1).padStart(2,'0')).map(d=>`<option value="${d}">${+d}</option>`).join('');
 fillProgramas();
}
// --- filtro por programa do canal ---
function fillProgramas(){
 if(!el('fprogB'))return;
 const c={};DATA.forEach(d=>{if(d.prog)c[d.prog]=(c[d.prog]||0)+1;});
 const arr=Object.entries(c).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]));
 el('fprogB').innerHTML='<option value="">Programa: todos</option>'
  +arr.map(([k,v])=>`<option value="${esc(k)}">${esc(k)} (${v})</option>`).join('');
}
function progOk(doc){
 const p=el('fprogB')?el('fprogB').value:'';
 if(!p)return true;
 return doc.k==='v'&&doc.d.prog===p;   // programa só existe em vídeo
}
function pcount(){
 const s=el('fprogB');if(!s)return;
 s.classList.toggle('has',!!s.value);
}
function periodoAtivo(){return {d:el('fdia').value,m:el('fmesB').value,a:el('fanoB').value,
 ini:el('dini').value,fim:el('dfim').value};}   // ini/fim no formato AAAA-MM-DD
function chaveData(dataStr){                     // DD/MM/AAAA -> AAAAMMDD (número)
 const s=(dataStr||'').split('/');
 return s.length===3?+(s[2]+s[1]+s[0]):0;
}
function dataOk(dataStr){
 const p=periodoAtivo();
 const k=chaveData(dataStr);
 // intervalo De/Até tem prioridade
 if(p.ini||p.fim){
  if(!k)return false;
  if(p.ini&&k<+p.ini.replace(/-/g,''))return false;
  if(p.fim&&k>+p.fim.replace(/-/g,''))return false;
  return true;
 }
 if(!p.d&&!p.m&&!p.a)return true;
 const s=(dataStr||'').split('/');
 if(s.length!==3)return false;
 if(p.d&&s[0]!==p.d)return false;
 if(p.m&&s[1]!==p.m)return false;
 if(p.a&&s[2]!==p.a)return false;
 return true;
}
function fmtBR(iso){const s=(iso||'').split('-');return s.length===3?s[2]+'/'+s[1]+'/'+s[0]:'';}
function periodoLabel(){
 const p=periodoAtivo();
 if(p.ini||p.fim){
  if(p.ini&&p.fim)return fmtBR(p.ini)+' a '+fmtBR(p.fim);
  if(p.ini)return 'a partir de '+fmtBR(p.ini);
  return 'até '+fmtBR(p.fim);
 }
 if(!p.d&&!p.m&&!p.a)return '';
 const partes=[];
 if(p.d)partes.push('dia '+(+p.d));
 if(p.m)partes.push(MESES[+p.m-1]);
 if(p.a)partes.push(p.a);
 return partes.join(' de ');
}
function dcount(){
 const p=periodoAtivo();
 const n=(p.ini||p.fim)?[p.ini,p.fim].filter(Boolean).length:[p.d,p.m,p.a].filter(Boolean).length;
 const b=el('sdbtn');b.classList.toggle('has',n>0);b.querySelector('.dct').textContent=n;
 // ao usar De/Até, desabilita os seletores soltos (e vice-versa) para não confundir
 const usandoRange=!!(p.ini||p.fim), usandoSel=!!(p.d||p.m||p.a);
 ['fdia','fmesB','fanoB'].forEach(id=>{el(id).disabled=usandoRange;el(id).style.opacity=usandoRange?.45:1;});
 ['dini','dfim'].forEach(id=>{el(id).disabled=usandoSel;el(id).style.opacity=usandoSel?.45:1;});
}
window.togglePeriodo=()=>{const d=el('dpanel');d.hidden=!d.hidden;};
window.limparPeriodo=(silent)=>{
 el('fdia').value='';el('fmesB').value='';el('fanoB').value='';
 el('dini').value='';el('dfim').value='';
 ['fdia','fmesB','fanoB','dini','dfim'].forEach(id=>{el(id).disabled=false;el(id).style.opacity=1;});
 dcount();if(!silent)semSearch();
};
// paginação: guarda o resultado completo e renderiza em blocos
const PAG=25;
let RES_ALL=[],RES_HL=[],RES_N=0,RES_LABEL='',RES_BASE=[];
function renderMais(refiltrar){
 const out=el('sres'),more=el('smore');
 if(refiltrar){
  RES_ALL=buscaMes?RES_BASE.filter(r=>chaveMes(r.doc)===buscaMes):RES_BASE.slice();
  RES_N=0;
 }
 const ate=Math.min(RES_N+PAG,RES_ALL.length);
 const novos=RES_ALL.slice(RES_N,ate).map(r=>cardHtml(r,RES_HL)).join('');
 if(RES_N===0)out.innerHTML=novos; else out.insertAdjacentHTML('beforeend',novos);
 RES_N=ate;
 const resta=RES_ALL.length-RES_N;
 more.innerHTML=resta>0
  ? '<button class="btn ghost" type="button" onclick="renderMais()">Mostrar mais '+Math.min(PAG,resta)+' (faltam '+resta+')</button>'
  : (RES_ALL.length>PAG?'<div class="hint">Todos os '+RES_ALL.length+' resultados foram exibidos.</div>':'');
 el('sstats').innerHTML='<b>'+RES_ALL.length+'</b> '+RES_LABEL+(buscaMes?' · '+buscaMes.split('-').reverse().join('/'):'');
 const icoDl='<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="margin-right:6px;vertical-align:-2px"><path d="M12 3v12M7 11l5 5 5-5M4 20h16"/></svg>';
 el('sdl').innerHTML=RES_ALL.length
  ? '<button class="btn btn-glass" type="button" onclick="baixarResumos()">'+icoDl+'Baixar resumos .txt ('+RES_ALL.length+')</button>'
   +' <button class="btn btn-glass" type="button" onclick="baixarIntegras()">'+icoDl+'Baixar textos completos .txt ('+RES_ALL.length+')</button>'
   +' <button class="btn btn-glass" type="button" onclick="boletimBusca()">Boletim em PDF</button>'
  : '';
 renderTLBusca();
}
let buscaMes="";
window.filtrarMesBusca=(k)=>{
 buscaMes=(buscaMes===k?"":k);
 RES_N=PAG; renderMais(true); renderTLBusca();
};
function chaveMes(doc){
 const d=(doc.d.data||'');
 const m=d.match(/(\d{2})\/(\d{2})\/(\d{4})/);
 if(m)return m[3]+'-'+m[2];
 const i=d.match(/(\d{4})-(\d{2})/); return i?i[1]+'-'+i[2]:'';
}
function renderTLBusca(){
 const box=el('stl'); if(!box)return;
 if(!RES_BASE.length){box.style.display='none';box.innerHTML='';return;}
 const m={}; RES_BASE.forEach(r=>{const k=chaveMes(r.doc); if(k)m[k]=(m[k]||0)+1;});
 const ks=Object.keys(m).sort();
 if(ks.length<2){box.style.display='none';return;}
 const todos=[]; let [y,mo]=ks[0].split('-').map(Number);
 const [fy,fm]=ks[ks.length-1].split('-').map(Number);
 while(y<fy||(y===fy&&mo<=fm)){todos.push(y+'-'+String(mo).padStart(2,'0'));mo++;if(mo>12){mo=1;y++;}}
 const mx=Math.max(...Object.values(m));
 box.style.display='';
 box.innerHTML=todos.map(k=>{
  const v=m[k]||0, h=v?Math.max(8,Math.round(v/mx*100)):2;
  const [yy,mm]=k.split('-');
  return `<div class="bar${buscaMes===k?' on':''}" style="height:${h}%" title="${mm}/${yy}: ${v} item(ns)" onclick="filtrarMesBusca('${k}')"></div>`;
 }).join('');
}
window.boletimBusca=()=>{
 if(!RES_ALL.length){alert('Faça uma pesquisa primeiro.');return;}
 const hoje=new Date().toLocaleDateString('pt-BR');
 const termo=(el('sq').value||'').trim();
 const grupos={'Vídeos do canal':[], 'Notícias do portal':[]};
 RES_ALL.forEach(r=>{
  const d=r.doc.d, isV=r.doc.k==='v';
  const txt=isV?(d.txt||d.resumo||''):(d.txt||'');
  grupos[isV?'Vídeos do canal':'Notícias do portal'].push({
   titulo:isV?d.t:d.titulo,
   meta:(d.data||'')+(isV&&d.prog?' · '+d.prog:'')+(isV&&d.dur?' · '+d.dur:'')+(d.area?' · '+d.area:''),
   resumo:extractSummary(txt,isV?d.resumo:'').resumo,
   link:isV?((()=>{const sx=secExato(d,RES_HL,r.doc.sec);return sx!=null?dlink(d,sx):d.link;})()):d.url});
 });
 const corpo=Object.keys(grupos).filter(k=>grupos[k].length).map(k=>
  `<h2>${esc(k)} <span class="qt">${grupos[k].length}</span></h2>`+
  grupos[k].map(it=>`<article><h3>${esc(it.titulo)}</h3>
    <div class="meta">${esc(it.meta)}</div><p>${esc(it.resumo||'')}</p>
    <div class="lnk">${esc(it.link||'')}</div></article>`).join('')).join('');
 const w=window.open('','_blank');
 w.document.write(`<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Acervo MP-AP — ${hoje}</title>
 <style>@page{margin:18mm 15mm}
  body{font:13px/1.55 -apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1a2733;margin:0}
  .cap{background:linear-gradient(135deg,#0070b0,#00588c 55%,#007030);color:#fff;padding:22px 24px;border-radius:14px;margin-bottom:18px;-webkit-print-color-adjust:exact;print-color-adjust:exact}
  .cap h1{margin:6px 0 4px;font-size:23px}
  .cap .k{font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;opacity:.88;font-weight:700}
  .cap .s{font-size:12.5px;opacity:.94}
  h2{font-size:15px;color:#0070b0;border-bottom:2px solid #e3edf5;padding-bottom:5px;margin:20px 0 10px}
  h2 .qt{font-size:11px;color:#5a6e82;font-weight:600}
  article{page-break-inside:avoid;margin-bottom:13px;padding-left:11px;border-left:3px solid #e3edf5}
  h3{font-size:13.5px;margin:0 0 3px}.meta{font-size:11px;color:#5a6e82;margin-bottom:4px}
  p{margin:0 0 4px;text-align:justify}.lnk{font-size:10px;color:#7a8b9c;word-break:break-all}
 </style></head><body>
 <div class="cap"><div class="k">Assessoria de Comunicação · Ministério Público do Amapá</div>
  <h1>Acervo da Comunicação</h1>
  <div class="s">${RES_ALL.length} item(ns)${termo?' · pesquisa: “'+esc(termo)+'”':''} · gerado em ${hoje}</div></div>
 ${corpo}</body></html>`);
 w.document.close(); w.focus(); setTimeout(()=>w.print(),400);
};
window.renderMais=renderMais;
// --- baixar os resumos de todos os resultados da pesquisa (arquivo .txt) ---
window.baixarResumos=()=>{
 if(!RES_ALL.length)return;
 const btn=el('sdl').querySelector('button');
 const orig=btn?btn.innerHTML:'';
 if(btn){btn.disabled=true;btn.textContent='Gerando…';}
 setTimeout(()=>{
  const hoje=new Date().toLocaleDateString('pt-BR');
  const termo=el('sq').value.trim(), per=periodoLabel();
  const L=[];
  L.push('MEMÓRIA DA COMUNICAÇÃO — MP-AP');
  L.push('Assessoria de Comunicação do Ministério Público do Amapá');
  L.push('');
  L.push('RESUMOS DOS RESULTADOS DA PESQUISA');
  if(termo)L.push('Termo pesquisado: '+termo);
  if(per)L.push('Período: '+per);
  if(semSrcCur)L.push('Filtro de fonte: '+(semSrcCur==='v'?'somente vídeos':'somente notícias'));
  L.push('Total de itens: '+RES_ALL.length);
  L.push('Gerado em: '+hoje);
  L.push('='.repeat(78));
  L.push('');
  RES_ALL.forEach((r,i)=>{
   const d=r.doc.d,isV=r.doc.k==='v';
   const titulo=isV?d.t:d.titulo;
   const _sx=isV?secExato(d,RES_HL,r.doc.sec):null;
   const link=isV?(_sx!=null?dlink(d,_sx):d.link):d.url;
   const txt=isV?(d.txt||d.resumo||''):(d.txt||'');
   const rs=extractSummary(txt,isV?d.resumo:'');
   L.push((i+1)+'. '+titulo);
   L.push('   Tipo: '+(isV?'Vídeo (YouTube)':'Notícia (portal mpap.mp.br)')+'   |   Data: '+(d.data||'—')
        +(isV&&d.prog?'   |   Programa: '+d.prog:'')+(isV&&d.dur?'   |   Duração: '+d.dur:'')
        +(d.area?'   |   Área: '+d.area:''));
   L.push('   Link: '+link+(isV&&_sx!=null?'   (trecho aos '+mmss(_sx)+')':''));
   L.push('');
   L.push('   RESUMO: '+(rs.resumo||'(sem texto disponível para resumir)'));
   if(rs.top&&rs.top.length)L.push('   Tópicos: '+rs.top.join(', '));
   L.push('');
   L.push('-'.repeat(78));
   L.push('');
  });
  const blob=new Blob([L.join('\n')],{type:'text/plain;charset=utf-8'});
  const a=document.createElement('a');
  const slug=(termo||per||'acervo').replace(/[^\wà-ÿ]+/gi,'-').slice(0,40);
  a.href=URL.createObjectURL(blob);
  a.download='resumos_'+slug+'_'+hoje.replace(/\//g,'-')+'.txt';
  document.body.appendChild(a);a.click();document.body.removeChild(a);
  setTimeout(()=>URL.revokeObjectURL(a.href),4000);
  if(btn){btn.disabled=false;btn.innerHTML=orig;}
 },30);
};
// --- baixar os TEXTOS COMPLETOS (transcrição do vídeo / notícia na íntegra) ---
window.baixarIntegras=()=>{
 if(!RES_ALL.length)return;
 const btns=el('sdl').querySelectorAll('button');
 const btn=btns[1], orig=btn?btn.innerHTML:'';
 if(btn){btn.disabled=true;btn.textContent='Gerando…';}
 setTimeout(()=>{
  const hoje=new Date().toLocaleDateString('pt-BR');
  const termo=el('sq').value.trim(), per=periodoLabel();
  const L=[];
  L.push('MEMÓRIA DA COMUNICAÇÃO — MP-AP');
  L.push('Assessoria de Comunicação do Ministério Público do Amapá');
  L.push('');
  L.push('TEXTOS COMPLETOS DOS RESULTADOS DA PESQUISA');
  L.push('(transcrição integral dos vídeos e texto integral das notícias)');
  if(termo)L.push('Termo pesquisado: '+termo);
  if(per)L.push('Período: '+per);
  if(semSrcCur)L.push('Filtro de fonte: '+(semSrcCur==='v'?'somente vídeos':'somente notícias'));
  L.push('Total de itens: '+RES_ALL.length);
  L.push('Gerado em: '+hoje);
  L.push('='.repeat(78));
  L.push('');
  let semTexto=0;
  RES_ALL.forEach((r,i)=>{
   const d=r.doc.d,isV=r.doc.k==='v';
   const titulo=isV?d.t:d.titulo;
   const link=isV?d.link:d.url;
   L.push('#'+(i+1)+' — '+titulo);
   L.push('Tipo: '+(isV?'Vídeo (YouTube)':'Notícia (portal mpap.mp.br)')+'   |   Data: '+(d.data||'—')
        +(isV&&d.prog?'   |   Programa: '+d.prog:'')+(isV&&d.dur?'   |   Duração: '+d.dur:'')
        +(d.area?'   |   Área: '+d.area:''));
   L.push('Link: '+link);
   L.push('');
   if(isV&&d.segs&&d.segs.length){
    // transcrição com marcação de tempo, para localizar a fala no vídeo
    L.push('TRANSCRIÇÃO (com tempo):');
    d.segs.forEach(s=>{L.push('['+mmss(s[0])+'] '+s[1]);});
   }else if(isV&&d.txt){
    L.push('TRANSCRIÇÃO:');L.push(d.txt);
   }else if(!isV&&d.txt){
    L.push('TEXTO INTEGRAL:');L.push(d.txt);
   }else{
    L.push('(texto não disponível — vídeo sem legenda no YouTube)');semTexto++;
   }
   L.push('');
   L.push('='.repeat(78));
   L.push('');
  });
  if(semTexto)L.splice(9,0,'Observação: '+semTexto+' item(ns) sem texto disponível.');
  const blob=new Blob([L.join('\n')],{type:'text/plain;charset=utf-8'});
  const a=document.createElement('a');
  const slug=(termo||per||'acervo').replace(/[^\wà-ÿ]+/gi,'-').slice(0,40);
  a.href=URL.createObjectURL(blob);
  a.download='textos_completos_'+slug+'_'+hoje.replace(/\//g,'-')+'.txt';
  document.body.appendChild(a);a.click();document.body.removeChild(a);
  setTimeout(()=>URL.revokeObjectURL(a.href),6000);
  if(btn){btn.disabled=false;btn.innerHTML=orig;}
 },30);
};
function semSearch(){
 const qRaw=el('sq').value.trim();
 const out=el('sres'),st=el('sstats'),more=el('smore');
 dcount();
 const temPeriodo=!!periodoLabel();
 pcount();
 const progSel=el('fprogB')?el('fprogB').value:'';
 RES_ALL=[];RES_BASE=[];buscaMes='';RES_HL=[];RES_N=0;more.innerHTML='';el('sdl').innerHTML='';if(el('stl'))el('stl').style.display='none';
 el('bwrap2').classList.remove('center');el('bhero2').style.display='none';
 const idx=semIndex();
 const qf=bfold(qRaw);
 const words=[...new Set(qf.split(' ').filter(w=>w.length>1))];
 // só período, sem termo: lista tudo do período (mais recente primeiro)
 if(!words.length){
  const vist=new Set(),itens=[];
  idx.docs.forEach(doc=>{
   if(semSrcCur&&doc.k!==semSrcCur)return;
   if(!progOk(doc))return;
   const gk=doc.k==='v'?'v:'+doc.d.id:'n:'+doc.d.url;
   if(vist.has(gk))return;
   if(!dataOk(doc.d.data))return;
   vist.add(gk);itens.push({sc:0,doc});
  });
  itens.sort((a,b)=>key(b.doc.d)-key(a.doc.d));
  if(!itens.length){st.innerHTML='<b>0</b> item(ns)';out.innerHTML='<div class="sec empty">Nada encontrado com esses filtros.</div>';return;}
  RES_ALL=itens;RES_BASE=itens.slice();buscaMes='';RES_HL=[];RES_LABEL='item(ns)'+(temPeriodo?' em '+esc(periodoLabel()):'')+(progSel?' · '+esc(progSel):'');
  renderMais();
  return;
 }
 // busca simples: documento precisa conter TODAS as palavras; pontua ocorrências,
 // com bônus para casar no título e para a frase exata.
 const best={};
 idx.docs.forEach(doc=>{
  if(semSrcCur&&doc.k!==semSrcCur)return;
  if(!progOk(doc))return;
  if(!dataOk(doc.d.data))return;
  if(!words.every(w=>doc.f.includes(w)))return;
  let sc=0;words.forEach(w=>{sc+=doc.f.split(w).length-1;if(doc.ft.includes(w))sc+=8;});
  if(words.length>1&&doc.f.includes(qf))sc+=25;
  const gk=doc.k==='v'?'v:'+doc.d.id:'n:'+doc.d.url;
  if(!best[gk]||sc>best[gk].sc)best[gk]={sc,doc};
 });
 // ordena do mais recente para o mais antigo (empate: maior relevância primeiro)
 const rows=Object.values(best).sort((a,b)=>(key(b.doc.d)-key(a.doc.d))||(b.sc-a.sc));
 if(!rows.length){st.innerHTML='<b>0</b> resultado(s)';out.innerHTML='<div class="sec empty">Nada encontrado'+(temPeriodo?' nesse período':'')+'. Tente outras palavras ou limpe os filtros.</div>';return;}
 RES_ALL=rows;RES_BASE=rows.slice();buscaMes='';RES_HL=words.slice().sort((a,b)=>b.length-a.length);
 RES_LABEL='resultado(s)'+(temPeriodo?' em '+esc(periodoLabel()):'')+(progSel?' · '+esc(progSel):'');
 renderMais();
}
// monta o card de um resultado (hl = termos a destacar; vazio quando é só filtro de período)
// tempo exato da fala: procura a legenda que contém o termo e recua 10s de contexto
const RECUO=10;
function secExato(d,hl,fallback){
 if(!d.segs||!d.segs.length||!hl||!hl.length)return fallback;
 // 1) legenda que contenha a palavra inteira; 2) qualquer ocorrência
 let achou=null;
 for(const modo of [0,1]){
  for(const seg of d.segs){
   const t=bfold(seg[1]);
   for(const w of hl){
    const ok = modo===0
      ? new RegExp('(^|[^a-z0-9à-ÿ])'+w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).test(t)
      : t.includes(w);
    if(ok){achou=seg[0];break;}
   }
   if(achou!=null)break;
  }
  if(achou!=null)break;
 }
 if(achou==null)return fallback;
 return Math.max(0,Math.round(achou-RECUO));
}
function cardHtml(r,hl){
 const d=r.doc.d,isV=r.doc.k==='v';
 let pos=-1;for(const w of (hl||[])){const p2=r.doc.f.indexOf(w);if(p2>=0&&(pos<0||p2<pos))pos=p2;}
 let snip=esc(r.doc.text.slice(Math.max(0,pos-60),Math.max(0,pos-60)+240).trim());
 if(hl&&hl.length){try{snip=snip.replace(new RegExp('(^|[^a-zà-üA-ZÀ-Ü])('+hl.join('|')+')([a-zà-üçãõéêíóôúâá]*)','gi'),'$1<mark>$2$3</mark>');}catch(_){}}
 if(isV){
  const secOk=secExato(d,hl,r.doc.sec);
  const lk=secOk!=null?dlink(d,secOk):d.link;
  const min=secOk!=null?'<span class="go">▶ '+mmss(secOk)+'</span>':'';
  const abtn=`<div class="cbtns"><button class="abtn" onclick="autoResumo('${d.id}',this)">Resumo</button></div>`;
  return `<div class="card"><div class="crow">${thumb(d)}<div class="cbody"><h3><a href="${lk}" target="_blank" rel="noopener">${esc(d.t)}</a></h3>
   <div class="meta"><span class="stype v">Vídeo</span><span class="badge">${esc(d.prog||'')}</span><span>${esc(d.data||'')}</span><span>${esc(d.dur||'')}</span>${d.segs?'<span class="badge g">tempo exato</span>':(d.txt?'<span class="badge g">transcrição</span>':'')}</div>
   <div class="snip" onclick="window.open('${lk}','_blank')">${snip}${min}</div>${abtn}${relVideoHtml(d.id)}</div></div></div>`;
 }
 return `<div class="card"><div class="cbody"><h3><a href="${d.url}" target="_blank" rel="noopener">${esc(d.titulo)}</a></h3>
  <div class="meta"><span class="stype n">Notícia</span><span>${esc(d.data||'')}</span><span>portal mpap.mp.br</span></div>
  <div class="snip" onclick="window.open('${d.url}','_blank')">${snip}<span class="go">abrir notícia ↗</span></div>
  <div class="cbtns"><button class="abtn" onclick="toggleResumo(this,'n','${d.url.replace(/'/g,"\\'")}')">Resumo</button></div>${relNewsHtml(d.url)}</div></div>`;
}

window.printOut=btn=>{
 const cx=btn.closest('.man')||btn.closest('.fres');
 const f=cx&&cx.classList.contains('man')?cx:(cx?cx.querySelector('.fout'):null);
 if(!f){alert('Nada para imprimir nesta seção.');return;}
 const titulo=(btn.closest('details')||btn.closest('.sec'))?.querySelector('summary, h2, .s')?.textContent||'Manual do usuário';
 const hoje=new Date().toLocaleDateString('pt-BR');
 const w=window.open('','_blank');
 w.document.write('<html><head><title>'+esc(titulo)+' — Acervo da Comunicação</title><style>'
  +'body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;font-size:13px;line-height:1.65;color:#1c2733;max-width:800px;margin:28px auto;padding:0 20px}'
  +'.cab{border-bottom:2px solid #0b3d66;padding-bottom:10px;margin-bottom:18px}'
  +'.cab .t1{font-size:17px;font-weight:700;color:#0b3d66}'
  +'.cab .t2{font-size:11px;color:#5b6774;margin-top:2px}'
  +'.mh{font-weight:700;font-size:15px;margin:16px 0 6px;color:#0b3d66}'
  +'p{margin:0 0 9px}ul,ol{margin:0 0 10px;padding-left:22px}li{margin:3px 0}'
  +'hr{border:none;border-top:1px dashed #bbb;margin:12px 0}a{color:#0b3d66}b{color:#0b3d66}'
  +'.man-hero{background:#0b3d66;color:#fff;padding:16px 18px;border-radius:10px;margin-bottom:14px;-webkit-print-color-adjust:exact;print-color-adjust:exact}'
  +'.man-hero h2{margin:4px 0 6px;font-size:19px;color:#fff}.man-hero p{opacity:.95;margin:0}'
  +'.man-kicker{font-size:9px;letter-spacing:.12em;text-transform:uppercase;font-weight:700;opacity:.85}'
  +'.man-nums{display:flex;flex-wrap:wrap;gap:16px;margin-top:10px}'
  +'.man-nums div{display:flex;flex-direction:column}.man-nums b{font-size:15px}'
  +'.man-nums span{font-size:9px;text-transform:uppercase;letter-spacing:.06em;opacity:.85}'
  +'.man-grid{display:flex;gap:10px;margin-bottom:12px}'
  +'.man-card{flex:1;border:1px solid #cfdae4;border-radius:8px;padding:9px 11px;page-break-inside:avoid}'
  +'.man-card h3{margin:0 0 4px;font-size:12.5px;color:#0b3d66}.man-card p{font-size:11px;margin:0}'
  +'.man-ic{display:none}'
  +'.man-sec{border:1px solid #dde5ec;border-radius:8px;padding:11px 13px;margin-bottom:11px;page-break-inside:avoid}'
  +'.man-sec h3{margin:0 0 6px;font-size:13.5px;color:#0b3d66}'
  +'.man-n{display:inline-block;width:17px;height:17px;line-height:17px;text-align:center;border-radius:50%;background:#0b3d66;color:#fff;font-size:10px;margin-right:6px;-webkit-print-color-adjust:exact;print-color-adjust:exact}'
  +'.man-tip{background:#fdf4d8;border-left:3px solid #d8a800;padding:7px 10px;border-radius:6px;font-size:11.5px;-webkit-print-color-adjust:exact;print-color-adjust:exact}'
  +'.man-why{display:flex;flex-wrap:wrap;gap:10px}.man-why div{flex:1 1 45%}'
  +'.man-why b{display:block;color:#00703c;font-size:12px}.man-why span{font-size:11px}'
  +'.man-list{font-size:12px}.man-foot{font-size:11px;color:#4a5967}'
  +'.fbtns,.btn{display:none !important}'
  +'</style></head><body>'
  +'<div class="cab"><div class="t1">'+esc(titulo)+'</div>'
  +'<div class="t2">Repositório @CanalMPAP · Assessoria de Comunicação do Ministério Público do Amapá · '+hoje+'</div></div>'
  +f.innerHTML+'</body></html>');
 w.document.close();w.focus();
 setTimeout(()=>w.print(),300);
};
// tabs
document.querySelectorAll('.tab[data-t]').forEach(t=>t.addEventListener('click',()=>{
 const tk=t.dataset.t;
 document.querySelectorAll('.tab[data-t]').forEach(x=>x.classList.remove('active'));t.classList.add('active');
 document.querySelectorAll('.panel').forEach(p=>p.classList.remove('on'));
 el('p-'+tk).classList.add('on');
 if(tk==='relatorios')renderReports();
 if(tk==='analytics')renderAnalytics();
 if(tk==='clipping')renderClipping();
}));

// --- aba Clipping (G1) ---
let clipInit=false;
function fmtBR(iso){if(!iso)return'';const p=iso.split('-');return p.length===3?`${p[2]}/${p[1]}/${p[0]}`:iso;}
const LS_FAV="ascom_clip_fav";
let clipFav=new Set(JSON.parse(localStorage.getItem(LS_FAV)||"[]"));
function salvarFav(){localStorage.setItem(LS_FAV,JSON.stringify([...clipFav]));}
window.toggleFav=(btn,url)=>{
 if(clipFav.has(url)){clipFav.delete(url);btn.classList.remove('on');btn.title='Marcar como favorito';}
 else{clipFav.add(url);btn.classList.add('on');btn.title='Remover dos favoritos';}
 salvarFav(); if(el('clipfav').checked)renderClipping();
};
let clipMes="";           // filtro vindo da linha do tempo (AAAA-MM)
function renderTimeline(its){
 const box=el('cliptl'); if(!box)return;
 const m={}; its.forEach(c=>{const k=(c.data||'').slice(0,7); if(k)m[k]=(m[k]||0)+1;});
 const ks=Object.keys(m).sort();
 if(!ks.length){box.innerHTML='';return;}
 const ini=ks[0], fim=ks[ks.length-1];
 const todos=[]; let [y,mo]=ini.split('-').map(Number); const [fy,fm]=fim.split('-').map(Number);
 while(y<fy||(y===fy&&mo<=fm)){todos.push(y+'-'+String(mo).padStart(2,'0'));mo++;if(mo>12){mo=1;y++;}}
 const mx=Math.max(...Object.values(m));
 box.innerHTML=todos.map(k=>{
  const v=m[k]||0, h=v?Math.max(8,Math.round(v/mx*100)):2;
  const [yy,mm]=k.split('-');
  return `<div class="bar${clipMes===k?' on':''}" style="height:${h}%" title="${mm}/${yy}: ${v} matéria(s)" onclick="filtrarMes('${k}')"></div>`;
 }).join('');
}
window.filtrarMes=(k)=>{clipMes=(clipMes===k?"":k);renderClipping();};
function boletimPDF(){
 const its=window.__clipVis||[]; if(!its.length){alert('Nenhuma notícia no filtro atual.');return;}
 const hoje=new Date().toLocaleDateString('pt-BR');
 const porFonte={}; its.forEach(c=>{const f=c.veiculo||'G1';(porFonte[f]=porFonte[f]||[]).push(c);});
 const corpo=Object.keys(porFonte).sort().map(f=>
  `<h2>${esc(f)} <span class="qt">${porFonte[f].length}</span></h2>`+
  porFonte[f].map(c=>`<article>
     <h3>${esc(c.titulo)}</h3>
     <div class="meta">${fmtBR(c.data)}${c.area?' · '+esc(c.area):''}</div>
     <p>${esc(extractSummary(c.texto||'',c.resumo||'').resumo)}</p>
     <div class="lnk">${esc(c.url)}</div>
    </article>`).join('')).join('');
 const w=window.open('','_blank');
 w.document.write(`<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Clipping MP-AP — ${hoje}</title>
 <style>
  @page{margin:18mm 15mm}
  body{font:13px/1.55 -apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1a2733;margin:0}
  .cap{background:linear-gradient(135deg,#0070b0,#00588c 55%,#007030);color:#fff;padding:22px 24px;border-radius:14px;margin-bottom:18px;-webkit-print-color-adjust:exact;print-color-adjust:exact}
  .cap h1{margin:6px 0 4px;font-size:23px}
  .cap .k{font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;opacity:.88;font-weight:700}
  .cap .s{font-size:12.5px;opacity:.94}
  h2{font-size:15px;color:#0070b0;border-bottom:2px solid #e3edf5;padding-bottom:5px;margin:20px 0 10px}
  h2 .qt{font-size:11px;color:#5a6e82;font-weight:600}
  article{page-break-inside:avoid;margin-bottom:13px;padding-left:11px;border-left:3px solid #e3edf5}
  h3{font-size:13.5px;margin:0 0 3px}
  .meta{font-size:11px;color:#5a6e82;margin-bottom:4px}
  p{margin:0 0 4px;text-align:justify}
  .lnk{font-size:10px;color:#7a8b9c;word-break:break-all}
 </style></head><body>
 <div class="cap"><div class="k">Assessoria de Comunicação · Ministério Público do Amapá</div>
  <h1>Clipping da imprensa</h1>
  <div class="s">${its.length} matéria(s) · gerado em ${hoje}</div></div>
 ${corpo}</body></html>`);
 w.document.close(); w.focus(); setTimeout(()=>w.print(),400);
}
function indiceCitacoes(){
 const its=window.__clipVis||[];
 const cont={}, vei={};
 its.forEach(c=>(c.membros||[]).forEach(m=>{
  cont[m]=(cont[m]||0)+1;
  (vei[m]=vei[m]||{})[c.veiculo||'G1']=((vei[m]||{})[c.veiculo||'G1']||0)+1;
 }));
 const arr=Object.entries(cont).sort((a,b)=>b[1]-a[1]);
 if(!arr.length){alert('Nenhuma citação de membro nas matérias do filtro atual.');return;}
 const hoje=new Date().toLocaleDateString('pt-BR');
 const w=window.open('','_blank');
 w.document.write(`<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Citações — Clipping MP-AP</title>
 <style>@page{margin:18mm 15mm}body{font:13px/1.5 -apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1a2733}
 h1{font-size:20px;color:#0070b0;margin:0 0 3px}.s{color:#5a6e82;font-size:12px;margin-bottom:16px}
 table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid #e3edf5;font-size:12.5px}
 th{background:#f2f7fb;color:#0a4a72}td.n{text-align:right;font-weight:700;width:60px}
 td.v{color:#5a6e82;font-size:11.5px}</style></head><body>
 <h1>Quem foi citado na imprensa</h1>
 <div class="s">${arr.length} membro(s) em ${its.length} matéria(s) do filtro atual · ${hoje}</div>
 <table><tr><th>Membro</th><th class="n">Matérias</th><th>Veículos</th></tr>
 ${arr.map(([m,n])=>`<tr><td>${esc(m)}</td><td class="n">${n}</td><td class="v">${esc(Object.entries(vei[m]||{}).sort((a,b)=>b[1]-a[1]).map(x=>x[0]+' ('+x[1]+')').join(', '))}</td></tr>`).join('')}
 </table></body></html>`);
 w.document.close(); w.focus();
}
window.__clipVis=[];
window.resumoClip=(btn,url)=>{
 const c=CLIPPING.find(x=>x.url===url); if(!c)return;
 const box=btn.closest('.card').querySelector('.clipres');
 if(box){box.remove();btn.textContent='Resumo';return;}
 const rs=extractSummary(c.texto||'',c.resumo||'');
 const d=document.createElement('div');
 d.className='clipres';
 d.style.cssText='margin-top:8px;padding:11px 14px;border-radius:13px;font-size:13px;line-height:1.5;border:1px solid rgba(150,208,245,.45);background:linear-gradient(140deg,rgba(228,245,255,.62),rgba(255,255,255,.55));box-shadow:0 1px 0 rgba(255,255,255,.8) inset,0 3px 12px rgba(0,90,150,.1)';
 d.innerHTML='<div style="font-weight:700;color:var(--blue-d);margin-bottom:4px">Resumo automático</div>'
  +esc(rs.resumo)
  +(rs.top&&rs.top.length?'<div class="tag" style="margin-top:6px">Tópicos: '+esc(rs.top.join(', '))+'</div>':'')
  +(((c.texto||'').length>=3900)?'<div class="tag" style="margin-top:4px">Texto truncado no acervo; matéria completa no link acima.</div>':'');
 btn.closest('.card').appendChild(d); btn.textContent='Ocultar resumo';
};
function baixarClip(modo){
 const its=window.__clipVis||[];
 if(!its.length){alert('Nenhuma notícia no filtro atual.');return;}
 const hoje=new Date().toLocaleDateString('pt-BR');
 const L=[modo==='res'?'RESUMOS — CLIPPING (imprensa) · MP-AP':'TEXTOS COMPLETOS — CLIPPING (imprensa) · MP-AP',
          'Gerado em '+hoje+' · '+its.length+' notícia(s)','','='.repeat(78),''];
 its.forEach((c,i)=>{
  L.push((i+1)+'. '+c.titulo);
  L.push('   Fonte: '+(c.veiculo||'G1')+'   |   Data: '+fmtBR(c.data)+(c.area?'   |   Área: '+c.area:''));
  L.push('   Link: '+c.url);
  L.push('');
  if(modo==='res'){
   const rs=extractSummary(c.texto||'',c.resumo||'');
   L.push('   RESUMO: '+(rs.resumo||'(sem texto disponível)'));
   if(rs.top&&rs.top.length)L.push('   Tópicos: '+rs.top.join(', '));
  }else{
   L.push(c.texto||c.resumo||'(texto não disponível)');
  }
  L.push('');L.push('-'.repeat(78));L.push('');
 });
 const blob=new Blob([L.join('\n')],{type:'text/plain;charset=utf-8'});
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);
 a.download=(modo==='res'?'clipping_resumos_':'clipping_textos_')+hoje.replace(/\//g,'-')+'.txt';
 document.body.appendChild(a);a.click();document.body.removeChild(a);
 setTimeout(()=>URL.revokeObjectURL(a.href),4000);
}
const G1LOGO='data:image/svg+xml;utf8,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" rx="14" fill="#fff"/><text x="50" y="72" font-family="Helvetica,Arial,sans-serif" font-size="62" font-weight="bold" fill="#c4170c" text-anchor="middle">g1</text></svg>');
const trechoClip=(c,q)=>{
 if(!q)return '';
 const tx=c.texto||''; const i=norm(tx).indexOf(q);
 if(i<0)return '';
 if(norm(c.titulo+' '+(c.resumo||'')).includes(q))return '';
 const a=Math.max(0,i-90), b=Math.min(tx.length,i+q.length+140);
 const pre=a>0?'…':'', pos=b<tx.length?'…':'';
 const seg=esc(tx.slice(a,b));
 const re=new RegExp('('+q.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+')','ig');
 return `<div class="tag" style="margin-top:5px;font-style:italic">${pre}${seg.replace(re,'<mark>$1</mark>')}${pos}</div>`;
};
const logoOf=c=>{try{const h=new URL(c.url).hostname;if(/globo\.com$/.test(h))return G1LOGO;if(/agazetadoamapa\.com/.test(h))return GZLOGO;return 'https://www.google.com/s2/favicons?sz=128&domain='+h;}catch(e){return G1LOGO;}};
function renderClipping(){
 const sel=el('clipano');
 if(!clipInit){
  clipInit=true;
  const anos=[...new Set(CLIPPING.map(c=>(c.data||'').slice(0,4)).filter(Boolean))].sort().reverse();
  sel.innerHTML='<option value="">Todos os anos</option>'+anos.map(a=>`<option>${a}</option>`).join('');
  const fontes=[...new Set(CLIPPING.map(c=>c.veiculo||'G1'))].sort();
  el('clipfonte').innerHTML='<option value="">Todas as fontes</option>'+fontes.map(f=>`<option>${esc(f)}</option>`).join('');
  const fnt={};CLIPPING.forEach(c=>{const f=c.veiculo||'G1';fnt[f]=(fnt[f]||0)+1;});
  const lista=Object.entries(fnt).sort((a,b)=>b[1]-a[1]).map(x=>x[0]);
  if(el('clipsub'))el('clipsub').textContent='Fontes: '+(lista.length>1?lista.slice(0,-1).join(', ')+' e '+lista[lista.length-1]:lista[0]||'—')
   +' · termos: "Ministério Público do Amapá", "Ministério Público do Estado do Amapá", "MP-AP", "MPAP", "MP do AP" e "MP do Amapá"';
  const areasC=[...new Set(CLIPPING.map(c=>c.area).filter(Boolean))].sort();
  el('cliparea').innerHTML='<option value="">Todas as áreas (CNMP)</option>'+areasC.map(a=>`<option>${esc(a)}</option>`).join('');
  el('cliparea').addEventListener('change',renderClipping);
  el('clipDlRes').addEventListener('click',()=>baixarClip('res'));
  el('clipDlTxt').addEventListener('click',()=>baixarClip('txt'));
  el('clipBoletim').addEventListener('click',boletimPDF);
  el('clipCitacoes').addEventListener('click',indiceCitacoes);
  el('clipfav').addEventListener('change',renderClipping);
  const mcount={};CLIPPING.forEach(c=>(c.membros||[]).forEach(m=>mcount[m]=(mcount[m]||0)+1));
  const mArr=Object.entries(mcount).sort((a,b)=>b[1]-a[1]);
  el('clipmembro').innerHTML='<option value="">Todos os membros</option>'+mArr.map(([m,n])=>`<option value="${esc(m)}">${esc(m)} (${n})</option>`).join('');
  el('clipmembro').addEventListener('change',renderClipping);
  el('clipLimpar').addEventListener('click',()=>{
   ['clipq','clipfonte','clipano','cliparea','clipmembro','clipini','clipfim'].forEach(i=>el(i).value='');
   el('clipfav').checked=false; clipMes=''; renderClipping();
  });
  el('clipq').addEventListener('input',renderClipping);
  sel.addEventListener('change',renderClipping);
  el('clipfonte').addEventListener('change',renderClipping);
  el('clipini').addEventListener('change',renderClipping);
  el('clipfim').addEventListener('change',renderClipping);
 }
 const q=norm(el('clipq').value.trim()), ano=sel.value, fonte=el('clipfonte').value;
 const ini=el('clipini').value, fim=el('clipfim').value, areaC=el('cliparea').value;
 const memb=el('clipmembro').value, soFav=el('clipfav').checked;
 const its=CLIPPING.filter(c=>{
  if(ano && (c.data||'').slice(0,4)!==ano)return false;
  if(clipMes && (c.data||'').slice(0,7)!==clipMes)return false;
  if(memb && !(c.membros||[]).includes(memb))return false;
  if(soFav && !clipFav.has(c.url))return false;
  if(ini && (c.data||'')<ini)return false;
  if(fim && (c.data||'')>fim)return false;
  if(areaC && c.area!==areaC)return false;
  if(fonte && (c.veiculo||'G1')!==fonte)return false;
  if(q && !norm(c.titulo+' '+(c.resumo||'')+' '+(c.texto||'')).includes(q))return false;
  return true;
 });
 window.__clipVis=its; window.__clipQ=q;
 renderTimeline(clipMes?CLIPPING.filter(c=>{
   if(ano && (c.data||'').slice(0,4)!==ano)return false;
    if(memb && !(c.membros||[]).includes(memb))return false;
   if(soFav && !clipFav.has(c.url))return false;
   if(fonte && (c.veiculo||'G1')!==fonte)return false;
   if(areaC && c.area!==areaC)return false;
   if(q && !norm(c.titulo+' '+(c.resumo||'')+' '+(c.texto||'')).includes(q))return false;
   return true;}):its);
 const per=(ini||fim)?` · período ${ini?fmtBR(ini):'…'} a ${fim?fmtBR(fim):'…'}`:'';
 el('clipinfo').textContent=`${its.length} notícia(s)${fonte?' · '+fonte:''}${areaC?' · '+areaC:''}${ano?' em '+ano:''}${clipMes?' · '+clipMes.split('-').reverse().join('/'):''}${memb?' · '+memb:''}${soFav?' · favoritos':''}${per}${q?' com "'+el('clipq').value.trim()+'"':''}`;
 CLIP_N=Math.min(CLIP_PAG,its.length);
 renderClipLista(its.slice(0,CLIP_N),q);
 renderClipMais(its,q);
}
const CLIP_PAG=25; let CLIP_N=0;
function renderClipMais(its,q){
 const resta=its.length-CLIP_N;
 el('clipmais').innerHTML=resta>0
  ? `<button class="btn btn-glass" onclick="clipMais()">Mostrar mais ${Math.min(CLIP_PAG,resta)} (faltam ${resta})</button>`
  : (its.length>CLIP_PAG?`<div class="tag">Todas as ${its.length} matérias foram exibidas.</div>`:'');
}
window.clipMais=()=>{
 const its=window.__clipVis||[];
 const ate=Math.min(CLIP_N+CLIP_PAG,its.length);
 el('cliplist').insertAdjacentHTML('beforeend',cardsClip(its.slice(CLIP_N,ate),window.__clipQ||''));
 CLIP_N=ate; renderClipMais(its,window.__clipQ||'');
};
function renderClipLista(its,q){ el('cliplist').innerHTML=cardsClip(its,q)||'<div class="tag">Nenhuma notícia encontrada.</div>'; }
function cardsClip(its,q){
 return its.map(c=>{
  const logo=logoOf(c);
  const fb=`this.onerror=null;this.src='${logo}';this.style.objectFit='contain';this.style.padding='14px';this.style.background='rgba(0,0,0,.04)'`;
  const thumbOk=c.thumb && !/glbimg\.com/.test(c.thumb);
  const img=thumbOk
   ?`<img src="${esc(c.thumb)}" alt="" onerror="${fb}" style="width:92px;height:62px;object-fit:cover;border-radius:8px;flex:none" loading="lazy">`
   :(logo?`<img src="${logo}" alt="" style="width:92px;height:62px;object-fit:contain;padding:14px;background:rgba(0,0,0,.04);border-radius:8px;flex:none;box-sizing:border-box" loading="lazy">`:'');
  return `
  <div class="card" style="margin-bottom:10px;padding:12px 14px">
   <div style="display:flex;gap:12px;align-items:flex-start">
    ${img}
    <div style="min-width:0">
     <button class="clipstar${clipFav.has(c.url)?' on':''}" title="${clipFav.has(c.url)?'Remover dos favoritos':'Marcar como favorito'}" onclick="toggleFav(this,'${esc(c.url)}')">★</button>
     <a href="${esc(c.url)}" target="_blank" rel="noopener" style="font-weight:700;color:var(--blue-d);text-decoration:none">${esc(c.titulo)}</a>
     <div class="tag" style="margin:3px 0">${fmtBR(c.data)} · ${esc(c.veiculo||'G1')}${c.tipo?' · '+esc(c.tipo):''}</div>
     <div style="font-size:13px;line-height:1.45">${esc(c.resumo||'')}</div>
     ${c.repercute?`<div class="clipmemb tag"><b>Repercutiu:</b> <a href="${esc(c.repercute.url)}" target="_blank" rel="noopener">${esc(c.repercute.titulo)}</a> <span style="opacity:.7">(portal, ${esc(c.repercute.data||'')})</span></div>`:''}
     ${(c.membros&&c.membros.length)?`<div class="clipmemb tag"><b>Citados:</b> ${esc(c.membros.join(' · '))}</div>`:''}
     ${trechoClip(c,q)}
     ${c.texto?`<div style="margin-top:7px"><button class="btn btn-s btn-glass btn-gray btn-mini" onclick="resumoClip(this,'${esc(c.url)}')">Resumo</button></div>`:''}
    </div>
   </div>
  </div>`;}).join('');
}

// --- inicialização do modo aplicativo ---
function aplicarDadosApp(dd){
 APPDATA.txt=dd.txt||{};APPDATA.segs=dd.segs||{};
 if(dd.itens&&dd.itens.length)userItems=dd.itens;
 build();fillFilters();renderReports();fcount();renderSearch();
}
async function appInit(){
 try{
  const est=await window.pywebview.api.get_estado();
  if(el('cardPasta'))el('cardPasta').style.display='';
  APP_PASTA=est.pasta||null;
  if(el('pastaAtual'))el('pastaAtual').textContent=APP_PASTA?('Pasta atual: '+APP_PASTA):'';
  if(APP_PASTA)aplicarDadosApp(await window.pywebview.api.carregar_dados());
  // detecta modelos do Ollama em silêncio (se instalado)
  try{
   const r=await window.pywebview.api.ollama_modelos();
   if(r&&r.ok&&r.modelos.length){
    el('k_ollama_m').innerHTML=r.modelos.map(m=>`<option>${esc(m)}</option>`).join('');
    if(ia.ollamaModel)el('k_ollama_m').value=ia.ollamaModel;
   }
  }catch(_){}
 }catch(e){}
}
window.addEventListener('pywebviewready',appInit);
if(el('btnPasta'))el('btnPasta').addEventListener('click',async()=>{
 const p=await window.pywebview.api.escolher_pasta();
 if(p){APP_PASTA=p;if(el('pastaAtual'))el('pastaAtual').textContent='Pasta atual: '+p;aplicarDadosApp(await window.pywebview.api.carregar_dados());}
});

build();applyCfg();applyTheme();renderReports();fillPeriodo();
['fdia','fmesB','fanoB','dini','dfim','fprogB'].forEach(id=>el(id).addEventListener('change',()=>semSearch()));
semSearch();
</script></main></div></body></html>"""

html=(TPL.replace("__DATA__",DATA).replace("__NEWS__",NEWS).replace("__METRICS__",METRICS).replace("__XV__",XV).replace("__XN__",XN).replace("__AREAS__",AREAS).replace("__CLIP__",CLIP).replace("__MEMBROS__",MEMBROS).replace("__GZLOGO__",GZLOGO)
      .replace("__BRAND__",BRAND).replace("__LOGO__",LOGO)
      )
out=os.path.join(BASE,"Acervo_MPAP_Busca.html")   # nome canônico — NÃO renomear
open(out,"w",encoding="utf-8").write(html)
print("gerado:",out)
# cópia com o nome de exibição do sistema (para abrir/compartilhar com nome amigável)
out2=os.path.join(BASE,"Acervo_da_Comunicação.html")
open(out2,"w",encoding="utf-8").write(html)
print("cópia:",out2)
print("vídeos:",len(recs),"| com transcrição:",sum(1 for r in recs if r["txt"]),"| com timestamps:",sum(1 for r in recs if r.get("segs")))
print("notícias:",len(NEWS_LIST),"| cobertura cruzada: vídeos",len(XV_MAP),"notícias",len(XN_MAP))
print("classificados por área:",N_CLASS,"| áreas:",len(AREAS_LIST))
print("KB:",round(len(html)/1024))
