"""Synthetic pane hypotheses only; no image inspection or production integration."""

from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import subprocess


def decide(image: tuple, point: tuple, layouts: tuple, seam: int) -> tuple:
    """Return a consensus pane candidate or abstain on unsafe synthetic inputs.

    Inputs are image dimensions, a pixel point, up to eight externally supplied
    (axis, split, first-label, second-label) hypotheses, and an integer seam
    margin. Outputs are a reason and, only for consensus, axis/side/label.
    Labels are assumed inputs, not inferred camera orientations or visibility.
    """
    def finite(value: object) -> bool:
        try:
            return type(value) in (int, float) and math.isfinite(value)
        except OverflowError:
            return False

    if (not isinstance(image, (tuple, list)) or len(image) != 2
            or any(type(n) is not int or not 1 <= n <= 1_000_000 for n in image)
            or not isinstance(point, (tuple, list)) or len(point) != 2
            or not all(map(finite, point)) or type(seam) is not int or seam < 0
            or not isinstance(layouts, (tuple, list)) or not 1 <= len(layouts) <= 8):
        return ('invalid_input',)
    for layout in layouts:
        if not isinstance(layout, (tuple, list)) or len(layout) != 4:
            return ('invalid_input',)
        axis, split, first, second = layout
        if (axis not in ('vertical', 'horizontal') or type(split) is not int
                or first not in ('front', 'rear', 'unknown')
                or second not in ('front', 'rear', 'unknown')
                or (first == second and first != 'unknown')):
            return ('invalid_input',)
        dimension = image[0 if axis == 'vertical' else 1]
        if not (0 < split - seam and split + seam < dimension):
            return ('invalid_input',)
    if not (0 <= point[0] < image[0] and 0 <= point[1] < image[1]):
        return ('outside_image',)
    candidates = set()
    at_seam = False
    unknown = False
    for axis, split, first, second in layouts:
        coordinate = point[0 if axis == 'vertical' else 1]
        if split - seam <= coordinate <= split + seam:
            at_seam = True
        unknown |= 'unknown' in (first, second)
        side = 0 if coordinate < split else 1
        candidates.add((axis, side, (first, second)[side]))
    # ponytail: fixed pixel seam is not uncertainty calibration; use measured bounds before deployment.
    if at_seam:
        return ('seam',)
    if unknown:
        return ('unknown_orientation',)
    if len(candidates) != 1:
        return ('ambiguous_layout',)
    return ('candidate', *next(iter(candidates)))


def run() -> dict:
    """Run labeled cases and a grid oracle; return synthetic aggregate evidence."""
    vertical = ('vertical', 50, 'front', 'rear')
    horizontal = ('horizontal', 40, 'front', 'rear')
    base = dict(image=(100, 80), point=(25, 20), layouts=(vertical,), seam=1)
    cases = [
        ('vertical_first', {}, ('candidate', 'vertical', 0, 'front')),
        ('vertical_second', {'point': (75, 20)}, ('candidate', 'vertical', 1, 'rear')),
        ('horizontal_first', {'layouts': (horizontal,)}, ('candidate', 'horizontal', 0, 'front')),
        ('horizontal_second', {'layouts': (horizontal,), 'point': (25, 60)}, ('candidate', 'horizontal', 1, 'rear')),
        ('exact_left_seam', {'point': (49, 20)}, ('seam',)),
        ('exact_right_seam', {'point': (51, 20)}, ('seam',)),
        ('just_inside_seam', {'point': (math.nextafter(49, 50), 20)}, ('seam',)),
        ('just_outside_seam', {'point': (math.nextafter(49, 0), 20)}, ('candidate', 'vertical', 0, 'front')),
        ('zero_width_seam', {'point': (50, 20), 'seam': 0}, ('seam',)),
        ('origin_inclusive', {'point': (0, 0)}, ('candidate', 'vertical', 0, 'front')),
        ('right_exclusive', {'point': (100, 20)}, ('outside_image',)),
        ('bottom_exclusive', {'point': (25, 80)}, ('outside_image',)),
        ('negative_coordinate', {'point': (-1, 20)}, ('outside_image',)),
        ('unknown_unused_label', {'layouts': (('vertical', 50, 'front', 'unknown'),)}, ('unknown_orientation',)),
        ('different_splits_agree', {'layouts': (vertical, ('vertical', 60, 'front', 'rear'))}, ('candidate', 'vertical', 0, 'front')),
        ('different_splits_disagree', {'point': (55, 20), 'layouts': (vertical, ('vertical', 60, 'front', 'rear'))}, ('ambiguous_layout',)),
        ('axis_disagreement', {'layouts': (vertical, horizontal)}, ('ambiguous_layout',)),
        ('label_disagreement', {'layouts': (vertical, ('vertical', 50, 'rear', 'front'))}, ('ambiguous_layout',)),
        ('any_seam_abstains', {'point': (50, 20), 'layouts': (vertical, horizontal)}, ('seam',)),
        ('empty_candidates', {'layouts': ()}, ('invalid_input',)),
        ('too_many_candidates', {'layouts': (vertical,) * 9}, ('invalid_input',)),
        ('max_candidates', {'layouts': (vertical,) * 8}, ('candidate', 'vertical', 0, 'front')),
        ('invalid_axis', {'layouts': (('diagonal', 50, 'front', 'rear'),)}, ('invalid_input',)),
        ('same_labels', {'layouts': (('vertical', 50, 'front', 'front'),)}, ('invalid_input',)),
        ('invalid_split', {'layouts': (('vertical', 1, 'front', 'rear'),)}, ('invalid_input',)),
        ('nan', {'point': (float('nan'), 20)}, ('invalid_input',)),
        ('huge_integer', {'point': (10 ** 400, 20)}, ('invalid_input',)),
        ('boolean_point', {'point': (True, 20)}, ('invalid_input',)),
        ('boolean_margin', {'seam': True}, ('invalid_input',)),
        ('fractional_dimension', {'image': (100.0, 80)}, ('invalid_input',)),
        ('invalid_label', {'layouts': (('vertical', 50, 'left', 'rear'),)}, ('invalid_input',)),
    ]
    counts: Counter[str] = Counter()
    for name, changes, expected in cases:
        args = base | changes
        actual = decide(**args)
        assert actual == expected, (name, actual, expected)
        assert decide(**(args | {'layouts': args['layouts'][::-1]})) == expected, name
        counts[actual[0]] += 1
    # Independently enumerate a pixel-center grid around two possible split lines.
    grid_checks = 0
    for x in range(100):
        for y in range(80):
            result = decide((100, 80), (x, y), (vertical, ('vertical', 60, 'front', 'rear')), 1)
            if 49 <= x <= 51 or 59 <= x <= 61:
                expected = ('seam',)
            elif x < 49:
                expected = ('candidate', 'vertical', 0, 'front')
            elif x > 61:
                expected = ('candidate', 'vertical', 1, 'rear')
            else:
                expected = ('ambiguous_layout',)
            assert result == expected, (x, y, result, expected)
            grid_checks += 1
    return {'scope': 'synthetic_pane_hypotheses_not_integrated',
            'base_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
            'harness_sha256_lf': hashlib.sha256(Path(__file__).read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
            'labeled_cases': len(cases), 'reversed_order_checks': len(cases),
            'grid_oracle_checks': grid_checks, 'decisions': dict(sorted(counts.items())),
            'mismatched_expectations': 0, 'real_data': 'blocked', 'production_changed': False}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2))
