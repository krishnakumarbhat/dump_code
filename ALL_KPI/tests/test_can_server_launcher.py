"""Regression check for the CAN server image's ZMQ command line."""

from pathlib import Path


def test_combined_can_server_uses_zmq_subcommand():
    script = Path(__file__).resolve().parents[1] / 'scripts/hpcc_bundle_templates/kpi/inplot_can.sh'
    assert 'bundle_run_image --app server "$COMBINED_IMAGE" zmq "\\$port"' in script.read_text(encoding='utf-8')
