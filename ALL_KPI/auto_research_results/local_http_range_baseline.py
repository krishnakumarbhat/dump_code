"""Exercise only a generated fixture over an ephemeral loopback HTTP server."""

import concurrent.futures
import hashlib
import http.client
import json
import logging
from pathlib import Path
import random
import subprocess
import tempfile
import threading
import time

from local_range_baseline import main, percentile
from werkzeug.serving import make_server


def run() -> dict:
    """Return bounded, repeated fixture-only HTTP observations; never contact a service."""
    payload = bytes(range(256)) * 1024
    cases = [('bytes=0-4095', 206, 0, 4095),
             ('bytes=1024-8191', 206, 1024, 8191),
             ('bytes=-2048', 206, len(payload) - 2048, len(payload) - 1),
             (f'bytes={len(payload)-1}-999999', 206, len(payload) - 1, len(payload) - 1),
             (f'bytes={len(payload)}-', 416, None, None)]
    rng = random.Random(5009)
    old_dirs, old_transcode = main._hyperlink_get_user_dirs, main._hyperlink_prepare_browser_video
    rows = []
    with tempfile.TemporaryDirectory(prefix='http-range-fixture-') as directory:
        root = Path(directory)
        main._hyperlink_get_user_dirs = lambda: (str(root), str(root), str(root))
        # ponytail: cached synthetic bytes only; transcode, Gunicorn and proxies need separate tests.
        main._hyperlink_prepare_browser_video = lambda path: path

        def fixture_only(environ, start_response):
            """Reject every non-fixture route before the application sees the request."""
            if environ.get('REQUEST_METHOD') != 'GET' or environ.get('PATH_INFO') != '/hyperlink/data/video/fixture.mp4':
                start_response('404 Not Found', [('Content-Length', '0')])
                return [b'']
            return main.app(environ, start_response)

        server = None
        thread = None
        try:
            server = make_server('127.0.0.1', 0, fixture_only, threaded=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def batch(users: int, repetitions: int, offset: int) -> dict:
                """Measure synchronized clients and validate status, byte interval and body."""
                barrier = threading.Barrier(users, timeout=30)

                def client(index: int) -> list[tuple[float, bool, bool]]:
                    """Return request latency, byte-validity and transport-error observations."""
                    observations = []
                    barrier.wait()
                    for item in range(repetitions):
                        header, status, start, end = cases[(index + item + offset) % len(cases)]
                        connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=30)
                        started = time.perf_counter()
                        try:
                            connection.request('GET', '/hyperlink/data/video/fixture.mp4', headers={'Range': header})
                            response = connection.getresponse()
                            data = response.read()
                            expected = f'bytes {start}-{end}/{len(payload)}' if status == 206 else f'bytes */{len(payload)}'
                            valid = (response.status == status and response.getheader('Content-Range') == expected
                                     and (status == 416 or (data == payload[start:end + 1]
                                          and response.getheader('Content-Length') == str(len(data)))))
                            observations.append(((time.perf_counter() - started) * 1000, valid, False))
                        except (OSError, http.client.HTTPException):
                            observations.append(((time.perf_counter() - started) * 1000, False, True))
                        finally:
                            connection.close()
                    return observations

                started = time.perf_counter()
                with concurrent.futures.ThreadPoolExecutor(max_workers=users) as pool:
                    samples = [sample for group in pool.map(client, range(users)) for sample in group]
                seconds = time.perf_counter() - started
                latencies = [value for value, _, _ in samples]
                return {'requests': len(samples), 'bad_responses': sum(not ok for _, ok, _ in samples),
                        'transport_errors': sum(error for _, _, error in samples),
                        'p50_ms': round(percentile(latencies, .5), 3),
                        'p95_ms': round(percentile(latencies, .95), 3),
                        'wall_seconds': round(seconds, 3),
                        'completed_per_second': round((len(samples) - sum(error for _, _, error in samples)) / seconds, 2)}

            for trial in range(3):
                order = [10, 25, 50]
                rng.shuffle(order)
                for users in order:
                    (root / 'fixture.mp4').write_bytes(payload)
                    offset = rng.randrange(len(cases))
                    rows.append({'trial': trial + 1, 'users': users, 'case_offset': offset,
                                 'fresh_written_first_pass': batch(users, 1, offset),
                                 'immediate_repeat': batch(users, 4, offset)})
        finally:
            if server is not None:
                if thread is not None and thread.is_alive():
                    server.shutdown()
                    thread.join(timeout=10)
                server.server_close()
            main._hyperlink_get_user_dirs, main._hyperlink_prepare_browser_video = old_dirs, old_transcode
    try:
        import psutil
        rss = psutil.Process().memory_info().rss
    except ImportError:
        rss = None
    return {'scope': 'synthetic_loopback_http_fixture_only_not_hpcc',
            'application_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
            'harness_sha256_lf': hashlib.sha256(Path(__file__).read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
            'seed': 5009, 'fixture_bytes': len(payload), 'cases': [case[0] for case in cases],
            'server': 'werkzeug_threaded_ephemeral_loopback', 'transcode': 'bypassed',
            'os_cache_state': 'unknown_for_both_phases', 'rss_bytes_after': rss, 'results': rows}


if __name__ == '__main__':
    logging.disable(logging.CRITICAL)
    result = run()
    print(json.dumps(result, indent=2))
    if any(row[phase]['bad_responses'] for row in result['results']
           for phase in ('fresh_written_first_pass', 'immediate_repeat')):
        raise SystemExit(1)
