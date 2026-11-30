"""Synthetic RFC precondition ordering on already-evaluated facts, not an HTTP server."""

import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path
import subprocess


def decision(method: str, if_match: bool | None, unmodified: bool | None,
             none_match: bool | None, modified: bool | None,
             range_requested: bool, if_range: bool | None) -> int:
    """Return a synthetic GET/HEAD status for trusted, already-parsed conditions.

    Inputs: None means absent/ignored; Booleans are condition truth values,
    except none_match means an entity-tag matched. Range, if requested, is
    assumed syntactically valid, applicable, satisfiable and permitted.
    Output: hypothetical 200, 206, 304 or 412; no bytes or headers are served.
    """
    facts = (if_match, unmodified, none_match, modified, if_range)
    if method not in ('GET', 'HEAD') or type(range_requested) is not bool:
        raise ValueError('unsupported method or range fact')
    if any(value is not None and type(value) is not bool for value in facts):
        raise ValueError('conditions must be Boolean or absent')
    if if_match is False or (if_match is None and unmodified is False):
        return 412
    if none_match is True or (none_match is None and modified is False):
        return 304
    if method == 'GET' and range_requested and if_range is not False:
        return 206
    return 200


def run() -> dict:
    """Check named precedence cases and an independently expressed finite oracle."""
    if not __debug__:
        raise RuntimeError('run without Python optimization so assertions execute')
    base = dict(method='GET', if_match=None, unmodified=None, none_match=None,
                modified=None, range_requested=True, if_range=None)
    examples = [
        ('range', {}, 206),
        ('head_ignores_range', {'method': 'HEAD'}, 200),
        ('failed_if_match', {'if_match': False, 'none_match': True}, 412),
        ('if_match_ignores_unmodified', {'if_match': True, 'unmodified': False}, 206),
        ('failed_unmodified', {'unmodified': False}, 412),
        ('matching_if_none_match', {'none_match': True}, 304),
        ('none_match_ignores_modified', {'none_match': False, 'modified': False}, 206),
        ('unmodified_before_none_match', {'unmodified': False, 'none_match': True}, 412),
        ('matching_if_match_then_none_match', {'if_match': True, 'none_match': True}, 304),
        ('not_modified', {'modified': False}, 304),
        ('stale_if_range', {'if_range': False}, 200),
        ('not_modified_before_stale_if_range', {'none_match': True, 'if_range': False}, 304),
        ('if_range_without_range', {'range_requested': False, 'if_range': False}, 200),
        ('head_none_match', {'method': 'HEAD', 'none_match': True}, 304),
    ]
    for name, changes, expected in examples:
        assert decision(**(base | changes)) == expected, name
    counts: Counter[int] = Counter()
    for method, im, us, inm, ms, requested, ir in itertools.product(
            ('GET', 'HEAD'), (None, False, True), (None, False, True),
            (None, False, True), (None, False, True), (False, True), (None, False, True)):
        # Independent Boolean oracle: each row's earlier outcome masks later outcomes.
        fail = im is False or (im is None and us is False)
        not_modified = inm is True or (inm is None and ms is False)
        partial = method == 'GET' and requested and ir is not False
        expected = 412 * fail + 304 * (not fail and not_modified) + \
            206 * (not fail and not not_modified and partial) + \
            200 * (not fail and not not_modified and not partial)
        actual = decision(method, im, us, inm, ms, requested, ir)
        assert actual == expected, (method, im, us, inm, ms, requested, ir)
        counts[actual] += 1
    # 4/9 fail, 5/9 survive; among survivors 4/9 are not modified;
    # of the rest 1/6 are GET with an applicable requested range.
    assert counts == {412: 432, 304: 240, 206: 50, 200: 250}, counts
    invalid_cases = [({'if_match': 1}, 'conditions must be Boolean or absent'),
                     ({'none_match': 'yes'}, 'conditions must be Boolean or absent'),
                     ({'if_range': 0}, 'conditions must be Boolean or absent'),
                     ({'range_requested': 1}, 'unsupported method or range fact'),
                     ({'method': 'POST'}, 'unsupported method or range fact')]
    for changes, message in invalid_cases:
        try:
            decision(**(base | changes))
        except ValueError as exc:
            assert str(exc) == message, (changes, exc)
            continue
        raise AssertionError(f'accepted invalid synthetic fact: {changes}')
    return {'scope': 'synthetic_precondition_order_trusted_facts_not_http',
            'base_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'],
                                                      cwd=Path(__file__).resolve().parents[2], text=True).strip(),
            'harness_sha256_lf': hashlib.sha256(Path(__file__).read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
            'named_cases': len(examples), 'truth_table_cases': sum(counts.values()),
            'status_counts': dict(sorted(counts.items())), 'invalid_fact_cases': len(invalid_cases),
            'mismatches': 0, 'production_changed': False, 'real_data': 'blocked'}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2))
