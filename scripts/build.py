"""Gera o pacote portátil do DocBridge para o sistema atual (RNF05).

Uso, com o ambiente virtual ativado e `pip install -e .[build]`:

    python scripts/build.py

1. Roda o PyInstaller com packaging/DocBridge.spec (modo pasta) → dist/DocBridge/
2. Executa `DocBridge --diagnostico` no executável gerado e para se algum item der erro
3. Compacta: dist/DocBridge-<versão>-windows-<arq>.zip ou dist/DocBridge-<versão>-linux-<arq>.tar.gz
"""
from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "packaging" / "DocBridge.spec"
DIST = ROOT / "dist"
WORK = ROOT / "build"
APP_DIR = DIST / "DocBridge"


def version() -> str:
    text = (ROOT / "src" / "docbridge" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__ = "([^"]+)"', text).group(1)


def system_name() -> str:
    if sys.platform == "win32":
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    raise SystemExit("Sistema não suportado: o DocBridge é gerado para Windows e Linux (macOS fora do escopo).")


def arch() -> str:
    machine = platform.machine().lower()
    return {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64"}.get(machine, machine)


def run_pyinstaller() -> None:
    print("==> PyInstaller")
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", str(SPEC), "--noconfirm", "--clean", "--distpath", str(DIST), "--workpath", str(WORK)],
        check=True,
        cwd=ROOT,
    )


def run_diagnostics() -> None:
    print("==> Autodiagnóstico do executável")
    exe = APP_DIR / ("DocBridge.exe" if sys.platform == "win32" else "DocBridge")
    report = WORK / "diagnostico.txt"
    report.unlink(missing_ok=True)
    env = dict(os.environ)
    if sys.platform.startswith("linux") and not env.get("DISPLAY") and not env.get("WAYLAND_DISPLAY"):
        env["QT_QPA_PLATFORM"] = "offscreen"
    result = subprocess.run([str(exe), "--diagnostico", str(report)], env=env, timeout=300)
    if report.is_file():
        print(report.read_text(encoding="utf-8"))
    if result.returncode != 0 or not report.is_file():
        raise SystemExit(f"Autodiagnóstico falhou (código {result.returncode}). Veja o relatório acima.")


def archive() -> Path:
    print("==> Compactando")
    base = f"DocBridge-{version()}-{system_name()}-{arch()}"
    if sys.platform == "win32":
        target = DIST / f"{base}.zip"
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for path in sorted(APP_DIR.rglob("*")):
                zf.write(path, Path("DocBridge") / path.relative_to(APP_DIR))
    else:
        target = DIST / f"{base}.tar.gz"  # tar preserva a permissão de execução
        with tarfile.open(target, "w:gz") as tf:
            tf.add(APP_DIR, arcname="DocBridge")
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sem-pacote", action="store_true", help="não gera o .zip/.tar.gz")
    args = parser.parse_args()

    system_name()
    shutil.rmtree(APP_DIR, ignore_errors=True)
    run_pyinstaller()
    run_diagnostics()
    if not args.sem_pacote:
        target = archive()
        size = sum(p.stat().st_size for p in APP_DIR.rglob("*") if p.is_file())
        print(f"Pasta: {APP_DIR} ({size / 1024 / 1024:.0f} MB)")
        print(f"Pacote: {target} ({target.stat().st_size / 1024 / 1024:.0f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
