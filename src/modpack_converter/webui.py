from __future__ import annotations

import argparse
import cgi
import json
import os
import shutil
import subprocess
import tempfile
import traceback
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .converter import ModpackConverter, report_to_dict
from .pack_readers import read_pack
from .providers import CurseForgeClient, ModrinthClient

INDEX_HTML = """<!doctype html>
<html lang=\"en\">
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>Modpack Converter</title>
  <style>
    :root {
      --bg: #f2efe8;
      --panel: #fffaf1;
      --ink: #1f2a2e;
      --muted: #5c676d;
      --accent: #0f766e;
      --border: #d7d0c1;
      --warn: #9a3412;
      --ok: #166534;
      --err: #991b1b;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "IBM Plex Sans", "Segoe UI", sans-serif;
      color: var(--ink);
      background:
        radial-gradient(circle at 5% 10%, #e8f5f2, transparent 28%),
        radial-gradient(circle at 92% 0%, #f8ecd6, transparent 25%),
        var(--bg);
      min-height: 100vh;
      padding: 20px;
    }
    .wrap {
      max-width: 980px;
      margin: 0 auto;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 18px;
      box-shadow: 0 18px 40px rgba(31, 42, 46, 0.08);
      animation: rise 320ms ease-out;
    }
    @keyframes rise {
      from { transform: translateY(10px); opacity: 0; }
      to { transform: translateY(0); opacity: 1; }
    }
    h1 {
      margin: 0 0 4px 0;
      font-size: 1.45rem;
      letter-spacing: 0.02em;
    }
    p { color: var(--muted); margin: 0 0 16px 0; }
    .grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 12px;
    }
    label {
      display: block;
      font-size: 0.9rem;
      margin-bottom: 6px;
      color: var(--muted);
    }
    input, select {
      width: 100%;
      padding: 10px 11px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: #fff;
      color: var(--ink);
    }
    .full { grid-column: 1 / -1; }
    .picker-row {
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 8px;
      align-items: center;
    }
    .picker-button {
      white-space: nowrap;
      padding: 10px 12px;
      border-radius: 8px;
    }
    .sr-file-input {
      position: absolute;
      width: 1px;
      height: 1px;
      opacity: 0;
      pointer-events: none;
    }
    .actions {
      margin-top: 16px;
      display: flex;
      gap: 10px;
      align-items: center;
      flex-wrap: wrap;
    }
    button {
      border: none;
      border-radius: 10px;
      background: var(--accent);
      color: #fff;
      padding: 10px 14px;
      font-weight: 600;
      cursor: pointer;
    }
    button:disabled { opacity: 0.5; cursor: not-allowed; }
    .status { color: var(--muted); }
    .panel {
      margin-top: 14px;
      border: 1px solid var(--border);
      border-radius: 10px;
      background: #fff;
      padding: 10px;
      white-space: pre-wrap;
      min-height: 180px;
      font-family: "IBM Plex Mono", Consolas, monospace;
      font-size: 0.85rem;
    }
    .ok { color: var(--ok); }
    .warn { color: var(--warn); }
    .err { color: var(--err); }
    @media (max-width: 800px) {
      .grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <main class=\"wrap\">
    <h1>Minecraft Modpack Converter</h1>
    <p>Local web GUI for converting <code>.mrpack</code> or CurseForge <code>.zip</code> packs.</p>
    <form id=\"converter-form\" class=\"grid\">
      <div class=\"full\">
        <label for="input_path">Input pack</label>
        <div class="picker-row">
          <input id="input_path" name="input_path" placeholder="Use file picker or local path" />
          <button class="picker-button" id="pick_input" type="button">Browse File</button>
        </div>
        <input id="pack_file" class="sr-file-input" type="file" accept=".mrpack,.zip" />
      </div>
      <div class=\"full\">
        <label for="output_dir">Output directory (optional)</label>
        <div class="picker-row">
          <input id="output_dir" name="output_dir" placeholder="Defaults to ./converted" />
          <button class="picker-button" id="pick_output" type="button">Browse</button>
        </div>
      </div>
      <div>
        <label for=\"target_loader\">Target loader</label>
        <select id=\"target_loader\" name=\"target_loader\">
          <option value=\"fabric\">fabric</option>
          <option value=\"forge\">forge</option>
          <option value=\"neoforge\">neoforge</option>
          <option value=\"quilt\">quilt</option>
        </select>
      </div>
      <div>
        <label for=\"target_mc_version\">Target MC version</label>
        <input id=\"target_mc_version\" name=\"target_mc_version\" value=\"1.20.1\" required />
      </div>
      <div>
        <label for=\"timeout\">Timeout (seconds)</label>
        <input id=\"timeout\" name=\"timeout\" type=\"number\" min=\"1\" value=\"25\" required />
      </div>
      <div>
        <label for=\"dry_run\">Dry run</label>
        <select id=\"dry_run\" name=\"dry_run\">
          <option value=\"false\">false</option>
          <option value=\"true\">true</option>
        </select>
      </div>
      <div class=\"full\">
        <label for=\"curseforge_api_key\">CurseForge API key (optional)</label>
        <input id=\"curseforge_api_key\" name=\"curseforge_api_key\" type=\"password\" />
      </div>
      <div class=\"actions full\">
        <button id=\"submit\" type=\"submit\">Start Conversion</button>
        <span id=\"status\" class=\"status\">Idle</span>
      </div>
    </form>
    <div id=\"log\" class=\"panel\">No runs yet.</div>
  </main>

  <script>
    const form = document.getElementById('converter-form');
    const statusEl = document.getElementById('status');
    const submitBtn = document.getElementById('submit');
    const logEl = document.getElementById('log');
    const pickInputBtn = document.getElementById('pick_input');
    const pickOutputBtn = document.getElementById('pick_output');
    const fileInput = document.getElementById('pack_file');

    function nowStamp() {
      return new Date().toLocaleTimeString();
    }

    function appendLog(level, message) {
      const line = `[${nowStamp()}] [${level}] ${message}`;
      if (logEl.textContent === 'No runs yet.') {
        logEl.textContent = line;
      } else {
        logEl.textContent += `\n${line}`;
      }
      logEl.scrollTop = logEl.scrollHeight;
    }

    function clearLog() {
      logEl.textContent = '';
    }

    function renderReport(data) {
      const lines = [];
      lines.push(`[OK] Converted: ${data.converted.length}`);
      lines.push(`[WARN] Failed: ${data.failed.length}`);
      lines.push(`[WARN] Excluded: ${data.excluded.length}`);
      lines.push(`[INFO] Report: ${data.report_path}`);
      if (data.failed.length) {
        lines.push('');
        lines.push('Failed mods:');
        data.failed.forEach(item => lines.push(`- ${item.source.display_name}: ${item.reason}`));
      }
      if (data.excluded.length) {
        lines.push('');
        lines.push('Excluded mods:');
        data.excluded.forEach(item => lines.push(`- ${item.source.display_name}: ${item.reason}`));
      }
      return lines.join('\\n');
    }

    async function runPicker(endpoint, targetId) {
      appendLog('INFO', `Opening server picker: ${endpoint}`);
      try {
        const response = await fetch(endpoint, { method: 'POST' });
        appendLog('INFO', `Picker response status: ${response.status}`);
        const data = await response.json();
        if (!response.ok) {
          appendLog('ERROR', data.error || 'Picker failed');
          return;
        }
        if (data.path) {
          document.getElementById(targetId).value = data.path;
          appendLog('OK', `Selected path for ${targetId}: ${data.path}`);
        }
      } catch (error) {
        appendLog('ERROR', `Picker request failed: ${error}`);
      }
    }

    pickInputBtn.addEventListener('click', async () => {
      appendLog('INFO', 'Browse File clicked');
      try {
        if (typeof fileInput.showPicker === 'function') {
          appendLog('INFO', 'Using browser showPicker()');
          fileInput.showPicker();
          return;
        }
        appendLog('INFO', 'Using fileInput.click() fallback');
        fileInput.click();
      } catch (_error) {
        // Fallback for environments where browser picker is blocked.
        appendLog('WARN', 'Browser picker unavailable, falling back to server picker');
        await runPicker('/pick-file', 'input_path');
      }
    });
    fileInput.addEventListener('change', () => {
      const file = fileInput.files && fileInput.files[0];
      if (file) {
        document.getElementById('input_path').value = `[upload] ${file.name}`;
        appendLog('OK', `Picked file: ${file.name} (${file.size} bytes)`);
      } else {
        appendLog('WARN', 'File picker closed without selection');
      }
    });
    pickOutputBtn.addEventListener('click', () => {
      appendLog('INFO', 'Browse output directory clicked');
      runPicker('/pick-dir', 'output_dir');
    });

    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      submitBtn.disabled = true;
      statusEl.textContent = 'Running...';
      clearLog();
      appendLog('INFO', 'Starting conversion...');

      const payload = {
        input_path: document.getElementById('input_path').value.trim(),
        output_dir: document.getElementById('output_dir').value.trim(),
        target_loader: document.getElementById('target_loader').value,
        target_mc_version: document.getElementById('target_mc_version').value.trim(),
        timeout: Number(document.getElementById('timeout').value),
        dry_run: document.getElementById('dry_run').value === 'true',
        curseforge_api_key: document.getElementById('curseforge_api_key').value,
      };

      appendLog('INFO', `Payload target: ${payload.target_loader} / ${payload.target_mc_version}`);
      appendLog('INFO', `Payload timeout: ${payload.timeout}s, dry_run: ${payload.dry_run}`);
      appendLog('INFO', `Input mode: ${(fileInput.files && fileInput.files.length > 0) ? 'upload' : 'path'}`);

      try {
        const hasUpload = fileInput.files && fileInput.files.length > 0;
        let response;
        if (hasUpload) {
          appendLog('INFO', 'Sending request to /convert-upload');
          const formData = new FormData();
          formData.append('pack_file', fileInput.files[0]);
          formData.append('payload', JSON.stringify(payload));
          response = await fetch('/convert-upload', {
            method: 'POST',
            body: formData,
          });
        } else {
          appendLog('INFO', 'Sending request to /convert');
          response = await fetch('/convert', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
          });
        }
        appendLog('INFO', `Response status: ${response.status}`);
        const data = await response.json();
        if (!response.ok) {
          statusEl.textContent = 'Failed';
          appendLog('ERROR', data.error || 'Unknown error');
          if (data.traceback) {
            appendLog('ERROR', 'Server traceback follows:');
            appendLog('ERROR', data.traceback);
          }
        } else {
          statusEl.textContent = 'Completed';
          appendLog('OK', 'Conversion completed successfully');
          const reportText = renderReport(data);
          for (const line of reportText.split('\\n')) {
            if (line.trim()) {
              appendLog('INFO', line);
            }
          }
        }
      } catch (error) {
        statusEl.textContent = 'Failed';
        appendLog('ERROR', `Request failed: ${error}`);
      } finally {
        submitBtn.disabled = false;
        appendLog('INFO', 'Run finished');
      }
    });
  </script>
</body>
</html>
"""


