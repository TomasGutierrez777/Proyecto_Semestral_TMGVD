"""Resume los experimentos por cohorte. Lee exclusivamente los resultados de una ventana."""
import argparse
import json
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import numpy as np

from final import leer, guardar

METODOS = ("HLL", "SetSketch", "KMV")
PRESUPUESTOS = (3072, 12288)
ETIQUETAS = {
    "hasta_2017": "Hasta 2017", "2018_2019": "2018–2019", "2020": "2020", "2021": "2021",
    "2022": "2022", "2023": "2023", "2024_enero_febrero": "Ene–feb 2024", "2024_marzo": "Marzo 2024",
}



def numero(x, dec=0):
    return f"{float(x):,.{dec}f}".translate(str.maketrans(",.", ".,"))


def banda(j):
    if j == 0:
        return "J=0"
    if j < 0.01:
        return "0<J<0.01"
    return "0.01<=J<=0.10" if j <= 0.10 else "J>0.10"


def resumir(card, pares):
    e1, e3 = [], []
    for metodo in METODOS:
        for b in PRESUPUESTOS:
            c = [r for r in card if r["metodo"] == metodo and int(r["bytes"]) == b]
            for ventana in ("total", "dias"):
                valores = [r for r in c if (r["ventana"] == "total") == (ventana == "total") and int(r["exacto"])]
                errores = np.array([float(r["error_abs_pct"]) for r in valores])
                sesgos = [100 * float(r["diferencia_usuarios"]) / int(r["exacto"]) for r in valores]
                fila = dict(metodo=metodo, bytes=b, ventana=ventana, n=len(valores))
                for k, q in [("mediana_pct", 50), ("p95_pct", 95), ("p99_pct", 99)]:
                    fila[k] = float(np.percentile(errores, q)) if valores else ""
                fila.update(media_pct=np.mean(errores) if valores else "", sesgo_pct=np.mean(sesgos) if valores else "")
                e1.append(fila)
            p = [r for r in pares if r["metodo"] == metodo and int(r["bytes"]) == b]
            for rango in ("todos", "J=0", "0<J<0.01", "0.01<=J<=0.10", "J>0.10"):
                muestra = [r for r in p if rango == "todos" or banda(float(r["jaccard_exacto"])) == rango]
                relativos = [100*float(r["error_abs_interseccion"])/float(r["interseccion_exacto"])
                             for r in muestra if float(r["interseccion_exacto"]) > 0]
                fila = dict(metodo=metodo, bytes=b, rango=rango, pares=len(muestra))
                for metrica in ("jaccard", "interseccion", "solo_a", "solo_b"):
                    fila["mae_"+metrica] = np.mean([float(r["error_abs_"+metrica]) for r in muestra]) if muestra else ""
                fila["pares_con_interseccion"] = len(relativos)
                fila["interseccion_error_rel_medio_pct"] = np.mean(relativos) if relativos else ""
                e3.append(fila)
    return e1, e3


def figura_usuarios(destino, doc, periodo):
    datos = {r["grupo"]: r for r in doc if r["ventana"] == "total"}
    fig, ax = plt.subplots(figsize=(8.8, 4.1), layout="constrained")
    y = np.arange(len(ETIQUETAS))
    total = [int(datos[g]["usuarios_todos"]) for g in ETIQUETAS]
    documentados = [int(datos[g]["usuarios_documentados"]) for g in ETIQUETAS]
    ax.barh(y, documentados, color="#245f66", label="Con algún repo documentado")
    ax.barh(y, np.subtract(total, documentados), left=documentados, color="#c8ddd9",
            label="Solo repos con período estimado")
    for i, v in enumerate(total):
        ax.annotate(numero(v), (v, i), xytext=(4, 0), textcoords="offset points", va="center", fontsize=9)
    ax.set_yticks(y, ETIQUETAS.values())
    ax.invert_yaxis()
    ax.set_xlim(0, max(max(total)*1.22, 1))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x,_: numero(x/1e6,1)))
    ax.set_xlabel("Millones de usuarios distintos")
    ax.set_title("Usuarios por período de creación del repositorio", loc="left", weight="bold")
    ax.legend(loc="upper right", frameon=False, fontsize=9, title=periodo)
    fig.savefig(destino / "usuarios_por_grupo.png", dpi=160)
    plt.close(fig)


