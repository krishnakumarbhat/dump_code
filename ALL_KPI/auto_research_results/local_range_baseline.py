"""Run a bounded, synthetic in-process video-route baseline; no network access."""
import concurrent.futures
import hashlib
import importlib.metadata
import json
import logging
import math
import os
from pathlib import Path
import platform
import subprocess
import tempfile
import threading
import time

# Importing the application initializes its databases; isolate them before import.
_sandbox = tempfile.TemporaryDirectory(prefix='range-baseline-')
for _key in ('HPCC_PROJECT_ROOT', 'HPCC_BUNDLE_ROOT'):
    os.environ.pop(_key, None)
os.environ.update({'FLASK_ENV': 'testing', 'DATABASE_URL': 'sqlite:///:memory:',
                   'CACHE_HTML_DIR': _sandbox.name,
                   'HPCC_RUNTIME_DB': str(Path(_sandbox.name) / 'runtime.sqlite'),
                   'HPC_TOOLS_DISABLE_DEFAULT_ADMIN': '1', 'HPCC_CLUSTER': 'southfield'})
logging.disable(logging.CRITICAL)
from main_html import app as main


def percentile(values: list[float], p: float) -> float:
    """Return the nearest-rank percentile of a nonempty sample."""
    return sorted(values)[math.ceil(len(values) * p) - 1]


def run() -> dict:
    """Exercise the existing route with synthetic bytes and validate each response."""
    payload = bytes(range(256)) * 1024
    cases = [
        ('bytes=0-4095', 206, 0, 4095),
        ('bytes=1024-8191', 206, 1024, 8191),
        ('bytes=-2048', 206, len(payload) - 2048, len(payload) - 1),
        (f'bytes={len(payload)-1}-999999', 206, len(payload) - 1, len(payload) - 1),
        (f'bytes={len(payload)}-', 416, None, None),
    ]
    results = []
    originals = main._hyperlink_get_user_dirs, main._hyperlink_prepare_browser_video
    old_disable = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with tempfile.TemporaryDirectory(prefix='range-fixture-') as directory:
            root = Path(directory)
            main._hyperlink_get_user_dirs = lambda: (str(root), str(root), str(root))
            # ponytail: isolate cached-byte serving, not transcode or storage misses.
            main._hyperlink_prepare_browser_video = lambda path: path
            for users in (10, 25, 50):
                name = f'fixture-{users}.mp4'
                (root / name).write_bytes(payload)
                route = '/hyperlink/data/video/' + name

                def batch(repetitions: int) -> dict:
                    """Measure concurrent client requests and check payloads and range headers."""
                    barrier = threading.Barrier(users)

                    def client_run(index: int) -> list[tuple[float, bool]]:
                        client = main.app.test_client()
                        barrier.wait(timeout=30)
                        observations = []
                        for item in range(repetitions):
                            header, status, start, end = cases[(index + item) % len(cases)]
                            started = time.perf_counter()
                            response = client.get(route, headers={'Range': header})
                            data = response.get_data()
                            elapsed = (time.perf_counter() - started) * 1000
                            expected_range = f'bytes {start}-{end}/{len(payload)}' if status == 206 else f'bytes */{len(payload)}'
                            valid = (response.status_code == status and response.headers.get('Content-Range') == expected_range
                                     and (status == 416 or (data == payload[start:end + 1]
                                          and response.headers.get('Content-Length') == str(len(data)))))
                            response.close()
                            observations.append((elapsed, valid))
                        return observations

                    started = time.perf_counter()
                    with concurrent.futures.ThreadPoolExecutor(max_workers=users) as pool:
                        samples = [sample for group in pool.map(client_run, range(users)) for sample in group]
                    seconds = time.perf_counter() - started
                    latencies = [value for value, _ in samples]
                    return {'requests': len(samples), 'bad_responses': sum(not ok for _, ok in samples),
                            'p50_ms': round(percentile(latencies, .50), 3),
                            'p95_ms': round(percentile(latencies, .95), 3),
                            'wall_seconds': round(seconds, 3), 'completed_per_second': round(len(samples) / seconds, 2)}

                results.append({'users': users, 'fresh_fixture_first_pass': batch(1), 'warmed_fixture': batch(6)})
            client = main.app.test_client()
            full = client.get(route)
            etag = full.headers.get('ETag')
            full.close()
            stale = client.get(route, headers={'Range': 'bytes=0-3', 'If-Range': '"stale-validator"'})
            stale_status = stale.status_code
            stale.close()
            not_modified = client.get(route, headers={'Range': 'bytes=0-3', 'If-None-Match': etag or '"missing"'})
            not_modified_status = not_modified.status_code
            not_modified.close()
            head = client.head(route, headers={'Range': 'bytes=0-3'})
            head_status = head.status_code
            head.close()
    finally:
        main._hyperlink_get_user_dirs, main._hyperlink_prepare_browser_video = originals
        logging.disable(old_disable)
    try:
        import psutil
        rss = psutil.Process().memory_info().rss
    except ImportError:
        rss = None
    return {'scope': 'synthetic_in_process_wsgi_not_http_or_hpcc',
            'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
            'harness_sha256_lf': hashlib.sha256(Path(__file__).read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
            'python': platform.python_version(), 'flask': importlib.metadata.version('flask'),
            'werkzeug': importlib.metadata.version('werkzeug'), 'logical_cpus': os.cpu_count(),
            'fixture_bytes': len(payload), 'rss_bytes_after': rss, 'cases': [case[0] for case in cases],
            'os_cache_state': 'unknown', 'transcode': 'bypassed', 'range_profile': 'southfield', 'results': results,
            'conditional_probe': {'etag_present': bool(etag), 'stale_if_range_status': stale_status,
                                  'if_none_match_with_range_status': not_modified_status,
                                  'head_with_range_status': head_status}}


if __name__ == '__main__':
    result = run()
    print(json.dumps(result, indent=2))
    if any(phase['bad_responses'] for row in result['results'] for phase in
           (row['fresh_fixture_first_pass'], row['warmed_fixture'])):
        raise SystemExit(1)
