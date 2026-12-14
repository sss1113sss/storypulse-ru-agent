"""Хранилище видео частей в отдельной ветке `videos` (всегда один коммит, перезаписывается).

Нужно, чтобы после финала собрать все части сериала в одно длинное видео.
"""
import os
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WT = os.path.join(ROOT, "out", "videos_wt")
BRANCH = "videos"


def _git(*args, cwd=ROOT, check=True):
    return subprocess.run(["git", *args], cwd=cwd, check=check, capture_output=True, text=True)


def _open():
    """Рабочая копия ветки videos в out/videos_wt (пустая, если ветки ещё нет)."""
    if os.path.isdir(WT):
        return WT
    os.makedirs(os.path.dirname(WT), exist_ok=True)
    r = _git("fetch", "--depth", "1", "origin", BRANCH, check=False)
    if r.returncode == 0:
        _git("worktree", "add", "--detach", WT, "FETCH_HEAD")
    else:
        _git("worktree", "add", "--detach", WT, "HEAD")
        for name in os.listdir(WT):
            if name != ".git":
                p = os.path.join(WT, name)
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    return WT


def _push(message):
    _git("config", "user.name", "storypulse-bot", cwd=WT)
    _git("config", "user.email", "bot@users.noreply.github.com", cwd=WT)
    _git("checkout", "-q", "--orphan", "tmp-videos", cwd=WT, check=False)
    _git("add", "-A", ".", cwd=WT)
    _git("commit", "-q", "--allow-empty", "-m", message, cwd=WT)
    _git("push", "-q", "-f", "origin", f"HEAD:{BRANCH}", cwd=WT)
    _git("checkout", "-q", "--detach", cwd=WT, check=False)
    _git("branch", "-D", "tmp-videos", cwd=WT, check=False)


def save_part(tag, idx, path):
    w = _open()
    d = os.path.join(w, tag)
    os.makedirs(d, exist_ok=True)
    shutil.copy(path, os.path.join(d, f"part_{idx + 1}.mp4"))
    _push(f"{tag}: часть {idx + 1}")
    print(f"Видео части сохранено для полного фильма ({tag}/part_{idx + 1}.mp4)")


def part_paths(tag, n):
    d = os.path.join(_open(), tag)
    paths = [os.path.join(d, f"part_{k + 1}.mp4") for k in range(n)]
    missing = [os.path.basename(p) for p in paths if not os.path.exists(p)]
    return paths, missing


def drop(tag):
    d = os.path.join(_open(), tag)
    if os.path.isdir(d):
        shutil.rmtree(d)
        _push(f"{tag}: собрано, удалено")
