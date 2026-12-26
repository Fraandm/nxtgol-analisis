"""Comparaciones estadísticas para el laboratorio de Monte Carlo."""

from statistics import NormalDist

import numpy as np


_NOMBRES = ("shots", "shots_on_target", "goals", "corners", "cards", "fouls", "saves")


def compare(a, b, *, families=1):
    """Compara dos muestras independientes; controla el error familiar al 1 %.

    Las columnas corresponden a siete magnitudes locales, visitantes y totales.
    Los límites usan errores estándar estimados y corrección de Bonferroni.
    """
    matrices = []
    for nombre, matriz in (("a", a), ("b", b)):
        if not isinstance(matriz, np.ndarray) or matriz.dtype != np.uint32:
            raise ValueError(f"{nombre} debe ser una matriz numpy uint32")
        if matriz.ndim != 2 or matriz.shape[1] != 21 or matriz.shape[0] < 50000:
            raise ValueError(f"{nombre} debe tener forma (n, 21), con n >= 50000")
        matrices.append(matriz.astype(np.float64))
    x, y = matrices
    # 21 medias, 21 varianzas, 21 distribuciones, 3 resultados y 7 correlaciones.
    alpha = 0.01 / (73 * families)
    limite = NormalDist().inv_cdf(1 - alpha / 2)
    failures = []

    def evaluar(nombre, valor_a, valor_b, se):
        diferencia = abs(float(valor_a) - float(valor_b))
        if se == 0:
            estadistico = 0.0 if diferencia == 0 else None
            falla = diferencia != 0
        else:
            estadistico = diferencia / float(se)
            falla = estadistico > limite
        if falla:
            failures.append(nombre)
        return {"a": float(valor_a), "b": float(valor_b),
                "error_estandar": float(se), "z": estadistico}

    medias = {}
    varianzas = {}
    distribuciones = {}
    # DKW en cada muestra y desigualdad triangular, válida para conteos discretos.
    margen = sum(np.sqrt(np.log(4 / alpha) / (2 * len(z))) for z in (x, y))
    for i in range(21):
        nombre = ("local", "visitante", "total")[i // 7] + "." + _NOMBRES[i % 7]
        _, indices = np.unique(np.concatenate((a[:, i], b[:, i])), return_inverse=True)
        bins = int(indices.max()) + 1
        ca = np.bincount(indices[:len(a)], minlength=bins).cumsum() / len(a)
        cb = np.bincount(indices[len(a):], minlength=bins).cumsum() / len(b)
        distancia = float(np.abs(ca - cb).max())
        distribuciones[nombre] = distancia
        if distancia > margen:
            failures.append(nombre + ".distribucion")
        u, v = x[:, i], y[:, i]
        ma, mb = u.mean(), v.mean()
        da, db = u - ma, v - mb
        va, vb = np.mean(da ** 2), np.mean(db ** 2)
        medias[nombre] = evaluar(nombre + ".media", ma, mb,
                                  np.sqrt(va / len(u) + vb / len(v)))
        # Var[(X-mu)^2] / n estima el error estándar de la varianza.
        sea = max(0.0, np.mean(da ** 4) - va ** 2) / len(u)
        seb = max(0.0, np.mean(db ** 4) - vb ** 2) / len(v)
        varianzas[nombre] = evaluar(nombre + ".varianza", va, vb, np.sqrt(sea + seb))

    resultados = {}
    for nombre, operador in (("1", np.greater), ("X", np.equal), ("2", np.less)):
        pa = float(np.mean(operador(x[:, 2], x[:, 9])))
        pb = float(np.mean(operador(y[:, 2], y[:, 9])))
        se = np.sqrt(pa * (1 - pa) / len(x) + pb * (1 - pb) / len(y))
        resultados[nombre] = evaluar("1X2." + nombre, pa, pb, se)

    def correlacion(matriz, i):
        u = matriz[:, i] - matriz[:, i].mean()
        v = matriz[:, i + 7] - matriz[:, i + 7].mean()
        su, sv = np.sqrt(np.mean(u * u)), np.sqrt(np.mean(v * v))
        if su == 0 or sv == 0:
            return None, None
        u, v = u / su, v / sv
        r = np.mean(u * v)
        # Función de influencia: válida también para distribuciones no normales.
        influencia = u * v - r * (u * u + v * v) / 2
        return float(r), float(np.mean(influencia * influencia) / len(matriz))

    correlaciones = {}
    for i, nombre in enumerate(_NOMBRES):
        ra, ea = correlacion(x, i)
        rb, eb = correlacion(y, i)
        if ra is None or rb is None:
            if (ra is None) != (rb is None):
                failures.append("correlacion." + nombre + ".indefinida")
            correlaciones[nombre] = {"a": ra, "b": rb, "error_estandar": None, "z": None}
        else:
            correlaciones[nombre] = evaluar("correlacion." + nombre, ra, rb, np.sqrt(ea + eb))

    return {"failures": failures, "filas": {"a": len(x), "b": len(y)},
            "alfa_familiar": 0.01, "limite_z": limite, "medias": medias,
            "varianzas": varianzas, "probabilidades_1x2": resultados,
            "correlaciones": correlaciones, "distancias_cdf": distribuciones,
            "limite_cdf": float(margen)}
