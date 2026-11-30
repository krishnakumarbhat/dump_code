"""Synthetic regression for retired, path-addressed Hyperlink comment routes."""

import pytest


@pytest.mark.parametrize('route', ['get-comment', 'save-comment'])
@pytest.mark.parametrize('path_kind', ['absolute', 'relative_escape', 'inside'])
@pytest.mark.parametrize('query', ['', '?validation=1'])
@pytest.mark.parametrize('owner', [None, 'fixture-owner'])
def test_legacy_comment_routes_do_not_touch_files(monkeypatch, tmp_path, route, path_kind, query, owner):
    """Retired routes must not read or overwrite synthetic files for any caller."""
    from main_html import app as main

    video = tmp_path / 'video'
    video.mkdir()
    outside = tmp_path / 'outside.txt'
    outside.write_text('fixture', encoding='utf-8')
    inside = video / 'inside.txt'
    inside.write_text('fixture', encoding='utf-8')
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (str(tmp_path), str(tmp_path), str(video)))
    paths = {'absolute': str(outside), 'relative_escape': '/data/video/../outside.txt',
             'inside': '/data/video/inside.txt'}
    client = main.app.test_client()
    if owner:
        with client.session_transaction() as session:
            session['hyperlink_net_id'] = owner
    response = client.post(
        '/hyperlink/api/' + route + query, json={'path': paths[path_kind], 'content': 'changed'}
    )
    assert response.status_code == 410
    assert 'fixture' not in response.get_data(as_text=True)
    assert outside.read_text(encoding='utf-8') == 'fixture'
    assert inside.read_text(encoding='utf-8') == 'fixture'
