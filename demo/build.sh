#!/usr/bin/env bash
# Builds the static demo: the page, the Python package, and Python for the browser (Pyodide).
set -euo pipefail
out="${1:-_site}"
work="$(mktemp -d)"
rm -rf "$out" && mkdir -p "$out/vendor/pyodide" "$out/notam"
cp demo/index.html demo/app.js "$out/"
if [ -f demo/recorded.json ]; then cp demo/recorded.json "$out/"; else echo null > "$out/recorded.json"; fi
cp notam/__init__.py notam/parse.py notam/plain.py notam/store.py notam/synth.py notam/web.py "$out/notam/"
npm install --silent --prefix "$work" pyodide@314.0.8
src="$work/node_modules/pyodide"
cp "$src"/pyodide.mjs "$src"/pyodide.asm.mjs "$src"/pyodide.asm.wasm "$src"/python_stdlib.zip "$src"/pyodide-lock.json "$out/vendor/pyodide/"
rm -rf "$work"
echo "built $out"
