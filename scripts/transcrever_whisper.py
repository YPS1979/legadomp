# -*- coding: utf-8 -*-
"""Transcreve com o Whisper os vídeos do canal @CanalMPAP que estão sem transcrição
(sem legenda no YouTube) e os vídeos do YouTube que estão no clipping (canais de TV). Roda no Mac: baixa só o áudio de cada vídeo, transcreve
em português e grava entrada/transcricoes/<id>.txt, enviando ao GitHub a cada poucos
vídeos. O agendamento na nuvem incorpora esses arquivos ao painel
(scripts/incorporar_transcricoes.py).

Instalado e chamado por scripts/transcrever_mac.sh. Pode ser interrompido e retomado:
vídeo já transcrito não é refeito.

    python transcrever_whisper.py              # todos os pendentes
    python transcrever_whisper.py --limite 5   # no máximo 5 (rotina diária)
    python transcrever_whisper.py --tempos     # refaz os já transcritos, agora com o minuto de cada fala
    python transcrever_whisper.py --navegador chrome   # usa o login do YouTube do Chrome (ou safari, firefox, edge)
"""
import os, re, sys, json, glob, shutil, platform, subprocess, tempfile, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atualizar as A

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAIDA = os.path.join(ROOT, "entrada", "transcricoes")
SEM_FALA = "__SEM_FALA__"          # vídeo só com música/vinheta: não tenta de novo
ENVIA_A_CADA = 5
NAVEGADOR = sys.argv[sys.argv.index("--navegador") + 1].lower() if "--navegador" in sys.argv else ""


def ffmpeg_no_path():
    """yt-dlp e o Whisper chamam 'ffmpeg' pelo nome; usa o binário do pacote imageio-ffmpeg."""
    if shutil.which("ffmpeg"): return
    import imageio_ffmpeg
    d = tempfile.mkdtemp(prefix="ffbin")
    os.symlink(imageio_ffmpeg.get_ffmpeg_exe(), os.path.join(d, "ffmpeg"))
    os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")


def baixar_audio(vid, pasta):
    import yt_dlp
    opts = {"format": "bestaudio/best", "outtmpl": os.path.join(pasta, f"{vid}.%(ext)s"),
            "quiet": True, "no_warnings": True, "noprogress": True, "retries": 5}
    if NAVEGADOR:   # usa o login do YouTube do navegador (quando o YouTube pede "confirme que não é um robô")
        opts["cookiesfrombrowser"] = (NAVEGADOR,)
    with yt_dlp.YoutubeDL(opts) as y:
        y.download([f"https://www.youtube.com/watch?v={vid}"])
    arqs = glob.glob(os.path.join(pasta, f"{vid}.*"))
    if not arqs: raise RuntimeError("áudio não baixado")
    return arqs[0]


def transcritor():
    if platform.machine() == "arm64":                     # Mac com chip Apple (M1, M2…)
        import mlx_whisper
        def f(audio):
            r = mlx_whisper.transcribe(audio, path_or_hf_repo="mlx-community/whisper-large-v3-turbo",
                                       language="pt", condition_on_previous_text=False)
            return [[round(s["start"], 1), s["text"].strip()] for s in r["segments"]]
        return f
    from faster_whisper import WhisperModel                # Mac com processador Intel
    m = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
    def f(audio):
        segs, _ = m.transcribe(audio, language="pt", vad_filter=True, condition_on_previous_text=False)
        return [[round(s.start, 1), s.text.strip()] for s in segs]
    return f


# frases que o Whisper "inventa" em trechos só com música (vêm das legendas com que foi treinado)
ALUCINACOES = re.compile(r"(?i)legendas? (?:adriana zanotto|pela comunidade amara\.org)|\bE aí\b[.!?,]?|"
                         r"\bMúsica\b[.!?]?|A CIDADE NO BRASIL|se inscreva no canal|inscreva-se no canal|"
                         r"obrigad[oa] por assistir")
NAO_LATINO = re.compile(r"\S*[^\x00-\u024F\u2000-\u206F\s]\S*")   # palavras com letras de outros alfabetos
MIN_FALA = 80


def limpar_segs(segs):
    """Legendas com tempo [[segundo, texto], …], sem as frases inventadas; vazio se não houver fala."""
    out = []
    for t, x in segs:
        x = re.sub(r"\s+", " ", NAO_LATINO.sub(" ", ALUCINACOES.sub(" ", x))).strip()
        if x and re.search(r"[A-Za-zÀ-ÿ0-9]", x): out.append([t, x])
    return out if limpar(" ".join(x for _, x in out)) else []


