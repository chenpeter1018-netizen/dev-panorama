"""Build the offline D28 preview from an explicit list. No GitHub access."""

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
NAME = "dev-panorama-D28"
DOCS = ("README.md", "README.zh-CN.md", "ARCHITECTURE.md", "ARCHITECTURE.zh-CN.md")
START, END = "<!-- dev-panorama:docs ", "<!-- /dev-panorama:docs -->"


def manifest(root):
    names = (root / "tools/preview-files.txt").read_text("utf8").splitlines()
    if not names or names != sorted(set(names)):
        raise ValueError("Expected a sorted, unique preview file list")
    for name in names:
        parts = PurePosixPath(name).parts
        if (
            not re.fullmatch(r"[\w./-]+", name)
            or not parts
            or name.startswith("/")
            or ".." in parts
            or str(PurePosixPath(name)) != name
            or name in DOCS
        ):
            raise ValueError(f"Invalid relative path: {name}")
        path = root / name
        if any(part.startswith(".") for part in parts) and name != ".gitignore":
            raise ValueError(f"Private path: {name}")
        if path.suffix.lower() in {
            ".dpbackup",
            ".db",
            ".sqlite",
            ".sqlite3",
            ".log",
            ".key",
            ".pem",
            ".pfx",
            ".env",
            ".zip",
        }:
            raise ValueError(f"Blocked extension: {name}")
        if not path.is_file() or path.resolve() != path.absolute() or path.is_symlink():
            raise ValueError(f"Missing or redirected file: {name}")
    return names


def generate_docs(staging):
    # Rebuild managed sections from the clean distribution, never from the user's ledger.
    def cli(*args):
        return json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    "panorama/bridge.py",
                    "--home",
                    ".panorama/local",
                    "-p",
                    "dev-panorama",
                    *args,
                ],
                cwd=staging,
            )
        )

    subprocess.run(["git", "init", "-q"], cwd=staging, check=True)
    cli("init", "--root", ".", "--name", "Thoth Console")
    cli("docs", "sync", "--language", "both")
    for name in DOCS:
        source = ROOT / name
        if source.is_symlink() or source.resolve() != source:
            raise ValueError(f"Redirected document: {name}")
        text = source.read_text("utf8")
        if (
            text.count(START) != 1
            or text.count(END) != 1
            or text.index(START) > text.index(END)
        ):
            raise ValueError(f"Missing managed document section: {name}")
        prefix = text.partition(START)[0]
        suffix = text.partition(END)[2].partition("\n---")[0]
        path = staging / name
        path.write_text(
            prefix + path.read_text("utf8").rstrip() + suffix, "utf8", newline="\n"
        )
    if cli("docs", "sync", "--language", "both")["updated"]:
        raise ValueError("Generated docs changed during verification")


def check_links(folder, files):
    sys.path.insert(0, str(ROOT))
    try:
        from panorama.server import ASSETS
    finally:
        sys.path.pop(0)
    public = {url: path.relative_to(ROOT) for url, (path, _) in ASSETS.items()}
    allowed = {(folder / n).resolve() for n in files}
    if any((folder / path).resolve() not in allowed for path in public.values()):
        raise ValueError("Missing dashboard assets in package")
    for name in files:
        path = folder / name
        if path.suffix not in (".md", ".html"):
            continue
        text = path.read_text("utf8")
        if (
            name.startswith("README")
            and len(re.findall(r"!\[.*?\]\(docs/assets/.*?\)", text)) != 6
        ):
            raise ValueError(f"Expected cover plus five screenshots in {name}")
        if path.suffix == ".md":
            targets = re.findall(r"\[[^]\n]*\]\(([^)\n]+)\)", text)
        else:
            targets = re.findall(r'(?:href|src)="([^"]+)"', text)
        for ref in targets:
            if ref.startswith(("#", "https://", "http://", "mailto:")):
                continue
            local = ref.partition("#")[0]
            if name == "panorama/web/index.html" and local in public:
                local = "/" + public[local].as_posix()
            target = (
                folder / local.lstrip("/")
                if local.startswith("/")
                else path.parent / local
            ).resolve()
            if target not in allowed or not target.is_file():
                raise ValueError(f"Broken local link in {name}: {ref}")


def build():
    target = ROOT / ".panorama"
    if target.is_symlink() or target.resolve() != target:
        raise ValueError("Use a local .panorama directory")
    target.mkdir(exist_ok=True)
    output = target / (NAME + ".zip")
    names = manifest(ROOT)
    files = sorted(names + list(DOCS))
    with tempfile.TemporaryDirectory(dir=target) as tmp:
        folder = Path(tmp) / NAME
        for name in names:
            dest = folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, dest)
        generate_docs(folder)
        check_links(folder, files)
        pending = Path(tmp) / output.name
        with ZipFile(pending, "w", ZIP_DEFLATED) as archive:
            for name in files:
                data = (folder / name).read_bytes()
                if any(str(p).encode("utf8") in data for p in (ROOT, folder)):
                    raise ValueError(f"Local build path in {name}")
                archive.writestr(NAME + "/" + name, data)
        with ZipFile(pending) as archive:
            if archive.testzip() or len(archive.namelist()) != len(files):
                raise ValueError("Invalid ZIP")
        checksum = hashlib.sha256(pending.read_bytes()).hexdigest()
        digest = Path(tmp) / (output.name + ".sha256")
        digest.write_text(f"{checksum}  {output.name}\n", "ascii", newline="\n")
        pending.replace(output)
        digest.replace(output.with_suffix(".zip.sha256"))
        print(f"{output.name}  {len(files)} files  SHA-256 {checksum}")


if __name__ == "__main__":
    build()
