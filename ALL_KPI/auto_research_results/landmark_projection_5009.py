"""Offline bridge from reviewed scan/PTS landmarks to tracker projection.

Inputs must be immutable local snapshots throughout hashing and projection.
Manifest review, scan identity, timestamp basis and calibration are external
responsibilities; matching hashes and a fit cannot establish any of them.
"""

import hashlib
from pathlib import Path

import h5py
import numpy as np

from clock_landmarks_5009 import fit_reviewed_manifest
from tracker_projection_5009 import project_tracker


def _sha256(path: Path) -> str:
    """Hash the supplied local artifact incrementally; return its SHA-256."""
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def project_with_landmarks(source: Path, video: Path, destination: Path, manifest: bytes,
                           *, max_residual_seconds: float, clock_key: str, **geometry) -> dict:
    """Project only scans within a reviewed, asset-bound landmark interval.

    Inputs: immutable HDF/video snapshots, manifest bytes, explicit tolerance,
    scan dataset path and project_tracker geometry arguments. Output: fit and
    projection counts; validation failures raise ValueError before output.
    The video PTS and downstream detections must use first-frame-relative time.
    No extrapolation, estimated offset or clock-unit conversion is substituted.
    """
    source, video, destination = Path(source), Path(video), Path(destination)
    fit = fit_reviewed_manifest(manifest, video_sha256=_sha256(video),
                                hdf_sha256=_sha256(source),
                                max_residual_seconds=max_residual_seconds)
    if not fit['available']:
        raise ValueError('landmark fit unavailable: ' + fit['reason'])
    with h5py.File(source, 'r') as handle:
        scans = handle[clock_key]
        if (not isinstance(scans, h5py.Dataset) or scans.dtype.kind not in 'iu'
                or len(scans.shape) != 1 or not 1 <= scans.shape[0] <= 1_000_000):
            raise ValueError('scan clock must be a bounded one-dimensional integer dataset')
        values = scans[:]
    lo, hi = fit['valid_scan_interval']
    if (np.any(values < lo) or np.any(values > hi) or np.any(values > 2**53)
            or np.any(values[1:] <= values[:-1])):
        raise ValueError('scan clock must increase within the landmark interval')
    # ponytail: reject the whole output instead of dropping out-of-range scans;
    # add explicit per-frame abstention only after the scorer has that contract.
    times = values.astype(float) * fit['seconds_per_scan'] + fit['intercept_seconds']
    if not np.isfinite(times).all() or np.any(times < 0) or np.any(times[1:] <= times[:-1]):
        raise ValueError('converted PTS must be finite, nonnegative and strictly increasing')
    counts = project_tracker(source, destination, clock_key=clock_key,
                             clock_scale=fit['seconds_per_scan'],
                             clock_offset=fit['intercept_seconds'], **geometry)
    return {'fit': fit, 'projection': counts}
