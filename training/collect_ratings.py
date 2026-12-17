"""Football-Data. Extraer solo resultados, sin cuotas ni estadísticas del objetivo."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess

DATA = Path(__file__).resolve().parents[1]/"backups"/"ratings_20261216"
TRAIN = "AUT DNK NOR SWE RUS MEX USA JPN ARG BRA".split()
TEST = "CHN FIN IRL POL ROU SWZ".split()
URL = "https://football-data.co.uk/new/{}.csv"


def fetch(code):
    path = DATA/(code+".csv")
    if path.exists():
        return
    raw = subprocess.check_output(["curl.exe","--compressed","-fsSL","--retry","2","--max-time","45",URL.format(code)])
    if b"Home,Away,HG,AG" not in raw[:200]:
        raise ValueError(code)
    path.write_bytes(raw)


if __name__ == "__main__":
    DATA.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(fetch, TRAIN+TEST))
