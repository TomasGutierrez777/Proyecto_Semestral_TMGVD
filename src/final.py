"""Clasifica la ventana completa antes de construir sketches por grupo y día UTC."""
import argparse
import csv
import gzip
import hashlib
import json
import platform
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from preparar_horas import RAIZ, nombre, ventana

BASE = RAIZ / "catalogos/catalogo_repos_periodo_creacion_2024-03-01_a_07.csv.gz"
ADICIONALES = RAIZ / "catalogos/fechas_creacion_adicionales_2024-03-01_a_07.csv.gz"


def clasificar(horas, trabajo, catalogos):
    with tempfile.TemporaryFile() as fuentes:
        for archivo in catalogos:
            abrir = gzip.open if archivo.suffix == ".gz" else open
            with abrir(archivo, "rb") as entrada:
                campos = entrada.readline().strip()
                esquemas = (b"repo_id,periodo_creacion,fuente_periodo", b"repo_id,fecha_creacion_utc,fuente")
                if campos not in esquemas:
                    raise ValueError(f"Esquema de catálogo desconocido en {archivo}")
                shutil.copyfileobj(entrada, fuentes)
        fuentes.seek(0)
        subprocess.run([RAIZ/"build/clasificar", trabajo, *horas], stdin=fuentes, check=True)


def leer(ruta):
    with ruta.open(newline="") as f:
        return list(csv.DictReader(f))


def guardar(ruta, filas):
    with ruta.open("w", newline="") as f:
        w = csv.DictWriter(f, filas[0].keys())
        w.writeheader()
        w.writerows(filas)


def medir(temporales, salida, dias, huella):
    card, pares, uniones, recursos = [], [], [], []
    dias_bin = [temporales / (dia + ".bin") for dia in dias]
    mediciones = [("Exacto", 0), ("ExactoDocumentado", 0)]
    mediciones += [(m, b) for b in (3072, 12288) for m in ("HLL","SetSketch","KMV")]
    (salida/"estados").mkdir()
    for metodo, presupuesto in mediciones:
        destino = temporales / f"{metodo}-{presupuesto}"
        destino.mkdir()
        print(f"Evaluando {metodo} con {presupuesto} bytes", flush=True)
        subprocess.run([RAIZ/"build/evaluar_grupos", metodo, str(presupuesto), destino, *dias_bin],
                       env=dict(os.environ, TMGVD_CATALOGO_SHA256=huella), check=True)
        if presupuesto:
            shutil.move(destino/"estados", salida/"estados"/f"{metodo}-{presupuesto}")
        for nombre_csv, acumulador in [("card",card), ("pares",pares), ("union",uniones), ("recursos",recursos)]:
            for fila in leer(destino / (nombre_csv + ".csv")):
                acumulador.append(dict(metodo=metodo, bytes=presupuesto, **fila))
    verdad = {(r["ventana"], r["grupo"]):int(r["usuarios"]) for r in card if r["metodo"]=="Exacto"}
    for r in card:
        exacto = verdad[r["ventana"],r["grupo"]]
        delta = float(r["usuarios"]) - exacto
        r.update(exacto=exacto, diferencia_usuarios=delta, error_abs_pct=100*abs(delta)/exacto if exacto else "")
    verdad_pares = {(r["grupo_a"],r["grupo_b"]):r.copy() for r in pares if r["metodo"]=="Exacto"}
    for r in pares:
        ref = verdad_pares[r["grupo_a"],r["grupo_b"]]
        for k in ["interseccion","jaccard","solo_a","solo_b"]:
            r[k+"_exacto"] = ref[k]
            r["error_abs_"+k] = abs(float(r[k])-float(ref[k]))
    sensibilidad = []
    for r in card:
        if r["metodo"] == "ExactoDocumentado":
            n, total = int(r["usuarios"]), r["exacto"]
            sensibilidad.append(dict(ventana=r["ventana"], grupo=r["grupo"], usuarios_todos=total,
                                     usuarios_documentados=n, usuarios_solo_en_repos_estimados=total-n))
    pares_doc = [
        dict(grupo_a=r["grupo_a"], grupo_b=r["grupo_b"], interseccion_todos=r["interseccion_exacto"],
             interseccion_documentada=r["interseccion"], jaccard_todos=r["jaccard_exacto"], jaccard_documentado=r["jaccard"])
        for r in pares if r["metodo"] == "ExactoDocumentado"
    ]
    guardar(salida / "sensibilidad.csv", sensibilidad)
    guardar(salida / "pares_documentados.csv", pares_doc)
    card = [r for r in card if r["metodo"] != "ExactoDocumentado"]
    pares = [r for r in pares if r["metodo"] != "ExactoDocumentado"]
    for r in recursos:
        if r["metodo"] in ("Exacto", "ExactoDocumentado"):
            r["segundos_merge"] = ""
        r["eventos_por_segundo_directo"] = int(r["eventos"])/float(r["segundos_directo"]) if float(r["segundos_directo"]) else ""
    for nombre_csv, filas in [("cardinalidad",card),("intersecciones",pares),("union",uniones),("recursos",recursos)]:
        guardar(salida / (nombre_csv+".csv"),filas)


