import importlib.util
import re
from pathlib import Path
from types import SimpleNamespace

import pytest


def _load_viewer_module():
    path = Path(__file__).resolve().parents[1] / 'Hyperlink_tool' / 'code' / 'html_online' / 'main.py'
    spec = importlib.util.spec_from_file_location('hyperlink_test_main', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_mcip_html_and_nested_video_match_by_session(tmp_path):
    viewer = _load_viewer_module()
    html = tmp_path / 'html'
    video = tmp_path / 'video'
    folder = 'IRep158_SRR_ThunderMCIP_WS11656_20251024_140453_0146_b05_HDF_Report.h5'
    session = 'ThunderMCIP_WS11656_20251024_140453_0146_g02'
    (html / folder).mkdir(parents=True)
    (html / folder / 'KPI_DashBoard.html').write_text('<html/>', encoding='utf-8')
    mp4 = video / session / 'bus91100' / 'bus91100.mp4'
    mp4.parent.mkdir(parents=True)
    mp4.write_bytes(b'video')

    mapping = viewer.LogViewerApp(str(html), str(video)).build_mapping()

    assert len(mapping) == 1
    for pair in mapping.values():
        assert pair['video_name'] == 'bus91100.mp4'
        assert pair['video'] == '/data/video/' + mp4.relative_to(video).as_posix()
        assert pair['video_relative_path'] == mp4.relative_to(video).as_posix()
        assert pair['html_missing'] is False
        assert pair['video_missing'] is False


def test_session_key_handles_hdf_report_and_g02_suffix_variants():
    viewer = _load_viewer_module()
    report = 'IRep158_SRR_ThunderMCIP_WS11656_20251024_140453_0146_b05_HDF_Report.h5'
    assert viewer.mapping_key_from_name(report) == '20251024_140453_0146'
    assert viewer.mapping_key_from_name('ThunderMCIP_WS11656_20251024_140453_0146_g02') == '20251024_140453_0146'
    assert viewer.mapping_key_from_name('ThunderMCIP_WS11656_20251024_140453_0146_g02_0001') == '20251024_140453_0146'
    assert viewer.mapping_key_from_name('ThunderMCIP_WS11656_20251024_140453_0146_g05') == '20251024_140453_0146'
    assert viewer.mapping_key_from_name('IRep158_SRR_ThunderMCIP_WS11656_20251024_140453_0146_b04_HDF_Report.h5') == '20251024_140453_0146'


def test_hdf_path_match_requires_capture_match_or_very_strong_unique_similarity():
    from main_html import app as main

    exact = {'name': 'IRep158_SRR_ThunderMCIP_WS11656_20251024_140453_0146_b05_HDF.h5', 'path': '/mnt/hdf/exact.h5'}
    unrelated = {'name': 'IRep158_SRR_ThunderMCIP_WS11656_20251024_140453_0999_b05_HDF.h5', 'path': '/mnt/hdf/other.h5'}
    assert main._hyperlink_match_hdf_path(['IRep158_SRR_ThunderMCIP_WS11656_20251024_140453_0146_b05_HDF_Report.h5'], [exact, unrelated]) == '/mnt/hdf/exact.h5'
    same_timestamp_wrong_capture = {
        'name': 'unrelated_20251024_140453_0146.h5', 'path': '/mnt/hdf/wrong.h5',
    }
    assert main._hyperlink_match_hdf_path(
        ['IRep158_SRR_ThunderMCIP_WS11656_20251024_140453_0146_b05_HDF_Report.h5'],
        [same_timestamp_wrong_capture],
    ) == ''
    assert main._hyperlink_match_hdf_path(['capture_without_timestamp'], [unrelated]) == ''
    assert main._hyperlink_match_hdf_path(['capture_without_timestamp'], [
        {'name': 'capture_without_timestamp.h5', 'path': '/mnt/hdf/one.h5'},
        {'name': 'capture_without_timestamps.h5', 'path': '/mnt/hdf/two.h5'},
    ]) == ''


def test_hyperlink_scanner_supports_html_only_and_video_only(tmp_path):
    viewer = _load_viewer_module()
    html = tmp_path / 'html'
    video = tmp_path / 'video'
    folder = 'IRep158_SRR_ThunderMCIP_WS11656_20251024_140453_0146_b05_HDF_Report.h5'
    session = 'ThunderMCIP_WS11656_20251024_140453_0146_g02'
    (html / folder).mkdir(parents=True)
    (html / folder / 'KPI_DashBoard.html').write_text('<html/>', encoding='utf-8')
    mp4 = video / session / 'bus91100' / 'bus91100.mp4'
    mp4.parent.mkdir(parents=True)
    mp4.write_bytes(b'video')

    html_entries = viewer.LogViewerApp(str(html), '').build_mapping()
    video_entries = viewer.LogViewerApp('', str(video)).build_mapping()

    assert len(html_entries) == 1
    assert len(video_entries) == 1
    assert next(iter(html_entries.values()))['html_missing'] is False
    assert next(iter(html_entries.values()))['video_missing'] is True
    assert next(iter(video_entries.values()))['html_missing'] is True
    assert next(iter(video_entries.values()))['video_missing'] is False


def test_multiple_report_folders_pair_to_one_video_session(tmp_path):
    viewer = _load_viewer_module()
    html = tmp_path / 'html'
    video = tmp_path / 'video'
    session = 'ThunderMCIP_WS11656_20251024_140453_0146_g02'
    reports = [
        'IRep158_SRR_ThunderMCIP_WS11656_20251024_140453_0146_b05_HDF_Report.h5',
        'IRep57_MRR_ThunderMCIP_WS11656_20251024_140453_0146_b05_HDF_Report.h5',
    ]
    for name in reports:
        folder = html / name
        folder.mkdir(parents=True)
        (folder / 'KPI_DashBoard.html').write_text('<html/>', encoding='utf-8')
    mp4 = video / session / 'bus91100' / 'bus91100.mp4'
    mp4.parent.mkdir(parents=True)
    mp4.write_bytes(b'video')

    mapping = viewer.LogViewerApp(str(html), str(video)).build_mapping()

    assert len(mapping) == 2
    assert {entry['html_folder'] for entry in mapping.values()} == set(reports)
    assert all(entry['video_missing'] is False for entry in mapping.values())
    assert all(len(entry['html_reports']) == 2 for entry in mapping.values())


def test_multiple_videos_are_kept_and_best_path_match_selected_per_report(tmp_path):
    viewer = _load_viewer_module()
    html = tmp_path / 'html'
    video = tmp_path / 'video'
    report = 'IRep158_SRR_ThunderMCIP_WS11656_20251024_140453_0146_bus91100_b05_HDF_Report.h5'
    (html / report).mkdir(parents=True)
    (html / report / 'KPI_DashBoard.html').write_text('<html/>', encoding='utf-8')
    session = video / 'ThunderMCIP_WS11656_20251024_140453_0146_g02'
    near = session / 'bus91100' / 'bus91100.mp4'
    far = session / 'bus91200' / 'bus91200.mp4'
    near.parent.mkdir(parents=True)
    far.parent.mkdir(parents=True)
    near.write_bytes(b'near')
    far.write_bytes(b'far')

    entry = next(iter(viewer.LogViewerApp(str(html), str(video)).build_mapping().values()))

    assert len(entry['video_candidates']) == 2
    assert entry['video_relative_path'] == near.relative_to(video).as_posix()
    assert entry['comparison_video'].endswith('/bus91200/bus91200.mp4')
    assert len(entry['html_reports']) == 1


def test_full_capture_name_video_beats_same_session_bus_fallback():
    viewer = _load_viewer_module()
    report = 'IRep10_SRR_CEER_PT047_20261016_120213_0003_b05_HDF_Report.h5'
    matching = 'CEER_PT047_20261016_120213_0003_g02_combined.mp4'
    candidates = [
        {'name': 'bus91001.mp4', 'url': '/data/video/CEER_PT047_20261016_120213_0003_g02/bus91001/bus91001.mp4'},
        {'name': 'bus91002.mp4', 'url': '/data/video/CEER_PT047_20261016_120213_0003_g02/bus91002/bus91002.mp4'},
        {'name': matching, 'url': '/data/video/CEER_PT047_20261016_120213_0003_g02/' + matching},
    ]

    assert viewer.select_best_video(report, candidates)['name'] == matching


def test_overlay_matching_preserves_radar_mode_and_rejects_ambiguity():
    viewer = _load_viewer_module()
    report = 'IRep10_SRR_CEER_PT047_20261016_120213_0003_b05_HDF_Report.h5'
    mrr = 'MRR_CEER_PT047_20261016_120213_0003_b05_HDF_Report_output_video_overlay.mp4'
    srr = 'SRR_CEER_PT047_20261016_120213_0003_b05_HDF_Report_output_video_overlay.mp4'
    assert viewer.find_overlay_video_name(report, '', [mrr, srr]) == srr
    assert viewer.find_overlay_video_name(report, '', [mrr]) is None
    assert viewer.find_overlay_video_name(report, '', [srr, 'copy_' + srr]) is None
    assert viewer.find_overlay_video_name('CEER_20261016_120213_0003', '', [mrr, srr]) is None


def test_unmatched_videos_remain_visible_as_individual_rows(tmp_path):
    viewer = _load_viewer_module()
    html = tmp_path / 'html'
    video = tmp_path / 'video'
    (html / 'report_without_session_key').mkdir(parents=True)
    session = video / 'ThunderMCIP_WS11656_20251024_140453_0199_g02'
    paths = [session / name / (name + '.mp4') for name in ('bus91100', 'bus91200')]
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'video')

    mapping = viewer.LogViewerApp(str(html), str(video)).build_mapping()

    video_entries = [entry for entry in mapping.values() if entry['video']]
    assert len(video_entries) == 2
    assert all(entry['html_missing'] and not entry['video_missing'] for entry in video_entries)
    assert {entry['video_name'] for entry in video_entries} == {'bus91100.mp4', 'bus91200.mp4'}


