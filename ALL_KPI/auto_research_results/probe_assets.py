"""Bounded, read-only inventory; no radar samples or video frames are exported."""

import argparse
import json
import os
import shutil
import subprocess
from collections import Counter
from pathlib import Path


def metadata(path: Path) -> dict:
    """Return bounded HDF dataset descriptors or video stream headers for a file."""
    if path.suffix.casefold() in {'.hdf', '.hdf5', '.h5'}:
        import h5py

        datasets = []
        with h5py.File(path, 'r') as handle:
            visited = 0

            def describe(name: str, obj: object) -> bool | None:
                """Collect a dataset descriptor and stop at either metadata budget."""
                nonlocal visited
                visited += 1
                if isinstance(obj, h5py.Dataset):
                    datasets.append({'name': name, 'shape': obj.shape, 'dtype': str(obj.dtype)[:180]})
                return True if visited >= 512 or len(datasets) >= 48 else None

            truncated = handle.visititems(describe) is not None
        return {'datasets': datasets, 'metadata_cap_reached': truncated}
    if path.suffix.casefold() in {'.mp4', '.avi', '.mkv', '.mov'} and shutil.which('ffprobe'):
        result = subprocess.run(
            ['ffprobe', '-v', 'error', '-protocol_whitelist', 'file', '-select_streams', 'v:0',
             '-show_entries', 'stream=codec_name,width,height,avg_frame_rate,duration',
             '-of', 'json', str(path.resolve())],
            check=True, capture_output=True, timeout=10,
        )
        return json.loads(result.stdout)
    return {}


def inventory(root: Path, limit: int, samples: int) -> dict:
    """Walk one root without following child symlinks; return inventory and sample metadata."""
    extensions = {'.hdf', '.hdf5', '.h5', '.mp4', '.avi', '.mkv', '.mov', '.html', '.png', '.jpeg', '.jpg'}
    errors = Counter()
    counts = Counter()
    examples = []
    pending = [root]
    entries = 0
    while pending and entries < limit:
        folder = pending.pop()
        try:
            with os.scandir(folder) as listing:
                for entry in listing:
                    entries += 1
                    if entry.is_dir(follow_symlinks=False):
                        pending.append(Path(entry.path))
                    elif entry.is_file(follow_symlinks=False):
                        path = Path(entry.path)
                        suffix = path.suffix.casefold()
                        counts[suffix] += 1
                        if suffix in extensions and counts[suffix] <= samples:
                            example = {'path': str(path.relative_to(root)), 'bytes': entry.stat(follow_symlinks=False).st_size}
                            try:
                                example.update(metadata(path))
                            except (OSError, ValueError, ImportError, subprocess.SubprocessError) as exc:
                                example['metadata_error'] = type(exc).__name__
                            examples.append(example)
                    if entries >= limit:
                        break
        except OSError as exc:
            errors[type(exc).__name__] += 1
    return {'root': str(root), 'entries': entries, 'entry_cap_reached': entries >= limit,
            'extensions': dict(counts), 'examples': examples, 'errors': dict(errors)}


def main() -> None:
    """Parse root paths and limits and write one JSON inventory to stdout."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('roots', type=Path, nargs='+')
    parser.add_argument('--entry-cap', type=int, default=3000)
    parser.add_argument('--samples-per-extension', type=int, default=2)
    args = parser.parse_args()
    if args.entry_cap <= 0 or not 0 <= args.samples_per_extension <= 10:
        parser.error('entry cap must be positive; samples per extension must be 0–10')
    print(json.dumps([inventory(root, args.entry_cap, args.samples_per_extension) for root in args.roots], indent=2))


if __name__ == '__main__':
    main()
