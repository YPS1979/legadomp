# -*- coding: utf-8 -*-
"""Varre o histórico completo dos canais de TV do Amapá no YouTube (CANAIS_TV) e incorpora ao
clipping os vídeos que citam o MP-AP no título ou na descrição. A coleta diária (atualizar.py) só
enxerga os 15 envios mais recentes de cada canal pelo RSS; este script cobre o passado.
Pode ser rodado de novo: pula os vídeos que já estão no clipping.

    python3 scripts/tv_historico.py            # incorpora
    python3 scripts/tv_historico.py --listar   # só mostra o que entraria
"""
import datetime as dt
import json, os, subprocess, sys, time
import atualizar as A

YT = ["yt-dlp", "--extractor-args", "youtube:lang=pt"]   # sem isso alguns títulos vêm traduzidos


def listar_canal(cid):
    out = subprocess.run(YT + ["-J", "--flat-playlist", f"https://www.youtube.com/channel/{cid}/videos"],
                         capture_output=True, text=True, timeout=900).stdout
    return json.loads(out).get("entries") or []


def detalhes(vid, tentativas=4):
    """Data, título e descrição lidos da página do vídeo. O YouTube às vezes pede verificação
    anti-robô: espera e tenta de novo; por último tenta o yt-dlp."""
    import re, time, urllib.request
    for k in range(tentativas):
        try:
            req = urllib.request.Request(f"https://www.youtube.com/watch?v={vid}&hl=pt-BR", headers={
                "User-Agent": A.UA, "Accept-Language": "pt-BR", "Cookie": "SOCS=CAI; CONSENT=YES+cb"})
            h = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
            d = re.search(r'"uploadDate":"(\d{4})-(\d{2})-(\d{2})', h)
            if d:
                t = re.search(r'<meta name="title" content="([^"]*)"', h)
                ds = re.search(r'"shortDescription":"((?:[^"\\]|\\.)*)"', h)
                return {"upload_date": "".join(d.groups()),
                        "title": A.html.unescape(t.group(1)) if t else "",
                        "description": json.loads('"' + ds.group(1) + '"') if ds else ""}
        except Exception:
            pass
        time.sleep(20 * (k + 1))
    out = subprocess.run(YT + ["-J", "--skip-download", f"https://www.youtube.com/watch?v={vid}"],
                         capture_output=True, text=True, timeout=180).stdout
    return json.loads(out) if out.strip() else None


PROG = os.path.join(A.ROOT, "entrada", "tv_historico_progresso.json")
LISTAS = os.path.join(A.ROOT, "entrada", "tv_listas")


def carregar_prog():
    return json.load(open(PROG, encoding="utf-8")) if os.path.exists(PROG) else {"tentados": {}, "achados": []}


def salvar_prog(pr):
    json.dump(pr, open(PROG, "w", encoding="utf-8"), ensure_ascii=False, indent=0)


def lista_cache(cid):
    """Lista do canal guardada em disco (a do TV Equinócio leva minutos para baixar)."""
    os.makedirs(LISTAS, exist_ok=True)
    f = os.path.join(LISTAS, cid + ".json")
    if os.path.exists(f):
        return json.load(open(f, encoding="utf-8"))
    es = [{"id": e["id"], "title": e.get("title") or ""} for e in listar_canal(cid)]
    json.dump(es, open(f, "w", encoding="utf-8"), ensure_ascii=False)
    return es


def main():
    """Salva o progresso a cada vídeo (entrada/tv_historico_progresso.json) e retoma de onde parou;
    no fim incorpora os achados ao clipping. --listar só mostra; --refazer-listas baixa as listas de novo."""
    import shutil
    if "--refazer-listas" in sys.argv and os.path.isdir(LISTAS): shutil.rmtree(LISTAS)
    D = A.carregar(); clip = D["__CLIPPING"]
    vistos = {c["url"] for c in clip}
    membros = sorted({m for c in clip for m in c.get("membros", [])}, key=len, reverse=True)
    nomes = [A.norm(x).lower() for x in membros if len(x.split()) >= 2]
    nomes_rx = A.re.compile(r"(?<![a-z])(" + "|".join(A.re.escape(x) for x in nomes) + r")(?![a-z])") if nomes else None
    pr = carregar_prog()
    for veiculo, cid in A.CANAIS_TV:
        es = lista_cache(cid)
        cand = [e for e in es if f"https://www.youtube.com/watch?v={e['id']}" not in vistos
                and A.termo_tv(e.get("title") or "", nomes_rx)]
        print(f"{veiculo}: {len(es)} vídeos, {len(cand)} candidatos pelo título", flush=True)
        for e in cand:
            if e["id"] in pr["tentados"]: continue
            d = detalhes(e["id"]); time.sleep(3)
            if d and len(str(d.get("upload_date") or "")) != 8:
                ts = d.get("timestamp") or d.get("release_timestamp")
                d["upload_date"] = dt.datetime.utcfromtimestamp(ts).strftime("%Y%m%d") if ts else None
                if not d["upload_date"]: d = None      # bloqueio parcial do YouTube: sem data, tenta depois
            if not d:
                print(f"  sem acesso: {e['title'][:80]}", flush=True); continue   # não marca: tenta de novo na próxima
            titulo, desc = (d.get("title") or e.get("title") or "").strip(), (d.get("description") or "").strip()
            termo = A.termo_tv(titulo + " " + desc, nomes_rx); ud = d.get("upload_date") or ""
            if termo and len(ud) == 8:
                pr["achados"].append({"url": f"https://www.youtube.com/watch?v={e['id']}", "titulo": titulo,
                    "resumo": (desc or titulo)[:280], "texto": desc or titulo, "data": f"{ud[:4]}-{ud[4:6]}-{ud[6:]}",
                    "veiculo": veiculo, "secao": [], "tipo": "Vídeo (YouTube)",
                    "thumb": f"https://i.ytimg.com/vi/{e['id']}/mqdefault.jpg", "termo": termo})
                print(f"  + {pr['achados'][-1]['data']} · {veiculo} · {termo} · {titulo[:80]}", flush=True)
                pr["tentados"][e["id"]] = "ok"
            else:
                print(f"  descartado: {titulo[:80]}", flush=True); pr["tentados"][e["id"]] = "descartado"
            salvar_prog(pr)
    novos = [x for x in pr["achados"] if x["url"] not in vistos]
    print(f"achados: {len(pr['achados'])} · novos para o clipping: {len(novos)}", flush=True)
    if "--listar" in sys.argv or not novos:
        return
    D = A.carregar(); clip = D["__CLIPPING"]          # relê: o clipping pode ter mudado (tom, coleta)
    vistos = {c["url"] for c in clip}; novos = [x for x in novos if x["url"] not in vistos]
    A.enriquecer_clipping(novos, membros, D["__NEWS"])
    clip = sorted(clip + novos, key=lambda x: x.get("data", ""), reverse=True)
    A.atualizar_index("clipping", A.gravar("__CLIPPING", "clipping", clip))
    A.gravar_meta()
    print(f"clipping: +{len(novos)} → {len(clip)}", flush=True)


if __name__ == "__main__":
    main()
