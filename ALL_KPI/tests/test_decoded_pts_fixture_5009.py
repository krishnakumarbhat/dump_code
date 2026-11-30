"""Synthetic decoded-PTS comparison; not evidence about capture clocks."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'auto_research_results'))
from score_hdf_video import detect_video


class EmptyDetector:
    """Return empty detections so the actual video timestamp path is exercised."""

    def predict(self, crops, **kwargs):
        """Accept synthetic crops and return one empty detection per crop."""
        class Boxes:
            @property
            def xyxyn(self):
                return self

            def cpu(self):
                return self

            def tolist(self):
                return []

        class Result:
            boxes = Boxes()

        return [Result() for _ in crops]


@pytest.mark.parametrize('offset', [0, 2])
def test_synthetic_ffmpeg_pts_against_scorer(tmp_path, offset):
    """Compare scorer timestamps with first-frame-relative ffprobe PTS on generated video."""
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        pytest.skip('ffmpeg and ffprobe are required for this synthetic fixture')
    video = tmp_path / 'fixture.mkv'
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-f', 'lavfi',
                    '-i', 'color=black:s=32x32:r=2:d=2', '-vf', f'setpts=PTS+{offset}/TB',
                    '-fps_mode', 'passthrough', '-c:v', 'mpeg4', '-y', str(video)], check=True)
    probe = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                            '-show_entries', 'frame=best_effort_timestamp_time', '-of', 'json',
                            str(video)], check=True, capture_output=True, text=True)
    pts = [float(row['best_effort_timestamp_time']) for row in json.loads(probe.stdout)['frames']]
    assert pts == pytest.approx([offset + t for t in (0, .5, 1, 1.5)])
    frames = detect_video(video, EmptyDetector(), [(0., 0., 1., 1.)], sample_fps=2,
                          max_seconds=2, video_start_s=0, device='cpu')
    assert [frame['timestamp_s'] for frame in frames] == pytest.approx([t - pts[0] for t in pts])
    assert all(not frame['boxes'] for frame in frames)
