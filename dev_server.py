#!/usr/bin/env python3
"""名片網站的開發用伺服器，會在 HTML/CSS/JS 變更時自動重新載入頁面。

用法：python3 dev_server.py [port]   預設 port 5500
"""

import functools
import hashlib
import http.server
import os
import socketserver
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WATCHED = {".html", ".css", ".js"}
POLL_PATH = "/__reload"

RELOAD_SNIPPET = """
<script>
(function () {
  let known = null;
  async function poll() {
    try {
      const res = await fetch("%s", { cache: "no-store" });
      const stamp = await res.text();
      if (known === null) known = stamp;
      else if (stamp !== known) return location.reload();
    } catch (err) {
      /* 伺服器重啟中，下一輪再試 */
    }
    setTimeout(poll, 500);
  }
  poll();
})();
</script>
""" % POLL_PATH


def fingerprint():
    """所有被監看檔案的修改時間指紋，任一檔案變動就會改變。"""
    digest = hashlib.sha1()
    for path in sorted(ROOT.rglob("*")):
        if path.is_file() and path.suffix.lower() in WATCHED:
            digest.update(f"{path}:{path.stat().st_mtime_ns}".encode())
    return digest.hexdigest()


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store, must-revalidate")
        super().end_headers()

    def do_GET(self):
        if self.path.split("?")[0] == POLL_PATH:
            return self._send_body(fingerprint().encode(), "text/plain")

        target = self.translate_path(self.path)
        if os.path.isdir(target):
            target = os.path.join(target, "index.html")
        if target.endswith(".html") and os.path.isfile(target):
            html = Path(target).read_text(encoding="utf-8")
            if "</body>" in html:
                html = html.replace("</body>", RELOAD_SNIPPET + "</body>", 1)
            else:
                html += RELOAD_SNIPPET
            return self._send_body(html.encode("utf-8"), "text/html; charset=utf-8")

        super().do_GET()

    def _send_body(self, body, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        if self.path.split("?")[0] != POLL_PATH:
            super().log_message(fmt, *args)


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5500
    handler = functools.partial(Handler, directory=str(ROOT))
    with Server(("127.0.0.1", port), handler) as httpd:
        print(f"serving {ROOT} at http://localhost:{port} (live reload on)", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
