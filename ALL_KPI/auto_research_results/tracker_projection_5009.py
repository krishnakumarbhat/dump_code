"""Convert explicitly mapped tracker arrays to scorer-compatible projected HDF.

No schema, clock, axes, units, camera, pane, or visibility is inferred. The
caller must verify all of these against the actual capture before use.
"""

from pathlib import Path
from typing import Mapping, Sequence

import h5py
import numpy as np


def project_tracker(source: Path, destination: Path, *, clock_key: str,
                    coordinate_keys: Mapping[str, str], clock_scale: float,
                    clock_offset: float, rotation: Sequence[Sequence[float]],
                    translation: Sequence[float], intrinsics: Sequence[float],
                    image_size: Sequence[int], pane: Sequence[float]) -> dict:
    """Project mapped HDF coordinates into a normalized composite image.

    Inputs: three explicit dataset paths keyed x/y/z, each [frames, objects]
    in a common metric radar frame, and one clock [frames]. Clock seconds are
    raw*clock_scale+clock_offset in the video clock domain. Rotation and
    translation map radar to camera right/down/forward. Intrinsics are
    fx,fy,cx,cy in pixels; image_size is width,height and pane is normalized
    left,top,right,bottom. All-NaN coordinate triples are padding; partial
    NaNs and infinities are errors. No distortion or occlusion is modeled.

    Outputs: newly created HDF datasets /clock_s and /radar_xy_norm plus
    aggregate counts. Out-of-view and nonpositive-depth observations become
    [-1,-1], preserving scorer coverage; padding remains [NaN,NaN].
    """
    if set(coordinate_keys) != {'x', 'y', 'z'} or any(not isinstance(v, str) or not v for v in coordinate_keys.values()):
        raise ValueError('coordinate_keys must explicitly map x, y and z to dataset paths')
    if len(set(coordinate_keys.values())) != 3 or not isinstance(clock_key, str) or not clock_key:
        raise ValueError('coordinate paths must be distinct and clock_key must be explicit')
    r = np.asarray(rotation, dtype=float)
    t = np.asarray(translation, dtype=float)
    intr = np.asarray(intrinsics, dtype=float)
    dims = np.asarray(image_size)
    rect = np.asarray(pane, dtype=float)
    if (r.shape != (3, 3) or t.shape != (3,) or intr.shape != (4,) or dims.shape != (2,) or rect.shape != (4,)
            or not all(np.isfinite(v).all() for v in (r, t, intr, dims, rect))
            or not np.isfinite(clock_scale) or clock_scale <= 0 or not np.isfinite(clock_offset)
            or not np.allclose(r @ r.T, np.eye(3), rtol=0, atol=1e-9)
            or not np.isclose(np.linalg.det(r), 1, rtol=0, atol=1e-9)
            or np.any(intr[:2] <= 0) or np.any(dims <= 0) or np.any(dims != np.floor(dims))
            or not (0 <= rect[0] < rect[2] <= 1 and 0 <= rect[1] < rect[3] <= 1)):
        raise ValueError('invalid calibration, clock conversion, image size or pane')
    with h5py.File(source, 'r') as handle:
        datasets = [handle[clock_key], *(handle[coordinate_keys[k]] for k in ('x', 'y', 'z'))]
        if any(not isinstance(d, h5py.Dataset) or d.dtype.kind not in 'iuf' for d in datasets):
            raise ValueError('clock and coordinate paths must be numeric datasets')
        clock, x, y, z = datasets
        if (len(clock.shape) != 1 or not clock.shape[0] or len(x.shape) != 2 or
                x.shape[0] != clock.shape[0] or y.shape != x.shape or z.shape != x.shape or
                x.size > 1_000_000):
            raise ValueError('expected clock [frames] and coordinates [frames, objects], at most 1M points')
        times = np.asarray(clock[:], dtype=float) * clock_scale + clock_offset
        xyz = np.stack([np.asarray(d[:], dtype=float) for d in (x, y, z)], axis=-1)
    if not np.isfinite(times).all() or not (np.diff(times) > 0).all():
        raise ValueError('converted clock must be finite and strictly increasing')
    padding = np.isnan(xyz).all(axis=-1)
    if not (np.isfinite(xyz).all(axis=-1) | padding).all():
        raise ValueError('coordinate triples must be finite or all NaN padding')
    with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
        camera = xyz @ r.T + t
        u = intr[0] * camera[..., 0] / camera[..., 2] + intr[2]
        v = intr[1] * camera[..., 1] / camera[..., 2] + intr[3]
    valid_math = np.isfinite(camera).all(axis=-1) & np.isfinite(u) & np.isfinite(v)
    # A finite zero-depth point is outside view, but numerical overflow is an error.
    if np.any(~padding & (~np.isfinite(camera).all(axis=-1) | ((camera[..., 2] > 0) & ~valid_math))):
        raise ValueError('projection overflow')
    visible = (~padding & valid_math & (camera[..., 2] > 0) & (u >= 0) & (u < dims[0]) & (v >= 0) & (v < dims[1]))
    output = np.full((*x.shape, 2), -1., dtype=float)
    output[padding] = np.nan
    output[..., 0][visible] = rect[0] + (u[visible] / dims[0]) * (rect[2] - rect[0])
    output[..., 1][visible] = rect[1] + (v[visible] / dims[1]) * (rect[3] - rect[1])
    with h5py.File(destination, 'x') as out:
        out.create_dataset('clock_s', data=times)
        out.create_dataset('radar_xy_norm', data=output)
    observations = int((~padding).sum())
    in_view = int(visible.sum())
    return {'observations': observations, 'in_view': in_view, 'outside': observations - in_view,
            'coverage': in_view / observations if observations else None}
