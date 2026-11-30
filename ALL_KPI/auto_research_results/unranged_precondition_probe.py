"""Probe ordinary conditional GET/HEAD on generated data, without networking."""

import hashlib
import importlib.metadata
import json
import logging
import os
from pathlib import Path
import subprocess
import tempfile


def run() -> dict:
    """Exercise synthetic route preconditions; return statuses and byte comparisons."""
    with tempfile.TemporaryDirectory(prefix='precondition-probe-') as directory:
        root = Path(directory)
        for key in ('HPCC_PROJECT_ROOT', 'HPCC_BUNDLE_ROOT'):
            os.environ.pop(key, None)
        os.environ.update({'FLASK_ENV': 'testing', 'DATABASE_URL': 'sqlite:///:memory:',
                           'CACHE_HTML_DIR': directory, 'HPCC_RUNTIME_DB': str(root / 'runtime.sqlite'),
                           'HPC_TOOLS_DISABLE_DEFAULT_ADMIN': '1', 'HPCC_CLUSTER': 'southfield'})
        logging.disable(logging.CRITICAL)
        from main_html import app as main

        payload = bytes(range(256)) * 2
        file_path = root / 'fixture.mp4'
        file_path.write_bytes(payload)
        os.utime(file_path, (946684800, 946684800))
        originals = main._hyperlink_get_user_dirs, main._hyperlink_prepare_browser_video
        main._hyperlink_get_user_dirs = lambda: (directory, directory, directory)
        main._hyperlink_prepare_browser_video = lambda path: path
        try:
            client = main.app.test_client()
            route = '/hyperlink/data/video/fixture.mp4'
            full = client.get(route)
            assert full.status_code == 200 and full.data == payload
            etag = full.headers['ETag']
            full.close()
            past = 'Fri, 01 Jan 1999 00:00:00 GMT'
            future = 'Sat, 01 Jan 2005 00:00:00 GMT'
            cases = [
                ('strong_match', 'GET', {'If-Match': etag}, 200),
                ('weak_match', 'GET', {'If-Match': 'W/' + etag}, 412),
                ('wildcard_match', 'GET', {'If-Match': '*'}, 200),
                ('stale_match', 'GET', {'If-Match': '"stale"'}, 412),
                ('weak_none_match', 'GET', {'If-None-Match': 'W/' + etag}, 304),
                ('wildcard_none_match', 'GET', {'If-None-Match': '*'}, 304),
                ('stale_none_match', 'GET', {'If-None-Match': '"stale"'}, 200),
                ('match_then_none_match', 'GET', {'If-Match': etag, 'If-None-Match': etag}, 304),
                ('failed_match_before_none_match', 'GET', {'If-Match': '"stale"', 'If-None-Match': etag}, 412),
                ('ignore_date_with_if_match', 'GET', {'If-Match': etag, 'If-Unmodified-Since': past}, 200),
                ('ignore_date_with_if_none_match', 'GET', {'If-None-Match': '"stale"', 'If-Modified-Since': future}, 200),
                ('unmodified_since_failed', 'GET', {'If-Unmodified-Since': past}, 412),
                ('modified_since_matching', 'GET', {'If-Modified-Since': future}, 304),
                ('head_weak_none_match', 'HEAD', {'If-None-Match': 'W/' + etag}, 304),
            ]
            results = []
            for name, method, headers, expected in cases:
                response = client.open(route, method=method, headers=headers)
                data = response.get_data()
                expected_body = payload if expected == 200 and method == 'GET' else b'' if expected in (200, 304) else None
                results.append({'case': name, 'method': method, 'expected_status': expected,
                                'observed_status': response.status_code,
                                'expected_body_matches': None if expected_body is None else data == expected_body,
                                'body_length': len(data), 'etag_matches_full': response.headers.get('ETag') == etag})
                response.close()
            assert results[0]['observed_status'] == 200 and results[0]['expected_body_matches']
            assert results[3]['observed_status'] == 412
        finally:
            main._hyperlink_get_user_dirs, main._hyperlink_prepare_browser_video = originals
    return {'scope': 'synthetic_application_unranged_preconditions_in_process_not_http',
            'base_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
            'harness_sha256_lf': hashlib.sha256(Path(__file__).read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
            'flask': importlib.metadata.version('flask'), 'werkzeug': importlib.metadata.version('werkzeug'),
            'fixture_bytes': len(payload), 'cases': results, 'real_data': 'blocked', 'production_changed': False}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2))
