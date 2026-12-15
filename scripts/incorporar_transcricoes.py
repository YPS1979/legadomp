# -*- coding: utf-8 -*-
"""Incorpora ao painel as transcrições feitas no Mac com o Whisper
(entrada/transcricoes/<id>.txt, geradas por transcrever_whisper.py): vídeos do canal
(campo txt) e vídeos do YouTube no clipping (campos fala e segs da matéria).

Grava o texto no campo txt dos vídeos que ainda não têm transcrição e apaga o arquivo
aplicado. Os marcadores __SEM_FALA__ (vídeo só com música) ficam na pasta, para o Mac
não tentar de novo.

    python3 scripts/incorporar_transcricoes.py
"""
import glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atualizar as A
from transcrever_whisper import limpar, yt_id, SEM_FALA

PASTA = os.path.join(A.ROOT, "entrada", "transcricoes")


def main():
    arqs = sorted(glob.glob(os.path.join(PASTA, "*.txt")) + glob.glob(os.path.join(PASTA, "*.json")))
    if not arqs:
        print("nenhuma transcrição nova"); return
    D = A.carregar()
    por_id = {x["id"]: x for x in D["__RAW"]}
    clip_id = {}                                  # vídeos do YouTube no clipping
    for c in D["__CLIPPING"]:
        v = yt_id(c.get("url"))
        if v and v not in por_id: clip_id.setdefault(v, []).append(c)
    n = nt = nc = 0
    for p in arqs:
        vid, ext = os.path.splitext(os.path.basename(p))
        x = por_id.get(vid)
        if x is None and vid in clip_id:          # vídeo do clipping: grava a fala à parte do texto da matéria
            txt = ""; segs = []
            if ext == ".json":
                d = json.load(open(p, encoding="utf-8")); txt, segs = d.get("txt") or "", d.get("segs") or []
            else:
                txt = open(p, encoding="utf-8").read().strip()
                if txt == SEM_FALA: continue
                txt = limpar(txt)
            if not txt:
                open(os.path.join(PASTA, vid + ".txt"), "w", encoding="utf-8").write(SEM_FALA + "\n")
                if ext == ".json": os.remove(p)
                continue
            for c in clip_id[vid]:
                if not c.get("fala"):
                    c["fala"] = txt
                    if segs: c["segs"] = segs
                    nc += 1
                    print(f"  [clipping] {c.get('data','')} {c.get('titulo','')[:70]} ({len(txt)} caracteres)")
            os.remove(p); continue
        if ext == ".json":        # texto + legendas com tempo [[segundo, texto], …]
            d = json.load(open(p, encoding="utf-8"))
            if x is not None and d.get("segs") and not x.get("segs"):
                novo = not (x.get("txt") or "").strip()
                x["txt"] = d["txt"]; x["segs"] = d["segs"]; nt += 1; n += novo
                print(f"  {x.get('data','')} {x.get('t','')[:70]} ({len(d['segs'])} falas com tempo)")
            os.remove(p); continue
        txt = open(p, encoding="utf-8").read().strip()
        if txt == SEM_FALA: continue
        txt = limpar(txt)                       # tira frases inventadas pelo Whisper em trechos de música
        if not txt:
            open(p, "w", encoding="utf-8").write(SEM_FALA + "\n"); continue
        if x is not None and not (x.get("txt") or "").strip():
            x["txt"] = txt; n += 1
            print(f"  {x.get('data','')} {x.get('t','')[:70]} ({len(txt)} caracteres)")
        os.remove(p)
    if n or nt:
        A.atualizar_index("raw", A.gravar("__RAW", "raw", D["__RAW"]))
    if nc:
        A.atualizar_index("clipping", A.gravar("__CLIPPING", "clipping", D["__CLIPPING"]))
    if n or nt or nc:
        A.gravar_meta()
    vc = [c for c in D["__CLIPPING"] if yt_id(c.get("url")) and yt_id(c.get("url")) not in por_id]
    print(f"clipping: falas novas {nc}; vídeos do YouTube no clipping com fala: {sum(1 for c in vc if c.get('fala'))}/{len(vc)}")
    sem = sum(1 for x in D["__RAW"] if not (x.get("txt") or "").strip())
    semt = sum(1 for x in D["__RAW"] if (x.get("txt") or "").strip() and not x.get("segs"))
    print(f"transcrições novas: {n}; com minuto exato: {nt}; vídeos sem transcrição: {sem}; com transcrição sem minuto exato: {semt}")


if __name__ == "__main__":
    main()
