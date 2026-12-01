"""Build a local, non-scoring inspection report from SHA-256-verified captures."""

import hashlib
import json
import re
from pathlib import Path

import h5py


DATA = Path.home() / 'Desktop' / 'data_dir'
DEST = Path.home() / 'Desktop' / 'kpi_vide_hdf'


def build_capture(directory: Path) -> dict:
    """Verify manifest assets and collect HDF structure without guessing sensor timing."""
    document = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    if document['capture'] != directory.name:
        raise ValueError('capture ID and manifest differ')
    assets = {}
    for item in document['files']:
        rel = Path(item['asset'])
        if rel.is_absolute() or '..' in rel.parts:
            raise ValueError('unsafe manifest path')
        path = (directory / rel).resolve(strict=True)
        if not path.is_relative_to(directory.resolve()) or not path.is_file():
            raise ValueError('asset is outside capture')
        with path.open('rb') as handle:
            digest = hashlib.file_digest(handle, 'sha256').hexdigest()
        if digest != item['sha256'] or path.stat().st_size != item['bytes']:
            raise ValueError('asset checksum mismatch')
        assets[rel.as_posix()] = path
    videos = [x for x in assets if x.endswith('_combined.mp4')]
    if len(videos) != 1:
        raise ValueError('need one exact combined video')
    sensors = []
    for sensor in ('SRR', 'MRR'):
        stem = f'{sensor}_CEER_PT047_{directory.name}_b05_HDF_Report.h5'
        variants = []
        for mode in ('dgps_enabled', 'dgps_disabled'):
            paths = [f'{mode}/HDF_{role}/{stem}' for role in ('Input', 'Output')]
            if not all(p in assets for p in paths):
                continue
            data = []
            indices = []
            for path in paths:
                datasets = []
                with h5py.File(assets[path], 'r') as hdf:
                    def collect(name, obj):
                        if isinstance(obj, h5py.Dataset) and len(datasets) < 4000:
                            datasets.append({'path': name, 'shape': list(obj.shape), 'dtype': str(obj.dtype)})
                    hdf.visititems(collect)
                    key = '01_Scan_Index/scan_index'
                    if key in hdf and len(hdf[key].shape) == 1 and hdf[key].dtype.kind in 'ui' and len(hdf[key]) <= 100000:
                        values = [int(value) for value in hdf[key][:]]
                        indices.append(values if all(a < b for a, b in zip(values, values[1:])) else [])
                    else:
                        indices.append([])
                data.append(datasets)
            variants.append({'mode': mode, 'input': paths[0], 'output': paths[1],
                             'scans': None, 'input_fields': data[0], 'output_fields': data[1],
                             'input_scan_indices': indices[0], 'output_scan_indices': indices[1]})
        if variants:
            overlay = f'shared/{sensor}_CEER_PT047_{directory.name}_b05_HDF_Report_output_video_overlay.mp4'
            sensors.append({'name': sensor, 'variants': variants,
                            'overlay': '/data/' + directory.name + '/' + overlay if overlay in assets else None})
    if not sensors:
        raise ValueError('no complete HDF variants')
    return {'id': directory.name, 'split': 'unassigned',
            'video': '/data/' + directory.name + '/' + videos[0],
            'video_sha256': next(item['sha256'] for item in document['files'] if item['asset'] == videos[0]), 'sensors': sensors,
            'detection': {'status': 'not run: model licence approval required', 'frames': []},
            'score': {'status': 'unavailable', 'reason': 'Verified radar/video synchronization, camera calibration, pane orientation and visibility are not available.'}}


def main() -> None:
    """Build a first-15/last-6 report and leave original captures unchanged."""
    dirs = sorted(p for p in DATA.iterdir() if p.is_dir() and re.fullmatch(r'\d{8}_\d{6}_\d{4}', p.name))
    if len(dirs) != 21:
        raise SystemExit(f'Expected 21 captures, found {len(dirs)}; refusing an ambiguous split')
    captures = []
    for index, directory in enumerate(dirs):
        capture = build_capture(directory)
        capture['split'] = 'analysis' if index < 15 else 'held_out'
        captures.append(capture)
        print('Verified', directory.name, flush=True)
    if sum(c['split'] == 'analysis' for c in captures) != 15:
        raise SystemExit('Expected 15 analysis and 6 held-out captures')
    DEST.mkdir(exist_ok=True)
    temp = DEST / 'report.json.tmp'
    temp.write_text(json.dumps({'captures': captures}, separators=(',', ':'), allow_nan=False), encoding='utf-8')
    temp.replace(DEST / 'report.json')
    print('Wrote 15 analysis + 6 held-out captures to', DEST, flush=True)


if __name__ == '__main__':
    main()
