#!/usr/bin/env bash
# Instala EZresearchLM en macOS o Linux con un solo comando. En Windows, scripts/install.ps1.
# El entorno se crea DENTRO del clon: fuera de él, pip instala en otro lado y nada de esto queda donde dice.
set -euo pipefail

folder="${1:-$HOME/Documents/EZresearchLM}"
repository='https://github.com/NazarenOMICS/EzResearchLM.git'

need() { command -v "$1" >/dev/null 2>&1 || { echo "Falta $1. $2" >&2; exit 1; }; }
need git 'Instálalo y vuelve a correr este script.'
need python3 'Instala Python 3.10 o superior.'

python3 - <<'PY'
import sys
if sys.version_info < (3, 10):
    raise SystemExit('Python %d.%d es anterior a 3.10, que es lo que EZ necesita.' % sys.version_info[:2])
PY

if [ -f "$folder/AGENTS.md" ]; then
  echo "Ya hay un EZ en $folder; se actualiza."
  git -C "$folder" pull --ff-only
else
  [ -d "$folder" ] && [ -n "$(ls -A "$folder" 2>/dev/null)" ] && { echo "$folder existe y no está vacía." >&2; exit 1; }
  git clone "$repository" "$folder"
fi

cd "$folder"
[ -d .venv ] || python3 -m venv .venv
./.venv/bin/python -m pip install --quiet --upgrade pip
./.venv/bin/python -m pip install --quiet -c requirements.lock .
[ -x ./.venv/bin/ez ] || { echo "La instalación terminó sin dejar .venv/bin/ez." >&2; exit 1; }
./.venv/bin/ez setup --check >/dev/null
./.venv/bin/ez setup >/dev/null

echo
echo "EZ quedó instalado. Su carpeta no está en el PATH, así que llámalo así:"
echo "  \"$folder/.venv/bin/ez\" setup --check"
echo
echo 'Ahora vuelve a tu agente y pídele: «EZ, ayúdame a empezar».'
