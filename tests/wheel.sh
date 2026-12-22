#!/bin/sh
# Installs the built wheel in an empty environment and runs the same tests there.
set -eu
root=$(cd "$(dirname "$0")/.." && pwd)
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
uv build --out-dir "$dir/dist" "$root"
uv venv "$dir/venv"
uv pip install --python "$dir/venv/bin/python" pytest "$dir"/dist/*.whl
cp "$root"/tests/*.py "$dir"
cd "$dir"
"$dir/venv/bin/python" -c 'import llm_nodehelix; print(llm_nodehelix.__file__)'
"$dir/venv/bin/llm" plugins
"$dir/venv/bin/python" -m pytest -v -p no:cacheprovider
