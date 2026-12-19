"""Punto de entrada para el ejecutable de Windows.

La interfaz web local es la opción por defecto. El modo clásico de Tkinter
sigue disponible con ``NxtGol.exe --classic`` o ``python -m sofascore gui``.

Genera el motor incrustado en NxtGol.exe con:
    python -m PyInstaller --noconfirm --clean SofaScore.spec
"""

import os
import sys
from pathlib import Path

if getattr(sys, "frozen", False) and "SOFASCORE_UPDATE_TARGET" in os.environ:
    from sofascore.updates import install
    raise SystemExit(install(Path(os.environ.pop("SOFASCORE_UPDATE_TARGET")),
                             os.environ.pop("SOFASCORE_UPDATE_TICKET")))

from sofascore.webapp import main

if __name__ == "__main__":
    raise SystemExit(main())
