"""Series europeas de Football-Data. El pronóstico utiliza solo columnas sin C."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1] / "backups" / "market_20261216"
LEAGUES = (
    "E0 E1 E2 E3 EC SC0 SC1 SC2 SC3 D1 D2 I1 I2 SP1 SP2 F1 F2 N1 B1 P1 T1 G1".split()
)
RESERVE = LEAGUES
DEV = "1920 2021 2122".split()
TEST = ["2223"]


def fetch(item):
    season, code = item
    path = ROOT / (season + "_" + code + ".csv")
    if path.exists():
        return
    url = f"https://www.football-data.co.uk/mmz4281/{season}/{code}.csv"
    raw = subprocess.check_output(
        ["curl.exe", "--compressed", "-fsSL", "--max-time", "35", "--retry", "2", url]
    )
    if b"HomeTeam,AwayTeam" not in raw[:160]:
        raise ValueError(item)
    path.write_bytes(raw)


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        list(
            pool.map(
                fetch,
                [
                    (s, c)
                    for s in DEV + TEST
                    for c in (LEAGUES if s in DEV else RESERVE)
                ],
            )
        )
