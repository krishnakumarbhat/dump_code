"""Multiprocess and security regressions for private media publication."""
import multiprocessing
import os
from pathlib import Path
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from main_html.media_singleflight_5009 import published_media


def _worker(root, source, start, count, locked):
    """Purpose: simulate competing producers. Inputs: fixture and counter. Outputs: none."""
    def produce(src, out):
        with count.get_lock():
            count.value += 1
        time.sleep(0.1)
        out.write(src.read())
    def verify(src, out):
        return src.read() == out.read()
    start.wait()
    if locked:
        with published_media(root, source, 'tenant', produce, verify) as result:
            assert result.read() == b'media'
    else:
        with open(source, 'rb') as src, open(os.devnull, 'wb') as out:
            produce(src, out)


@unittest.skipUnless(os.name == 'posix', 'requires POSIX flock')
class MediaTests(unittest.TestCase):
    def test_consumers_do_not_hold_producer_lock(self):
        """Cold and warm streams can proceed without blocking another consumer."""
        import fcntl
        import tempfile

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'cache'
            root.mkdir(mode=0o700)
            source = Path(directory) / 'source'
            source.write_bytes(b'media')
            for _ in range(2):
                with published_media(str(root), str(source), 'tenant', lambda src, out: out.write(src.read()),
                                     lambda src, out: src.read() == out.read()) as result:
                    with next(root.glob('*.lock')).open('rb') as lock:
                        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        self.assertEqual(result.read(), b'media')

    def test_multiprocess_and_fail_closed(self):
        """Purpose: exercise contention and trust boundaries. Inputs: fixture. Outputs: assertions."""
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'cache'
            root.mkdir(mode=0o700)
            source = Path(directory) / 'source'
            source.write_bytes(b'media')
            ctx = multiprocessing.get_context('spawn')
            counts = []
            for locked in (False, True):
                start = ctx.Event()
                count = ctx.Value('i', 0)
                workers = [ctx.Process(target=_worker, args=(str(root), str(source), start, count, locked)) for _ in range(4)]
                for worker in workers:
                    worker.start()
                start.set()
                for worker in workers:
                    worker.join(15)
                    self.assertEqual(worker.exitcode, 0)
                counts.append(count.value)
            self.assertEqual(counts, [4, 1])
            def verify(src, out):
                return src.read() == out.read()
            calls = []
            def copy(src, out):
                calls.append(1)
                out.write(src.read())
            with published_media(str(root), str(source), 'another-tenant', copy, verify) as result:
                self.assertEqual(result.read(), b'media')
            self.assertEqual(len(calls), 1)
            with self.assertRaises(ValueError):
                with published_media(str(root), str(source), 'failed', lambda src, out: out.write(b'bad'), verify):
                    pass
            self.assertFalse(list(root.glob('.media-*')))
            def replace(src, out):
                out.write(src.read())
                replacement = source.with_name('replacement')
                replacement.write_bytes(b'other')
                os.replace(replacement, source)
            with self.assertRaises(RuntimeError):
                with published_media(str(root), str(source), 'other', replace, verify):
                    pass
            self.assertFalse(list(root.glob('.media-*')))
            root.chmod(0o755)
            with self.assertRaises(PermissionError):
                with published_media(str(root), str(source), 'tenant', replace, verify):
                    pass
            root.chmod(0o700)
            link = Path(directory) / 'link'
            link.symlink_to(root, target_is_directory=True)
            with self.assertRaises(OSError):
                with published_media(str(link), str(source), 'tenant', replace, verify):
                    pass


if __name__ == '__main__':
    unittest.main()
