"""Shared helpers: capture discovery, session split, ffmpeg frame decoding."""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]          # new_hyper/
DATA = Path(os.environ.get('KVH_DATA', ROOT / 'data_dir'))
OUT = Path(os.environ.get('KVH_OUT', ROOT / 'kpi_vide_hdf' / 'fusion_out'))

# Session-level split. One full session (121921, 4 captures) plus the single-capture
# session 122945 are held out; they are never used to choose thresholds.
HELD_OUT_SESSIONS = ('20261016_121921', '20261016_122945')


@dataclass
class Capture:
    id: str
    folder: Path
    combined: Path | None
    eagle: dict = field(default_factory=dict)       # sensor -> mp4
    hdf: dict = field(default_factory=dict)         # (sensor, variant, io) -> h5 (only when present)

    @property
    def session(self) -> str:
        return self.id.rsplit('_', 1)[0]

    @property
    def split(self) -> str:
        return 'heldout' if self.session in HELD_OUT_SESSIONS else 'dev'


def discover(data: Path = DATA) -> list[Capture]:
    """List every capture folder; HDF paths are filled only for files that exist locally."""
    caps = []
    for folder in sorted(p for p in data.iterdir() if re.fullmatch(r'\d{8}_\d{6}_\d{4}', p.name)):
        shared = folder / 'shared'
        combined = next(iter(sorted(shared.glob('*_combined.mp4'))), None)
        eagle = {}
        for mp4 in shared.glob('*_output_video_overlay.mp4'):
            eagle[mp4.name.split('_', 1)[0]] = mp4
        hdf = {}
        for h5 in folder.glob('*/HDF_*/*.h5'):
            variant, io = h5.parent.parent.name, h5.parent.name.replace('HDF_', '').lower()
            hdf[(h5.name.split('_', 1)[0], variant, io)] = h5
        caps.append(Capture(folder.name, folder, combined, eagle, hdf))
    return caps


def probe(path: Path) -> dict:
    out = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                          'stream=width,height,r_frame_rate,nb_frames,duration', '-of', 'json', str(path)],
                         capture_output=True, text=True, check=True).stdout
    s = json.loads(out)['streams'][0]
    num, den = map(int, s['r_frame_rate'].split('/'))
    return {'width': int(s['width']), 'height': int(s['height']), 'fps': num / den,
            'frames': int(s.get('nb_frames', 0)), 'duration': float(s.get('duration', 0))}


def read_frames(path: Path, size: tuple[int, int] | None = None, gray: bool = False,
                crop: tuple[int, int, int, int] | None = None) -> np.ndarray:
    """Decode a whole (short) video to an array [N,H,W(,3)] uint8 with ffmpeg."""
    info = probe(path)
    w, h = info['width'], info['height']
    filters = []
    if crop:
        cw, ch, cx, cy = crop
        filters.append(f'crop={cw}:{ch}:{cx}:{cy}')
        w, h = cw, ch
    if size:
        filters.append(f'scale={size[0]}:{size[1]}:flags=area')
        w, h = size
    cmd = ['ffmpeg', '-v', 'error', '-i', str(path)]
    if filters:
        cmd += ['-vf', ','.join(filters)]
    cmd += ['-f', 'rawvideo', '-pix_fmt', 'gray' if gray else 'rgb24', '-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    c = 1 if gray else 3
    arr = np.frombuffer(raw, np.uint8)
    arr = arr[: arr.size // (w * h * c) * (w * h * c)].reshape(-1, h, w, c)
    return arr[..., 0] if gray else arr


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, indent=1, allow_nan=False, default=_np_default))
    os.replace(tmp, path)


def _np_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, Path):
        return str(o)
    raise TypeError(type(o))
