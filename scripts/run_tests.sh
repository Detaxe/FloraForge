#!/usr/bin/env bash
# Run the pure tests, validate the extension, install it, and exercise it in Blender.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BLENDER="${BLENDER:-/home/ubuntu/apps/blender-5.3.1-linux-x64/blender}"
RESOURCES="${ROOT}/.blender"
CONFIG="${RESOURCES}/config"
SCRIPTS="${RESOURCES}/scripts"
DATAFILES="${RESOURCES}/data"
EXTENSIONS="${RESOURCES}/extensions"

export BLENDER_USER_RESOURCES="${RESOURCES}"
export BLENDER_USER_CONFIG="${CONFIG}"
export BLENDER_USER_SCRIPTS="${SCRIPTS}"
export BLENDER_USER_DATAFILES="${DATAFILES}"
export BLENDER_USER_EXTENSIONS="${EXTENSIONS}"

rm -rf "${RESOURCES}" "${ROOT}/dist"
mkdir -p "${CONFIG}" "${SCRIPTS}" "${DATAFILES}" "${EXTENSIONS}" "${ROOT}/dist"

python3 -m unittest discover -s "${ROOT}/tests" -p "test_*.py" -v

"${BLENDER}" --background --command extension validate "${ROOT}/flora_forge"
"${BLENDER}" --background --command extension build \
  --source-dir "${ROOT}/flora_forge" \
  --output-dir "${ROOT}/dist"

ZIP="$(echo "${ROOT}"/dist/flora_forge-*.zip)"
"${BLENDER}" --background --command extension install-file -r user_default -e "${ZIP}"
"${BLENDER}" --background --python "${ROOT}/tests/blender_smoke.py" -- "${BLENDER}"
"${BLENDER}" --background --python "${ROOT}/tests/blender_generate.py"
