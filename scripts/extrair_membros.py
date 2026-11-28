# -*- coding: utf-8 -*-
"""Extrai nomes de membros (promotores/procuradores) das notícias do portal -> membros.json"""
import os, re, json, collections
BASE = os.path.dirname(os.path.abspath(__file__))
RAW  = os.path.join(os.path.dirname(BASE), "raw")

CARGO = r"(?:promotor|promotora|procurador|procuradora)\s+(?:de\s+justi[çc]a\s+)?(?:substituto\s+|substituta\s+)?"
NOME  = r"([A-ZÁÂÃÀÉÊÍÓÔÕÚÇ][a-zàáâãéêíóôõúç]+(?:\s+(?:d[aeo]s?|e)\s+|\s+)[A-ZÁÂÃÀÉÊÍÓÔÕÚÇ][a-zàáâãéêíóôõúç]+(?:\s+[A-ZÁÂÃÀÉÊÍÓÔÕÚÇ][a-zàáâãéêíóôõúç]+){0,3})"
PAD = [re.compile(CARGO + NOME, re.I), re.compile(NOME + r",\s+" + CARGO, re.I)]
RUIDO = {"de justiça","do amapá","ministério público","justiça do","público do","do mp","da comarca","de macapá"}
STOP1 = {"do","da","de","dos","das","e","no","na","em","mp","cnmp","ministerio","ministério"}

cont = collections.Counter()
arqs = [f for f in os.listdir(RAW) if f.startswith("www_mpap") and f.endswith(".md")]
for i, f in enumerate(arqs):
    try: txt = open(os.path.join(RAW, f), encoding="utf-8").read()
    except Exception: continue
    for pad in PAD:
        for m in pad.finditer(txt):
            nome = re.sub(r"\s+", " ", m.group(1)).strip()
            toks = nome.split()
            if len(toks) < 2 or nome.lower() in RUIDO: continue
            if toks[0].lower() in STOP1 or toks[-1].lower() in STOP1: continue
            if re.search(r"(?i)\b(justi[çc]a|amap[áa]|p[úu]blico|geral|estado|federal|nacional|comarca|mp)\b", nome): continue
            if not all(t[0].isupper() or t.lower() in {"de","da","do","dos","das","e"} for t in toks): continue
            cont[nome] += 1

# descarta órgãos/unidades — não são pessoas
INST = re.compile(r"(?i)\b(regional|eleitoral|tribunal|conselho|superior|assembleia|c[âa]mara|secretaria|"
                  r"delegacia|defensoria|corregedoria|promotoria|promotorias|procuradoria|coordenadoria|"
                  r"nacional|federal|geral|instituto|universidade|prefeitura|governo|pol[íi]cia|corpo|"
                  r"junta|vara|comarca|ordem|sindicato|associa[çc][ãa]o|minist[ée]rio|j[úu]ri|"
                  # unidades, temas e áreas de atuação — nunca são nomes de pessoa
                  r"apoio|operacional|centro|n[úu]cleo|grupo|for[çc]a-tarefa|c[âa]mara|comiss[ãa]o|"
                  r"defesa|prote[çc][ãa]o|combate|controle|fiscaliza[çc][ãa]o|concilia[çc][ãa]o|"
                  r"pr[áa]ticas|restaurativas|media[çc][ãa]o|ouvidoria|escola|academia|"
                  r"meio ambiente|ambiente|sa[úu]de|educa[çc][ãa]o|habita[çc][ãa]o|urbanismo|patrim[ôo]nio|"
                  r"cidadania|inf[âa]ncia|juventude|idoso|idosa|fam[íi]lia|consumidor|"
                  r"c[íi]vel|criminal|crime|crimes|direitos|humanos|santana|macap[áa]|oiapoque|"
                  r"laranjal|jari|amap[áa]|estadual|municipal|regi[ãa]o|distrito|setor)\b")
# palavras que denunciam captura invadindo o texto ao redor
LIXO = re.compile(r"(?i)\b(source|grupo|for[çc]a|foto|fotos|texto|assessoria|gerente|contato|servi[çc]o|"
                  r"coordenador|coordenadora|titular|respons[áa]vel|durante|segundo|ainda|tamb[ée]m|"
                  r"sobre|par[aa]|com|www|http)\b")
cont = collections.Counter({n: c for n, c in cont.items()
                            if not INST.search(n) and not LIXO.search(n)})

# unifica nome curto com o nome completo da mesma pessoa (ex.: "Paulo Celso" -> "Paulo Celso Ramos dos Santos")
nomes = sorted(cont, key=lambda n: -len(n))
grupo = {}                     # nome -> raiz do grupo (a forma mais curta da cadeia)
for curto in list(cont):
    for outro in nomes:
        if outro != curto and outro.startswith(curto + " "):
            grupo[outro] = grupo.get(curto, curto)
    grupo.setdefault(curto, curto)
for n in list(grupo):          # achata cadeias
    r = grupo[n]
    while grupo.get(r, r) != r: r = grupo[r]
    grupo[n] = r
melhor = {}                    # raiz -> variante mais citada
for n, c in cont.items():
    r = grupo[n]
    if r not in melhor or (c, len(n)) > (cont[melhor[r]], len(melhor[r])): melhor[r] = n
canon = {n: melhor[grupo[n]] for n in cont}
# resolve cadeias (curto -> médio -> completo)
for n in list(canon):
    v = canon[n]
    while canon.get(v, v) != v: v = canon[v]
    canon[n] = v
uni = collections.Counter()
for n, c in cont.items(): uni[canon[n]] += c
cont = uni

membros = sorted([n for n, c in cont.items() if c >= 5], key=lambda n: -cont[n])
json.dump([{"nome": n, "mencoes_portal": cont[n], "variantes": sorted({k for k, v in canon.items() if v == n and k != n})} for n in membros],
          open(os.path.join(BASE, "membros.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"{len(membros)} membros (>=5 menções) de {len(arqs)} notícias")
print(", ".join(membros[:12]))
