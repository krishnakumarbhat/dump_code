"""Read-only validation feature and saved-log authorization checks."""

from types import SimpleNamespace

import pytest
from flask import abort


@pytest.fixture
def validation_client(monkeypatch):
    """Purpose: isolate feature tests; inputs: monkeypatch; outputs: client and query recorder."""
    from main_html import app as main

    calls = []

    class Query:
        def filter_by(self, **filters):
            calls.append(filters)
            self.filters = filters
            return self

        def first_or_404(self):
            if self.filters != {'id': 7, 'owner_net_id': 'alice'}:
                abort(404)
            return SimpleNamespace(id=7, owner_net_id='alice', html_folder='h', video_name='v',
                                   overlay_name=None, remote_html_path='/h', remote_video_path='/v',
                                   remote_overlay_path=None)

    monkeypatch.setattr(main, 'HyperlinkSavedPair', SimpleNamespace(query=Query()))
    monkeypatch.setitem(main.app.config, 'LOGIN_DISABLED', True)
    monkeypatch.delenv('HYPERLINK_VALIDATE_ENABLED', raising=False)
    monkeypatch.delenv('HYPERLINK_VALIDATION_RESULT_DIR', raising=False)
    client = main.app.test_client()
    with client.session_transaction() as session:
        session['hyperlink_net_id'] = 'alice'
    return main, client, calls


def test_default_off_and_double_opt_in(validation_client, monkeypatch):
    """Purpose: check both gates; inputs: fixture and environment; outputs: assertions."""
    _, client, calls = validation_client
    url = '/hyperlink/api/saved-logs/7/validation'
    assert client.get('/hyperlink/api/validate-feature?dev_validate=1').json['enabled'] is False
    assert client.get(url + '?dev_validate=1').status_code == 404
    monkeypatch.setenv('HYPERLINK_VALIDATE_ENABLED', '1')
    assert client.get(url).status_code == 404
    assert client.get('/hyperlink/api/validate-feature').json['enabled'] is False
    assert calls == []
    response = client.get(url + '?dev_validate=1&path=/etc/passwd')
    assert response.status_code == 200
    assert response.json['status'] == 'unavailable'
    assert 'score' not in response.json
    assert response.headers['Cache-Control'] == 'no-store'
    assert calls == [{'id': 7, 'owner_net_id': 'alice'}]


def test_owner_scope_and_methods(validation_client, monkeypatch):
    """Purpose: reject other owners and mutations; inputs: fixture; outputs: assertions."""
    _, client, _ = validation_client
    monkeypatch.setenv('HYPERLINK_VALIDATE_ENABLED', '1')
    with client.session_transaction() as session:
        session['hyperlink_net_id'] = 'bob'
    url = '/hyperlink/api/saved-logs/7/validation?dev_validate=1'
    assert client.get(url).status_code == 404
    assert client.post(url).status_code == 405


def test_login_is_required(validation_client, monkeypatch):
    """Purpose: reject unauthenticated callers; inputs: fixture; outputs: assertions."""
    main, client, _ = validation_client
    monkeypatch.setitem(main.app.config, 'LOGIN_DISABLED', False)
    monkeypatch.setenv('HYPERLINK_VALIDATE_ENABLED', '1')
    assert client.get('/hyperlink/api/saved-logs/7/validation?dev_validate=1').status_code in (302, 401)
    assert client.get('/hyperlink/api/validate-feature?dev_validate=1').status_code in (302, 401)


def test_verified_result_is_bound_to_owned_assets(validation_client, monkeypatch, tmp_path):
    """Return only verified measurements and use the persisted, not requested, binding."""
    import hyperlink_validation_store

    _, client, _ = validation_client
    monkeypatch.setenv('HYPERLINK_VALIDATE_ENABLED', '1')
    monkeypatch.setenv('HYPERLINK_VALIDATION_RESULT_DIR', str(tmp_path))
    measurements = {'score': 75., 'pass_percentage': 75., 'ranking': 1, 'total_count': 4, 'passed_count': 3}

    def fake_read(root, saved_id, binding):
        assert root == str(tmp_path) and saved_id == 7
        assert binding['owner_net_id'] == 'alice' and binding['remote_video_path'] == '/v'
        return measurements

    monkeypatch.setattr(hyperlink_validation_store, 'read_result', fake_read)
    response = client.get('/hyperlink/api/saved-logs/7/validation?dev_validate=1&remote_video_path=/untrusted')
    assert response.json == {'status': 'verified', 'summary': measurements}
