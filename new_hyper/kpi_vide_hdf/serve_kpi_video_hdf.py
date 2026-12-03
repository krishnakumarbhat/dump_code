"""Serve the local KPI viewer and browser-compatible video on loopback only."""

import json
import hashlib
import mimetypes
import os
import re
import subprocess
import tempfile
import threading
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit


DESKTOP = Path.home() / 'Desktop'
VIEW = Path(__file__).resolve().parent
DATA = Path(os.environ.get('KVH_DATA', VIEW.parent / 'data_dir' if (VIEW.parent / 'data_dir').is_dir() else DESKTOP / 'data_dir'))
FUSION = VIEW / 'fusion_out'
CONVERSION_LOCK = threading.Lock()
INFERENCE_LOCK = threading.Lock()
INFERENCE = {}


class ViewerHandler(BaseHTTPRequestHandler):
    """Serve only the report, viewer and verified video URLs; no directory listing."""

    def do_GET(self):
        """Respond with a local asset or one bounded seek range."""
        port = self.server.server_port
        if self.headers.get('Host') not in (f'127.0.0.1:{port}', f'localhost:{port}'):
            self.send_error(403)
            return
        path = unquote(urlsplit(self.path).path)
        status = re.fullmatch(r'/infer/status/(\d{8}_\d{6}_\d{4})', path)
        if status:
            with INFERENCE_LOCK:
                process = INFERENCE.get(status[1])
                code = process.poll() if process else None
                state = 'not_started' if not process else ('running' if code is None else ('complete' if code == 0 else 'failed'))
            data = json.dumps({'status': state}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(data)
            return
        if path in ('/', '/index.html'):
            source = VIEW / 'index.html'
        elif path == '/fusion.html':
            source = VIEW / 'fusion.html'
        elif re.fullmatch(r'/fusion/(\d{8}_\d{6}_\d{4}|metrics|metrics_heldout|bench_detectors|pane_calibration|vehicle_prior)\.json', path):
            source = FUSION / path.removeprefix('/fusion/')
        elif path == '/report.json':
            source = VIEW / 'report.json'
        elif re.fullmatch(r'/detections/\d{8}_\d{6}_\d{4}\.json', path):
            captures = json.loads((VIEW / 'report.json').read_text(encoding='utf-8'))['captures']
            if not any(path == '/detections/' + c['id'] + '.json' for c in captures):
                self.send_error(404)
                return
            source = VIEW / path.lstrip('/')
        elif re.fullmatch(r'/data/\d{8}_\d{6}_\d{4}/shared/[A-Za-z0-9_]+\.mp4', path):
            captures = json.loads((VIEW / 'report.json').read_text(encoding='utf-8'))['captures']
            permitted = {c['video'] for c in captures}
            permitted.update(s['overlay'] for c in captures for s in c['sensors'] if s.get('overlay'))
            if path not in permitted:
                self.send_error(404)
                return
            original = (DATA / path.removeprefix('/data/')).resolve()
            if not original.is_relative_to(DATA.resolve()) or not original.is_file():
                self.send_error(404)
                return
            # ponytail: encode once on first use; upgrade to a background job for long videos.
            cache = VIEW / 'browser_video'
            cache.mkdir(exist_ok=True)
            source = cache / (original.parent.parent.name + '-' + hashlib.sha256(path.encode()).hexdigest()[:16] + '.mp4')
            with CONVERSION_LOCK:
                if not source.exists():
                    fd, temporary = tempfile.mkstemp(suffix='.mp4', dir=cache)
                    os.close(fd)
                    try:
                        subprocess.run(['ffmpeg', '-nostdin', '-y', '-loglevel', 'error', '-i', str(original),
                                        '-threads', '1', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p',
                                        '-an', '-movflags', '+faststart', temporary], check=True, timeout=600)
                        os.replace(temporary, source)
                    except (OSError, subprocess.SubprocessError):
                        self.send_error(503, 'Video conversion failed; install FFmpeg with libx264')
                        return
                    finally:
                        if os.path.exists(temporary):
                            os.unlink(temporary)
        else:
            self.send_error(404)
            return
        if not source.is_file():
            self.send_error(404)
            return
        size = source.stat().st_size
        start, end = 0, size - 1
        header = self.headers.get('Range')
        if header:
            match = re.fullmatch(r'bytes=(\d+)-(\d*)', header)
            if not match or int(match[1]) >= size:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{size}')
                self.end_headers()
                return
            start = int(match[1])
            end = min(int(match[2]) if match[2] else end, end)
            if end < start:
                self.send_error(416)
                return
        self.send_response(206 if header else 200)
        self.send_header('Content-Type', mimetypes.guess_type(source.name)[0] or 'application/octet-stream')
        self.send_header('Content-Length', str(end - start + 1))
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        if header:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.end_headers()
        with source.open('rb') as stream:
            stream.seek(start)
            remaining = end - start + 1
            while remaining:
                block = stream.read(min(remaining, 1024 * 1024))
                if not block:
                    break
                try:
                    self.wfile.write(block)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    break
                remaining -= len(block)

    def do_POST(self):
        """Allow an explicit same-origin request to process one held-out capture."""
        if self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}' or self.headers.get('Origin') != f'http://127.0.0.1:{self.server.server_port}':
            self.send_error(403)
            return
        match = re.fullmatch(r'/infer/(\d{8}_\d{6}_\d{4})', urlsplit(self.path).path)
        if not match or self.headers.get('Content-Length', '0') != '0':
            self.send_error(400)
            return
        capture = match[1]
        captures = json.loads((VIEW / 'report.json').read_text(encoding='utf-8'))['captures']
        if not any(c['id'] == capture and c['split'] == 'held_out' for c in captures):
            self.send_error(404)
            return
        with INFERENCE_LOCK:
            process = INFERENCE.get(capture)
            if process and process.poll() is None:
                self.send_response(202)
                self.end_headers()
                return
            if any(p.poll() is None for p in INFERENCE.values()):
                self.send_error(409, 'Another detection job is already running')
                return
            deps = Path.home() / 'AppData/Local/Temp/opencode/hpcc-cv-pilot/deps'
            script = VIEW / 'infer_kpi_video_hdf.py'
            if not deps.is_dir() or not script.is_file():
                self.send_error(503, 'Local model dependencies not available')
                return
            env = os.environ.copy()
            env['PYTHONPATH'] = str(deps)
            process = subprocess.Popen([sys.executable, str(script), '--test-id', capture],
                                       cwd=str(VIEW), env=env, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            INFERENCE[capture] = process
        self.send_response(202)
        self.end_headers()


if __name__ == '__main__':
    print('Open http://127.0.0.1:8765/   (Ctrl+C to stop)', flush=True)
    ThreadingHTTPServer(('127.0.0.1', 8765), ViewerHandler).serve_forever()
