"""Verify report links without modifying generated output."""

from main_html.job_report_navigation import add_big_script_navigation


def test_sensor_sections_and_consolidated_link_to_existing_reports(tmp_path):
    folder = tmp_path / 'big_script'
    folder.mkdir()
    for sensor in ('FL', 'RL', 'RR'):
        (folder / f'sample_{sensor}_big_script.html').write_text('report', encoding='utf-8')
    source = '<html><head><title>Master Interactive Plot Report</title></head><body>' + ''.join(
        '<div class="sensor-section"><div class="sensor-title" onclick="toggleSection(this)">'
        '<span class="sensor-summary"><span class="sensor-summary-primary">Sensor ' + sensor +
        ' - Match</span></span></div><div class="sensor-content">STREAMS</div></div>'
        for sensor in ('FL', 'RL', 'RR', 'FC')
    ) + '</body></html>'
    rendered = add_big_script_navigation(source, 'sample/sample.html', str(tmp_path), lambda path: '/job/10/file/' + path)
    assert rendered.count('class="stream-section" data-big-script-navigation') == 3
    assert 'Open Big Script · RL' in rendered
    assert '/job/10/file/big_script/sample_RL_big_script.html' in rendered
    assert 'Open Big Script · FC' not in rendered
    assert 'Consolidated Big Script · all sensors' in rendered
    assert rendered.count('<iframe ') == 6
    assert rendered.count('data-src="/job/10/file/big_script/') == 6
    assert rendered.count('ontoggle=') == 6
    assert add_big_script_navigation(rendered, 'sample/sample.html', str(tmp_path), lambda path: path) == rendered


def test_other_html_or_missing_reports_remain_unchanged(tmp_path):
    source = '<html><head><title>Master Interactive Plot Report</title></head><body>plain</body></html>'
    assert add_big_script_navigation(source, 'sample/sample.html', str(tmp_path), lambda path: path) == source
    assert add_big_script_navigation(source, 'other/index.html', str(tmp_path), lambda path: path) == source


def test_nested_interactive_plot_folder_links_within_output_root(tmp_path):
    folder = tmp_path / 'interactive_plot' / 'big_script'
    folder.mkdir(parents=True)
    (folder / 'sample_RL_big_script.html').write_text('report', encoding='utf-8')
    source = '<title>Master Interactive Plot Report</title><body>index</body>'
    rendered = add_big_script_navigation(source, 'interactive_plot/sample/sample.html', str(tmp_path), lambda path: '/' + path)
    assert '/interactive_plot/big_script/sample_RL_big_script.html' in rendered
