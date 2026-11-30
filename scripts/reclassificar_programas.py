# -*- coding: utf-8 -*-
"""Reaplica refinar_programa (atualizar.py) aos vídeos já catalogados em dados/raw_*.js.
Muda só o campo 'prog' de vídeos em 'Institucional' e de reportagens de TV.

    python3 scripts/reclassificar_programas.py
"""
import collections
import atualizar as A

D = A.carregar()
raw, mud = D["__RAW"], collections.Counter()
for r in raw:
    novo = A.refinar_programa(r["t"], r["prog"])
    if novo != r["prog"]:
        mud[novo] += 1; r["prog"] = novo
A.atualizar_index("raw", A.gravar("__RAW", "raw", raw))
print(f"{sum(mud.values())} vídeos reclassificados:", dict(mud))
print(collections.Counter(r["prog"] for r in raw).most_common())