def figura_pares(destino, pares, periodo):
    fig, ax = plt.subplots(figsize=(7.6, 5.6), layout="constrained")
    matriz = np.full((8, 8), np.nan)
    grupos = list(ETIQUETAS)
    for r in pares:
        if r["metodo"] == "Exacto":
            i, j = grupos.index(r["grupo_a"]), grupos.index(r["grupo_b"])
            matriz[j, i] = 100*float(r["jaccard"])
    img = ax.imshow(matriz, cmap="GnBu", vmin=0, vmax=max(1,np.nanmax(matriz)), aspect="auto")
    for (j,i), valor in np.ndenumerate(matriz):
        if np.isfinite(valor):
            ax.text(i,j,numero(valor,1),ha="center",va="center",fontsize=10,
                    color="white" if valor > 0.67*img.get_clim()[1] else "#163a43")
    ax.set_xticks(range(7), list(ETIQUETAS.values())[:-1],rotation=28,ha="right")
    ax.set_yticks(range(1,8), list(ETIQUETAS.values())[1:])
    ax.set_xlim(-0.5,6.5)
    ax.set_ylim(7.5,0.5)
    ax.set_title("Usuarios compartidos entre pares de grupos", loc="left", weight="bold")
    ax.set_xlabel(f"Jaccard exacto (%)  ·  {periodo}")
    fig.colorbar(img, ax=ax, shrink=0.7, label="% de la unión")
    fig.savefig(destino / "solapamiento.png", dpi=160)
    plt.close(fig)


def figura_errores(destino, e1, e3, periodo):
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 3.9), layout="constrained")
    y = np.arange(len(METODOS))
    for ax, filas, campo, titulo in [
        (axs[0],[r for r in e1 if r["ventana"]=="total"],"media_pct","Usuarios distintos por grupo"),
        (axs[1],[r for r in e3 if r["rango"]=="todos"],"interseccion_error_rel_medio_pct","Usuarios compartidos por par"),
    ]:
        for i,b in enumerate(PRESUPUESTOS):
            v = [next(r[campo] for r in filas if r["metodo"]==m and r["bytes"]==b) for m in METODOS]
            ax.barh(y+(i-0.5)*0.34, [np.nan if x=="" else x for x in v],height=0.31,
                    color=("#9dbeb8","#275964")[i], label=f"{b//1024} KiB")
        ax.set_yticks(y,METODOS)
        ax.invert_yaxis()
        ax.set_title(titulo, loc="left",weight="bold",fontsize=12)
        ax.set_xlabel("Error relativo absoluto medio (%)")
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x,_: numero(x,1)))
    axs[1].legend(frameon=False)
    fig.suptitle(periodo, x=0.01, ha="left", fontsize=11, color="#455855")
    fig.savefig(destino/"error_por_metodo.png",dpi=160)
    plt.close(fig)


