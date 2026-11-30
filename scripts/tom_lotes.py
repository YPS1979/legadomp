# -*- coding: utf-8 -*-
"""Prepara lotes de matérias do clipping ainda sem tom, da mais recente para a mais antiga.

    python3 scripts/tom_lotes.py [tamanho=250] [quantos_lotes=4]

Grava entrada/tom/pendente_NNN.json com {u,d,v,t,x}: url, data, veículo, título e um trecho
(o resumo mais o texto em volta da primeira menção ao MP-AP). Os resultados da classificação
ficam em entrada/tom/tom_NNN.json ({url: [tom, justificativa]}) e entram no clipping com
scripts/tom_aplicar.py.
"""
import glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atualizar as A

DIR = os.path.join(A.ROOT, "entrada", "tom")


def classificados():
    feito = {}
    for f in sorted(glob.glob(os.path.join(DIR, "tom_*.json"))):
        feito.update(json.load(open(f, encoding="utf-8")))
    return feito


def trecho(c):
    txt = re.sub(r"\s+", " ", c.get("texto") or "")
    m = A.REL.search(A.norm(txt).lower()) or A.REL_AMPLO.search(A.norm(txt).lower())
    i = m.start() if m else 0
    meio = txt[max(0, i - 350): i + 450]
    res = (c.get("resumo") or "").strip()
    return (res + " … " + meio if res and res[:60] not in meio else meio or res)[:1000]


def main():
    tam = int(sys.argv[1]) if len(sys.argv) > 1 else 250
    qtd = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    for f in glob.glob(os.path.join(DIR, "pendente_*.json")): os.remove(f)
    feito = classificados()
    clip = [c for c in A.carregar()["__CLIPPING"] if c["url"] not in feito]
    clip.sort(key=lambda c: c.get("data") or "", reverse=True)
    prox = len(glob.glob(os.path.join(DIR, "tom_*.json")))
    for k in range(qtd):
        lote = clip[k * tam:(k + 1) * tam]
        if not lote: break
        n = prox + k + 1
        json.dump([{"u": c["url"], "d": c.get("data", ""), "v": c.get("veiculo", ""), "t": c.get("titulo", ""),
                    "x": trecho(c)} for c in lote],
                  open(os.path.join(DIR, f"pendente_{n:03d}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        print(f"pendente_{n:03d}.json: {len(lote)} matérias, {lote[-1].get('data')} a {lote[0].get('data')}")
    print(f"sem tom: {len(clip)} · já classificadas: {len(feito)}")


if __name__ == "__main__":
    main()