def limpar(t):
    t = NAO_LATINO.sub(" ", ALUCINACOES.sub(" ", t))
    t = re.sub(r"\s+", " ", t).strip(" .,")
    if len(t) < MIN_FALA: return ""
    # alucinação típica do Whisper em trechos de música: a mesma frase repetida em sequência
    t = re.sub(r"((?:\S+\s+){0,12}?\S+[.!?]?)(?:\s+\1){2,}", r"\1", t)
    return t


def yt_id(url):
    """id do vídeo num endereço do YouTube (watch?v=, youtu.be/, shorts/, live/); vazio se não for"""
    m = re.search(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|live/|embed/)|youtu\.be/)([\w-]{11})", url or "")
    return m.group(1) if m else ""


def git(*a):
    return subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True)


def enviar(n):
    git("add", "entrada/transcricoes")
    if git("diff", "--cached", "--quiet").returncode == 0: return
    git("-c", "user.name=Rotina Mac", "-c", "user.email=rotina-mac@users.noreply.github.com",
        "commit", "-q", "-m", f"Transcrições de vídeos feitas no Mac com o Whisper ({n})")
    for _ in range(3):
        if git("push", "-q", "origin", "main").returncode == 0:
            print("  enviado ao GitHub", flush=True); return
        time.sleep(15); git("pull", "-q", "--rebase", "origin", "main")
    print("  falha no envio ao GitHub (tenta de novo no próximo envio)", flush=True)


def main():
    lim = int(sys.argv[sys.argv.index("--limite") + 1]) if "--limite" in sys.argv else None
    os.makedirs(SAIDA, exist_ok=True)
    feitos = {os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(SAIDA, "*.*"))}
    if "--tempos" in sys.argv:   # refaz, para ter o minuto exato, os vídeos já transcritos sem marcação de tempo
        pend = [x for x in A.carregar()["__RAW"]
                if (x.get("txt") or "").strip() and not x.get("segs") and x["id"] not in feitos]
    else:
        pend = [x for x in A.carregar()["__RAW"]
                if not (x.get("txt") or "").strip() and x["id"] not in feitos]
        # vídeos do YouTube no clipping (TV Equinócio, NC TV, TV Diário): transcreve o que é falado
        vistos = {x["id"] for x in pend} | feitos
        for c in A.carregar()["__CLIPPING"]:
            vid = yt_id(c.get("url"))
            if vid and vid not in vistos and not c.get("fala"):
                pend.append({"id": vid, "t": "[clipping] " + (c.get("titulo") or ""), "ds": 0}); vistos.add(vid)
    pend.sort(key=lambda x: int(x.get("ds") or 0))        # os curtos primeiro
    if lim: pend = pend[:lim]
    tot_h = sum(int(x.get("ds") or 0) for x in pend) / 3600
    print(f"vídeos sem transcrição: {len(pend)} ({tot_h:.1f} h de áudio)", flush=True)
    if not pend: return
    ffmpeg_no_path()
    tr = transcritor()
    novos = 0
    for i, x in enumerate(pend, 1):
        vid = x["id"]; t0 = time.time()
        print(f"[{i}/{len(pend)}] {x.get('dur','')} {x.get('t','')[:70]}", flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            try:
                segs = limpar_segs(tr(baixar_audio(vid, tmp)))
            except Exception as e:
                print(f"  erro: {str(e)[:200]}", flush=True); continue
        txt = limpar(" ".join(x for _, x in segs)) if segs else ""
        if not txt:
            txt = SEM_FALA
            open(os.path.join(SAIDA, vid + ".txt"), "w", encoding="utf-8").write(txt + "\n")
        else:   # texto + legendas com tempo (para a busca abrir o vídeo no minuto da fala)
            json.dump({"txt": txt, "segs": segs}, open(os.path.join(SAIDA, vid + ".json"), "w", encoding="utf-8"),
                      ensure_ascii=False)
        novos += 1
        print(f"  {'sem fala' if txt == SEM_FALA else f'{len(txt)} caracteres'} em {time.time()-t0:.0f}s", flush=True)
        if novos % ENVIA_A_CADA == 0: enviar(novos)
    enviar(novos)
    print(f"concluído: {novos} transcrições", flush=True)


if __name__ == "__main__":
    main()
