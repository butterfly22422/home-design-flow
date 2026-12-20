"""Inspect first. Only install missing components explicitly requested on the command line."""

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path.home() / ".local" / "share" / "home-design-flow"
ENV = ROOT / "cad"
EXE = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQ = Path(__file__).resolve().with_name("requirements.txt")


def blender():
    candidates = [
        os.getenv("BLENDER_BIN"),
        shutil.which("blender"),
        "/Applications/Blender.app/Contents/MacOS/Blender",
        Path.home() / "Applications/Blender.app/Contents/MacOS/Blender",
    ]
    if os.name == "nt":
        for base in ("ProgramFiles", "LOCALAPPDATA"):
            if os.environ.get(base):
                candidates.extend(
                    sorted(
                        Path(os.environ[base]).glob("Blender Foundation/Blender */blender.exe"),
                        reverse=True,
                    )
                )
        for drive in "CDEFGH":
            candidates.extend(
                Path(drive + ":/GPT/runtimes/home-design-flow").glob("blender*/blender.exe")
            )
    for p in candidates:
        if p and Path(p).is_file() and os.access(p, os.X_OK):
            try:
                check = subprocess.run(
                    [str(p), "--version"], capture_output=True, timeout=20, check=True
                )
                if check.stdout.startswith(b"Blender "):
                    return str(p)
            except (OSError, subprocess.SubprocessError):
                pass


def cad():
    candidates = [sys.executable, EXE]
    if os.name == "nt":
        candidates += [
            Path(d + ":/GPT/runtimes/home-design-flow/cad/Scripts/python.exe") for d in "CDEFGH"
        ]
    for p in candidates:
        if (
            Path(p).is_file()
            and not subprocess.run(
                [
                    str(p),
                    "-B",
                    "-c",
                    "import ezdxf,shapely,matplotlib; from importlib.metadata import version; "
                    "v=lambda n:tuple(map(int,version(n).split('.')[:2])); "
                    "exit(0 if (1,4)<=v('ezdxf')<(2,) and (2,1)<=v('shapely')<(3,) and (3,8)<=v('matplotlib')<(4,) else 1)",
                ],
                capture_output=True,
            ).returncode
        ):
            return str(p)


def install_cad():
    ROOT.mkdir(parents=True, exist_ok=True)
    if ENV.exists() and not (ENV / "pyvenv.cfg").is_file():
        raise SystemExit("已有同名非虚拟环境目录，请单独核对，未覆盖")
    if not EXE.exists():
        subprocess.run([sys.executable, "-m", "venv", str(ENV)], check=True)
    subprocess.run([str(EXE), "-m", "pip", "install", "-r", str(REQ)], check=True)


def install_blender():
    manager = {
        "Darwin": ["brew", "install", "--cask", "blender"],
        "Windows": ["winget", "install", "--exact", "--id", "BlenderFoundation.Blender"],
    }.get(platform.system())
    if not manager or not shutil.which(manager[0]):
        raise SystemExit(
            "缺少包管理器。由助手从 https://www.blender.org/download/ 获取对应系统的安装包。"
        )
    subprocess.run(manager, check=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--install", choices=["cad", "blender"], action="append", default=[])
    args = ap.parse_args()
    for name in args.install:
        if name == "cad" and not cad():
            install_cad()
        if name == "blender" and not blender():
            install_blender()
    status = dict(
        system=platform.platform(),
        python=sys.executable,
        cad=cad(),
        blender=blender(),
        codex=shutil.which("codex"),
    )
    print(json.dumps(status, ensure_ascii=False, indent=2))
    if any(not status[k] for k in args.install):
        raise SystemExit("环境尚不可用，请检查安装回执与路径")
