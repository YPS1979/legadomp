# -*- coding: utf-8 -*-
"""Grava no clipping o tom de cada matéria (campo "tom": positivo | neutro | negativo, e "tomj":
a justificativa curta), a partir de entrada/tom/tom_*.json. Correções manuais em
entrada/tom/ajustes.json ({url: "positivo"|"neutro"|"negativo"}) têm prioridade.

    python3 scripts/tom_aplicar.py
"""
import collections, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atualizar as A
import tom_lotes as T

VALIDOS = {"positivo", "neutro", "negativo"}


def main():
    feito = T.classificados()
    aj = os.path.join(T.DIR, "ajustes.json")
    ajustes = json.load(open(aj, encoding="utf-8")) if os.path.exists(aj) else {}
    clip = A.carregar()["__CLIPPING"]
    n = 0
    for c in clip:
        r = feito.get(c["url"])
        tom = ajustes.get(c["url"]) or (r[0] if r else None)
        if tom in VALIDOS:
            c["tom"] = tom; c["tomj"] = (r[1] if r and len(r) > 1 else "") if not ajustes.get(c["url"]) else "ajuste manual"
            n += 1
        else:
            c.pop("tom", None); c.pop("tomj", None)
    A.atualizar_index("clipping", A.gravar("__CLIPPING", "clipping", clip))
    print(f"tom gravado em {n} de {len(clip)} matérias:", dict(collections.Counter(c.get("tom", "sem") for c in clip)))


if __name__ == "__main__":
    main()
