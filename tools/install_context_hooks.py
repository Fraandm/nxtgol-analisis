"""Opt in to local, offline Obsidian summaries after commits and merges."""
from pathlib import Path
import shutil
import subprocess


ROOT = Path(__file__).resolve().parents[1]
HOOK = """#!/bin/sh
# nxtgol-context v1
if test -f memory/INDEX.md; then
    python -I -c 'import sys, pathlib; sys.path.insert(0, sys.argv[1]); from summarize_project import refresh; refresh(pathlib.Path.cwd())' "$(git rev-parse --git-path hooks)/nxtgol_context" || echo "No se pudo actualizar memory/AUTO.md" >&2
fi
exit 0
"""


def install(root):
    config = subprocess.run(["git", "config", "--get", "core.hooksPath"], cwd=root,
                            stdout=subprocess.DEVNULL)
    if config.returncode != 1:
        raise ValueError("Comprueba core.hooksPath antes de instalar")
    hooks = root / ".git/hooks"
    if not hooks.is_dir() or hooks.resolve() != root.resolve() / ".git/hooks":
        raise ValueError("Se requiere un directorio local .git/hooks")
    targets = [hooks / name for name in ("post-commit", "post-merge")]
    for target in targets:
        if target.is_symlink() or (target.exists() and target.read_bytes() != HOOK.encode()):
            raise FileExistsError(target)
    copies = hooks / "nxtgol_context"
    if copies.resolve() != hooks.resolve() / copies.name or (
            copies.exists() and not (copies / ".managed").is_file()):
        raise FileExistsError(copies)
    copies.mkdir(exist_ok=True)
    (copies / ".managed").touch()
    for script in ("project_status.py", "summarize_project.py"):
        destination = copies / script
        if destination.is_symlink():
            raise FileExistsError(destination)
        shutil.copyfile(Path(__file__).with_name(script), destination)
    for target in targets:
        if not target.exists():
            with target.open("xb") as stream:
                stream.write(HOOK.encode())
        target.chmod(0o755)


if __name__ == "__main__":
    install(ROOT)
    print("Resumen local activo tras commit y merge")
