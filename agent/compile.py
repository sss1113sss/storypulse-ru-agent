"""Сборка всех частей сериала в одно длинное горизонтальное видео 1920x1080 (обычное видео, не Shorts)."""
import json
import os
import subprocess

# Кадр Shorts 1080x1920: заголовок части сверху, сцена 16:9 с y=560, субтитры под ней.
CROP_Y, CROP_H = 330, 1150      # область с заголовком, сценой и субтитрами
SCENE_Y, SCENE_H = 560, 608     # сама сцена — из неё размытый фон
END_CARD = 1.2                  # «ПРОДОЛЖЕНИЕ СЛЕДУЕТ...» в конце нефинальных частей


def _dur(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=nw=1:nk=1", path])
    return float(out.strip())


def _normalize(src, dst, cut_end):
    d = _dur(src)
    t = max(1.0, d - END_CARD) if cut_end else d
    vf = (f"[0:v]split[a][b];"
          f"[a]crop=1080:{SCENE_H}:0:{SCENE_Y},scale=1920:1080,boxblur=24:2,eq=brightness=-0.12[bg];"
          f"[b]crop=1080:{CROP_H}:0:{CROP_Y},scale=-2:1080[fg];"
          f"[bg][fg]overlay=(W-w)/2:0,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-t", f"{t:.3f}",
                    "-filter_complex", vf, "-map", "[v]", "-map", "0:a?",
                    "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
                    "-movflags", "+faststart", dst], check=True)
    return t


def compile_series(part_paths, out_path, part_titles):
    """part_paths — mp4 частей по порядку. Возвращает текст глав для описания."""
    work = os.path.join(os.path.dirname(out_path) or ".", "compile_work")
    os.makedirs(work, exist_ok=True)
    chapters, t = [], 0.0
    lst = os.path.join(work, "list.txt")
    with open(lst, "w") as f:
        for k, p in enumerate(part_paths):
            dst = os.path.join(work, f"n{k}.mp4")
            d = _normalize(p, dst, cut_end=k < len(part_paths) - 1)
            m, s = divmod(int(t), 60)
            chapters.append(f"{m}:{s:02d} {part_titles[k]}")
            t += d
            f.write(f"file '{os.path.abspath(dst)}'\n")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
                    "-c", "copy", "-movflags", "+faststart", out_path], check=True)
    return "\n".join(chapters)


if __name__ == "__main__":
    import sys
    paths = sys.argv[2:]
    print(compile_series(paths, sys.argv[1], [f"Часть {i + 1}" for i in range(len(paths))]))
