"""Extrae en paralelo y publica una hora sólo después de verificar el gzip completo."""
import argparse
import filecmp
import fcntl
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def ventana(inicio, fin):
    primero = datetime.combine(date.fromisoformat(inicio), time.min, timezone.utc)
    ultimo = datetime.combine(date.fromisoformat(fin), time.min, timezone.utc)
    if not datetime(2024, 3, 1, tzinfo=timezone.utc) <= primero <= ultimo < datetime(2024, 4, 1, tzinfo=timezone.utc):
        raise ValueError("La clasificación se calibró para marzo de 2024.")
    return [primero + timedelta(hours=h) for h in range(24 * ((ultimo - primero).days + 1))]


def nombre(fecha):
    return f"{fecha:%Y-%m-%d}-{fecha.hour}"


def preparar(fecha, datos, cache, existentes):
    clave = nombre(fecha)
    ruta = datos / (clave + ".json.gz")
    destino = cache / clave
    def firma():
        stat = ruta.stat()
        return f"v1,{stat.st_size},{stat.st_mtime_ns}"
    with (cache / (clave + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        inicial = firma()
        if destino.exists():
            if (destino / "origen").read_text() != inicial:
                raise ValueError(f"Cambió {ruta}. Use otra carpeta de caché para la nueva versión.")
            if (destino / "eventos.bin").stat().st_size != 20 * int((destino / "conteos").read_text().strip().split(",")[3]):
                raise ValueError(f"Binario incompleto para {clave}")
            return
        with tempfile.TemporaryDirectory(dir=cache) as temporal:
            trabajo = Path(temporal) / clave
            trabajo.mkdir()
            binario = trabajo / "eventos.bin"
            with subprocess.Popen(["gzip", "-dc", "--", ruta], stdout=subprocess.PIPE) as gz:
                try:
                    conteos = subprocess.check_output(
                        [RAIZ / "build/leer_hora", fecha.strftime("%Y-%m-%dT%H"),
                         str(int(fecha.timestamp()) // 3600), binario, trabajo / "fechas.csv"], stdin=gz.stdout)
                finally:
                    gz.stdout.close()
                if gz.wait():
                    raise ValueError(f"Gzip incompleto o corrupto: {ruta}")
            if inicial != firma():
                raise ValueError(f"La descarga sigue escribiendo {ruta}")
            previo = existentes / (clave + ".bin") if existentes else None
            if previo and previo.is_file():
                if not filecmp.cmp(previo, binario, shallow=False):
                    raise ValueError(f"La extracción difiere del binario previo: {previo}")
                # Reusar el espacio del avance si ambos residen en el mismo volumen.
                if previo.stat().st_dev == binario.stat().st_dev:
                    binario.unlink()
                    os.link(previo, binario)
            (trabajo / "origen").write_text(inicial)
            (trabajo / "conteos").write_bytes(conteos)
            trabajo.rename(destino)
        print(f"{clave} verificada", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("datos", type=Path)
    p.add_argument("cache", type=Path)
    p.add_argument("--inicio", default="2024-03-01")
    p.add_argument("--fin", default="2024-03-31")
    p.add_argument("--trabajadores", type=int, default=4)
    p.add_argument("--bin-existentes", type=Path)
    args = p.parse_args()
    horas = ventana(args.inicio, args.fin)
    args.cache.mkdir(parents=True, exist_ok=True)
    faltan = [nombre(h) for h in horas if not (args.datos / (nombre(h) + ".json.gz")).is_file()]
    if faltan:
        p.exit(1, f"Faltan {len(faltan)} horas. Primera: {faltan[0]}\n")
    with ThreadPoolExecutor(max_workers=args.trabajadores) as executor:
        for _ in executor.map(lambda f: preparar(f, args.datos, args.cache, args.bin_existentes), horas):
            pass


if __name__ == "__main__":
    main()
