"""Synthetic projection and abstention experiment; not an association or production API."""

from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import subprocess


def project(point: tuple, rotation: tuple, translation: tuple, intrinsics: tuple,
            image: tuple, times: tuple, margin: float = 0.0) -> tuple:
    """Project a synthetic radar-frame point or abstain; inputs use meters, seconds and pixels.

    rotation and translation map radar coordinates into camera coordinates, whose
    axes are right/down/forward. Times already share a clock; no clock correction,
    motion compensation, lens distortion, occlusion or uncertainty is modeled.
    A returned pixel is only a projection candidate, never a visibility label.
    """
    def finite_number(value: object) -> bool:
        try:
            return type(value) in (int, float) and math.isfinite(value)
        except OverflowError:
            return False

    def vector(value: object, size: int) -> bool:
        return isinstance(value, (tuple, list)) and len(value) == size and all(map(finite_number, value))

    if not (vector(point, 3) and isinstance(rotation, (tuple, list)) and len(rotation) == 3
            and all(vector(row, 3) for row in rotation) and vector(translation, 3)
            and vector(intrinsics, 4) and vector(image, 2) and vector(times, 3)
            and finite_number(margin)):
        return ('invalid_input',)
    fx, fy, cx, cy = intrinsics
    width, height = image
    radar_time, video_time, max_delta = times
    if (fx <= 0 or fy <= 0 or any(type(n) is not int or n <= 0 for n in image)
            or max_delta < 0 or margin < 0 or 2 * margin >= min(width, height)):
        return ('invalid_input',)
    # A rigid proper rotation, not a reflection, shear or unscaled coordinate map.
    if any(abs(sum(rotation[i][k] * rotation[j][k] for k in range(3)) - (i == j)) > 1e-9
           for i in range(3) for j in range(3)):
        return ('invalid_rotation',)
    a, b, c = rotation
    determinant = (a[0] * (b[1] * c[2] - b[2] * c[1])
                   - a[1] * (b[0] * c[2] - b[2] * c[0])
                   + a[2] * (b[0] * c[1] - b[1] * c[0]))
    if abs(determinant - 1) > 1e-9:
        return ('invalid_rotation',)
    if abs(radar_time - video_time) > max_delta:
        return ('time_mismatch',)
    xyz = tuple(sum(rotation[i][j] * point[j] for j in range(3)) + translation[i]
                for i in range(3))
    if not all(map(math.isfinite, xyz)):
        return ('invalid_input',)
    x, y, z = xyz
    if z <= 0:
        return ('invalid_depth',)
    u, v = fx * (x / z) + cx, fy * (y / z) + cy
    if not math.isfinite(u) or not math.isfinite(v):
        return ('invalid_input',)
    if not (margin <= u < width - margin and margin <= v < height - margin):
        return ('outside_safe_image',)
    return ('candidate', u, v)


def run() -> dict:
    """Run hand-derived synthetic checks and return reproducible aggregate evidence."""
    identity = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    # Radar forward/left/up -> camera right/down/forward; determinant +1.
    radar_to_camera = ((0, -1, 0), (0, 0, -1), (1, 0, 0))
    base = dict(point=(0, 0, 10), rotation=identity, translation=(0, 0, 0),
                intrinsics=(100, 100, 50, 40), image=(100, 80), times=(0, 0, 0), margin=0)
    cases = [
        ('principal', {}, ('candidate', 50, 40)),
        ('axis_and_depth', {'point': (1, -2, 10)}, ('candidate', 60, 20)),
        ('translation', {'point': (1, -2, 10), 'translation': (1, 1, 0)}, ('candidate', 70, 30)),
        ('radar_frame', {'point': (10, -1, 2), 'rotation': radar_to_camera}, ('candidate', 60, 20)),
        ('zero_depth', {'point': (1, 1, 0)}, ('invalid_depth',)),
        ('negative_depth', {'point': (0, 0, -1)}, ('invalid_depth',)),
        ('left_edge_inclusive', {'point': (-5, 0, 10)}, ('candidate', 0, 40)),
        ('right_edge_exclusive', {'point': (5, 0, 10)}, ('outside_safe_image',)),
        ('bottom_edge_exclusive', {'point': (0, 4, 10)}, ('outside_safe_image',)),
        ('margin_excludes_edge', {'point': (-5, 0, 10), 'margin': 1}, ('outside_safe_image',)),
        ('margin_inclusive', {'point': (-4.5, 0, 10), 'margin': 5}, ('candidate', 5, 40)),
        ('rounded_near_margin', {'point': (-4.9, 0, 10), 'margin': 1}, ('outside_safe_image',)),
        ('time_limit_inclusive', {'times': (0, 0.125, 0.125)}, ('candidate', 50, 40)),
        ('time_limit_exceeded', {'times': (0, 0.126, 0.125)}, ('time_mismatch',)),
        ('reflection', {'rotation': ((-1, 0, 0), (0, 1, 0), (0, 0, 1))}, ('invalid_rotation',)),
        ('shear', {'rotation': ((1, 1, 0), (0, 1, 0), (0, 0, 1))}, ('invalid_rotation',)),
        ('nan', {'point': (float('nan'), 0, 10)}, ('invalid_input',)),
        ('huge_integer', {'point': (10 ** 400, 0, 10)}, ('invalid_input',)),
        ('overflowed_projection', {'point': (1e308, 0, 1e-308)}, ('invalid_input',)),
        ('boolean_coordinate', {'point': (True, 0, 10)}, ('invalid_input',)),
        ('infinite_time', {'times': (0, float('inf'), 1)}, ('invalid_input',)),
        ('negative_tolerance', {'times': (0, 0, -1)}, ('invalid_input',)),
        ('invalid_focal', {'intrinsics': (0, 100, 50, 40)}, ('invalid_input',)),
        ('invalid_dimensions', {'image': (100.0, 80)}, ('invalid_input',)),
        ('invalid_margin', {'margin': 40}, ('invalid_input',)),
        ('malformed_matrix', {'rotation': ((1, 0),)}, ('invalid_input',)),
    ]
    counts: Counter[str] = Counter()
    for name, changes, expected in cases:
        actual = project(**(base | changes))
        assert actual[0] == expected[0], (name, actual, expected)
        assert len(actual) == len(expected), (name, actual, expected)
        assert all(math.isclose(a, b, abs_tol=1e-9) for a, b in zip(actual[1:], expected[1:])), name
        counts[actual[0]] += 1
    # Independently calculated inverse projection under the identity transform.
    for point in ((1, 2, 10), (-2, -1, 20), (0, 0, 3)):
        result = project(**(base | {'point': point}))
        assert result[0] == 'candidate'
        _, u, v = result
        assert math.isclose((u - 50) * point[2] / 100, point[0], abs_tol=1e-9)
        assert math.isclose((v - 40) * point[2] / 100, point[1], abs_tol=1e-9)
    return {'scope': 'synthetic_geometry_projection_not_integrated',
            'base_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
            'harness_sha256_lf': hashlib.sha256(Path(__file__).read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
            'labeled_cases': len(cases), 'inverse_projection_checks': 3,
            'decisions': dict(sorted(counts.items())), 'mismatched_expectations': 0,
            'real_data': 'blocked', 'production_changed': False}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2))
