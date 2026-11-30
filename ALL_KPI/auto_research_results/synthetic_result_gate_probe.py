"""Synthetic completed-result display contract; not application authorization."""

import hashlib
import itertools
import json
from pathlib import Path
import subprocess


def visible(*, enabled: object, authorized: object, trusted: object,
            completed: object, pair_id: object, result_pair_id: object,
            current_hashes: object, result_hashes: object) -> bool:
    """Return whether trusted synthetic facts satisfy the proposed read gate.

    Inputs are hypothetical server-side facts, not claims from a request or result.
    Outputs are only a Boolean decision; this does not authenticate any facts.
    """
    def valid_hashes(value: object) -> bool:
        return (type(value) is tuple and len(value) == 2 and all(
            type(item) is str and len(item) == 64
            and all(c in '0123456789abcdef' for c in item) for item in value))

    return (enabled is True and authorized is True and trusted is True
            and completed is True and type(pair_id) is int and pair_id > 0
            and type(result_pair_id) is int and result_pair_id == pair_id
            and valid_hashes(current_hashes) and valid_hashes(result_hashes)
            and current_hashes == result_hashes)


def run() -> dict:
    """Check every Boolean gate combination and stale/malformed synthetic facts."""
    hashes = tuple(hashlib.sha256(value).hexdigest() for value in (b'report', b'video'))
    base = dict(enabled=True, authorized=True, trusted=True, completed=True,
                pair_id=1, result_pair_id=1, current_hashes=hashes, result_hashes=hashes)
    for flags in itertools.product((False, True), repeat=4):
        case = base | dict(zip(('enabled', 'authorized', 'trusted', 'completed'), flags))
        assert visible(**case) is all(flags), flags
    cases = [
        ('wrong_pair', {'result_pair_id': 2}),
        ('boolean_pair', {'pair_id': True, 'result_pair_id': True}),
        ('zero_pair', {'pair_id': 0, 'result_pair_id': 0}),
        ('stale_report', {'result_hashes': ('0' * 64, hashes[1])}),
        ('stale_video', {'result_hashes': (hashes[0], '0' * 64)}),
        ('swapped_roles', {'result_hashes': hashes[::-1]}),
        ('missing_digest', {'result_hashes': (hashes[0], '')}),
        ('invalid_digest', {'result_hashes': (hashes[0], 'x' * 64)}),
        ('uppercase_digest', {'result_hashes': (hashes[0], hashes[1].upper())}),
        ('list_not_tuple', {'current_hashes': list(hashes)}),
        ('string_enabled', {'enabled': 'true'}),
        ('integer_authorized', {'authorized': 1}),
        ('missing_completion', {'completed': None}),
    ]
    for name, changes in cases:
        assert not visible(**(base | changes)), name
    return {'scope': 'synthetic_result_read_gate_not_integrated',
            'base_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
            'harness_sha256_lf': hashlib.sha256(Path(__file__).read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
            'boolean_combinations_checked': 16, 'negative_cases_checked': len(cases),
            'mismatched_expectations': 0, 'production_changed': False,
            'real_data': 'blocked'}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2))
