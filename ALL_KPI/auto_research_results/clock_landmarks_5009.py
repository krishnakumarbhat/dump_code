"""Validate operator-reviewed clock landmarks for an exact HDF/video pair."""

import json
import math
import re

from capture_clock_fit import fit_capture_clock


_LIMIT = 32768
_SHA = re.compile(r'[0-9a-f]{64}\Z')
_ID = re.compile(r'[a-zA-Z0-9_.-]{1,64}\Z')
_ORIGINS = {'recorded_sync_marker', 'source_clock_export', 'reviewed_shared_event'}


def _unique_pairs(pairs: list[tuple]) -> dict:
    """Build a JSON object and reject duplicate keys at every level."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def fit_reviewed_manifest(raw: bytes, *, video_sha256: str, hdf_sha256: str,
                          max_residual_seconds: float) -> dict:
    """Fit landmarks only when bound to both independently hashed input artifacts.

    The calling operator must verify event provenance and compute the expected
    hashes from the actual inputs. This is format/binding validation, not a
    signature or proof that a review actually happened. Unknown input never
    falls back to frame counts or guessed offsets.
    """
    try:
        if not isinstance(raw, bytes) or not 1 <= len(raw) <= _LIMIT:
            raise ValueError('invalid manifest length')
        if not all(isinstance(v, str) and _SHA.fullmatch(v) for v in (video_sha256, hdf_sha256)):
            raise ValueError('invalid expected artifact hashes')
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_pairs)
        if (not isinstance(doc, dict) or set(doc) != {
                'version', 'video_sha256', 'hdf_sha256', 'pts_basis', 'anchors'}
                or type(doc['version']) is not int or doc['version'] != 1
                or doc['pts_basis'] != 'relative_to_first_video_frame'):
            raise ValueError('unsupported landmark manifest')
        if doc['video_sha256'] != video_sha256 or doc['hdf_sha256'] != hdf_sha256:
            raise ValueError('landmark manifest does not match the HDF/video hashes')
        rows = doc['anchors']
        if not isinstance(rows, list) or not 3 <= len(rows) <= 100:
            raise ValueError('need 3 to 100 reviewed anchors')
        points, ids = [], []
        for row in rows:
            if (not isinstance(row, dict) or set(row) != {'event_id', 'origin', 'scan', 'pts_s'}
                    or not isinstance(row['event_id'], str) or not _ID.fullmatch(row['event_id'])
                    or not isinstance(row['origin'], str) or row['origin'] not in _ORIGINS
                    or type(row['scan']) is not int or row['scan'] < 0
                    or type(row['pts_s']) not in (int, float) or not math.isfinite(row['pts_s'])
                    or row['pts_s'] < 0):
                raise ValueError('invalid or unreviewed clock landmark')
            ids.append(row['event_id'])
            points.append((row['scan'], row['pts_s']))
        if len(set(ids)) != len(ids):
            raise ValueError('each anchor needs a distinct evidence event')
        result = fit_capture_clock(points, max_residual_seconds=max_residual_seconds)
        if result['available']:
            result['inlier_event_ids'] = [ids[i] for i in result['inlier_indices']]
        return result
    except (ValueError, UnicodeError, RecursionError, OverflowError) as exc:
        return {'available': False, 'reason': str(exc) if isinstance(exc, ValueError)
                and not isinstance(exc, (UnicodeError, json.JSONDecodeError)) else 'malformed landmark manifest'}
