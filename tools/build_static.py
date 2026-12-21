"""Build a static, server-free copy of BinGate in docs/ for GitHub Pages.

The page runs BinGate's own Python (bingate/, server.py's response helpers, the same data and rule
packs) inside the browser with Pyodide, and answers the UI's /api calls from it. No backend, and
nothing typed leaves the browser. Pyodide itself loads once from the jsDelivr CDN.
Run: python3 tools/build_static.py
"""
import json, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs"
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.2/full/"

def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "py").mkdir(parents=True)
    files = ["server.py"] + [str(p.relative_to(ROOT)) for p in sorted((ROOT / "bingate").glob("*.py"))]
    files += [str(p.relative_to(ROOT)) for p in sorted((ROOT / "data").glob("*.json")) if "toronto" not in p.name]
    files += [str(p.relative_to(ROOT)) for p in sorted((ROOT / "rule_packs").glob("*.json"))]
    for rel in files:
        dest = OUT / "py" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, dest)
    shutil.copy2(ROOT / "web" / "app.js", OUT / "app.js")
    shutil.copy2(ROOT / "web" / "styles.css", OUT / "styles.css")
    shim = f"""<script src="{PYODIDE}pyodide.js"></script>
<script>
(function () {{
  const FILES = {json.dumps(files)};
  const banner = document.createElement("div");
  banner.id = "static-banner";
  banner.textContent = "Loading BinGate's Python in your browser (first visit takes a few seconds; nothing you type leaves this page)...";
  banner.style.cssText = "position:sticky;top:0;z-index:50;padding:8px 14px;background:#1f5f3f;color:#fff;font:14px system-ui";
  document.addEventListener("DOMContentLoaded", () => document.body.prepend(banner));
  const ready = (async () => {{
    const py = await loadPyodide({{ indexURL: "{PYODIDE}" }});
    for (const rel of FILES) {{
      const text = await (await fetch("py/" + rel)).text();
      const parts = rel.split("/"); let dir = "/app";
      for (const part of parts.slice(0, -1)) {{ dir += "/" + part; try {{ py.FS.mkdir(dir); }} catch (_) {{}} }}
      try {{ py.FS.mkdir("/app"); }} catch (_) {{}}
      py.FS.writeFile("/app/" + rel, text);
    }}
    try {{ py.FS.mkdir("/app/artifacts"); }} catch (_) {{}}
    py.runPython(`
import sys, json
sys.path.insert(0, "/app")
import server
from bingate.rules import list_rule_packs
from bingate.engine import RULE_DIR
def _api(path, body):
    payload = json.loads(body or "{{}}")
    if path == "/api/config":
        cfg = dict(server.SERVER_CONFIG); cfg["rule_packs"] = list_rule_packs(RULE_DIR)
        return json.dumps([200, cfg])
    if path == "/api/try":
        return json.dumps(list(server.try_response(payload)))
    return json.dumps(list(server.state_response(payload)))
`);
    const p = new URLSearchParams(location.search).get("pack");
    if (p) py.runPython(`server.SERVER_CONFIG["default_pack"] = ${{JSON.stringify(p)}}`);
    banner.textContent = "Live demo: BinGate's own Python running in your browser. Same code and rule packs as the repo; nothing leaves this page.";
    banner.style.background = "#2c4a3a";
    return py;
  }})();
  const realFetch = window.fetch.bind(window);
  window.fetch = async (url, opts) => {{
    const u = typeof url === "string" ? url : (url instanceof URL ? url.href : (url && url.url) || String(url));
    if (!(u.startsWith("/api/") || u.startsWith(location.origin + "/api/"))) return realFetch(url, opts);
    const apiPath = u.startsWith("/api/") ? u : u.slice(location.origin.length);
    const py = await ready;
    const call = py.globals.get("_api");
    const [status, body] = JSON.parse(call(apiPath.split("?")[0], (opts && opts.body) || "{{}}"));
    return new Response(JSON.stringify(body), {{ status, headers: {{ "Content-Type": "application/json" }} }});
  }};
}})();
</script>
"""
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    html = html.replace('href="/static/styles.css"', 'href="styles.css"')
    html = html.replace('<script src="/static/app.js"></script>', shim + '<script src="app.js"></script>')
    (OUT / "index.html").write_text(html, encoding="utf-8")
    (OUT / ".nojekyll").write_text("")
    print(f"wrote {OUT} with {len(files)} Python and data files")

if __name__ == "__main__":
    main()
