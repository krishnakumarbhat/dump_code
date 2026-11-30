from pathlib import Path
import sys

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'auto_research_results'))
from cross_pane_association import associate_panes


def test_corner_target_can_match_adjacent_pane_without_counting_twice():
    """One observation with two possible views can leave the other box for a second observation."""
    box = [.3, .3, .7, .7]
    observations = [{'front': [.5, .5], 'left': [.5, .5]}, {'front': [.5, .5]}]
    result = associate_panes(observations, {'front': [box], 'left': [box]})
    assert result['matched'] == 2 and result['eligible'] == 2
    assert associate_panes(observations[:1], {'front': [box], 'left': [box]})['matched'] == 1


def test_missing_inference_is_different_from_no_detection():
    """An absent pane is unknown, while a processed empty pane can provide disagreement evidence."""
    result = associate_panes([{'front': [.5, .5]}, {'left': [.5, .5]}, {}], {'front': []})
    assert result == {'matched': 0, 'eligible': 1, 'unmatched': 1, 'unknown': 2, 'score': 0., 'coverage': 1 / 3}
    assert associate_panes([{'front': [.5, .5]}], {})['score'] is None


def test_reject_invalid_geometry():
    """Invalid point and degenerate box cannot silently count as misses."""
    with pytest.raises(ValueError, match='projection'):
        associate_panes([{'front': [2., .5]}], {'front': []})
    with pytest.raises(ValueError, match='box'):
        associate_panes([], {'front': [[.5, .2, .5, .8]]})
