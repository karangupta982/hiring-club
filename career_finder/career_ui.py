# python career_ui.py
# #!/usr/bin/env python3
# """Run: python career_ui.py   then open http://127.0.0.1:8765
# Needs find_careers.py in the same folder. Files are only ever appended to."""
# import json, re
# from datetime import datetime
# from http.server import BaseHTTPRequestHandler, HTTPServer
# from pathlib import Path
# from find_careers import resolve

# HERE = Path(__file__).resolve().parent
# INPUTS = HERE / "input_history.tsv"   # time, company, linkedin, override
# OUTPUT = HERE / "all_careers.txt"     # Company: careers URL
# LOG = HERE / "run_log.tsv"            # time, company, url, status, note
# PORT = 8765

# def lines(path):
#     return path.read_text("utf-8-sig").splitlines() if path.exists() else []

# def append(path, line):
#     old = path.read_bytes() if path.exists() else b""
#     with path.open("a", encoding="utf-8") as f:
#         f.write(("\n" if old and not old.endswith(b"\n") else "") + line + "\n")

# def latest():
#     """Newest URL per company."""
#     found = {}
#     for line in lines(OUTPUT):
#         name, sep, url = line.rpartition(": http")
#         if sep:
#             found[name.lower()] = f"{name}: http{url}"
#     return found

# def process(raw):
#     m = re.match(r"\s*(.+?)\s+(https?://(?:[\w-]+\.)?linkedin\.com/company/\S+)\s*(\S*)\s*$", raw)
#     if not m:
#         return {"name": raw, "url": "", "status": "skipped", "note": "needs a name and a LinkedIn company URL"}
#     name, linkedin, override = m.groups()
#     now = datetime.now().isoformat(timespec="seconds")
#     append(INPUTS, "\t".join([now, name, linkedin, override]))
#     saved = latest().get(name.lower())
#     if saved and not override:  # already found earlier: no new web requests
#         return {"name": name, "url": saved[len(name) + 2:], "status": "already saved", "note": ""}
#     try:
#         url, _, status, _, note = resolve(name, linkedin, override)
#     except Exception as e:
#         url, status, note = "", "error", str(e)
#     if url and f"{name}: {url}" != saved:
#         append(OUTPUT, f"{name}: {url}")
#     append(LOG, "\t".join([now, name, url, status, note]))
#     return {"name": name, "url": url, "status": status, "note": "" if url else note}

# PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
# <title>Careers link finder</title>
# <style>
# :root{color-scheme:light dark;--bg:#f3f6f8;--card:#fff;--ink:#172b36;--line:#c5d2da;--go:#0b6e75;--warn:#9a5b00}
# @media(prefers-color-scheme:dark){:root{--bg:#10202a;--card:#172b36;--ink:#e6eef2;--line:#39515f;--go:#57c5c9;--warn:#e9ad52}}
# body{margin:0 auto;max-width:56rem;padding:2rem 1rem;background:var(--bg);color:var(--ink);font:16px/1.5 "Segoe UI",system-ui,sans-serif}
# textarea{box-sizing:border-box;width:100%;height:12rem;padding:.75rem;background:var(--card);color:inherit;border:1px solid var(--line);font:14px/1.6 Consolas,monospace;white-space:pre}
# button{padding:.6rem 1.1rem;background:var(--go);color:var(--bg);border:0;font:inherit;font-weight:600;cursor:pointer}
# button:disabled{opacity:.5}a{color:var(--go)}
# table{width:100%;border-collapse:collapse;margin-top:1rem}td{border-bottom:1px solid var(--line);padding:.5rem;vertical-align:top;overflow-wrap:anywhere}
# .check{color:var(--warn);font-weight:600}
# </style>
# <h1>Careers link finder</h1>
# <p>Paste one company per line: name, LinkedIn URL, and optionally a domain or careers URL.</p>
# <textarea id="t" aria-label="Companies" placeholder="Sprinto    https://www.linkedin.com/company/sprinto-com/"></textarea>
# <p><button id="b">Find careers pages</button> <span id="s" role="status"></span></p>
# <p>Saved files: <a href="/file/latest" target="_blank">latest link per company</a>,
# <a href="/file/all" target="_blank">full link history</a>, <a href="/file/inputs" target="_blank">input history</a></p>
# <table id="r"></table>
# <script>
# b.onclick=async()=>{
#   const rows=t.value.split("\\n").filter(x=>x.trim());
#   b.disabled=true;r.textContent="";
#   try{
#     for(let i=0;i<rows.length;i++){
#       s.textContent=`Checking ${i+1} of ${rows.length}`;
#       const res=await fetch("/find",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({line:rows[i]})});
#       if(!res.ok)throw 0;
#       const d=await res.json(),tr=r.insertRow();
#       tr.insertCell().textContent=d.name;
#       const c=tr.insertCell();
#       if(d.url.startsWith("http")){const a=document.createElement("a");a.href=a.textContent=d.url;a.target="_blank";a.rel="noreferrer";c.append(a)}
#       else c.textContent=d.note;
#       const st=tr.insertCell();st.textContent=d.status;
#       if(!["ok","already saved"].includes(d.status))st.className="check";
#     }
#     s.textContent=`Done: ${rows.length} checked`;
#   }catch(e){s.textContent="Stopped. Check the terminal running career_ui.py, then try again."}
#   b.disabled=false;
# };
# </script>"""

