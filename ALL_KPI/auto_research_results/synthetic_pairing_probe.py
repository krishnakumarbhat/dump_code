"""Synthetic-only exact pairing contract; no scanning, file access, or service integration."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess


def pair(left: list[dict[str, str]], right: list[dict[str, str]]) -> dict[str, str]:
    """Return per-session decisions for validated synthetic report/video descriptors.

    Every descriptor needs exact session, capture, and DGPS-mode fields. Any
    duplicate on either side of a session forces abstention, even across modes.
    Malformed descriptors invalidate the batch instead of hiding a collision.
    """
    groups: dict[str, tuple[list[dict[str, str]], list[dict[str, str]]]] = {}
    for side, records in enumerate((left, right)):
        for record in records:
            if not isinstance(record, dict) or any(
                not isinstance(record.get(k), str) or not record[k] or record[k] != record[k].strip()
                for k in ('session', 'capture', 'mode')
            ) or record['mode'] not in ('enabled', 'disabled'):
                raise ValueError('invalid synthetic descriptor')
            groups.setdefault(record['session'], ([], []))[side].append(record)
    decisions = {}
    for session, (reports, videos) in groups.items():
        if len(reports) > 1 or len(videos) > 1:
            decisions[session] = 'collision'
        elif not reports or not videos:
            decisions[session] = 'missing'
        elif (reports[0]['capture'], reports[0]['mode']) != (videos[0]['capture'], videos[0]['mode']):
            decisions[session] = 'mismatch'
        else:
            decisions[session] = 'paired'
    return decisions


def run() -> dict:
    """Execute independent, hand-labeled synthetic cases and return aggregate evidence."""
    def item(session: str = 's1', capture: str = 'c1', mode: str = 'enabled') -> dict[str, str]:
        return {'session': session, 'capture': capture, 'mode': mode}

    a, b = item(), item('s2', 'c2', 'disabled')
    cases = [
        ('exact', [a], [a], {'s1': 'paired'}),
        ('different_capture', [a], [item(capture='c2')], {'s1': 'mismatch'}),
        ('different_mode', [a], [item(mode='disabled')], {'s1': 'mismatch'}),
        ('different_session', [a], [b], {'s1': 'missing', 's2': 'missing'}),
        ('missing_video', [a], [], {'s1': 'missing'}),
        ('missing_report', [], [a], {'s1': 'missing'}),
        ('duplicate_report', [a, a], [a], {'s1': 'collision'}),
        ('duplicate_video', [a], [a, a], {'s1': 'collision'}),
        ('same_session_other_mode', [a, item(mode='disabled')], [a], {'s1': 'collision'}),
        ('same_session_other_capture', [a], [a, item(capture='c2')], {'s1': 'collision'}),
        ('independent_sessions', [a, b], [a, b], {'s1': 'paired', 's2': 'paired'}),
        ('mixed_collision', [a, a, b], [a, b], {'s1': 'collision', 's2': 'paired'}),
        ('empty', [], [], {}),
    ]
    counts: Counter[str] = Counter()
    for name, left, right, expected in cases:
        result = pair(left, right)
        assert result == expected, name
        assert pair(left[::-1], right[::-1]) == expected, name + ':reverse'
        counts.update(result.values())
    invalid = [{}, item(session=''), item(session=' s1'), item(mode='unknown'),
               {'session': None, 'capture': 'c1', 'mode': 'enabled'}]
    for record in invalid:
        try:
            pair([a, record], [a])
        except ValueError:
            continue
        raise AssertionError('invalid descriptor did not invalidate batch')
    return {'scope': 'synthetic_exact_pairing_contract_not_integrated',
            'base_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
            'harness_sha256_lf': hashlib.sha256(Path(__file__).read_bytes().replace(b'\r\n', b'\n')).hexdigest(),
            'labeled_cases': len(cases), 'reversed_order_checks': len(cases),
            'invalid_batch_checks': len(invalid), 'session_decisions': dict(sorted(counts.items())),
            'mismatched_expectations': 0, 'real_data': 'blocked', 'production_changed': False}


if __name__ == '__main__':
    print(json.dumps(run(), indent=2))