def generar(d, destino):
    meta = json.loads((d/"ventana.json").read_text())
    periodo = f"{int(meta['inicio'][-2:])}–{int(meta['fin'][-2:])} de marzo de 2024 (UTC)"
    card, pares, cob, recursos, doc, uniones = [leer(d/(n+".csv")) for n in
        ("cardinalidad","intersecciones","cobertura","recursos","sensibilidad","union")]
    e1, e3 = resumir(card, pares)
    guardar(destino/"resumen_cardinalidad.csv", e1)
    guardar(destino/"resumen_pares.csv", e3)
    plt.rcParams.update({"axes.spines.right":False,"axes.spines.top":False,"axes.labelcolor":"#344443",
                         "text.color":"#253836","font.size":10, "axes.titlepad":10})
    figura_usuarios(destino, doc, periodo)
    figura_pares(destino, pares, periodo)
    figura_errores(destino, e1, e3, periodo)
    repos = sum(int(r["repositorios"]) for r in cob)
    estimados = sum(int(r["repositorios"]) for r in cob if r["fuente"]=="estimado_por_id")
    exacto = next(r for r in recursos if r["metodo"]=="Exacto")
    pexact = [r for r in pares if r["metodo"]=="Exacto"]
    max_par = max(pexact,key=lambda r:float(r["interseccion"]))
    relacionadas = [r for r in doc if r["ventana"]=="total"]
    lineas = [
        f"# Usuarios de repositorios de GitHub · {periodo}", "",
        f"Los {numero(meta['eventos_incluidos'])} eventos incluidos corresponden a **{numero(exacto['usuarios_globales'])} cuentas distintas** "
        f"en {numero(repos)} repositorios con actividad en la ventana. Un usuario puede aparecer en varios grupos.", "",
        f"GH Archive aportó {meta['horas']} archivos horarios ({numero(meta['bytes_gzip']/1e9,2)} GB comprimidos), "
        f"con {numero(meta['eventos_leidos'])} eventos. Se excluyeron {numero(meta['bots'])} eventos de cuentas con sufijo `[bot]` "
        f"y {numero(meta['invalidos'])} registros inválidos.", "",
        "## Participación por período de creación", "",
        f"{numero(repos-estimados)} repositorios ({numero(100*(repos-estimados)/repos,2)} %) tienen un período respaldado por "
        f"metadatos o un evento de creación. Para {numero(estimados)} se usó el identificador numérico del repositorio. "
        "La columna de usuarios con fecha documentada repite el conteo exacto después de excluir esos repositorios.", "",
        "| Creación del repositorio | Repositorios | Usuarios distintos | Usuarios con fecha del repo documentada |",
        "|---|---:|---:|---:|",
    ]
    for r in relacionadas:
        g = r["grupo"]
        nr = sum(int(x["repositorios"]) for x in cob if x["grupo"]==g)
        lineas.append(f"| {ETIQUETAS[g]} | {numero(nr)} | {numero(r['usuarios_todos'])} | {numero(r['usuarios_documentados'])} |")
    lineas += ["", "El par con más usuarios compartidos fue "
        f"**{ETIQUETAS[max_par['grupo_a']]} y {ETIQUETAS[max_par['grupo_b']]}**, con {numero(max_par['interseccion'])} cuentas "
        f"y Jaccard de {numero(100*float(max_par['jaccard']),2)} %. Jaccard divide la intersección por la unión.", "",
        "## Exactitud y recursos", "", "Cada media de cardinalidad da el mismo peso a los ocho grupos. Para Jaccard e intersección, "
        "cada uno de los 28 pares tiene el mismo peso. La tasa mide la actualización directa desde bloques de eventos ya clasificados. "
        "El pico de RAM comprende el proceso evaluador, con sus estados directos, diarios y acumulados.", "",
        "| Método | KiB por grupo | Error medio de cardinalidad | MAE de Jaccard | MAE de intersección (usuarios) | Millones de eventos/s | Pico RAM (MiB) |",
        "|---|---:|---:|---:|---:|---:|---:|",
        f"| Exacto | variable | 0 % | 0 | 0 | {numero(float(exacto['eventos_por_segundo_directo'])/1e6,2)} | {numero(float(exacto['rss_kib'])/1024,1)} |",
    ]
    for b in PRESUPUESTOS:
        for m in METODOS:
            x=next(r for r in e1 if r["ventana"]=="total" and r["metodo"]==m and r["bytes"]==b)
            y=next(r for r in e3 if r["rango"]=="todos" and r["metodo"]==m and r["bytes"]==b)
            z=next(r for r in recursos if r["metodo"]==m and int(r["bytes"])==b)
            lineas.append(f"| {m} | {b//1024} | {numero(x['media_pct'],2)} % | {numero(y['mae_jaccard'],4)} | "
                          f"{numero(y['mae_interseccion'])} | {numero(float(z['eventos_por_segundo_directo'])/1e6,2)} | {numero(float(z['rss_kib'])/1024,1)} |")
    validacion = leer(d/"validacion_id.csv")
    comparados = sum(int(r["repositorios"]) for r in validacion)
    coinciden = sum(int(r["repositorios"]) for r in validacion if r["grupo_documentado"]==r["grupo_por_id"])
    precio = 12288
    mejor_c = min((r for r in e1 if r["bytes"]==precio and r["ventana"]=="total"),key=lambda r:r["media_pct"])
    mejor_p = min((r for r in e3 if r["bytes"]==precio and r["rango"]=="todos"),key=lambda r:r["mae_interseccion"])
    j = [float(r["jaccard"]) for r in pexact]
    hll = [r for r in pares if r["metodo"]=="HLL" and int(r["bytes"])==precio]
    kmv = {(r["grupo_a"],r["grupo_b"]):r for r in pares if r["metodo"]=="KMV" and int(r["bytes"])==precio}
    lineas += ["", f"Con 12 KiB, **{mejor_c['metodo']}** obtuvo el menor error medio de cardinalidad y **{mejor_p['metodo']}** "
               f"el menor error absoluto medio de intersección. La unión de los días reprodujo los registros del cálculo directo en "
               f"{sum(r['estado_igual']=='1' for r in uniones)} de {len(uniones)} comparaciones. Para conservar los ocho sketches de un día "
               "se necesitan 24 o 96 KiB de registros por método. Los índices para clasificar repositorios se miden aparte.", "",
               "## Alcance de la comparación", "",
               f"Los Jaccard exactos abarcaron de {numero(min(j),3)} a {numero(max(j),3)}. La propuesta anticipaba un cruce HLL–KMV "
               "cerca de J = 0,17 bajo conjuntos de igual tamaño y errores independientes. La tabla compara los errores de intersección "
               "de ambos métodos con 12 KiB en los pares observados.", "",
               "| Jaccard exacto | Pares | Menor error con HLL | Menor error con KMV | Empates |",
               "|---|---:|---:|---:|---:|"]
    for lado in [True,False]:
        seleccion = [r for r in hll if (float(r["jaccard_exacto"])<0.17)==lado]
        a = sum(float(r["error_abs_interseccion"])<float(kmv[r["grupo_a"],r["grupo_b"]]["error_abs_interseccion"]) for r in seleccion)
        b = sum(float(r["error_abs_interseccion"])>float(kmv[r["grupo_a"],r["grupo_b"]]["error_abs_interseccion"]) for r in seleccion)
        lineas.append(f"| {'J < 0,17' if lado else 'J ≥ 0,17'} | {len(seleccion)} | {a} | {b} | {len(seleccion)-a-b} |")
    lineas += ["", "El cruce teórico no puede localizarse con precisión a partir de estos 28 pares. Los resultados corresponden a "
               "una ventana de actividad pública y una semilla fija. Las pruebas por día comparten usuarios. "
               "La referencia exacta cabe en la máquina utilizada y permite comprobar el error observado de cada método. "
               "Los sketches aportan estados de tamaño fijo que se pueden transferir y unir entre días.", "",
               f"La clasificación previa tomó {numero(meta['segundos_clasificacion'],1)} s y el clasificador alcanzó "
               f"{numero(meta['rss_clasificacion_kib']/1024,1)} MiB. Los catálogos externos incorporados cubren repositorios de la primera semana. "
               "Para los demás se aprovecharon los metadatos de toda la ventana y los cortes por ID. Excluir los períodos inferidos "
               "también cambia la población observada, por lo que la diferencia entre ambos conteos no mide el error de clasificación.", ""]
    if comparados:
        lineas += [f"Al aplicar los cortes por ID a los {numero(comparados)} repositorios con período documentado, "
                   f"{numero(coinciden)} quedaron en el mismo grupo y {numero(comparados-coinciden)} cambiaron. "
                   "Este contraste es descriptivo. Los cortes se calibraron con fechas conocidas y algunos cruces por nombre "
                   "usaron la compatibilidad del ID como filtro.", ""]
    comprobacion = d/"verificacion.json"
    if comprobacion.is_file():
        v = json.loads(comprobacion.read_text())
        lineas.extend([f"Una segunda implementación ordenó los identificadores de usuario y verificó "
                       f"{v['cardinalidades_diarias']} conteos diarios, los ocho totales y las {v['intersecciones_verificadas']} "
                       "intersecciones sobre los binarios horarios. [Verificación](verificacion.json)", ""])
    lineas.extend(["## Gráficos y datos", "",
                   "[Usuarios por grupo](usuarios_por_grupo.png) · [Usuarios compartidos](solapamiento.png) · [Errores por método](error_por_metodo.png)",
                   "", "[Cardinalidades](cardinalidad.csv) · [Intersecciones](intersecciones.csv) · [Recursos](recursos.csv) · [Cobertura](cobertura.csv)", ""])
    (destino/"RESULTADOS.md").write_text("\n".join(lineas))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resultados", type=Path)
    carpeta = parser.parse_args().resultados
    with tempfile.TemporaryDirectory(dir=carpeta) as temp:
        preparar = Path(temp)
        generar(carpeta, preparar)
        for archivo in preparar.iterdir():
            archivo.replace(carpeta / archivo.name)
