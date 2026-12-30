"""Build the bilingual demo archive. Run before committing a demo change."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

SITE = Path(__file__).resolve().parent.parent

def package():
    with ZipFile(SITE / "thoth-demo.zip", "w") as archive:
        for name in ("index.html", "index.en.html", "LICENSE.txt"):
            if name == "LICENSE.txt":
                text = (SITE / "LICENSE-MIT-legacy.txt").read_text(encoding="utf-8")
            else:
                text = (SITE / "demo" / name).read_text(encoding="utf-8")
                text = text.replace('href="../', 'href="https://thothai.net/')
            info = ZipInfo("Thoth-Demo/" + name, date_time=(2026, 12, 30, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, text.encode(), compress_type=ZIP_DEFLATED)

if __name__ == "__main__":
    package()
