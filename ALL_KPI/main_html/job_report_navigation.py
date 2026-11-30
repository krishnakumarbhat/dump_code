"""Add non-destructive Big Script navigation to served Interactive Plot reports."""

import html
import os
import re
from pathlib import Path
from typing import Callable


SENSOR_SECTION = re.compile(
    r'(<div class="sensor-section">\s*<div class="sensor-title"[^>]*>\s*'
    r'<span class="sensor-summary">\s*<span class="sensor-summary-primary">'
    r'[^<]*?\bSensor\s+([A-Za-z0-9_-]+)\b[^<]*</span>'
    r'(?:(?!<div class="sensor-section">).)*?</div>\s*<div class="sensor-content">)',
    re.DOTALL,
)
LOAD_ON_OPEN = 'ontoggle="if(this.open){var f=this.querySelector(\'iframe\');if(f&&!f.getAttribute(\'src\'))f.src=f.dataset.src}"'


def add_big_script_navigation(page: str, report_path: str, output_root: str,
                              file_url: Callable[[str], str]) -> str:
    """Inputs: generated HTML, its relative path, output root, URL builder. Output: linked HTML without changing files."""
    if '<title>Master Interactive Plot Report</title>' not in page or 'data-big-script-navigation' in page:
        return page
    name = Path(report_path).stem
    if name != Path(report_path).parent.name:
        return page
    root = Path(output_root).resolve()
    report_dir = (root / Path(report_path).parent).resolve()
    try:
        if os.path.commonpath((str(root), str(report_dir))) != str(root):
            return page
    except ValueError:
        return page
    report_root = next((directory for directory in (report_dir, *report_dir.parents)
                        if (directory / 'big_script').is_dir()), None)
    if report_root is None or os.path.commonpath((str(root), str(report_root))) != str(root):
        return page
    available = {}
    for sensor in ('FC', 'FL', 'FR', 'RL', 'RR'):
        target = (report_root / 'big_script' / '{}_{}_big_script.html'.format(name, sensor)).resolve()
        try:
            if os.path.commonpath((str(root), str(target))) == str(root) and target.is_file():
                available[sensor] = file_url(target.relative_to(root).as_posix())
        except ValueError:
            continue
    if not available:
        return page

    def sensor_link(match: re.Match) -> str:
        sensor = match.group(2).upper()
        if sensor not in available:
            return match.group(0)
        url = html.escape(available[sensor], quote=True)
        return (match.group(0) + '<section class="stream-section" data-big-script-navigation>'
                '<details ' + LOAD_ON_OPEN + '><summary class="stream-title">Big Script · ' + sensor + '</summary>'
                '<div class="stream-content" style="display:block;padding:12px">'
                '<a class="plot-link" href="' + url + '">Open Big Script · ' + sensor + '</a>'
                '<iframe title="Big Script ' + sensor + '" loading="lazy" data-src="' + url +
                '" style="width:100%;height:75vh;border:1px solid #d9e3ec" sandbox="allow-scripts"></iframe>'
                '</div></details></section>')

    page = SENSOR_SECTION.sub(sensor_link, page)
    panels = ''.join(
        '<details style="margin:12px 0" ' + LOAD_ON_OPEN + '><summary>Big Script · ' + sensor + '</summary>'
        '<iframe title="Big Script ' + sensor + '" loading="lazy" data-src="' + html.escape(url, quote=True) +
        '" style="width:100%;height:75vh;border:1px solid #d9e3ec" sandbox="allow-scripts"></iframe></details>'
        for sensor, url in available.items()
    )
    consolidated = ('<section data-big-script-navigation style="margin:24px;padding:16px;border:1px solid #d9e3ec;'
                    'border-radius:16px"><h2>Consolidated Big Script · all sensors</h2>'
                    '<p>Expand a sensor to view its complete report.</p>' + panels + '</section>')
    return page.replace('</body>', consolidated + '</body>', 1)