# class Handler(BaseHTTPRequestHandler):
#     def send(self, body, kind="text/plain", code=200):
#         data = body.encode()
#         self.send_response(code)
#         self.send_header("Content-Type", kind + "; charset=utf-8")
#         self.send_header("Content-Length", str(len(data)))
#         self.end_headers()
#         self.wfile.write(data)

#     def local(self):  # refuse requests addressed to any other host name
#         return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

#     def do_GET(self):
#         files = {"/file/all": OUTPUT, "/file/inputs": INPUTS}
#         if not self.local():
#             self.send("Forbidden", code=403)
#         elif self.path == "/":
#             self.send(PAGE, "text/html")
#         elif self.path == "/file/latest":
#             self.send("\n".join(latest().values()) or "Nothing saved yet.")
#         elif self.path in files:
#             self.send("\n".join(lines(files[self.path])) or "Nothing saved yet.")
#         else:
#             self.send("Not found", code=404)

#     def do_POST(self):
#         if not self.local() or self.path != "/find" or self.headers.get("Content-Type") != "application/json":
#             return self.send("Forbidden", code=403)
#         body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
#         line = " ".join(body["line"].splitlines())
#         self.send(json.dumps(process(line)), "application/json")

# if __name__ == "__main__":
#     print(f"Open http://127.0.0.1:{PORT}")
#     HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()








#!/usr/bin/env python3
"""Run: python career_ui.py   then open http://127.0.0.1:8765
Needs find_careers.py in the same folder. Files are only ever appended to."""
import json, re
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from find_careers import resolve

HERE = Path(__file__).resolve().parent
INPUTS = HERE / "input_history.tsv"   # time, company, linkedin, override
OUTPUT = HERE / "all_careers.txt"     # Company: careers URL
LOG = HERE / "run_log.tsv"            # time, company, url, status, note
PORT = 8765

def lines(path):
    return path.read_text("utf-8-sig").splitlines() if path.exists() else []

def append(path, line):
    old = path.read_bytes() if path.exists() else b""
    with path.open("a", encoding="utf-8") as f:
        f.write(("\n" if old and not old.endswith(b"\n") else "") + line + "\n")

def latest():
    """Newest URL per company."""
    found = {}
    for line in lines(OUTPUT):
        name, sep, url = line.rpartition(": http")
        if sep:
            found[name.lower()] = f"{name}: http{url}"
    return found

def process(raw):
    m = re.match(r"\s*(.+?)\s+(https?://(?:[\w-]+\.)?linkedin\.com/company/\S+)\s*(\S*)\s*$", raw)
    if not m:
        return {"name": raw, "url": "", "status": "skipped", "note": "needs a name and a LinkedIn company URL"}
    name, linkedin, override = m.groups()
    now = datetime.now().isoformat(timespec="seconds")
    append(INPUTS, "\t".join([name, linkedin, override]).rstrip())
    saved = latest().get(name.lower())
    if saved and not override:  # already found earlier: no new web requests
        return {"name": name, "url": saved[len(name) + 2:], "status": "already saved", "note": ""}
    try:
        url, _, status, _, note = resolve(name, linkedin, override)
    except Exception as e:
        url, status, note = "", "error", str(e)
    if url and f"{name}: {url}" != saved:
        append(OUTPUT, f"{name}: {url}")
    append(LOG, "\t".join([now, name, url, status, note]))
    return {"name": name, "url": url, "status": status, "note": "" if url else note}

PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Careers link finder</title>
<style>
:root{color-scheme:light dark;--bg:#f3f6f8;--card:#fff;--ink:#172b36;--line:#c5d2da;--go:#0b6e75;--warn:#9a5b00}
@media(prefers-color-scheme:dark){:root{--bg:#10202a;--card:#172b36;--ink:#e6eef2;--line:#39515f;--go:#57c5c9;--warn:#e9ad52}}
body{margin:0 auto;max-width:56rem;padding:2rem 1rem;background:var(--bg);color:var(--ink);font:16px/1.5 "Segoe UI",system-ui,sans-serif}
textarea{box-sizing:border-box;width:100%;height:12rem;padding:.75rem;background:var(--card);color:inherit;border:1px solid var(--line);font:14px/1.6 Consolas,monospace;white-space:pre}
button{padding:.6rem 1.1rem;background:var(--go);color:var(--bg);border:0;font:inherit;font-weight:600;cursor:pointer}
button:disabled{opacity:.5}a{color:var(--go)}
table{width:100%;border-collapse:collapse;margin-top:1rem}td{border-bottom:1px solid var(--line);padding:.5rem;vertical-align:top;overflow-wrap:anywhere}
.check{color:var(--warn);font-weight:600}
</style>
<h1>Careers link finder</h1>
<p>Paste one company per line: name, LinkedIn URL, and optionally a domain or careers URL.</p>
<textarea id="t" aria-label="Companies" placeholder="Sprinto    https://www.linkedin.com/company/sprinto-com/"></textarea>
<p><button id="b">Find careers pages</button> <span id="s" role="status"></span></p>
<p>Saved files: <a href="/file/latest" target="_blank">latest link per company</a>,
<a href="/file/all" target="_blank">full link history</a>, <a href="/file/inputs" target="_blank">input history</a></p>
<table id="r"></table>
<script>
b.onclick=async()=>{
  const rows=t.value.split("\\n").filter(x=>x.trim());
  b.disabled=true;r.textContent="";
  try{
    for(let i=0;i<rows.length;i++){
      s.textContent=`Checking ${i+1} of ${rows.length}`;
      const res=await fetch("/find",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({line:rows[i]})});
      if(!res.ok)throw 0;
      const d=await res.json(),tr=r.insertRow();
      tr.insertCell().textContent=d.name;
      const c=tr.insertCell();
      if(d.url.startsWith("http")){const a=document.createElement("a");a.href=a.textContent=d.url;a.target="_blank";a.rel="noreferrer";c.append(a)}
      else c.textContent=d.note;
      const st=tr.insertCell();st.textContent=d.status;
      if(!["ok","already saved"].includes(d.status))st.className="check";
    }
    s.textContent=`Done: ${rows.length} checked`;
  }catch(e){s.textContent="Stopped. Check the terminal running career_ui.py, then try again."}
  b.disabled=false;
};
</script>"""

class Handler(BaseHTTPRequestHandler):
    def send(self, body, kind="text/plain", code=200):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def local(self):  # refuse requests addressed to any other host name
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def do_GET(self):
        files = {"/file/all": OUTPUT, "/file/inputs": INPUTS}
        if not self.local():
            self.send("Forbidden", code=403)
        elif self.path == "/":
            self.send(PAGE, "text/html")
        elif self.path == "/file/latest":
            self.send("\n".join(latest().values()) or "Nothing saved yet.")
        elif self.path in files:
            self.send("\n".join(lines(files[self.path])) or "Nothing saved yet.")
        else:
            self.send("Not found", code=404)

    def do_POST(self):
        if not self.local() or self.path != "/find" or self.headers.get("Content-Type") != "application/json":
            return self.send("Forbidden", code=403)
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        line = " ".join(body["line"].splitlines())
        self.send(json.dumps(process(line)), "application/json")

if __name__ == "__main__":
    print(f"Open http://127.0.0.1:{PORT}")
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()