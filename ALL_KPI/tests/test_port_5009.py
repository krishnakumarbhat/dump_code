"""Check that the 5009 development configuration stays isolated."""

from pathlib import Path
import importlib.util

import pytest


def test_5009_runtime_has_isolated_ports_and_paths():
    root = Path(__file__).resolve().parents[1]
    config = (root / 'hpcc_runtime_5009.env.example').read_text(encoding='utf-8')
    for item in ('PORT="5009"', 'HPCC_BROKER_PORT="9209"', 'RAG_PORT="33009"',
                 'all_services_9', 'hpcc_runtime_5009', 'logs_5009'):
        assert item in config
    launcher = (root / 'run_hpcc_5009.sh').read_text(encoding='utf-8')
    assert 'hpcc_runtime_5009.env.example' in launcher
    assert 'HPCC_RUNTIME_CONFIG' in launcher


def test_branch_rejects_old_runtime_and_deployment_roots(tmp_path):
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location('deployer_5009', root / 'generate_upload.py')
    deployer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(deployer)
    deployer._validate_5009_runtime(root / 'hpcc_runtime_5009.env.example')
    old = tmp_path / 'old.env'
    old.write_text('PORT="5008"\nHPCC_BROKER_PORT="9208"\n', encoding='utf-8')
    with pytest.raises(ValueError, match='5009'):
        deployer._validate_5009_runtime(old)
    deployer._validate_5009_targets([('krakow', 'host', '/cluster/all_services_9')])
    with pytest.raises(ValueError, match='all_services_9'):
        deployer._validate_5009_targets([('krakow', 'host', '/cluster/all_services_8')])
