"""Firma los hashes y nombres de los dos artefactos de una versión estable."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[1]


def sign(key, folder, version):
    if not re.fullmatch(r"(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*)){2}", version):
        raise ValueError("Versión no válida")
    files = [folder / "SofaScore.exe", folder / "dist-installer" / f"SofaScore-Setup-{version}.exe"]
    payload = dict(product="com.fraandm.sofascore", version=version,
                   files={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
    message = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return dict(payload=payload, signature=key.sign(message).hex())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--version")
    parser.add_argument("--init-public", action="store_true")
    args = parser.parse_args()
    secret = os.environ.get("SOFASCORE_SIGNING_KEY") or sys.stdin.readline().strip()
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(secret, validate=True))
    public = key.public_key().public_bytes_raw().hex()
    module = ROOT / "sofascore/update_key.py"
    if args.init_public:
        with module.open("x", encoding="ascii") as stream:
            stream.write(f'PUBLIC_KEY = bytes.fromhex("{public}")\n')
    else:
        if public not in module.read_text():
            raise ValueError("La clave no corresponde al cliente")
        manifest = sign(key, ROOT, args.version)
        (ROOT / "dist-installer/update.json").write_text(json.dumps(manifest, indent=2))
