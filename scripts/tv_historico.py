# -*- coding: utf-8 -*-
"""Varre o histórico completo dos canais de TV do Amapá no YouTube (CANAIS_TV) e incorpora ao
clipping os vídeos que citam o MP-AP no título ou na descrição. A coleta diária (atualizar.py) só
enxerga os 15 envios mais recentes de cada canal pelo RSS; este script cobre o passado.
Pode ser rodado de novo: pula os vídeos que já estão no clipping.

    python3 scripts/tv_historico.py            # incorpora
    python3 scripts/tv_historico.py --listar   # só mostra o que entraria
"""
import json, subprocess, sys
import atualizar as A

YT = ["yt-dlp", "--extractor-args", "youtube:lang=pt"]   # sem isso alguns títulos vêm traduzidos


def listar_canal(cid):
    out = subprocess.run(YT + ["-J", "--flat-playlist", f"https://www.youtube.com/channel/{cid}/videos"],
                         capture_output=True, text=True, timeout=900).stdout
    return json.loads(out).get("entries") or []


def detalhes(vid):
    out = subprocess.run(YT + ["-J", "--skip-download", f"https://www.youtube.com/watch?v={vid}"],
                         capture_output=True, text=True, timeout=180).stdout
    return json.loads(out) if out.strip() else None


def main():
    D = A.carregar(); clip, news = D["__CLIPPING"], D["__NEWS"]
    vistos = {c["url"] for c in clip}
    membros = sorted({m for c in clip for m in c.get("membros", [])}, key=len, reverse=True)
    nomes = [A.norm(x).lower() for x in membros if len(x.split()) >= 2]
    nomes_rx = A.re.compile(r"(?<![a-z])(" + "|".join(A.re.escape(x) for x in nomes) + r")(?![a-z])") if nomes else None
    novos = []
    for veiculo, cid in A.CANAIS_TV:
        es = listar_canal(cid); cand = []
        for e in es:
            url = f"https://www.youtube.com/watch?v={e['id']}"
            if url in vistos: continue
            if A.termo_tv(e.get("title") or "", nomes_rx): cand.append(e)
        n = 0
        for e in cand:
            d = detalhes(e["id"])
            if not d: continue
            titulo, desc = (d.get("title") or e.get("title") or "").strip(), (d.get("description") or "").strip()
            termo = A.termo_tv(titulo + " " + desc, nomes_rx)
            ud = d.get("upload_date") or ""
            if not termo or len(ud) != 8: continue
            novos.append({"url": f"https://www.youtube.com/watch?v={e['id']}", "titulo": titulo,
                          "resumo": (desc or titulo)[:280], "texto": desc or titulo,
                          "data": f"{ud[:4]}-{ud[4:6]}-{ud[6:]}", "veiculo": veiculo, "secao": [],
                          "tipo": "Vídeo (YouTube)", "thumb": f"https://i.ytimg.com/vi/{e['id']}/mqdefault.jpg",
                          "termo": termo})
            n += 1
            print(f"  {novos[-1]['data']} · {veiculo} · {termo} · {titulo[:90]}")
        print(f"{veiculo}: {len(es)} vídeos no canal, {len(cand)} candidatos pelo título, +{n}")
    if "--listar" in sys.argv or not novos:
        return
    A.enriquecer_clipping(novos, membros, news)
    clip = sorted(clip + novos, key=lambda x: x.get("data", ""), reverse=True)
    A.atualizar_index("clipping", A.gravar("__CLIPPING", "clipping", clip))
    A.gravar_meta()
    print(f"clipping: +{len(novos)} → {len(clip)}")


if __name__ == "__main__":
    main()