def convert_once(payload: dict) -> dict:
    input_raw = str(payload.get("input_path", "")).strip()
    output_raw = str(payload.get("output_dir", "")).strip()
    input_path = Path(input_raw) if input_raw else Path("")
    output_dir = Path(output_raw) if output_raw else (Path.cwd() / "converted")
    target_loader = str(payload.get("target_loader", "")).strip()
    target_mc_version = str(payload.get("target_mc_version", "")).strip()
    curseforge_api_key = str(payload.get("curseforge_api_key", "")).strip()
    timeout = int(payload.get("timeout", 25))
    dry_run = bool(payload.get("dry_run", False))

    if not input_raw:
      raise ValueError("Input pack is required (path or uploaded file)")
    if not input_path.exists():
        raise ValueError(f"Input file does not exist: {input_path}")
    if target_loader not in {"fabric", "forge", "neoforge", "quilt"}:
        raise ValueError(f"Unsupported target loader: {target_loader}")
    if not target_mc_version:
        raise ValueError("Target Minecraft version is required")
    if timeout <= 0:
        raise ValueError("Timeout must be a positive integer")

    pack = read_pack(input_path)
    modrinth = ModrinthClient(timeout=timeout)
    curseforge = (
        CurseForgeClient(api_key=curseforge_api_key, timeout=timeout) if curseforge_api_key else None
    )

    converter = ModpackConverter(
        modrinth=modrinth,
        curseforge=curseforge,
        target_loader=target_loader,
        target_minecraft_version=target_mc_version,
        output_dir=output_dir,
        dry_run=dry_run,
    )

    report = converter.convert(pack)
    report_path = output_dir / "conversion-report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report_to_dict(report), indent=2), encoding="utf-8")

    result = report_to_dict(report)
    result["report_path"] = str(report_path)
    return result


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path in {"/", "/index.html"}:
            self._send_html(INDEX_HTML)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

    def do_POST(self) -> None:  # noqa: N802
      if self.path == "/convert-upload":
        self._handle_convert_upload()
        return

      if self.path == "/pick-file":
        try:
          picked = _pick_path(path_type="file")
          self._send_json(HTTPStatus.OK, {"path": picked})
        except Exception as exc:  # noqa: BLE001
          self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        return

      if self.path == "/pick-dir":
        try:
          picked = _pick_path(path_type="directory")
          self._send_json(HTTPStatus.OK, {"path": picked})
        except Exception as exc:  # noqa: BLE001
          self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
        return

      if self.path != "/convert":
        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
        return

      try:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        payload = json.loads(raw.decode("utf-8"))
        result = convert_once(payload)
        self._send_json(HTTPStatus.OK, result)
      except Exception as exc:  # noqa: BLE001
        body = {
          "error": str(exc),
          "traceback": traceback.format_exc(),
        }
        self._send_json(HTTPStatus.BAD_REQUEST, body)

    def _handle_convert_upload(self) -> None:
        content_type = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in content_type:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Expected multipart/form-data"})
            return

        form = cgi.FieldStorage(
            fp=self.rfile,
            headers=self.headers,
            environ={
                "REQUEST_METHOD": "POST",
                "CONTENT_TYPE": content_type,
            },
        )

        if "pack_file" not in form:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Missing pack_file"})
            return

        upload = form["pack_file"]
        if not getattr(upload, "filename", ""):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "No uploaded filename"})
            return

        payload_raw = form.getvalue("payload", "{}")
        try:
            payload = json.loads(payload_raw)
        except Exception:  # noqa: BLE001
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid payload JSON"})
            return

        suffix = Path(upload.filename).suffix
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
            uploaded_bytes = upload.file.read()
            temp_file.write(uploaded_bytes)
            temp_path = temp_file.name

        try:
            payload["input_path"] = temp_path
            result = convert_once(payload)
            self._send_json(HTTPStatus.OK, result)
        except Exception as exc:  # noqa: BLE001
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                },
            )
        finally:
            try:
                os.unlink(temp_path)
            except OSError:
                pass

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return

    def _send_html(self, body: str) -> None:
        data = body.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, status: HTTPStatus, body: dict) -> None:
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def _pick_path(path_type: str) -> str:
    zenity = shutil.which("zenity")
    if zenity is None:
        raise RuntimeError(
            "No picker backend found. Install 'zenity' (Linux) or type the path manually."
        )

    command = [zenity, "--file-selection"]
    if path_type == "directory":
        command.append("--directory")
    elif path_type == "file":
        command.extend(["--file-filter=*.mrpack *.zip"])
    else:
        raise ValueError(f"Unsupported picker type: {path_type}")

    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise RuntimeError("Selection canceled or picker closed.")

    selected = completed.stdout.strip()
    if not selected:
        raise RuntimeError("No path selected.")
    return selected


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run local web GUI for modpack conversion")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind")
    parser.add_argument("--port", type=int, default=8765, help="Port to bind")
    parser.add_argument(
        "--open-browser",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Open the web UI in the default browser on startup",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    url = f"http://{args.host}:{args.port}"
    print(f"Web GUI running at {url}")
    print("Press Ctrl+C to stop.")

    if args.open_browser:
        try:
            webbrowser.open(url)
        except Exception as exc:  # noqa: BLE001
            print(f"Could not auto-open browser: {exc}")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