@pytest.mark.parametrize('name', [
    'IRep158_SRR_ThunderMCIP_WS11656_20251024_140453_0146_r01_HDF_Report.html',
    'IRep158_SRR_ThunderMCIP_WS11656_20251024_140453_0146_v02_export_extra.html',
])
def test_timestamp_matching_accepts_new_report_suffixes(name):
    viewer = _load_viewer_module()
    assert viewer.mapping_key_from_name(name) == '20251024_140453_0146'


def test_remote_scan_keeps_second_html_root_and_two_best_videos(monkeypatch, tmp_path):
    from main_html import app as main

    timestamp = '20251024_140453_0146'
    report_one = f'IRep158_SRR_ThunderMCIP_WS11656_{timestamp}_b05_HDF_Report.h5'
    report_two = f'DGPS_SRR_ThunderMCIP_WS11656_{timestamp}_b05_HDF_Report.h5'
    session = f'ThunderMCIP_WS11656_{timestamp}_g02'

    class Attr:
        def __init__(self, filename, is_dir):
            import stat
            self.filename = filename
            self.st_mode = stat.S_IFDIR if is_dir else stat.S_IFREG
            self.st_size = 100

    class Sftp:
        entries = {
            '/mnt/reports1': [Attr(report_one, True)],
            '/mnt/reports2': [Attr(report_two, True)],
            '/mnt/video': [Attr(session, True)],
            f'/mnt/video/{session}': [Attr('bus91100', True), Attr('bus91200', True)],
            f'/mnt/video/{session}/bus91100': [Attr('bus91100.mp4', False)],
            f'/mnt/video/{session}/bus91200': [Attr('bus91200.mp4', False)],
            '/mnt/hdf': [Attr('captures', True)],
            '/mnt/hdf/captures': [Attr(
                f'IRep158_SRR_ThunderMCIP_WS11656_{timestamp}_b05_HDF.h5', False
            )],
        }

        def listdir_attr(self, path):
            return self.entries.get(path, [])

    fake_session = {'sftp': Sftp(), 'ssh': None, 'server': 'southfield'}
    monkeypatch.setattr(main, '_hyperlink_get_live_session', lambda _user: fake_session)
    monkeypatch.setattr(main, '_hyperlink_saved_pairs', lambda: [])
    cache = tmp_path / 'cache'
    cache.mkdir()
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (
        str(cache), str(cache / 'html'), str(cache / 'video')
    ))

    response = main.app.test_client().post('/hyperlink/api/cluster/scan-logs', json={
        'html_path': '/mnt/reports1', 'html_path_2': '/mnt/reports2',
        'video_path': '/mnt/video', 'hdf_path': '/mnt/hdf', 'output_path': '',
    })

    assert response.status_code == 200, response.get_json()
    logs = response.get_json()['logs']
    assert len(logs) == 2
    html2 = next(item for item in logs.values() if item['html_cache_name'].startswith('html2__'))
    assert html2['html_path'] == f'/mnt/reports2/{report_two}'
    assert html2['video_path'].endswith('/bus91100/bus91100.mp4')
    assert not html2['overlay_path']
    assert html2['hdf_path'] == f'/mnt/hdf/captures/IRep158_SRR_ThunderMCIP_WS11656_{timestamp}_b05_HDF.h5'


