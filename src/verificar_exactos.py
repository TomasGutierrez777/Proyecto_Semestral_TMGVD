"""Contrasta los CSV exactos con operaciones independientes de NumPy sobre los binarios horarios."""
import argparse
import csv
import gzip
import json
import math
import tempfile
from array import array
from pathlib import Path

import numpy as np

from final import leer
from preparar_horas import nombre, ventana

EVENTO = np.dtype([("repo", "<u8"), ("usuario", "<u8"), ("hora", "<u4")])


def cargar_catalogo(ruta, grupos):
    ids = array("Q")
    clases = bytearray()
    with gzip.open(ruta, "rt", newline="") as f:
        filas = csv.reader(f)
        next(filas)
        for repo, grupo, fuente in filas:
            ids.append(int(repo))
            clases.append(grupos[grupo] + (8 if fuente == "estimado_por_id" else 0))
    repos = np.frombuffer(ids, dtype=np.uint64)
    if np.any(repos[1:] <= repos[:-1]):
        raise ValueError("El catálogo debe tener una fila por repo en orden ascendente.")
    return repos, np.frombuffer(clases, dtype=np.uint8)


def comprobar(obtenido, esperado, contexto):
    if obtenido != esperado:
        raise ValueError(f"{contexto} dio {obtenido}, se esperaba {esperado}")


def verificar(cache, salida):
    meta = json.loads((salida/"ventana.json").read_text())
    exacto = {(r["ventana"], r["grupo"]): int(r["usuarios"]) for r in leer(salida/"cardinalidad.csv")
              if r["metodo"] == "Exacto"}
    grupos = {g:i for i, g in enumerate(g for dia, g in exacto if dia=="total")}
    repos, clase = cargar_catalogo(salida/"catalogo.csv.gz", grupos)
    comprobar(len(repos), sum(int(r["repositorios"]) for r in leer(salida/"cobertura.csv")), "Número de repositorios")
    dias = {}
    for h in ventana(meta["inicio"], meta["fin"]):
        dias.setdefault(h.date().isoformat(), []).append(h)
    exacto_doc = {(r["ventana"], r["grupo"]): int(r["usuarios_documentados"]) for r in leer(salida/"sensibilidad.csv")}
    n_eventos = 0
    with tempfile.TemporaryDirectory() as temporal:
        tmp = Path(temporal)
        for dia, horas in dias.items():
            usuarios = {g: [] for g in grupos}
            documentados = {g: [] for g in grupos}
            for h in horas:
                eventos = np.fromfile(cache/nombre(h)/"eventos.bin", dtype=EVENTO)
                n_eventos += len(eventos)
                # Buscar una vez por repo distinto de la hora, conservando el orden de cada evento.
                ids, inversa = np.unique(eventos["repo"], return_inverse=True)
                pos = np.searchsorted(repos, ids)
                if np.any(pos == len(repos)) or np.any(repos[pos] != ids):
                    raise ValueError(f"Falta un repo de {nombre(h)} en el catálogo")
                por_evento = clase[pos][inversa]
                grupo_evento = por_evento % 8
                for g, codigo in grupos.items():
                    usuarios[g].append(np.unique(eventos["usuario"][grupo_evento == codigo]))
                    documentados[g].append(np.unique(eventos["usuario"][por_evento == codigo]))
            for conjuntos, esperado, sufijo in [(usuarios, exacto, ""), (documentados, exacto_doc, "_doc")]:
                for g in grupos:
                    distintos = np.unique(np.concatenate(conjuntos[g]))
                    comprobar(len(distintos), esperado[dia, g], (dia, g, sufijo))
                    with (tmp/(g+sufijo)).open("ab") as f:
                        distintos.tofile(f)
        total = {g: np.unique(np.fromfile(tmp/g, dtype=np.uint64)) for g in grupos}
        total_doc = {g: np.unique(np.fromfile(tmp/(g+"_doc"), dtype=np.uint64)) for g in grupos}
    for g in grupos:
        comprobar(len(total[g]), exacto["total", g], g)
        comprobar(len(total_doc[g]), exacto_doc["total", g], (g, "documentados"))
    pares = [r for r in leer(salida/"intersecciones.csv") if r["metodo"]=="Exacto"]
    pares_doc = {(r["grupo_a"],r["grupo_b"]): r for r in leer(salida/"pares_documentados.csv")}
    for par in pares:
        a, b = total[par["grupo_a"]], total[par["grupo_b"]]
        comunes = len(np.intersect1d(a, b, assume_unique=True))
        clave = (par["grupo_a"], par["grupo_b"])
        comprobar(comunes, int(par["interseccion"]), clave)
        comprobar(len(a)-comunes, int(par["solo_a"]), clave)
        comprobar(len(b)-comunes, int(par["solo_b"]), clave)
        union = len(a) + len(b) - comunes
        jaccard = comunes/union if union else 1.0
        comprobar(math.isclose(jaccard, float(par["jaccard"]), rel_tol=1e-10), True, clave)
        inter_doc = len(np.intersect1d(total_doc[clave[0]], total_doc[clave[1]], assume_unique=True))
        comprobar(inter_doc, int(pares_doc[clave]["interseccion_documentada"]), clave)
    globales = len(np.unique(np.concatenate(list(total.values()))))
    referencia = next(r for r in leer(salida/"recursos.csv") if r["metodo"]=="Exacto")
    comprobar(globales, int(referencia["usuarios_globales"]), "Usuarios globales")
    comprobar(n_eventos, meta["eventos_incluidos"], "Total de eventos")
    validacion = dict(horas=meta["horas"], eventos_verificados=n_eventos, usuarios_globales=globales,
                      cardinalidades_diarias=len(dias)*len(grupos), cardinalidades_totales=len(grupos),
                      intersecciones_verificadas=len(pares), intersecciones_documentadas_verificadas=len(pares_doc))
    with tempfile.NamedTemporaryFile("w", dir=salida, delete=False) as f:
        json.dump(validacion, f, indent=2)
        f.write("\n")
    Path(f.name).replace(salida/"verificacion.json")
    print(f"Cuadran {len(exacto)} cardinalidades, el total global y {len(pares)} intersecciones.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("resultados", type=Path)
    args = parser.parse_args()
    verificar(args.cache, args.resultados)
