"""Operator-controlled offline validation results; no asset paths are returned.

Use an existing, absolute, private directory from trusted server configuration.
Only the offline operator should have write access. Symlinks in the directory
path and result files are refused; platforms lacking safe dir-fd operations fail
closed. Callers must authorize saved_id against the database before reading.

Binding is a dict of the exact current database values for owner_net_id,
html_folder, video_name, overlay_name, remote_html_path, remote_video_path,
and remote_overlay_path (nullable overlay fields remain None). Changing any
value invalidates the result. Fingerprints detect stale bindings, not malicious
writers or in-place asset content changes. Operators must refresh results when
asset contents change in place.

Offline operator: write_result(root, saved_id, binding, summary) atomically
replaces <saved_id>.json. Summary has exactly score and pass_percentage
(finite numbers from 0 to 100), ranking (positive integer), and total_count
and passed_count (nonnegative integers, passed_count <= total_count). These
are independently supplied measurements; no scores or rankings are calculated.
"""

import hashlib
import json
import math
import os
import secrets
import stat
import unittest
import tempfile

MAX_FILE_BYTES = 65536
_BINDING_KEYS = frozenset(('owner_net_id', 'html_folder', 'video_name', 'overlay_name',
                           'remote_html_path', 'remote_video_path', 'remote_overlay_path'))
_SUMMARY_KEYS = frozenset(('score', 'pass_percentage', 'ranking', 'total_count', 'passed_count'))


def _fingerprint(binding: dict) -> str:
    """Purpose: bind current owner and asset references; inputs: binding; output: digest."""
    if not isinstance(binding, dict) or set(binding) != _BINDING_KEYS:
        raise ValueError('invalid binding')
    for key, value in binding.items():
        if not isinstance(value, str) and not (key in ('overlay_name', 'remote_overlay_path') and value is None):
            raise ValueError('invalid binding')
    if not binding['owner_net_id']:
        raise ValueError('invalid owner')
    return hashlib.sha256(json.dumps(binding, sort_keys=True, ensure_ascii=True,
                                     separators=(',', ':')).encode('ascii')).hexdigest()


def _validate_summary(summary: dict) -> dict:
    """Purpose: validate public measurements; inputs: summary; output: validated copy."""
    if not isinstance(summary, dict) or set(summary) != _SUMMARY_KEYS:
        raise ValueError('invalid summary')
    for key in ('score', 'pass_percentage'):
        value = summary[key]
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 100:
            raise ValueError('invalid percentage')
    for key in ('ranking', 'total_count', 'passed_count'):
        if type(summary[key]) is not int or summary[key] < (1 if key == 'ranking' else 0):
            raise ValueError('invalid count or ranking')
    if summary['passed_count'] > summary['total_count']:
        raise ValueError('invalid counts')
    return dict(summary)


def _open_root(root: str) -> int:
    """Purpose: safely open trusted directory; inputs: absolute path; output: directory fd."""
    if not isinstance(root, (str, os.PathLike)) or not os.path.isabs(root):
        raise ValueError('root must be an absolute path')
    # ponytail: require POSIX dir-fd and no-follow support; implement native
    # Windows handle traversal before enabling this store on Windows.
    if os.name != 'posix' or not hasattr(os, 'O_NOFOLLOW') or not hasattr(os, 'O_DIRECTORY'):
        raise OSError('secure directory traversal unavailable')
    path = os.fspath(root)
    if not isinstance(path, str) or any(part in ('.', '..') for part in path.split('/')):
        raise ValueError('invalid root')
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open('/', flags)
    try:
        for component in filter(None, path.split('/')):
            child = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise OSError('validation directory must be owned by the service account and not group/world writable')
        return fd
    except BaseException:
        os.close(fd)
        raise


def _name(saved_id: int) -> str:
    """Purpose: restrict lookup to persisted numeric IDs; inputs: ID; output: basename."""
    if type(saved_id) is not int or saved_id < 1:
        raise ValueError('invalid saved ID')
    return str(saved_id) + '.json'