def test_scan_groups_identical_reports_and_keeps_unmatched_video_rows(monkeypatch, tmp_path):
    from main_html import app as main
    import stat
    matching = 'IRep1_MRR_CEER_20261016_120213_0001_b05_HDF_Report.h5'
    missing = 'IRep2_MRR_CEER_20261016_120213_0002_b05_HDF_Report.h5'
    def item(name, directory):
        return SimpleNamespace(filename=name, st_mode=stat.S_IFDIR if directory else stat.S_IFREG, st_size=1)
    class Sftp:
        def listdir_attr(self, path):
            if path in ('/mnt/a', '/mnt/b'):
                return [item(matching, True), item(missing, True)]
            if path == '/mnt/video':
                return [item('CEER_20261016_120213_0001.mp4', False)]
            return []
    monkeypatch.setattr(main, '_hyperlink_get_live_session', lambda user: {'sftp': Sftp(), 'server': 'southfield'})
    monkeypatch.setattr(main, '_hyperlink_saved_pairs', lambda: [])
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (str(tmp_path), str(tmp_path / 'html'), str(tmp_path / 'video')))
    response = main.app.test_client().post('/hyperlink/api/cluster/scan-logs', json={
        'html_path': '/mnt/a', 'html_path_2': '/mnt/b', 'video_path': '/mnt/video'})
    assert response.status_code == 200
    rows = list(response.json['logs'].values())
    assert len(rows) == 2
    assert sum(not row['video_missing'] for row in rows) == 1
    assert all(row['other_html_path'].startswith('/mnt/b/') for row in rows)
    assert all(not row['overlay_path'] for row in rows)


