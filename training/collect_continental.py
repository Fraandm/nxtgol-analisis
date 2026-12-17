"""Partidos europeos de liga y fase principal continental."""

from training.collect_cups import ROOT, collect, ThreadPoolExecutor

CUPS = ("uefa.champions", "uefa.europa", "uefa.europa.conf")
LEAGUES = "eng.1 fra.1 esp.1 ger.1 ita.1 ned.1 por.1 bel.1 sco.1 tur.1 aut.1 sui.1 gre.1 den.1".split()
if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        list(
            pool.map(
                collect,
                [
                    (code, year)
                    for year in range(2019, 2027)
                    for code in (*CUPS, *LEAGUES)
                ],
            )
        )
