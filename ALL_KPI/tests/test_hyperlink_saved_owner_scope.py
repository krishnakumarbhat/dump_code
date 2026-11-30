"""Synthetic saved-pair ownership checks; no remote data or real writes."""

from types import SimpleNamespace

import pytest
from flask import abort


@pytest.fixture
def saved_pair_fixture(monkeypatch):
    """Use two in-memory records and record attempted deletes or cache writes."""
    from main_html import app as main

    pairs = [SimpleNamespace(id=1, owner_net_id='alice'),
             SimpleNamespace(id=2, owner_net_id='bob')]
    writes = []

    class Query:
        def __init__(self, filters=None):
            self.filters = filters or {}

        def filter_by(self, **filters):
            return Query(self.filters | filters)

        def first_or_404(self):
            pair = next((p for p in pairs if all(getattr(p, k) == v
                                                 for k, v in self.filters.items())), None)
            if pair is None:
                abort(404)
            return pair

    monkeypatch.setattr(main, 'HyperlinkSavedPair', SimpleNamespace(query=Query()))
    monkeypatch.setattr(main, '_hyperlink_remove_saved_pair_cache', lambda pair: writes.append('cache'))
    monkeypatch.setattr(main.db.session, 'delete', lambda pair: writes.append('delete'))
    monkeypatch.setattr(main.db.session, 'commit', lambda: writes.append('commit'))
    monkeypatch.setattr(main, '_hyperlink_cache_user_key', lambda: 'fixture')
    return main.app.test_client(), writes


@pytest.mark.parametrize('suffix,method', [('', 'delete'), ('/overlay', 'post')])
@pytest.mark.parametrize('query', ['', '?validation=1'])
def test_missing_owner_cannot_access_saved_pair(saved_pair_fixture, suffix, method, query):
    """No owner must deny before mutation, including with a visibility query."""
    client, writes = saved_pair_fixture
    response = getattr(client, method)('/hyperlink/api/saved-logs/1' + suffix + query, json={})
    assert response.status_code == 404
    assert writes == []


@pytest.mark.parametrize('suffix,method', [('', 'delete'), ('/overlay', 'post')])
def test_other_owner_cannot_access_saved_pair(saved_pair_fixture, suffix, method):
    """A different session owner cannot address another owner's record."""
    client, writes = saved_pair_fixture
    with client.session_transaction() as session:
        session['hyperlink_net_id'] = 'bob'
    response = getattr(client, method)('/hyperlink/api/saved-logs/1' + suffix, json={})
    assert response.status_code == 404
    assert writes == []


def test_owner_can_delete_saved_pair(saved_pair_fixture):
    """A matching session owner retains the existing delete behavior."""
    client, writes = saved_pair_fixture
    with client.session_transaction() as session:
        session['hyperlink_net_id'] = 'alice'
    response = client.delete('/hyperlink/api/saved-logs/1')
    assert response.status_code == 200
    assert writes == ['cache', 'delete', 'commit']


def test_owner_overlay_reaches_body_validation(saved_pair_fixture):
    """A matching owner reaches validation without invoking remote services."""
    client, writes = saved_pair_fixture
    with client.session_transaction() as session:
        session['hyperlink_net_id'] = 'alice'
    response = client.post('/hyperlink/api/saved-logs/1/overlay', json={})
    assert response.status_code == 400
    assert writes == []


def test_real_in_memory_saved_pair_query_and_delete(monkeypatch):
    """Verify ownership with the actual ORM, exclusively in an in-memory database."""
    from main_html import app as main

    if main.app.config.get('SQLALCHEMY_DATABASE_URI') != 'sqlite:///:memory:':
        pytest.skip('requires isolated in-memory database')
    monkeypatch.setattr(main, '_hyperlink_remove_saved_pair_cache', lambda pair: None)
    with main.app.app_context():
        pair = main.HyperlinkSavedPair(owner_net_id='fixture-alice', label='fixture',
                                       pair_key='fixture', html_folder='', video_name='',
                                       remote_html_path='', remote_video_path='')
        main.db.session.add(pair)
        main.db.session.commit()
        saved_id = pair.id
    client = main.app.test_client()
    try:
        assert client.delete(f'/hyperlink/api/saved-logs/{saved_id}?validation=1').status_code == 404
        with client.session_transaction() as session:
            session['hyperlink_net_id'] = 'fixture-bob'
        assert client.delete(f'/hyperlink/api/saved-logs/{saved_id}').status_code == 404
        with main.app.app_context():
            assert main.db.session.get(main.HyperlinkSavedPair, saved_id) is not None
        with client.session_transaction() as session:
            session['hyperlink_net_id'] = 'fixture-alice'
        assert client.delete(f'/hyperlink/api/saved-logs/{saved_id}').status_code == 200
        with main.app.app_context():
            assert main.db.session.get(main.HyperlinkSavedPair, saved_id) is None
    finally:
        with main.app.app_context():
            pair = main.db.session.get(main.HyperlinkSavedPair, saved_id)
            if pair is not None:
                main.db.session.delete(pair)
                main.db.session.commit()