def test_scan_reports_unreadable_selected_root(monkeypatch, tmp_path):
    from main_html import app as main
    class Sftp:
        def listdir_attr(self, path):
            raise PermissionError('unreadable')
    monkeypatch.setattr(main, '_hyperlink_get_live_session', lambda user: {'sftp': Sftp(), 'server': 'southfield'})
    monkeypatch.setattr(main, '_hyperlink_saved_pairs', lambda: [])
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (str(tmp_path), str(tmp_path / 'html'), str(tmp_path / 'video')))
    response = main.app.test_client().post('/hyperlink/api/cluster/scan-logs', json={'html_path': '/mnt/private'})
    assert response.status_code == 200
    assert response.json['scan_errors'] == [{'path': '/mnt/private', 'error': 'Directory is missing or not readable.'}]


def test_scan_matches_overlay_even_when_primary_video_is_missing(monkeypatch, tmp_path):
    from main_html import app as main
    import stat
    name = 'IRep10_SRR_CEER_20261016_120213_0003_b05_HDF_Report.h5'
    overlay = 'SRR_CEER_20261016_120213_0003_b05_HDF_Report_output_video_overlay.mp4'
    class Sftp:
        def listdir_attr(self, path):
            if path == '/mnt/reports':
                return [SimpleNamespace(filename=name, st_mode=stat.S_IFDIR, st_size=1)]
            if path == '/mnt/overlay':
                return [SimpleNamespace(filename=overlay, st_mode=stat.S_IFREG, st_size=1)]
            return []
    monkeypatch.setattr(main, '_hyperlink_get_live_session', lambda user: {'sftp': Sftp(), 'server': 'southfield'})
    monkeypatch.setattr(main, '_hyperlink_saved_pairs', lambda: [])
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (str(tmp_path), str(tmp_path / 'html'), str(tmp_path / 'video')))
    response = main.app.test_client().post('/hyperlink/api/cluster/scan-logs', json={
        'html_path': '/mnt/reports', 'video_path': '/mnt/videos', 'overlay_path': '/mnt/overlay'})
    row = next(iter(response.json['logs'].values()))
    assert row['video_missing'] is True
    assert row['overlay_path'] == '/mnt/overlay/' + overlay


