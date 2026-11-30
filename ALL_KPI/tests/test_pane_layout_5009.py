from pathlib import Path
import sys

import numpy as np
import pytest


pytest.importorskip('cv2')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'auto_research_results'))
from pane_layout_5009 import diagnose_pane_layout


def _fixture(seed, five=False):
    """Generate tiled, textured image content and narrow black gutters."""
    image = np.random.default_rng(seed).integers(50, 240, (180, 240, 3), dtype=np.uint8)
    image[88:92] = 0
    image[:88, 118:122] = 0
    if five:
        image[92:, 78:82] = 0
        image[92:, 158:162] = 0
    else:
        image[92:, 118:122] = 0
    return image


@pytest.mark.parametrize('count', [4, 5])
def test_stable_gutters_propose_layout_not_orientation(count):
    """A stable four- or five-pane candidate has normalized nonoverlapping crops."""
    result = diagnose_pane_layout([_fixture(i, count == 5) for i in range(4)])
    assert len(result['layout']) == count and result['support_frames'] == 4
    assert result['orientation'] is None
    assert all(0 <= a < c <= 1 and 0 <= b < d <= 1 for a, b, c, d in result['layout'])


def test_missing_or_inconsistent_seams_abstain():
    """Uniform imagery and changing pane counts do not give a layout."""
    assert diagnose_pane_layout([np.zeros((180, 240), np.uint8)] * 4)['layout'] is None
    assert diagnose_pane_layout([_fixture(i, bool(i % 2)) for i in range(4)])['layout'] is None
