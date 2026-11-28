# -*- coding: utf-8 -*-
import os, time, sys, json
from youtube_transcript_api import YouTubeTranscriptApi

BASE = os.path.dirname(__file__)
SRC = os.path.join(BASE, "videos_fonte_full.txt")
TDIR = os.path.join(BASE, "transcricoes")
TSDIR = os.path.join(BASE, "transcricoes_ts")
os.makedirs(TDIR, exist_ok=True)
os.makedirs(TSDIR, exist_ok=True)

ids = []
for line in open(SRC, encoding="utf-8"):
    line = line.strip()
    if line:
        ids.append(line.split("¦")[0].strip())

from youtube_transcript_api._errors import TranscriptsDisabled, NoTranscriptFound, RequestBlocked

def marker(path):
    try:
        return open(path, encoding="utf-8").read().strip() == "__SEM_LEGENDA__"
    except Exception:
        return False

def good(path):
    if not os.path.exists(path):
        return False
    try:
        c = open(path, encoding="utf-8").read().strip()
    except Exception:
        return False
    return c and c != "__SEM_LEGENDA__"

def save(vid, data):
    text = " ".join(s.text for s in data)
    text = " ".join(text.replace("\t", " ").replace("\r", " ").replace("\n", " ").split())
    with open(os.path.join(TDIR, vid + ".txt"), "w", encoding="utf-8") as f:
        f.write(text)
    segs = [{"start": round(float(s.start), 2), "text": s.text} for s in data]
    with open(os.path.join(TSDIR, vid + ".json"), "w", encoding="utf-8") as f:
        json.dump(segs, f, ensure_ascii=False)
    return len(text)

api = YouTubeTranscriptApi()
budget = time.time() + (float(sys.argv[1]) if len(sys.argv) > 1 else 600)  # segundos por rodada
PAUSA = float(sys.argv[2]) if len(sys.argv) > 2 else 3.0  # segundos entre vídeos
done = 0
blocked = False
seguidos_sem = []   # sem_legenda consecutivos → suspeita de bloqueio silencioso
for vid in ids:
    out = os.path.join(TDIR, vid + ".txt")
    ts_out = os.path.join(TSDIR, vid + ".json")
    # completo = txt bom + json de timestamps (ou marcador de sem legenda)
    if (good(out) and os.path.exists(ts_out)) or marker(out):
        continue
    if time.time() > budget or blocked:
        break
    data = None
    definitive_none = False
    for langs in (["pt"], ["pt-BR"], ["pt-PT"]):
        try:
            data = api.fetch(vid, languages=langs)
            break
        except RequestBlocked:
            blocked = True
            break
        except (TranscriptsDisabled, NoTranscriptFound):
            definitive_none = True
        except Exception:
            pass
    if blocked:
        break
    if data is None and not definitive_none:
        try:
            tl = api.list(vid)
            for t in tl:
                data = t.fetch()
                break
        except RequestBlocked:
            blocked = True
            break
        except (TranscriptsDisabled, NoTranscriptFound):
            definitive_none = True
        except Exception:
            pass
    if data is not None:
        n = save(vid, data)
        done += 1
        seguidos_sem = []
        print("ok", vid, n, flush=True)
    elif definitive_none:
        with open(out, "w", encoding="utf-8") as f:
            f.write("__SEM_LEGENDA__")
        seguidos_sem.append(out)
        print("sem_legenda", vid, flush=True)
        if len(seguidos_sem) >= 5:
            # 5 sem_legenda seguidos = quase certeza de bloqueio disfarçado:
            # desfaz os marcadores desta sequência e para a rodada
            for p in seguidos_sem:
                try: os.remove(p)
                except OSError: pass
            print("SUSPEITA_BLOQUEIO: %d marcadores desfeitos" % len(seguidos_sem), flush=True)
            blocked = True
            break
    else:
        print("retry_depois", vid, flush=True)   # falha transitória: não cacheia
    time.sleep(PAUSA)

if blocked:
    print("BLOQUEADO: YouTube recusou o IP; rodada interrompida sem cachear falsos negativos", flush=True)

total = len(ids)
have = len([1 for v in ids if os.path.exists(os.path.join(TDIR, v + ".txt"))])
print("RODADA: +%d | %d/%d prontos" % (done, have, total))
