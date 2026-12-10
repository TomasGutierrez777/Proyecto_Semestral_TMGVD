"""Comprueba el cruce de repositorios, la agregación por grupo y la fusión de estados."""
import csv
import gzip
import io
import json
import math
import struct
import subprocess
import tempfile
from pathlib import Path

from final import ejecutar, leer
from preparar_horas import RAIZ, nombre, preparar, ventana


def probar_ventana(raiz):
    horas = ventana("2024-03-01", "2024-03-02")
    cache = raiz / "horas"
    cache.mkdir()
    por_hora = {}
    for linea in (RAIZ / "datos_prueba/grupos.jsonl").read_text().splitlines():
        clave = json.loads(linea)["created_at"][:13]
        por_hora.setdefault(clave, []).append(linea)

    for h in horas:
        archivo = raiz / (nombre(h) + ".json.gz")
        with gzip.open(archivo, "wt") as entrada:
            for linea in por_hora.get(h.strftime("%Y-%m-%dT%H"), []):
                print(linea, file=entrada)
        if h == horas[0]:
            completo = archivo.read_bytes()
            archivo.write_bytes(completo[:-4])
            try:
                preparar(h, raiz, cache, None)
            except ValueError:
                assert not (cache / nombre(h)).exists()
            else:
                raise AssertionError("Una descarga incompleta fue aceptada")
            archivo.write_bytes(completo)
        preparar(h, raiz, cache, None)

    salida = raiz / "resultados"
    ejecutar([cache / nombre(h) for h in horas], salida, [], ["2024-03-01", "2024-03-02"])
    card = leer(salida / "cardinalidad.csv")
    for r in card:
        if r["metodo"] in ("Exacto", "KMV") and r["ventana"] == "total":
            esperado = {"hasta_2017": 3, "2024_marzo": 3, "2024_enero_febrero": 1, "2018_2019": 1}
            assert float(r["usuarios"]) == esperado.get(r["grupo"], 0)
        if r["metodo"] == "Exacto" and (r["ventana"], r["grupo"]) == ("2024-03-01", "hasta_2017"):
            assert int(r["usuarios"]) == 2
    doc = {r["grupo"]: int(r["usuarios_documentados"]) for r in leer(salida / "sensibilidad.csv")
           if r["ventana"] == "total"}
    assert doc["hasta_2017"] == 3 and doc["2024_marzo"] == 1
    pares = leer(salida / "intersecciones.csv")
    for r in pares:
        if r["metodo"] in ("KMV", "Exacto") and (r["grupo_a"], r["grupo_b"]) == ("hasta_2017", "2024_marzo"):
            assert float(r["interseccion"]) == 2 and float(r["jaccard"]) == 0.5
    for metodo in ("HLL", "SetSketch", "KMV"):
        estados = sorted((salida/"estados"/f"{metodo}-3072").glob("*.sketch"))
        assert len(estados) == 2
        cli = [RAIZ/"build/evaluar_grupos", "--unir", metodo, "3072"]
        consulta = subprocess.check_output([*cli, *estados], text=True)
        observados = list(csv.DictReader(io.StringIO(consulta)))
        medidos = [r for r in pares if r["metodo"]==metodo and r["bytes"]=="3072"]
        assert len(observados)==len(medidos)==28
        for o, m in zip(observados, medidos):
            for campo in ("grupo_a", "grupo_b", "interseccion", "jaccard"):
                assert o[campo]==m[campo]
        incompatible = raiz/"otro_catalogo.sketch"
        cabecera, huella, registros = estados[1].read_bytes().split(b"\n",2)
        incompatible.write_bytes(cabecera+b"\n"+b"x"*len(huella)+b"\n"+registros)
        assert subprocess.run([*cli, estados[0], incompatible], capture_output=True).returncode != 0
    union = leer(salida / "union.csv")
    assert len(pares) == 7 * 28 and len(union) == 6 * 8 and all(r["estado_igual"] == "1" for r in union)
    assert json.loads((salida / "ventana.json").read_text())["eventos_incluidos"] == 10


def hash_de_referencia(u):
    mascara = (1 << 64) - 1
    valor = u + 20240304
    valor = ((valor ^ (valor >> 30)) * 0xbf58476d1ce4e5b9) & mascara
    valor = ((valor ^ (valor >> 27)) * 0x94d049bb133111eb) & mascara
    return valor ^ (valor >> 31)


def probar_kmv(raiz):
    # Compara el estado procesado en dos días con el prefijo de un ordenamiento completo.
    for dia, inicio in [("a", 0), ("b", 500)]:
        with (raiz / (dia + ".bin")).open("wb") as f:
            for u in range(inicio, inicio + 2200):
                f.write(struct.pack("<QB", u, 0) * 2)
                if u % 2 == 0:
                    f.write(struct.pack("<QB", u, 1))
    orden = sorted((hash_de_referencia(u), u) for u in range(2700))
    for memoria in (3072, 12288):
        destino = raiz / str(memoria)
        destino.mkdir()
        subprocess.run([RAIZ / "build/evaluar_grupos", "KMV", str(memoria), destino,
                        raiz / "a.bin", raiz / "b.bin"], check=True)
        k = memoria // 8
        j = sum(u % 2 == 0 for _, u in orden[:k]) / k
        union_estimada = (k - 1) * (1 << 64) / (1 + orden[k - 1][0])
        par = leer(destino / "pares.csv")[0]
        assert math.isclose(float(par["jaccard"]), j, rel_tol=1e-10)
        assert math.isclose(float(par["interseccion"]), j * union_estimada, rel_tol=1e-10)
        assert all(r["estado_igual"] == "1" for r in leer(destino / "union.csv"))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        probar_ventana(Path(temp))
        probar_kmv(Path(temp))
    print("Prueba correcta. Agrupación por repositorios, usuarios compartidos, recuperación y unión diaria verificadas.")
