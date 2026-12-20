"""Refresh only the generated note. Refuse to overwrite manual content."""
import argparse
import hashlib
import os
from pathlib import Path
import tempfile

if __package__:
    from .project_status import ROOT, git, snapshot
else:
    from project_status import ROOT, git, snapshot


MARK = "<!-- nxtgol:auto:v1 -->"


def seal(body):
    digest = hashlib.sha256(body.encode("utf8")).hexdigest()
    return MARK + "\n<!-- " + digest + " -->\n" + body


def refresh(root):
    folder = root / "memory"
    if not folder.is_dir() or folder.resolve().parent != root.resolve():
        raise ValueError("Bóveda local ausente o externa")
    path = folder / "AUTO.md"
    if path.is_symlink():
        raise ValueError("AUTO.md no admite enlaces simbólicos")
    previous = path.read_text(encoding="utf8") if path.exists() else ""
    if path.exists() and previous != seal(previous.partition("\n")[2].partition("\n")[2]):
        raise ValueError("AUTO.md contiene texto manual. Se conserva intacto.")
    lines = ["# NxtGol · resumen generado", "Nota reemplazable. Edita [[STATE]] o [[TASKS]].", ""]
    lines.extend("- " + line for line in snapshot(root))
    lines.append("- Últimos commits " + " · ".join(git(root, "log", "-3", "--format=%h").splitlines()))
    lines.append("- Diagnóstico actual con `python tools/project_status.py`.")
    content = seal("\n".join(lines)+"\n")
    if content != previous:
        with tempfile.NamedTemporaryFile(dir=folder, delete=False, mode="w", encoding="utf8") as tmp:
            tmp.write(content)
        try:
            if (path.read_text(encoding="utf8") if path.exists() else "") != previous:
                raise ValueError("AUTO.md cambió durante la generación")
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    refresh(ROOT)
    if not args.quiet:
        print("Resumen actualizado en memory/AUTO.md")
