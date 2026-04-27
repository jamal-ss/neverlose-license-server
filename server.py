from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from service import LicenseStore


ADMIN_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>NeverLose License Admin</title>
  <style>
    :root { color-scheme: dark; }
    body { background:#0a0a0a; color:#f2f2f2; font-family:Segoe UI,Arial,sans-serif; margin:0; padding:24px; }
    .wrap { max-width:1200px; margin:0 auto; }
    .panel { border:1px solid #2c2c2c; background:#121212; padding:16px; margin-bottom:16px; }
    .row { display:flex; gap:12px; flex-wrap:wrap; align-items:center; }
    input, button { background:#0f0f0f; color:#f2f2f2; border:1px solid #3a3a3a; padding:10px 12px; }
    button { cursor:pointer; }
    button:hover { background:#1b1b1b; }
    table { width:100%; border-collapse:collapse; }
    th, td { border:1px solid #2f2f2f; padding:10px; text-align:left; font-size:13px; }
    th { background:#171717; }
    .muted { color:#9ba0a5; font-size:12px; }
    .ban { color:#ff9090; }
    .ok { color:#87e68c; }
    .tag { display:inline-block; padding:4px 8px; border:1px solid #363636; margin-right:6px; font-size:11px; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="panel">
      <h2 style="margin-top:0">NeverLose License Admin</h2>
      <div class="row">
        <input id="token" placeholder="Admin token" style="min-width:280px">
        <input id="note" placeholder="Optional note for new key" style="min-width:280px">
        <button onclick="createKey()">Create key</button>
        <button onclick="loadData()">Refresh</button>
      </div>
      <div id="status" class="muted" style="margin-top:10px">Ready.</div>
    </div>
    <div class="panel">
      <table>
        <thead>
          <tr>
            <th>License</th>
            <th>Status</th>
            <th>Machine</th>
            <th>User</th>
            <th>HWID</th>
            <th>Seen</th>
            <th>Note</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody id="rows"></tbody>
      </table>
    </div>
  </div>
  <script>
    async function api(path, options = {}) {
      const response = await fetch(path, options);
      return await response.json();
    }
    function token() {
      return document.getElementById('token').value.trim();
    }
    function setStatus(text, ok = false) {
      const el = document.getElementById('status');
      el.textContent = text;
      el.className = ok ? 'ok' : 'muted';
    }
    async function loadData() {
      const value = token();
      if (!value) { setStatus('Enter admin token first.'); return; }
      const data = await api('/api/admin/licenses?token=' + encodeURIComponent(value));
      if (!data.ok) { setStatus(data.message || 'Failed to load.'); return; }
      const tbody = document.getElementById('rows');
      tbody.innerHTML = '';
      for (const item of data.licenses) {
        const tr = document.createElement('tr');
        tr.innerHTML = `
          <td><strong>${item.licenseKey}</strong></td>
          <td>${item.banned ? '<span class="ban">BANNED</span>' : '<span class="ok">ACTIVE</span>'}</td>
          <td>${item.machineName || '--'}</td>
          <td>${item.userName || '--'}</td>
          <td><span class="tag">${item.hwid || '--'}</span></td>
          <td>
            <div class="muted">first: ${item.firstSeenAt || '--'}</div>
            <div class="muted">last: ${item.lastSeenAt || '--'}</div>
          </td>
          <td>${item.note || '--'}</td>
          <td>
            <button onclick="${item.banned ? `unban('${item.licenseKey}')` : `ban('${item.licenseKey}')`}">
              ${item.banned ? 'Unban' : 'Ban'}
            </button>
          </td>
        `;
        tbody.appendChild(tr);
      }
      setStatus('License table updated.', true);
    }
    async function createKey() {
      const value = token();
      if (!value) { setStatus('Enter admin token first.'); return; }
      const note = document.getElementById('note').value.trim();
      const data = await api('/api/admin/create', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: value, note })
      });
      if (!data.ok) { setStatus(data.message || 'Failed to create key.'); return; }
      setStatus('Created: ' + data.licenseKey, true);
      document.getElementById('note').value = '';
      await loadData();
    }
    async function ban(licenseKey) {
      const data = await api('/api/admin/ban', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: token(), licenseKey, reason: 'Banned by admin' })
      });
      setStatus(data.message || 'Done.', data.ok);
      await loadData();
    }
    async function unban(licenseKey) {
      const data = await api('/api/admin/unban', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: token(), licenseKey })
      });
      setStatus(data.message || 'Done.', data.ok);
      await loadData();
    }
  </script>
</body>
</html>
"""


class LicenseRequestHandler(BaseHTTPRequestHandler):
    store = LicenseStore(Path(__file__).resolve().parent)

    def _first(self, payload: dict, query: dict[str, list[str]] | None, header_name: str, *names: str) -> str:
        for name in names:
            value = payload.get(name)
            if value is not None:
                return str(value)
            if query is not None and name in query and query[name]:
                return str(query[name][0])
        header_value = self.headers.get(header_name)
        if header_value:
            return str(header_value)
        return ""

    def _send_json(self, payload: dict, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def _client_ip(self) -> str:
        return self.client_address[0] if self.client_address else ""

    def _require_token(self, token: str) -> bool:
        return token == self.store.config["adminToken"]

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/admin":
            body = ADMIN_HTML.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/api/admin/licenses":
            token = parse_qs(parsed.query).get("token", [""])[0]
            if not self._require_token(token):
                self._send_json({"ok": False, "message": "Invalid admin token."}, HTTPStatus.UNAUTHORIZED)
                return
            self._send_json(self.store.list_licenses())
            return

        if parsed.path == "/":
            self._send_json(
                {
                    "ok": True,
                    "message": "NeverLose license server online.",
                    "adminUrl": "/admin",
                    "port": self.store.config["port"],
                }
            )
            return

        self._send_json({"ok": False, "message": "Not found."}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        payload = self._read_json()

        if parsed.path == "/api/client/activate":
            response = self.store.activate_license(
                self._first(payload, query, "X-License-Key", "licenseKey", "license_key", "LicenseKey"),
                self._first(payload, query, "X-HWID", "hwid", "hwidHash", "Hwid", "HWID"),
                self._first(payload, query, "X-Machine-Name", "machineName", "machine_name", "MachineName"),
                self._first(payload, query, "X-User-Name", "userName", "user_name", "UserName"),
                self._first(payload, query, "X-Version", "version", "Version"),
                self._first(payload, query, "X-App-Id", "appId", "app_id", "AppId") or self.store.config["appId"],
                self._client_ip(),
            )
            self._send_json(response, HTTPStatus.OK if response.get("ok") else HTTPStatus.BAD_REQUEST)
            return

        if parsed.path == "/api/client/check":
            response = self.store.check_license(
                self._first(payload, query, "X-License-Key", "licenseKey", "license_key", "LicenseKey"),
                self._first(payload, query, "X-HWID", "hwid", "hwidHash", "Hwid", "HWID"),
                self._first(payload, query, "X-Machine-Name", "machineName", "machine_name", "MachineName"),
                self._first(payload, query, "X-User-Name", "userName", "user_name", "UserName"),
                self._first(payload, query, "X-Version", "version", "Version"),
                self._first(payload, query, "X-App-Id", "appId", "app_id", "AppId") or self.store.config["appId"],
                self._client_ip(),
            )
            self._send_json(response, HTTPStatus.OK if response.get("ok") else HTTPStatus.BAD_REQUEST)
            return

        token = str(payload.get("token", ""))
        if not self._require_token(token):
            self._send_json({"ok": False, "message": "Invalid admin token."}, HTTPStatus.UNAUTHORIZED)
            return

        if parsed.path == "/api/admin/create":
            self._send_json(self.store.create_license(str(payload.get("note", ""))))
            return

        if parsed.path == "/api/admin/ban":
            self._send_json(self.store.set_ban_state(str(payload.get("licenseKey", "")), True, str(payload.get("reason", ""))))
            return

        if parsed.path == "/api/admin/unban":
            self._send_json(self.store.set_ban_state(str(payload.get("licenseKey", "")), False))
            return

        self._send_json({"ok": False, "message": "Not found."}, HTTPStatus.NOT_FOUND)

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return


def main() -> None:
    store = LicenseRequestHandler.store
    host = str(store.config["bind"])
    port = int(store.config["port"])
    server = ThreadingHTTPServer((host, port), LicenseRequestHandler)
    print(f"NeverLose license server running on http://{host}:{port}")
    print(f"Admin token: {store.config['adminToken']}")
    print("Open /admin in your browser to see activations and ban licenses.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
