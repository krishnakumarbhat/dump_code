"""Exercise deterministic synthetic file mutation between path stat and open."""

import hashlib
import importlib.metadata
import json
import logging
import os
from pathlib import Path
import subprocess
import tempfile


def run() -> dict:
    """Use isolated generated fixtures and return only response metadata."""
    if not __debug__:
        raise RuntimeError('run without Python optimization so assertions execute')
    with tempfile.TemporaryDirectory(prefix='range-mutation-') as directory:
        root = Path(directory)
        for key in ('HPCC_PROJECT_ROOT', 'HPCC_BUNDLE_ROOT'):
            os.environ.pop(key, None)
        os.environ.update({'FLASK_ENV': 'testing', 'DATABASE_URL': 'sqlite:///:memory:',
                           'CACHE_HTML_DIR': directory, 'HPCC_RUNTIME_DB': str(root / 'runtime.sqlite'),
                           'HPC_TOOLS_DISABLE_DEFAULT_ADMIN': '1'})
        logging.disable(logging.CRITICAL)
        from main_html import app as main

        path = root / 'fixture.mp4'
        original_size = os.path.getsize
        originals = (main._hyperlink_get_user_dirs, main._hyperlink_prepare_browser_video,
                     main.detect_environment_cluster)
        main._hyperlink_get_user_dirs = lambda: (directory, directory, directory)
        main._hyperlink_prepare_browser_video = lambda name: name
        observations = []
        try:
            client = main.app.test_client()
            for site in ('krakow', 'southfield'):
                main.detect_environment_cluster = lambda: site
                for case, changed in (('stable', None), ('truncate', b'abc'),
                                      ('replace_longer', b'ABCDEFGHIJ')):
                    path.write_bytes(b'abcdefgh')
                    fired = []

                    def size_then_mutate(name):
                        size = original_size(name)
                        if changed is not None and Path(name) == path and not fired:
                            fired.append(True)
                            # Simulate another writer after stat; only this generated fixture changes.
                            if case == 'truncate':
                                path.write_bytes(changed)
                            else:
                                replacement = root / 'replacement.tmp'
                                replacement.write_bytes(changed)
                                os.replace(replacement, path)
                        return size

                    main.os.path.getsize = size_then_mutate
                    try:
                        response = client.get('/hyperlink/data/video/fixture.mp4',
                                              headers={'Range': 'bytes=1-7'})
                        try:
                            data = response.get_data()
                            observations.append({'site_setting': site, 'case': case,
                                                 'mutation_fired': bool(fired),
                                                 'status': response.status_code,
                                                 'content_range': response.headers.get('Content-Range'),
                                                 'content_length': response.headers.get('Content-Length'),
                                                 'body_length': len(data),
                                                 'body_matches_current_fixture': data == path.read_bytes()[1:8],
                                                 'current_fixture_size': original_size(path)})
                        finally:
                            response.close()
                    finally:
                        main.os.path.getsize = original_size
        finally:
            main.os.path.getsize = original_size
            (main._hyperlink_get_user_dirs, main._hyperlink_prepare_browser_video,
             main.detect_environment_cluster) = originals

    for row in observations:
        assert row['status'] == 206 and row['content_range'] == 'bytes 1-7/8', row
        assert row['body_matches_current_fixture'], row
        if row['case'] == 'stable':
            assert not row['mutation_fired'] and row['body_length'] == 7 and row['content_length'] == '7', row
        elif row['case'] == 'truncate':
            assert row['mutation_fired'] and row['body_length'] == 2 and row['content_length'] == '2', row
            assert row['current_fixture_size'] == 3, row
        else:
            assert row['mutation_fired'] and row['body_length'] == 7 and row['content_length'] == '7', row
            assert row['current_fixture_size'] == 10, row
    assert len(observations) == 6
    return {'scope': 'synthetic_mutation_application_in_process_not_http',
            'base_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'],
                cwd=Path(__file__).resolve().parents[2], text=True).strip(),
            'harness_sha256_lf': hashlib.sha256(Path(__file__).read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
            'flask': importlib.metadata.version('flask'), 'werkzeug': importlib.metadata.version('werkzeug'),
            'cases': observations, 'production_changed': False, 'real_data': 'blocked'}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2))
