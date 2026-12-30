"""Build the Windows x64 desktop ZIP. Run after pack_preview.py with an official runtime ZIP."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from panorama.edition import BUILD

SOURCE = "dev-panorama-D28"
NAME = f"Thoth-Console-{BUILD}-windows-x64"
# https://www.python.org/downloads/release/python-31411/
RUNTIME = "python-3.14.11-embed-amd64.zip"
EXPECTED = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def assemble(folder, runtime, source):
    require_files = (ROOT / "tools/preview-files.txt").read_text("utf8").splitlines()
    docs = {"README.md", "README.zh-CN.md", "ARCHITECTURE.md", "ARCHITECTURE.zh-CN.md"}
    if digest(runtime) != EXPECTED:
        raise ValueError(f"Use the verified Python distribution {RUNTIME}")
    if digest(source) != source.with_suffix(".zip.sha256").read_text("ascii").split()[0]:
        raise ValueError("Rebuild the source ZIP")
    folder.mkdir()
    with ZipFile(source) as src:
        allowed = set(require_files) | docs
        if sorted(src.namelist()) != sorted(SOURCE + "/" + n for n in allowed):
            raise ValueError("Unexpected source package contents")
        for name in sorted(allowed):
            data = src.read(SOURCE + "/" + name)
            if name not in docs and data != (ROOT / name).read_bytes():
                raise ValueError("Source changed since packaging: " + name)
            if name.startswith(("tools/", "tests/", "start-D", ".gitignore")):
                continue
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if name == "skills/dev-panorama/SKILL.md":
                data = data.replace(b"python -B .panorama/project.py", br".\.panorama\project.cmd")
                data = data.replace(b"python -B -m panorama", br".\panorama.cmd")
            target.write_bytes(data)
    with ZipFile(runtime) as archive:
        archive.extractall(folder / "runtime")
    compiler = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    subprocess.run([
        str(compiler), "/nologo", "/codepage:65001", "/target:winexe", "/platform:x64",
        "/optimize+", r"/win32icon:tools\brand.ico", "/out:" + str(folder / "Dev Panorama.exe"),
        "/reference:System.Web.Extensions.dll", r"tools\Desktop.cs", r"tools\Update.cs",
    ], check=True, cwd=ROOT)
    (folder / "panorama.cmd").write_bytes(
        b'@echo off\r\nsetlocal DisableDelayedExpansion\r\n'
        b'"%~dp0runtime\\python.exe" -I -B -X utf8 "%~dp0panorama\\bridge.py" %*\r\nexit /b %errorlevel%\r\n'
    )
    (folder / "Diagnostics.cmd").write_bytes(
        b'@echo off\r\n"%~dp0Dev Panorama.exe" --diagnostics\r\n'
    )
    (folder / "desktop-build.txt").write_text(BUILD, "ascii")
    (folder / "START.txt").write_text(
        f"Thoth Console / 托特控制台 / {BUILD} / Windows x64\r\n\r\n"
        "完整解压到固定目录，双击 Dev Panorama.exe。右键系统托盘图标可创建快捷方式、诊断和退出。\r\n"
        "Extract the full ZIP and open Dev Panorama.exe. Right-click the tray icon for a shortcut, diagnostics or quit.\r\n"
        "http://127.0.0.1:19453/    %LOCALAPPDATA%\\Dev Panorama\\local\r\n"
        "首次升级请从旧目录迁移。备份未加密，源码单独保存。\r\n"
        "Import older source installations manually. Keep backups private and save source separately.\r\n"
        "D28.md    Diagnostics.cmd    runtime/LICENSE.txt (Python 3.14.11 and third-party notices)\r\n",
        encoding="utf-8-sig", newline="",
    )
    checks = {p.relative_to(folder).as_posix(): digest(p)
              for p in sorted(folder.rglob("*")) if p.is_file()}
    (folder / "distribution.json").write_text(json.dumps(checks, indent=2), "utf8")


def build(runtime):
    base = ROOT / ".panorama"
    if base.resolve() != base:
        raise ValueError("Use a local output directory")
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        folder = Path(tmp) / NAME
        assemble(folder, runtime, base / (SOURCE + ".zip"))
        result = Path(tmp) / (NAME + ".zip")
        with ZipFile(result, "w", ZIP_DEFLATED) as archive:
            for path in sorted(folder.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(tmp))
        with ZipFile(result) as archive:
            if archive.testzip():
                raise ValueError("Broken ZIP")
        checksum = digest(result)
        print(result.name, checksum, result.stat().st_size)
        dest = base / result.name
        result.replace(dest)
        dest.with_suffix(".zip.sha256").write_text(checksum + "  " + dest.name + "\n", "ascii")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python -I -B tools/pack_windows.py PATH/TO/" + RUNTIME)
    build(Path(sys.argv[1]))
