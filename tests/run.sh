#!/usr/bin/env bash
# Ejecuta todas las pruebas: script de datos (Python) y página (Chrome sin ventana).
# Uso: tests/run.sh        Variables: CHROME (ruta del navegador), PORT (puerto local)
set -u
cd "$(dirname "$0")/.."
PORT="${PORT:-8791}"
CHROME="${CHROME:-}"
if [ -z "$CHROME" ]; then
  for c in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" google-chrome chromium chromium-browser; do
    if [ -x "$c" ] || command -v "$c" >/dev/null 2>&1; then CHROME="$c"; break; fi
  done
fi

echo "== Script de datos =="
python3 -m unittest discover -s tests 2>&1 | tail -6
py=${PIPESTATUS[0]}

echo "== Página =="
if [ -z "$CHROME" ]; then echo "No se encontró Chrome; se omiten las pruebas de la página."; exit "$py"; fi
# Servidor local. /__hold tarda HOLD segundos: retiene el evento "load" de la página de
# pruebas para que Chrome vuelque el DOM cuando ya terminaron, con reloj real.
HOLD="${HOLD:-12}" python3 - "$PORT" >/dev/null 2>&1 <<'PY' &
import http.server, os, sys, time
class H(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/__hold"):
            time.sleep(float(os.environ["HOLD"]))
            self.send_response(204); self.end_headers(); return
        super().do_GET()
http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
PY
srv=$!
trap 'kill $srv 2>/dev/null' EXIT
sleep 1
out=$("$CHROME" --headless=new --disable-gpu --dump-dom \
  "http://127.0.0.1:$PORT/tests/browser.html" 2>/dev/null | python3 -c '
import sys, re, html, json
m = re.search(r"<pre id=\"out\">(.*?)</pre>", sys.stdin.read(), re.S)
txt = html.unescape(m.group(1)) if m else "PENDIENTE"
if txt.strip() == "PENDIENTE":
    print("Las pruebas no terminaron."); sys.exit(2)
d = json.loads(txt)
for g, (ok, bad) in d["byGroup"].items():
    print("  %-38s %3d correctas%s" % (g, ok, ", %d FALLAS" % bad if bad else ""))
print("  Tiempos (ms):", {k: v for k, v in d["metrics"].items() if k.endswith("_ms")})
for f in d["failures"]:
    print("  FALLA [%s] %s\n     obtenido: %s\n     esperado: %s" % (f["group"], f["name"], json.dumps(f.get("got"), ensure_ascii=False)[:600], json.dumps(f.get("want"), ensure_ascii=False)[:600]))
print("  Total: %d, fallas: %d" % (d["total"], d["failed"]))
sys.exit(1 if d["failed"] else 0)
')
br=$?
echo "$out"
[ "$py" -eq 0 ] && [ "$br" -eq 0 ]
