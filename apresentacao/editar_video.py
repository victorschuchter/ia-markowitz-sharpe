"""Edita o vídeo da apresentação: tira pausas longas do vídeo com o rosto e emenda, com transição,
no vídeo que mostra o site. Os originais não são alterados.

Uso (de dentro de Ias/apresentacao/):  python editar_video.py
Requer ffmpeg (winget install Gyan.FFmpeg). Saída: video/apresentacao_final.mp4 e video/cortes.csv
"""
import csv
import re
import shutil
import subprocess
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ROSTO = AQUI / "WhatsApp Video 2026-12-13 at 13.34.05.mp4"
SITE = AQUI / "2026-12-13 13-36-27.mp4"
SAIDA = AQUI / "video"

LIMIAR_DB = -30          # abaixo disso é silêncio (a fala fica em torno de -25 dB); testado: a transcrição não perde palavras
PAUSA_MIN = 0.35         # pausas a partir deste tamanho são encurtadas
FOLGA = 0.10             # segundos mantidos antes e depois de cada pausa (não come sílaba)
TRANSICAO = 0.6          # duração do esmaecimento entre os dois vídeos
SITE_INI, SITE_FIM = 1.3, 117.3   # trecho do vídeo do site (tira o início e o fim parados)
# No vídeo do site só os silêncios grandes saem (a tela continua mudando enquanto ele navega):
SITE_LIMIAR_DB, SITE_PAUSA_MIN, SITE_FOLGA = -40, 1.0, 0.25
# Pausas sem fala que o detector não pega (cliques do mouse acima do limiar), achadas na transcrição:
SITE_CORTES_EXTRA = [(38.5, 42.0)]


def ffmpeg():
    exe = shutil.which("ffmpeg")
    if not exe:
        achados = list((Path.home() / "AppData/Local/Microsoft/WinGet/Packages").glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe"))
        exe = str(achados[0]) if achados else None
    if not exe:
        raise SystemExit("ffmpeg não encontrado: winget install Gyan.FFmpeg")
    return exe


def duracao(ff, arq):
    saida = subprocess.run([ff, "-hide_banner", "-i", str(arq)], capture_output=True, text=True, errors="replace").stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", saida).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def silencios(ff, arq, limiar=None, pausa_min=None):
    limiar, pausa_min = limiar or LIMIAR_DB, pausa_min or PAUSA_MIN
    saida = subprocess.run([ff, "-hide_banner", "-i", str(arq), "-vn", "-af",
                            f"silencedetect=noise={limiar}dB:d={pausa_min}", "-f", "null", "-"],
                           capture_output=True, text=True, errors="replace").stderr
    ini = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", saida)]
    fim = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", saida)]
    return list(zip(ini, fim))


def trechos(sil, total, folga=None, ini=0.0):
    """Trechos mantidos de [ini, total]: tudo menos o miolo de cada pausa; nas pontas, só a folga."""
    folga = FOLGA if folga is None else folga
    manter, cursor = [], ini
    for a, b in sil:
        if b <= ini or a >= total:
            continue
        corte_ini = a + folga if a > ini + 0.01 else ini
        corte_fim = b - folga if b < total - 0.01 else total
        if corte_fim - corte_ini <= 0.05:
            continue
        if corte_ini > cursor:
            manter.append((cursor, corte_ini))
        cursor = max(cursor, corte_fim)
    if cursor < total:
        manter.append((cursor, total))
    return [(round(a, 3), round(b, 3)) for a, b in manter if b - a > 0.08]


def main():
    ff = ffmpeg()
    SAIDA.mkdir(exist_ok=True)
    total = duracao(ff, ROSTO)
    manter = trechos(silencios(ff, ROSTO), total)
    dur_rosto = sum(b - a for a, b in manter)
    with open(SAIDA / "cortes.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["inicio_s", "fim_s", "duracao_s"])
        w.writerows([(a, b, round(b - a, 3)) for a, b in manter])

    sil_site = silencios(ff, SITE, SITE_LIMIAR_DB, SITE_PAUSA_MIN)
    sil_site = sorted(sil_site + [(a - SITE_FOLGA, b + SITE_FOLGA) for a, b in SITE_CORTES_EXTRA])
    site = trechos(sil_site, SITE_FIM, SITE_FOLGA, SITE_INI)
    dur_site = sum(b - a for a, b in site)
    with open(SAIDA / "cortes_site.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["inicio_s", "fim_s", "duracao_s"])
        w.writerows([(a, b, round(b - a, 3)) for a, b in site])

    def recortes(entrada, lista, pref):
        out = []
        for k, (a, b) in enumerate(lista):
            out.append(f"[{entrada}:v]trim=start={a}:end={b},setpts=PTS-STARTPTS[{pref}v{k}];"
                       f"[{entrada}:a]atrim=start={a}:end={b},asetpts=PTS-STARTPTS[{pref}a{k}];")
        return "".join(out) + "".join(f"[{pref}v{k}][{pref}a{k}]" for k in range(len(lista)))

    partes = [recortes(0, manter, "r")]
    pares = ""
    norm_v = "scale=1280:720:flags=lanczos,setsar=1,fps=30,format=yuv420p"
    norm_a = "aresample=48000,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000"
    grafo = (
        "".join(partes)
        + f"{pares}concat=n={len(manter)}:v=1:a=1[vr][ar];"
        + f"[vr]{norm_v}[v1];[ar]{norm_a}[a1];"
        + recortes(1, site, "s") + f"concat=n={len(site)}:v=1:a=1[vs][as];"
        + f"[vs]{norm_v}[v2];[as]{norm_a}[a2];"
        + f"[v1][v2]xfade=transition=fade:duration={TRANSICAO}:offset={dur_rosto - TRANSICAO:.3f},format=yuv420p[v];"
        + f"[a1][a2]acrossfade=d={TRANSICAO}[a]"
    )
    script = SAIDA / "filtro.txt"
    script.write_text(grafo, encoding="utf-8")
    final = SAIDA / "apresentacao_final.mp4"
    subprocess.run([ff, "-hide_banner", "-v", "error", "-y", "-i", str(ROSTO), "-i", str(SITE),
                    "-/filter_complex", str(script), "-map", "[v]", "-map", "[a]",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high",   # 4:2:0 toca em qualquer player
                    "-crf", "20", "-preset", "medium", "-c:a", "aac", "-b:a", "160k",
                    "-movflags", "+faststart", str(final)], check=True)
    print(f"Vídeo do rosto: {total:.1f}s -> {dur_rosto:.1f}s ({len(manter)} trechos, {total - dur_rosto:.1f}s de pausas tiradas)")
    print(f"Vídeo do site: {SITE_FIM - SITE_INI:.1f}s -> {dur_site:.1f}s ({len(site)} trechos); transição de {TRANSICAO}s")
    print(f"Final: {duracao(ff, final):.1f}s em {final}")


if __name__ == "__main__":
    main()
