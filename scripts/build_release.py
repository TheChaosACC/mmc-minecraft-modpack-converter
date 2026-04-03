from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from pathlib import Path


def run(command: list[str], cwd: Path) -> None:
    print("+", " ".join(command))
    subprocess.run(command, cwd=cwd, check=True)


def executable_name(base: str) -> str:
    if sys.platform.startswith("win"):
        return f"{base}.exe"
    return base


def platform_tag() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower().replace(" ", "_")
    return f"{system}-{machine}"


def write_bundle_readme(path: Path) -> None:
    path.write_text(
        """
Modpack Converter Web UI (Standalone)
=====================================

1. Run the executable in this folder:
   - Linux/macOS: ./modpack-converter-web
   - Windows: modpack-converter-web.exe

2. The app starts a local server and opens your browser automatically.

3. If browser does not open, visit:
   http://127.0.0.1:8765

4. Keep the app window open while using the web UI.

5. Stop with Ctrl+C in the terminal window.
""".strip()
        + "\n",
        encoding="utf-8",
    )


def write_start_scripts(bundle_dir: Path, exe: str) -> None:
    sh_path = bundle_dir / "start-webui.sh"
    sh_path.write_text(
        f"#!/usr/bin/env bash\nset -euo pipefail\nDIR=\"$(cd \"$(dirname \"$0\")\" && pwd)\"\n\"$DIR/{exe}\" --host 127.0.0.1 --port 8765 --open-browser\n",
        encoding="utf-8",
    )
    sh_path.chmod(0o755)

    bat_path = bundle_dir / "start-webui.bat"
    bat_path.write_text(
        f"@echo off\r\nset DIR=%~dp0\r\n\"%DIR%\\{exe}\" --host 127.0.0.1 --port 8765 --open-browser\r\n",
        encoding="utf-8",
    )


def write_source_bundle_scripts(bundle_dir: Path) -> None:
    sh_path = bundle_dir / "start-webui.sh"
    sh_path.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "DIR=\"$(cd \"$(dirname \"$0\")\" && pwd)\"\n"
        "cd \"$DIR\"\n"
        "if [ ! -d .venv ]; then python3 -m venv .venv; fi\n"
        "./.venv/bin/python -m ensurepip --upgrade\n"
        "./.venv/bin/python -m pip install --upgrade pip\n"
        "./.venv/bin/python -m pip install -e .\n"
        "PYTHONPATH=src ./.venv/bin/python -m modpack_converter.webui --host 127.0.0.1 --port 8765 --open-browser\n",
        encoding="utf-8",
    )
    sh_path.chmod(0o755)

    bat_path = bundle_dir / "start-webui.bat"
    bat_path.write_text(
        "@echo off\r\n"
        "set DIR=%~dp0\r\n"
        "cd /d \"%DIR%\"\r\n"
        "if not exist .venv (py -3 -m venv .venv)\r\n"
        ".venv\\Scripts\\python.exe -m ensurepip --upgrade\r\n"
        ".venv\\Scripts\\python.exe -m pip install --upgrade pip\r\n"
        ".venv\\Scripts\\python.exe -m pip install -e .\r\n"
        "set PYTHONPATH=src\r\n"
        ".venv\\Scripts\\python.exe -m modpack_converter.webui --host 127.0.0.1 --port 8765 --open-browser\r\n",
        encoding="utf-8",
    )


def create_source_bundle(root: Path, release_root: Path) -> tuple[Path, Path]:
    bundle_name = f"modpack-converter-web-source-{platform_tag()}"
    bundle_dir = release_root / bundle_name
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir)
    bundle_dir.mkdir(parents=True, exist_ok=True)

    shutil.copytree(root / "src", bundle_dir / "src")
    shutil.copy2(root / "pyproject.toml", bundle_dir / "pyproject.toml")
    shutil.copy2(root / "README.md", bundle_dir / "README.md")
    write_source_bundle_scripts(bundle_dir)

    (bundle_dir / "README-BUNDLE.txt").write_text(
        """
Portable Source Bundle
======================

Use start-webui.sh (Linux/macOS) or start-webui.bat (Windows).
On first run it creates a local virtual environment, installs dependencies,
and launches the web UI.

Requirements on target machine:
- Python 3.10+
- Internet access for first-time dependency install
""".strip()
        + "\n",
        encoding="utf-8",
    )

    archive_base = release_root / bundle_name
    zip_path = Path(f"{archive_base}.zip")
    if zip_path.exists():
        zip_path.unlink()
    shutil.make_archive(str(archive_base), "zip", root_dir=bundle_dir)
    return bundle_dir, zip_path


def can_build_pyinstaller() -> tuple[bool, str]:
    if shutil.which("pyinstaller") is None:
        return False, "PyInstaller not installed"
    if sys.platform.startswith("linux") and shutil.which("objdump") is None:
        return False, "objdump not found (install binutils)"
    return True, ""


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    entry_script = root / "scripts" / "run_webui.py"
    dist_dir = root / "dist"
    release_root = root / "release"

    can_build, reason = can_build_pyinstaller()
    if not can_build:
        print(f"Standalone build unavailable: {reason}")
        print("Creating portable source bundle instead...")
        bundle_dir, zip_path = create_source_bundle(root, release_root)
        print("\nPortable bundle created:")
        print(f"- Folder: {bundle_dir}")
        print(f"- Zip: {zip_path}")
        return 0

    try:
        run(
            [
                "pyinstaller",
                "--noconfirm",
                "--clean",
                "--onefile",
                "--name",
                "modpack-converter-web",
                str(entry_script),
            ],
            cwd=root,
        )
    except subprocess.CalledProcessError as exc:
        print(f"Standalone build failed: {exc}")
        print("Creating portable source bundle instead...")
        bundle_dir, zip_path = create_source_bundle(root, release_root)
        print("\nPortable bundle created:")
        print(f"- Folder: {bundle_dir}")
        print(f"- Zip: {zip_path}")
        return 0

    exe = executable_name("modpack-converter-web")
    built_exe = dist_dir / exe
    if not built_exe.exists():
        raise FileNotFoundError(f"Build output not found: {built_exe}")

    bundle_name = f"modpack-converter-web-{platform_tag()}"
    bundle_dir = release_root / bundle_name
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir)
    bundle_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy2(built_exe, bundle_dir / exe)
    write_start_scripts(bundle_dir, exe)
    write_bundle_readme(bundle_dir / "README.txt")

    archive_base = release_root / bundle_name
    if (release_root / f"{bundle_name}.zip").exists():
        (release_root / f"{bundle_name}.zip").unlink()
    shutil.make_archive(str(archive_base), "zip", root_dir=bundle_dir)

    print("\nRelease bundle created:")
    print(f"- Folder: {bundle_dir}")
    print(f"- Zip: {archive_base}.zip")
    print("Share the zip with friends on the same OS/architecture.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
