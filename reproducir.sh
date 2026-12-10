#!/usr/bin/env bash
set -euo pipefail
if (( $# < 3 || $# > 5 )); then
  echo 'Uso: ./reproducir.sh CARPETA_GZ CACHE RESULTADOS [DESDE [HASTA]]' >&2
  exit 2
fi
repo=$(cd -- "$(dirname -- "$0")" && pwd)
crudos=$(realpath -m -- "$1")
cache=$(realpath -m -- "$2")
salida=$(realpath -m -- "$3")
inicio=${4:-2024-03-01}
fin=${5:-2024-03-31}
if [[ -e "$salida" ]]; then
  echo "La salida ya existe. Elija otra carpeta para esta corrida: $salida" >&2
  exit 1
fi
opts=()
if [[ -n "${BIN_EXISTENTES:-}" ]]; then
  opts+=(--bin-existentes "$(realpath -- "$BIN_EXISTENTES")")
fi
cd "$repo"
make final
python3 src/preparar_horas.py "$crudos" "$cache" --inicio "$inicio" --fin "$fin" --trabajadores "${TRABAJADORES:-4}" "${opts[@]}"
python3 src/final.py "$cache" "$salida" --inicio "$inicio" --fin "$fin"
python3 src/verificar_exactos.py "$cache" "$salida"
python3 src/analizar.py "$salida"
