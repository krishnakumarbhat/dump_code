"""Opt-in regression coverage for bounded, conditional video responses."""

import os
from types import SimpleNamespace

import pytest


@pytest.fixture
def video(monkeypatch, tmp_path):
    """Provide an isolated enabled video endpoint and its representation."""
    from main_html import app as main

    monkeypatch.setenv('HYPERLINK_VIDEO_CONDITIONAL_RANGES', '1')
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (str(tmp_path),) * 3)
    monkeypatch.setattr(main, '_hyperlink_prepare_browser_video', lambda path: path)
    path = tmp_path / 'fixture.mp4'
    path.write_bytes(b'0123456789abcdef')
    return main, main.app.test_client(), '/hyperlink/data/video/fixture.mp4', path


def test_conditional_and_head(video):
    """Preconditions precede ranges, and HEAD describes the whole file."""
    _, client, url, path = video
    full = client.get(url)
    tag = full.headers['ETag']
    date = full.headers['Last-Modified']
    assert full.data == path.read_bytes()
    for headers, status, body in [
        ({'Range': 'bytes=2-5', 'If-Range': tag}, 206, b'2345'),
        ({'Range': 'bytes=2-5', 'If-Range': '"stale"'}, 200, path.read_bytes()),
        ({'Range': 'bytes=2-5', 'If-Range': 'W/' + tag}, 200, path.read_bytes()),
        ({'Range': 'bytes=2-5', 'If-Range': date}, 206, b'2345'),
        ({'Range': 'bytes=2-5', 'If-Range': 'Fri, 01 Jan 2100 00:00:00 GMT'}, 200, path.read_bytes()),
        ({'Range': 'bytes=99-100,2-5'}, 200, path.read_bytes()),
        ({'Range': 'bytes=2-5', 'If-None-Match': tag}, 304, b''),
        ({'Range': 'bytes=2-5', 'If-Match': '"stale"'}, 412, b''),
        ({'Range': 'bytes=99-'}, 416, b''),
    ]:
        response = client.get(url, headers=headers)
        assert (response.status_code, response.data) == (status, body)
        assert response.headers['ETag'] == tag
        if status == 206:
            assert response.headers['Content-Range'] == 'bytes 2-5/16'
        if status == 416:
            assert response.headers['Content-Range'] == 'bytes */16'
        if status == 200:
            assert 'Content-Range' not in response.headers
        response.close()
    head = client.head(url, headers={'Range': 'bytes=2-5'})
    assert head.status_code == 200 and head.data == b''
    assert head.headers['Content-Length'] == '16' and 'Content-Range' not in head.headers
    assert head.headers['Cache-Control'].startswith('private')
    full.close()
    head.close()


@pytest.mark.parametrize(('cluster', 'limit'), [('krakow', 256 * 1024), ('southfield', 1024 * 1024)])
def test_caps_and_seek(video, monkeypatch, cluster, limit):
    """Both sites retain their capped, inclusive seeking behavior."""
    main, client, url, path = video
    path.write_bytes(b'x' * (2 * 1024 * 1024))
    monkeypatch.setattr(main, 'detect_environment_cluster', lambda: cluster)
    response = client.get(url, headers={'Range': 'bytes=17-'})
    assert response.status_code == 206 and len(response.data) == limit
    assert response.headers['Content-Range'] == f'bytes 17-{16 + limit}/2097152'
    response.close()


def test_changed_open_file_fails_closed(video, monkeypatch):
    """A changed inode during a read cannot produce a contradictory 206."""
    main, client, url, _ = video
    original = os.fstat
    calls = 0

    def changed(fd):
        nonlocal calls
        result = original(fd)
        calls += 1
        if calls == 2:
            return SimpleNamespace(st_size=result.st_size, st_mtime_ns=result.st_mtime_ns + 1, st_ctime_ns=result.st_ctime_ns)
        return result

    monkeypatch.setattr(main.os, 'fstat', changed)
    response = client.get(url, headers={'Range': 'bytes=2-5'})
    assert response.status_code == 503 and response.data == b''
    assert 'Content-Range' not in response.headers
    assert response.headers['Cache-Control'] == 'no-store'
    response.close()