def test_remote_video_scan_returns_more_than_ten_thousand_indexed_files(monkeypatch, tmp_path):
    from main_html import app as main

    class Attr:
        def __init__(self, filename, is_dir):
            import stat
            self.filename = filename
            self.st_mode = stat.S_IFDIR if is_dir else stat.S_IFREG
            self.st_size = 1

    class Sftp:
        def listdir_attr(self, path):
            if path == '/mnt/video':
                return [Attr('ThunderMCIP_WS11656_20251024_140453_0146_g02', True)]
            if path.endswith('_g02'):
                return [Attr(f'clip{index:05}.mp4', False) for index in range(10001)]
            return []

    fake_session = {'sftp': Sftp(), 'ssh': None, 'server': 'southfield'}
    monkeypatch.setattr(main, '_hyperlink_get_live_session', lambda _user: fake_session)
    monkeypatch.setattr(main, '_hyperlink_saved_pairs', lambda: [])
    cache = tmp_path / 'cache'
    cache.mkdir()
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (str(cache), str(cache / 'html'), str(cache / 'video')))

    response = main.app.test_client().post('/hyperlink/api/cluster/scan-logs', json={
        'video_path': '/mnt/video',
    })

    assert response.status_code == 200, response.get_json()
    result = response.get_json()
    assert len(result['logs']) == 10001
    assert result['truncated'] is False


def test_session_keys_cover_mcip_suffix_variations_and_duplicate_reports():
    viewer = _load_viewer_module()
    report = 'IRep158_SRR_ThunderMCIP_WS11656_20251024_140453_0146_b05_HDF_Report.h5'
    video = 'ThunderMCIP_WS11656_20251024_140453_0146_g02'
    video_alt = 'ThunderMCIP_WS11656_20251024_140453_0146_g02_0001'
    keys = [viewer.mapping_key_from_name(value) for value in (report, video, video_alt)]
    assert keys == ['20251024_140453_0146'] * 3

    pattern = re.compile(r'(?i)(\d{8}_\d{6}_\d+)(?:_b05_hdf_report|_g02(?:_\d+)?)$')
    match = pattern.search(report[:-3])
    assert match and match.group(1) == keys[0]


def test_html_download_counts_acl_denied_folder_and_continues(tmp_path):
    from main_html import app as main

    class FakeSftp:
        def listdir_attr(self, path):
            if path.endswith('/restricted'):
                raise PermissionError(13, 'Permission denied')
            return [SimpleNamespace(filename='restricted', st_mode=0o040000)]

    assert main._hyperlink_sftp_download_dir(FakeSftp(), '/remote/report', str(tmp_path / 'report')) == 1


def test_nested_cached_video_path_resolves_under_video_root(monkeypatch, tmp_path):
    from main_html import app as main

    video_root = tmp_path / 'video'
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (str(tmp_path), str(tmp_path / 'html'), str(video_root)))

    resolved = main._hyperlink_resolve_video_abs_path('/hyperlink/data/video/session/g02/bus91100/bus91100.mp4')

    assert resolved == str(video_root / 'session' / 'g02' / 'bus91100' / 'bus91100.mp4')


def test_saved_video_cache_name_prefers_existing_nested_scan_path(tmp_path):
    from main_html import app as main

    video_root = tmp_path / 'video'
    nested = video_root / '20251024_140453_0189_g02' / 'bus91100' / 'bus91100.mp4'
    nested.parent.mkdir(parents=True)
    nested.write_bytes(b'video')

    cache_name = main._hyperlink_saved_video_cache_name(
        str(video_root),
        'bus91100.mp4',
        '20251024_140453_0189_g02/bus91100/bus91100.mp4',
    )

    assert cache_name == '20251024_140453_0189_g02/bus91100/bus91100.mp4'