def _unique_pairs(pairs: list) -> dict:
    """Purpose: reject ambiguous JSON; inputs: object pairs; output: unique mapping."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def read_result(root: str, saved_id: int, binding: dict) -> dict | None:
    """Purpose: read matching public summary; inputs: trusted root, ID, binding; output: summary or None."""
    try:
        name, fingerprint = _name(saved_id), _fingerprint(binding)
        directory = _open_root(root)
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            with os.fdopen(fd, 'rb') as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    return None
                data = stream.read(MAX_FILE_BYTES + 1)
        finally:
            os.close(directory)
        if len(data) > MAX_FILE_BYTES:
            return None
        record = json.loads(data.decode('utf-8'), object_pairs_hook=_unique_pairs)
        if (not isinstance(record, dict) or set(record) != {'version', 'saved_id', 'fingerprint', 'summary'}
                or type(record['version']) is not int or record['version'] != 1
                or type(record['saved_id']) is not int or record['saved_id'] != saved_id
                or record['fingerprint'] != fingerprint):
            return None
        return _validate_summary(record['summary'])
    except (OSError, ValueError, TypeError, UnicodeError, OverflowError, RecursionError):
        return None


def write_result(root: str, saved_id: int, binding: dict, summary: dict) -> None:
    """Purpose: atomically publish offline measurements; inputs: trusted root, ID, binding, summary; output: None.

    Raises on invalid input or I/O errors; the caller must supply independently
    measured results. The directory must exist and be writable only by trusted operators.
    """
    name = _name(saved_id)
    record = {'version': 1, 'saved_id': saved_id, 'fingerprint': _fingerprint(binding),
              'summary': _validate_summary(summary)}
    data = json.dumps(record, sort_keys=True, allow_nan=False, separators=(',', ':')).encode('utf-8')
    if len(data) > MAX_FILE_BYTES:
        raise ValueError('result too large')
    directory = _open_root(root)
    temp = '.validation-' + secrets.token_hex(16)
    created = False
    try:
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
        created = True
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, name, src_dir_fd=directory, dst_dir_fd=directory)
        created = False
    finally:
        try:
            if created:
                os.unlink(temp, dir_fd=directory)
        finally:
            os.close(directory)


class _StoreTests(unittest.TestCase):
    """Purpose: exercise offline store boundaries; inputs: unittest; output: assertions."""

    def test_validation(self) -> None:
        """Purpose: validate inputs on all platforms; inputs: sample data; output: assertions."""
        summary = dict(score=92.5, pass_percentage=90, ranking=2, total_count=10, passed_count=9)
        self.assertEqual(_validate_summary(summary), summary)
        for invalid in (dict(summary, score=float('nan')), dict(summary, ranking=True),
                        dict(summary, passed_count=11), dict(summary, pass_percentage=101),
                        dict(summary, path='/secret')):
            with self.assertRaises(ValueError):
                _validate_summary(invalid)
        self.assertIsNone(read_result('relative', 1, {}))
        self.assertIsNone(read_result('relative', '../1', {}))

    @unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'requires secure POSIX dir-fd')
    def test_roundtrip_and_rejection(self) -> None:
        """Purpose: check binding, schema, size and symlinks; inputs: temporary directory; output: assertions."""
        binding = dict(owner_net_id='owner', html_folder='h', video_name='v', overlay_name=None,
                       remote_html_path='/h', remote_video_path='/v', remote_overlay_path=None)
        summary = dict(score=92.5, pass_percentage=90, ranking=2, total_count=10, passed_count=9)
        with tempfile.TemporaryDirectory() as root:
            self.assertIsNone(read_result(root, 1, binding))
            write_result(root, 1, binding, summary)
            self.assertEqual(read_result(root, 1, binding), summary)
            self.assertIsNone(read_result(root, 1, dict(binding, owner_net_id='other')))
            self.assertIsNone(read_result(root, 1, dict(binding, remote_video_path='/changed')))
            self.assertIsNone(read_result(root, True, binding))
            with self.assertRaises(ValueError):
                write_result(root, 1, binding, dict(summary, score=float('nan')))
            with self.assertRaises(ValueError):
                write_result(root, 1, binding, dict(summary, passed_count=11))
            with open(os.path.join(root, '1.json'), 'wb') as stream:
                stream.write(b'x' * (MAX_FILE_BYTES + 1))
            self.assertIsNone(read_result(root, 1, binding))
            os.unlink(os.path.join(root, '1.json'))
            os.symlink('/etc/passwd', os.path.join(root, '1.json'))
            self.assertIsNone(read_result(root, 1, binding))
            write_result(root, 1, binding, summary)
            self.assertEqual(read_result(root, 1, binding), summary)


if __name__ == '__main__':
    unittest.main()
