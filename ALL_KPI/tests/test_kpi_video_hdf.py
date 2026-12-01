"""Local viewer regression checks with temporary synthetic data."""

import importlib.util
import json
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import h5py
import pytest


ROOT = Path(__file__).resolve().parents[1] / 'auto_research_results'


def load(name):
    """Load a viewer script directly without modifying global module paths."""
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_manifest_verifies_and_abstains(tmp_path):
    """An exact manifest is accepted; altered bytes are never presented as verified."""
    import hashlib

    mod = load('build_kpi_video_hdf')
    cap = tmp_path / '20261016_120213_0000'
    cap.mkdir()
    video = 'shared/CEER_PT047_20261016_120213_0000_g02_combined.mp4'
    files = [video]
    for mode in ('dgps_enabled', 'dgps_disabled'):
        for role in ('Input', 'Output'):
            name = f'{mode}/HDF_{role}/SRR_CEER_PT047_20261016_120213_0000_b05_HDF_Report.h5'
            dest = cap / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with h5py.File(dest, 'w') as f:
                f.create_dataset('test', data=[1, 2])
                f.create_dataset('01_Scan_Index/scan_index', data=[20, 21, 23])
            files.append(name)
    (cap / video).parent.mkdir()
    (cap / video).write_bytes(b'fake fixture')
    rows = [{'asset': name, 'bytes': (cap / name).stat().st_size,
             'sha256': hashlib.sha256((cap / name).read_bytes()).hexdigest()} for name in files]
    (cap / 'manifest.json').write_text(json.dumps({'capture': cap.name, 'files': rows}))
    result = mod.build_capture(cap)
    assert result['split'] == 'held_out' and result['score']['status'] == 'unavailable'
    assert len(result['sensors'][0]['variants']) == 2
    assert result['sensors'][0]['variants'][0]['input_scan_indices'] == [20, 21, 23]
    (cap / video).write_bytes(b'altered')
    with pytest.raises(ValueError, match='checksum'):
        mod.build_capture(cap)


def test_server_is_confined(tmp_path, monkeypatch):
    """Only expected local viewer files are served; ranges and host checks work."""
    mod = load('serve_kpi_video_hdf')
    monkeypatch.setattr(mod, 'VIEW', tmp_path)
    (tmp_path / 'index.html').write_bytes(b'0123456789')
    server = ThreadingHTTPServer(('127.0.0.1', 0), mod.ViewerHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        with urlopen(Request(base + '/', headers={'Host': '127.0.0.1:8765', 'Range': 'bytes=2-5'})) as response:
            assert response.status == 206 and response.read() == b'2345'
        for path, host, status in [('/report.json', 'evil.example', 403), ('/../secret', '127.0.0.1:8765', 404)]:
            with pytest.raises(HTTPError) as error:
                urlopen(Request(base + path, headers={'Host': host}))
            assert error.value.code == status
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