def test_saved_remote_video_recovers_relative_nested_cache_path():
    from main_html import app as main

    assert main._hyperlink_remote_video_cache_name(
        '/mnt/project/RESULTS/output/20251024/140453/VIDEO/out_jpeg/'
        'ThunderMCIP_WS11656_20251024_140453_0189_g02/bus91100/bus91100.mp4'
    ) == 'ThunderMCIP_WS11656_20251024_140453_0189_g02/bus91100/bus91100.mp4'


def test_legacy_flat_cache_cannot_replace_an_unrelated_session(tmp_path):
    from main_html import app as main

    video_root = tmp_path / 'video'
    flat = video_root / 'bus91100.mp4'
    flat.parent.mkdir(parents=True)
    flat.write_bytes(b'legacy-video')
    remote = '/mnt/project/out_jpeg/session_0189_g02/bus91100/bus91100.mp4'

    recovered = main._hyperlink_recover_saved_video(
        str(video_root), remote, 'session_0189_g02/bus91100/bus91100.mp4'
    )

    assert recovered is False
    assert not (video_root / 'session_0189_g02' / 'bus91100' / 'bus91100.mp4').exists()


def test_browser_video_cache_lock_serializes_same_target(monkeypatch, tmp_path):
    from main_html import app as main

    lock = main._hyperlink_browser_video_cache_lock(str(tmp_path / 'video.mp4'))
    same_lock = main._hyperlink_browser_video_cache_lock(str(tmp_path / '.' / 'video.mp4'))
    assert same_lock is lock


def test_browser_transcode_limits_threads_and_reuses_completed_cache(monkeypatch, tmp_path):
    from main_html import app as main

    source = tmp_path / 'bus91100.mp4'
    source.write_bytes(b'mp4v')
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        assert command.count('-threads') == 2
        assert command[command.index('-threads') + 1] == '1'
        Path(command[-1]).write_bytes(b'avc1')
        return SimpleNamespace(returncode=0, stderr='', stdout='')

    monkeypatch.setattr(main.subprocess, 'run', run)
    result = main._hyperlink_prepare_browser_video(str(source))
    assert Path(result).read_bytes() == b'avc1'
    monkeypatch.setattr(main, '_hyperlink_video_marker_sample', lambda _: pytest.fail('A warm browser cache must not reread the source'))
    assert main._hyperlink_prepare_browser_video(str(source)) == result
    assert len(calls) == 1


def test_saved_pair_keeps_nested_video_cache_path(monkeypatch):
    from main_html import app as main

    class FakeQuery:
        def filter_by(self, **kwargs):
            return self

        def first(self):
            return None

    class FakePair:
        query = FakeQuery()

        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    monkeypatch.setattr(main, 'HyperlinkSavedPair', FakePair)
    monkeypatch.setattr(main, '_hyperlink_saved_owner', lambda: ('tester', 1))
    monkeypatch.setattr(main.db.session, 'add', lambda pair: None)
    monkeypatch.setattr(main.db.session, 'commit', lambda: None)

    pair = main._hyperlink_upsert_saved_pair(
        key='session::report',
        html_path='/remote/report',
        video_path='/remote/session/bus91100/bus91100.mp4',
        output_root='/cache',
        video_cache_name='session/bus91100/bus91100.mp4',
    )

    assert pair.video_name == 'session/bus91100/bus91100.mp4'


def test_hyperlink_video_route_resolves_and_serves_nested_cache_path(monkeypatch, tmp_path):
    from main_html import app as main

    video_root = tmp_path / 'video'
    nested = video_root / 'session' / 'g02' / 'bus91100' / 'bus91100.mp4'
    nested.parent.mkdir(parents=True)
    nested.write_bytes(b'video-bytes')
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (str(tmp_path), str(tmp_path / 'html'), str(video_root)))
    monkeypatch.setattr(main, '_hyperlink_prepare_browser_video', lambda path: path)

    response = main.app.test_client().get('/hyperlink/data/video/session/g02/bus91100/bus91100.mp4')

    assert response.status_code == 200
    assert response.data == b'video-bytes'

    ranged = main.app.test_client().get(
        '/hyperlink/data/video/session/g02/bus91100/bus91100.mp4',
        headers={'Range': 'bytes=1-3'},
    )
    assert ranged.status_code == 206
    assert ranged.data == b'ide'
    assert ranged.headers['Content-Range'] == 'bytes 1-3/11'


