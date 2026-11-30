"""POSIX-only, private, per-identity single-flight media publication."""

import hashlib
import os
import secrets
import stat
from contextlib import contextmanager
from typing import BinaryIO, Callable, Iterator

try:
    import fcntl
except ImportError:  # Windows cannot provide the required cross-process guarantee.
    fcntl = None


def _signature(info: os.stat_result) -> tuple:
    """Purpose: identify a source version. Inputs: stat result. Outputs: version tuple."""
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _root_fd(root: str) -> int:
    """Purpose: open a private root without following links. Inputs: absolute root. Outputs: directory fd."""
    if fcntl is None or not hasattr(os, 'O_NOFOLLOW'):
        raise RuntimeError('POSIX flock and no-follow support are required')
    if not os.path.isabs(root) or os.path.normpath(root) != root or root == '/':
        raise ValueError('cache root must be a normalized absolute private directory')
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for component in root.split('/')[1:]:
            next_fd = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError('cache root must be owned by the current user and mode 0700')
        return fd
    except BaseException:
        os.close(fd)
        raise


@contextmanager
def published_media(root: str, source: str, namespace: str,
                    produce: Callable[[BinaryIO, BinaryIO], None],
                    verify: Callable[[BinaryIO, BinaryIO], bool]) -> Iterator[BinaryIO]:
    """Purpose: publish verified media once per source version and namespace.

    Inputs: existing private root, absolute source, nonempty isolation namespace,
    producer and verifier operating on binary files. Output: open read-only media.
    Callbacks must not retain descriptors; verifier must validate complete output.
    Lock files intentionally persist: removing them could split active lock domains.
    The lock covers verification and publication, not use of the open result.
    """
    if not isinstance(namespace, str) or not namespace or not os.path.isabs(source):
        raise ValueError('absolute source and nonempty namespace are required')
    root_fd = _root_fd(root)
    source_fd = lock_fd = -1
    temporary = None
    try:
        source_fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        initial = os.fstat(source_fd)
        if not stat.S_ISREG(initial.st_mode):
            raise ValueError('source must be a regular file')
        def check_source() -> None:
            """Purpose: reject source replacement or mutation. Inputs: open source. Outputs: none."""
            if (_signature(os.fstat(source_fd)) != _signature(initial) or
                    _signature(os.stat(source, follow_symlinks=False)) != _signature(initial)):
                raise RuntimeError('source changed during publication')

        check_source()
        key = hashlib.sha256(repr((namespace, source, _signature(initial))).encode('utf-8')).hexdigest()
        lock_fd = os.open(key + '.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=root_fd)
        lock_info = os.fstat(lock_fd)
        if not stat.S_ISREG(lock_info.st_mode) or lock_info.st_uid != os.geteuid() or lock_info.st_nlink != 1 or stat.S_IMODE(lock_info.st_mode) != 0o600:
            raise PermissionError('unsafe lock file')
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        check_source()
        name = key + '.media'
        try:
            result_fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root_fd)
        except FileNotFoundError:
            result_fd = -1
        if result_fd >= 0:
            with os.fdopen(result_fd, 'rb') as result, os.fdopen(os.dup(source_fd), 'rb') as src:
                info = os.fstat(result.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600:
                    raise PermissionError('unsafe cached media')
                src.seek(0)
                if verify(src, result):
                    check_source()
                    result.seek(0)
                    fcntl.flock(lock_fd, fcntl.LOCK_UN)
                    yield result
                    return
        temporary = '.media-' + secrets.token_hex(16)
        out_fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=root_fd)
        with os.fdopen(out_fd, 'w+b') as out, os.fdopen(os.dup(source_fd), 'rb') as src:
            src.seek(0)
            produce(src, out)
            out.flush()
            src.seek(0)
            out.seek(0)
            if not verify(src, out):
                raise ValueError('media verification failed')
            check_source()
            os.fsync(out.fileno())
            os.replace(temporary, name, src_dir_fd=root_fd, dst_dir_fd=root_fd)
            temporary = None
        result_fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=root_fd)
        with os.fdopen(result_fd, 'rb') as result:
            check_source()
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            yield result
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary, dir_fd=root_fd)
            except FileNotFoundError:
                pass
        if lock_fd >= 0:
            os.close(lock_fd)
        if source_fd >= 0:
            os.close(source_fd)
        os.close(root_fd)