def ejecutar(horas, salida, catalogos, dias):
    if salida.exists():
        raise FileExistsError(f"La salida ya existe: {salida}. Elija una ruta nueva.")
    salida.parent.mkdir(parents=True,exist_ok=True)
    for h in horas:
        for archivo in ("conteos","fechas.csv","eventos.bin","origen"):
            if not (h/archivo).is_file():
                raise FileNotFoundError(f"Hora aún sin preparar: {h.name}/{archivo}")
    with tempfile.TemporaryDirectory(dir=salida.parent) as temp:
        trabajo=Path(temp)
        publicar=trabajo/"resultados"
        publicar.mkdir()
        conteos = [list(map(int,(h/"conteos").read_text().strip().split(","))) for h in horas]
        totales = list(map(sum, zip(*conteos)))
        if totales[3] == 0:
            raise ValueError("La ventana no contiene eventos con actores incluidos.")
        if any(leidos != bots + invalidos + incluidos for leidos, bots, invalidos, incluidos in conteos):
            raise ValueError("Los conteos horarios no cuadran con los eventos leídos.")
        bruto_bytes = sum(int((h/"origen").read_text().split(",")[1]) for h in horas)
        inicio = time.perf_counter()
        clasificar(horas,trabajo,catalogos)
        segundos_clasificar = time.perf_counter()-inicio
        cobertura=leer(trabajo/"cobertura.csv")
        if sum(int(r["eventos"]) for r in cobertura)!=totales[3]:
            raise ValueError("La clasificación no preservó el total de eventos")
        shutil.move(trabajo/"cobertura.csv",publicar/"cobertura.csv")
        shutil.move(trabajo/"validacion_id.csv", publicar/"validacion_id.csv")
        with (trabajo/"catalogo.csv").open("rb") as bruto, (publicar/"catalogo.csv.gz").open("wb") as f:
            with gzip.GzipFile(filename="", fileobj=f, mode="wb", compresslevel=4, mtime=0) as gz:
                shutil.copyfileobj(bruto, gz)
        with (publicar/"catalogo.csv.gz").open("rb") as f:
            huella = hashlib.file_digest(f, "sha256").hexdigest()
        medir(trabajo,publicar,dias,huella)
        recursos=leer(publicar/"recursos.csv")
        for r in recursos:
            esperado=sum(int(c["eventos"]) for c in cobertura if c["fuente"]!="estimado_por_id") if r["metodo"]=="ExactoDocumentado" else totales[3]
            if int(r["eventos"])!=esperado:
                raise ValueError("El flujo medido difiere de los eventos clasificados")
        manifest=dict(inicio=dias[0],fin=dias[-1],dias=len(dias),horas=len(horas),bytes_gzip=bruto_bytes,
                      eventos_leidos=totales[0],bots=totales[1],invalidos=totales[2],eventos_incluidos=totales[3],
                      segundos_clasificacion=segundos_clasificar, rss_clasificacion_kib=int((trabajo/"rss_clasificar").read_text()),
                      catalogo_sha256=huella, semilla=20240304,plataforma=platform.platform(),catalogos=[p.name for p in catalogos])
        (publicar/"ventana.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+"\n")
        publicar.rename(salida)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("salida", type=Path)
    p.add_argument("--inicio",default="2024-03-01")
    p.add_argument("--fin",default="2024-03-31")
    p.add_argument("--catalogo",action="append",type=Path,help="Reemplaza los catálogos semanales predeterminados. Repetible.")
    args=p.parse_args()
    horas=ventana(args.inicio,args.fin)
    dias=sorted({h.date().isoformat() for h in horas})
    ejecutar([args.cache/nombre(h) for h in horas],args.salida,args.catalogo or [BASE, ADICIONALES],dias)


if __name__=="__main__":
    main()