@pytest.mark.parametrize(('cluster', 'limit_kib'), [('krakow', 256), ('southfield', 1024)])
def test_hyperlink_video_large_open_range_is_bounded(monkeypatch, tmp_path, cluster, limit_kib):
    from main_html import app as main

    video_root = tmp_path / 'video'
    path = video_root / 'large.mp4'
    path.parent.mkdir(parents=True)
    path.write_bytes(b'x' * (2 * 1024 * 1024))
    monkeypatch.setattr(main, 'detect_environment_cluster', lambda: cluster)
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (str(tmp_path), str(tmp_path / 'html'), str(video_root)))
    response = main.app.test_client().get('/hyperlink/data/video/large.mp4', headers={'Range': 'bytes=0-'})

    assert response.status_code == 206
    limit = limit_kib * 1024
    assert len(response.data) == limit
    assert response.headers['Content-Range'] == f'bytes 0-{limit - 1}/2097152'
    assert response.headers['Content-Length'] == str(limit)
    assert response.headers['Cache-Control'].startswith('private')


def test_hyperlink_video_chunk_returns_200(monkeypatch, tmp_path):
    from main_html import app as main

    video_root = tmp_path / 'video'
    path = video_root / 'movie.mp4'
    path.parent.mkdir(parents=True)
    path.write_bytes(b'video-bytes')
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (str(tmp_path), str(tmp_path / 'html'), str(video_root)))
    monkeypatch.setattr(main, '_hyperlink_prepare_browser_video', lambda file_path: file_path)

    response = main.app.test_client().get('/hyperlink/api/video-chunk/movie.mp4?start=2&size=3')

    assert response.status_code == 200
    assert response.data == b'deo'
    assert response.headers['X-File-Size'] == '11'


def test_duplicate_video_basenames_use_distinct_nested_cached_files(tmp_path, monkeypatch):
    from main_html import app as main

    video_root = tmp_path / 'video'
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (str(tmp_path), str(tmp_path / 'html'), str(video_root)))
    for session, content in [('0189', b'first'), ('0190', b'second')]:
        path = video_root / f'20251024_140453_{session}' / 'g02' / 'bus91100' / 'bus91100.mp4'
        path.parent.mkdir(parents=True)
        path.write_bytes(content)
        url = '/hyperlink/data/video/' + path.relative_to(video_root).as_posix()
        response = main.app.test_client().get(url)
        assert response.status_code == 200
        assert response.data == content


def test_video_scan_ignores_browser_cache_temp_mp4(tmp_path):
    viewer = _load_viewer_module()
    video_root = tmp_path / 'video'
    session = video_root / 'ThunderMCIP_WS11656_20251024_140453_0173_g02'
    actual = session / 'bus91100' / 'bus91100.mp4'
    actual.parent.mkdir(parents=True)
    actual.write_bytes(b'video')
    temp = actual.parent / '.browser_cache' / 'bus91100.browser.mp4.tmp.mp4'
    temp.parent.mkdir()
    temp.write_bytes(b'temporary')

    mapping = viewer.LogViewerApp('', str(video_root)).build_mapping()

    assert len(mapping) == 1
    assert next(iter(mapping.values()))['video_relative_path'] == actual.relative_to(video_root).as_posix()


def test_json_only_report_matches_video_under_wrapper_directories(tmp_path):
    viewer = _load_viewer_module()
    report = 'IRep185_SRR_ThunderMCIP_WS11656_20251024_140453_0173_b05_HDF_Report.h5'
    html = tmp_path / 'html'
    (html / report / 'JSON').mkdir(parents=True)
    video = tmp_path / 'video'
    clip = video / 'wrapper' / 'output' / 'ThunderMCIP_WS11656_20251024_140453_0173_g02' / 'bus91100' / 'bus91100.mp4'
    clip.parent.mkdir(parents=True)
    clip.write_bytes(b'video')
    mapping = viewer.LogViewerApp(str(html), str(video)).build_mapping()
    assert len(mapping) == 1
    entry = next(iter(mapping.values()))
    assert entry['html_folder'] == report
    assert entry['video_relative_path'] == clip.relative_to(video).as_posix()


