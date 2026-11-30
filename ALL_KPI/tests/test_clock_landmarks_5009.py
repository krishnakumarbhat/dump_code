import json
from pathlib import Path
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'auto_research_results'))
from clock_landmarks_5009 import fit_reviewed_manifest


def _manifest():
    """Return a three-anchor fixture tied to two placeholder artifact hashes."""
    return {'version': 1, 'video_sha256': 'a' * 64, 'hdf_sha256': 'b' * 64,
            'pts_basis': 'relative_to_first_video_frame',
            'anchors': [{'event_id': f'event-{i}', 'origin': 'recorded_sync_marker',
                         'scan': i * 10, 'pts_s': float(i)} for i in range(3)]}


def _fit(document):
    """Run the contract with explicit expected identities and a residual budget."""
    raw = document if isinstance(document, bytes) else json.dumps(document).encode()
    return fit_reviewed_manifest(raw, video_sha256='a' * 64, hdf_sha256='b' * 64,
                                 max_residual_seconds=.02)


def test_fits_only_bound_evidence():
    """Retain the evidence IDs used in the fit and reject a different HDF variant."""
    doc = _manifest()
    result = _fit(doc)
    assert result['available'] and result['seconds_per_scan'] == .1
    assert result['inlier_event_ids'] == ['event-0', 'event-1', 'event-2']
    doc['hdf_sha256'] = 'c' * 64
    assert not _fit(doc)['available']


def test_abstains_on_guessed_or_repeated_evidence():
    """A frame-count estimate or the same event twice is not independent evidence."""
    doc = _manifest()
    doc['anchors'][0]['origin'] = 'frame_count_ratio'
    assert not _fit(doc)['available']
    doc = _manifest()
    doc['anchors'][1]['event_id'] = doc['anchors'][0]['event_id']
    assert not _fit(doc)['available']


def test_rejects_bad_json_and_unknown_pts_basis():
    """Malformed JSON and implicit timestamps never silently produce a fit."""
    assert not _fit(b'{"version":1,"version":1}')['available']
    assert not _fit(b' ' * 32769)['available']
    doc = _manifest()
    doc['pts_basis'] = 'unknown'
    assert not _fit(doc)['available']
