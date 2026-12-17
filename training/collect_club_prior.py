"""Fuentes históricas para estimar fuerza entre jornadas."""

from concurrent.futures import ThreadPoolExecutor
from training.collect_market import ROOT, fetch

TOP = {"E0": 17, "D1": 35, "SP1": 8, "I1": 23, "F1": 34}
TEST = "D1 SP1 I1 F1 N1 P1 B1 T1 G1".split()
CODES = ["E0", *TEST]
TRAIN = range(7, 16)
HOLD = range(16, 19)


def season(i):
    return f"{i:02d}{i+1:02d}"


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True)
    items = [(season(i), code) for i in range(7, 19) for code in CODES]
    items.extend((season(i), code) for i in range(19, 27) for code in TOP)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, items))