def test_mappings_api_includes_saved_pair_without_discovered_match(monkeypatch, tmp_path):
    from datetime import datetime

    from main_html import app as main

    html_root = tmp_path / 'html'
    video_root = tmp_path / 'video'
    report = 'IRep185_SRR_ThunderMCIP_WS11656_20251024_140453_0173_b05_HDF_Report.h5'
    video_name = 'ThunderMCIP_WS11656_20251024_140453_0173_g02/bus91100/bus91100.mp4'
    (html_root / report).mkdir(parents=True)
    video_file = video_root / video_name
    video_file.parent.mkdir(parents=True)
    video_file.write_bytes(b'saved-video')
    pair = SimpleNamespace(
        id=173,
        pair_key='20251024_140453_0173::' + report,
        video_name=video_name,
        remote_video_path='/remote/out_jpeg/' + video_name,
        remote_html_path='/remote/html/' + report,
        remote_overlay_path=None,
        overlay_name=None,
        label=report,
        html_folder=report,
        created_at=datetime(2026, 10, 12),
        last_used_at=datetime(2026, 10, 12),
    )

    class EmptyViewer:
        def __init__(self, *_args):
            pass

        def build_mapping(self):
            return {}

    monkeypatch.setattr(main, '_load_hyperlink_log_viewer_app', lambda: EmptyViewer)
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (str(tmp_path), str(html_root), str(video_root)))
    monkeypatch.setattr(main, '_hyperlink_cached_mapping', lambda *_args: None)
    monkeypatch.setattr(main, '_hyperlink_store_mapping', lambda *_args: None)
    monkeypatch.setattr(main, '_hyperlink_saved_pairs', lambda: [pair])

    client = main.app.test_client()
    with client.session_transaction() as session:
        session['hyperlink_net_id'] = 'tester'
    response = client.get('/hyperlink/api/mappings')

    assert response.status_code == 200
    entry = response.get_json()['mappings']['173']
    assert entry['saved_id'] == 173
    assert entry['video_cache_name'] == video_name
    assert entry['video'] == '/hyperlink/data/video/' + video_name


def test_mappings_api_invalidates_cached_mapping_when_saved_pair_added(monkeypatch, tmp_path):
    from datetime import datetime

    from main_html import app as main

    html_root = tmp_path / 'html'
    video_root = tmp_path / 'video'
    html_root.mkdir()
    video_root.mkdir()
    pair = SimpleNamespace(
        id=173,
        pair_key='key-173',
        video_name='session/bus91100.mp4',
        remote_video_path='/remote/out_jpeg/session/bus91100.mp4',
        remote_html_path='/remote/report',
        remote_overlay_path=None,
        overlay_name=None,
        label='report',
        html_folder='report',
        created_at=datetime(2026, 10, 12),
        last_used_at=datetime(2026, 10, 12),
    )

    class EmptyViewer:
        def __init__(self, *_args):
            pass

        def build_mapping(self):
            return {}

    monkeypatch.setattr(main, '_load_hyperlink_log_viewer_app', lambda: EmptyViewer)
    monkeypatch.setattr(main, '_hyperlink_get_user_dirs', lambda: (str(tmp_path), str(html_root), str(video_root)))
    monkeypatch.setattr(main, '_hyperlink_cached_mapping', lambda *_args: {'old': {'saved_id': 1}})
    monkeypatch.setattr(main, '_hyperlink_store_mapping', lambda *_args: None)
    monkeypatch.setattr(main, '_hyperlink_saved_pairs', lambda: [pair])
    client = main.app.test_client()
    with client.session_transaction() as session:
        session['hyperlink_net_id'] = 'tester'

    response = client.get('/hyperlink/api/mappings')

    assert response.status_code == 200
    entries = response.get_json()['mappings'].values()
    assert any(entry.get('saved_id') == 173 for entry in entries)


def test_html_recursive_download_skips_acl_denied_subfolder(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from main_html import app as main

    class _Sftp:
        def listdir_attr(self, path):
            if path.endswith('/restricted'):
                raise PermissionError(13, 'Permission denied')
            return [SimpleNamespace(filename='restricted', st_mode=0o040000)]

    skipped = main._hyperlink_sftp_download_dir(_Sftp(), '/remote/report', str(tmp_path / 'report'))

    assert skipped == 1
    assert (tmp_path / 'report' / 'restricted').is_dir()
