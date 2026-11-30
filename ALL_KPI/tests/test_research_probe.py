from pathlib import Path
import subprocess
import sys
import json

import pytest


def test_probe_bounds_and_reports_schema(tmp_path):
    """Check schema-only output, entry limit and inaccessible root reporting."""
    h5py = pytest.importorskip('h5py')
    script = Path(__file__).resolve().parents[1] / 'auto_research_results' / 'probe_assets.py'
    with h5py.File(tmp_path / 'capture.h5', 'w') as handle:
        handle.create_dataset('tracks/x', shape=(200,), dtype='f4')
    result = subprocess.check_output(
        [sys.executable, str(script), '--entry-cap', '1', str(tmp_path), str(tmp_path / 'missing')], text=True,
    )
    local, missing = json.loads(result)
    assert local['entries'] == 1 and local['entry_cap_reached']
    assert local['examples'][0]['datasets'] == [{'name': 'tracks/x', 'shape': [200], 'dtype': 'float32'}]
    assert missing['errors'] == {'FileNotFoundError': 1}
