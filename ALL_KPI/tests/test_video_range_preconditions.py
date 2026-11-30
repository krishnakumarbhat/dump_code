"""Synthetic, in-process regression seams for video Range preconditions."""

import pytest


@pytest.fixture
def video(monkeypatch, tmp_path):
    """Provide an isolated video route, fixture bytes, and its full-response validators."""
    from main_html import app as main

    payload = b'0123456789abcdef'
    (tmp_path / 'fixture.mp4').write_bytes(payload)
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (str(tmp_path), str(tmp_path), str(tmp_path)))
    monkeypatch.setattr(main, '_hyperlink_prepare_browser_video', lambda path: path)
    client = main.app.test_client()
    route = '/hyperlink/data/video/fixture.mp4'
    full = client.get(route)
    assert full.status_code == 200 and full.data == payload
    assert full.headers.get('ETag')
    etag = full.headers['ETag']
    full.close()
    return client, route, payload, etag


def test_range_control_and_matching_if_range(video):
    """Known matching ranges retain their expected bytes and inclusive bounds."""
    client, route, payload, etag = video
    for headers in ({'Range': 'bytes=2-5'}, {'Range': 'bytes=2-5', 'If-Range': etag}):
        response = client.get(route, headers=headers)
        assert response.status_code == 206
        assert response.data == payload[2:6]
        assert response.headers['Content-Range'] == f'bytes 2-5/{len(payload)}'
        response.close()


def test_unranged_if_none_match_control(video):
    """The full-response path supports conditional GET independently of Range."""
    client, route, _, etag = video
    response = client.get(route, headers={'If-None-Match': etag})
    assert response.status_code == 304
    assert response.data == b''
    response.close()


@pytest.mark.xfail(strict=True, reason='Range path ignores stale If-Range; RFC 9110 section 13.1.5')
def test_stale_if_range_returns_full_representation(video):
    """A stale validator must not produce a partial representation."""
    client, route, payload, _ = video
    response = client.get(route, headers={'Range': 'bytes=2-5', 'If-Range': '"stale"'})
    assert response.status_code == 200
    assert response.data == payload
    assert 'Content-Range' not in response.headers
    response.close()


@pytest.mark.xfail(strict=True, reason='Range path ignores If-None-Match; RFC 9110 sections 13.1.2 and 13.2')
def test_matching_if_none_match_precedes_range(video):
    """A matching cache validator must be evaluated before the byte range."""
    client, route, _, etag = video
    response = client.get(route, headers={'Range': 'bytes=2-5', 'If-None-Match': etag})
    assert response.status_code == 304
    assert response.data == b''
    response.close()


@pytest.mark.xfail(strict=True, reason='Range path ignores If-Match; RFC 9110 sections 13.1.1 and 13.2')
def test_failed_if_match_precedes_range(video):
    """A failed precondition must not be bypassed by adding a Range header."""
    client, route, _, _ = video
    response = client.get(route, headers={'Range': 'bytes=2-5', 'If-Match': '"stale"'})
    assert response.status_code == 412
    response.close()


@pytest.mark.xfail(strict=True, reason='Range path omits ETag sent on 200; RFC 9110 section 15.3.7')
def test_range_response_carries_full_response_etag(video):
    """Partial responses should identify the same selected representation."""
    client, route, _, etag = video
    response = client.get(route, headers={'Range': 'bytes=2-5'})
    assert response.status_code == 206
    assert response.headers.get('ETag') == etag
    response.close()


@pytest.mark.xfail(strict=True, reason='Range path handles HEAD; RFC 9110 section 14.2 defines ranges only for GET')
def test_head_ignores_range(video):
    """HEAD ignores Range and describes the complete selected representation."""
    client, route, payload, _ = video
    response = client.head(route, headers={'Range': 'bytes=2-5'})
    assert response.status_code == 200
    assert response.data == b''
    assert response.headers['Content-Length'] == str(len(payload))
    assert 'Content-Range' not in response.headers
    response.close()
