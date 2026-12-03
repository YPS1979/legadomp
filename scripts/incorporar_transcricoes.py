# -*- coding: utf-8 -*-
"""Incorpora ao painel as transcrições feitas no Mac com o Whisper
(entrada/transcricoes/<id>.txt, geradas por transcrever_whisper.py).

Grava o texto no campo txt dos vídeos que ainda não têm transcrição e apaga o arquivo
aplicado. Os marcadores __SEM_FALA__ (vídeo só com música) ficam na pasta, para o Mac
não tentar de novo.

    python3 scripts/incorporar_transcricoes.py
"""
import glob, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atualizar as A
from transcrever_whisper import limpar, SEM_FALA

PASTA = os.path.join(A.ROOT, "entrada", "transcricoes")


def main():
    arqs = sorted(glob.glob(os.path.join(PASTA, "*.txt")))
    if not arqs:
        print("nenhuma transcrição nova"); return
    D = A.carregar()
    por_id = {x["id"]: x for x in D["__RAW"]}
    n = 0
    for p in arqs:
        vid = os.path.basename(p)[:-4]
        txt = open(p, encoding="utf-8").read().strip()
        if txt == SEM_FALA: continue
        txt = limpar(txt)                       # tira frases inventadas pelo Whisper em trechos de música
        if not txt:
            open(p, "w", encoding="utf-8").write(SEM_FALA + "\n"); continue
        x = por_id.get(vid)
        if x is not None and not (x.get("txt") or "").strip():
            x["txt"] = txt; n += 1
            print(f"  {x.get('data','')} {x.get('t','')[:70]} ({len(txt)} caracteres)")
        os.remove(p)
    if n:
        A.atualizar_index("raw", A.gravar("__RAW", "raw", D["__RAW"])); A.gravar_meta()
    sem = sum(1 for x in D["__RAW"] if not (x.get("txt") or "").strip())
    print(f"transcrições incorporadas: {n}; vídeos ainda sem transcrição: {sem}")


if __name__ == "__main__":
    main()
