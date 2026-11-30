"""Synthetic/local audit of precision in the tracker adapter's clock conversion.

This checks arithmetic only; it cannot establish clock units, synchronization,
capture provenance, or that a calibration is correct.
"""

from fractions import Fraction
from numbers import Real
from pathlib import Path
import math

import h5py
import numpy as np


def audit_integer_clock(source: Path, *, clock_key: str, clock_scale: float, clock_offset: float) -> dict:
    """Compare adapter float64 conversion against exact arithmetic on integer ticks.

    Inputs: local HDF path, explicit one-dimensional integer clock dataset, and
    finite float64-compatible scale and offset as used by the adapter. Outputs:
    aggregate rounding error and counts of non-increasing adjacent timestamps.
    Scale and offset are interpreted as their exact binary64 values, not ideal
    decimal values; results do not validate the supplied mapping.
    """
    if not isinstance(clock_key, str) or not clock_key:
        raise ValueError('clock_key must be an explicit dataset path')
    if any(isinstance(v, bool) or not isinstance(v, Real) or not math.isfinite(v)
           for v in (clock_scale, clock_offset)) or clock_scale <= 0:
        raise ValueError('invalid clock conversion')
    scale, offset = float(clock_scale), float(clock_offset)
    if not math.isfinite(scale) or scale <= 0 or not math.isfinite(offset):
        raise ValueError('clock conversion is not representable as float64')
    with h5py.File(source, 'r') as handle:
        dataset = handle[clock_key]
        if (not isinstance(dataset, h5py.Dataset) or dataset.dtype.kind not in 'iu'
                or len(dataset.shape) != 1 or not 1 <= dataset.shape[0] <= 100_000):
            raise ValueError('expected 1 to 100000 integer clock ticks')
        ticks = dataset[:]
    with np.errstate(over='ignore', invalid='ignore'):
        converted = ticks.astype(float) * scale + offset
    if not np.isfinite(converted).all():
        raise ValueError('clock conversion overflow')
    exact_scale, exact_offset = Fraction.from_float(scale), Fraction.from_float(offset)
    max_error = Fraction(0)
    raw_nonincreasing = converted_nonincreasing = lost_increases = 0
    previous_raw = previous_float = None
    for raw, actual in zip(ticks, converted):
        raw = int(raw)
        exact = raw * exact_scale + exact_offset
        max_error = max(max_error, abs(Fraction.from_float(float(actual)) - exact))
        if previous_raw is not None:
            raw_nonincreasing += raw <= previous_raw
            converted_nonincreasing += actual <= previous_float
            lost_increases += raw > previous_raw and actual <= previous_float
        previous_raw, previous_float = raw, actual
    return {'samples': len(ticks), 'raw_nonincreasing': raw_nonincreasing,
            'converted_nonincreasing': converted_nonincreasing,
            'lost_increases': lost_increases, 'max_abs_error_s': float(max_error)}
