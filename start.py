#!/usr/bin/env python3
"""
Sezar Discord Bot - Wispbyte & Docker Startup Launcher
------------------------------------------------------
Verifies environment, locates FFmpeg (with imageio-ffmpeg fallback),
and launches main.py cleanly.
"""

import os
import platform
import shutil
import subprocess
import sys


def resolve_ffmpeg() -> str | None:
    """Locate FFmpeg via env, PATH, common paths, or imageio-ffmpeg."""
    env_path = os.environ.get("FFMPEG_PATH")
    if env_path and os.path.isfile(env_path):
        print(f"✅ FFmpeg ortam değişkeninden bulundu: {env_path}")
        return env_path

    in_path = shutil.which("ffmpeg")
    if in_path:
        print(f"✅ FFmpeg sistem PATH içinde bulundu: {in_path}")
        os.environ["FFMPEG_PATH"] = in_path
        return in_path

    if platform.system() == "Windows":
        candidates = [
            r"C:\ffmpeg\bin\ffmpeg.exe",
            r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
            r"C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe",
        ]
    else:
        candidates = [
            "/usr/bin/ffmpeg",
            "/usr/local/bin/ffmpeg",
            "/opt/ffmpeg/bin/ffmpeg",
            "/home/container/ffmpeg",
        ]

    for path in candidates:
        if os.path.isfile(path):
            print(f"✅ FFmpeg bulundu: {path}")
            os.environ["FFMPEG_PATH"] = path
            return path

    # Fallback: bundled static FFmpeg binary from imageio-ffmpeg (great for Wispbyte!)
    try:
        import imageio_ffmpeg

        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled and os.path.isfile(bundled):
            print(f"✅ FFmpeg (imageio-ffmpeg) üzerinden bulundu: {bundled}")
            os.environ["FFMPEG_PATH"] = bundled
            return bundled
    except Exception as exc:
        print(f"⚠️ imageio-ffmpeg kontrolünde hata: {exc}")

    print("❌ FFmpeg bulunamadı! Müzik özelliği çalışmayabilir.")
    return None


def main() -> None:
    print(f"🤖 Sezar Discord Bot başlatılıyor ({platform.system()} | Python {platform.python_version()})")
    resolve_ffmpeg()

    script_dir = os.path.dirname(os.path.abspath(__file__))
    main_py = os.path.join(script_dir, "main.py")

    if platform.system() == "Windows":
        sys.exit(subprocess.call([sys.executable, main_py]))
    else:
        os.execv(sys.executable, [sys.executable, main_py])


if __name__ == "__main__":
    main()
