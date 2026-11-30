const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const staticDir = path.resolve(__dirname, '../static');
const viewerHtml = fs.readFileSync(path.join(staticDir, 'viewer.html'), 'utf8');
const viewerJs = fs.readFileSync(path.join(staticDir, 'js/viewer.js'), 'utf8');

function loadViewer(buttons = {}, windowObject = {}) {
  const context = {
    document: {
      addEventListener() {},
      getElementById(id) { return buttons[id] || null; },
    },
    window: windowObject,
    Blob,
    URL: {createObjectURL: () => 'blob:test-report', revokeObjectURL() {}},
  };
  vm.createContext(context);
  vm.runInContext(viewerJs, context);
  return context;
}

test('report buttons choose index/main before histogram subpages in each directory', () => {
  const context = loadViewer();
  const entry = {
    html_folder: 'report',
    html_reports: [
      { url: '/report/histogram_1.html', name: 'histogram_1.html', folder: 'report' },
      { url: '/report/main.html', name: 'main.html', folder: 'report' },
      { url: '/html2__report/histogram_2.html', name: 'histogram_2.html', folder: 'html2__report' },
      { url: '/html2__report/index.html', name: 'index.html', folder: 'html2__report' },
    ],
  };

  assert.equal(context.htmlReportForDirectory(entry, false).name, 'main.html');
  assert.equal(context.htmlReportForDirectory(entry, true).name, 'index.html');
});

test('report buttons prefer non-histogram report if no index/main entry exists', () => {
  const context = loadViewer();
  const entry = {
    html_folder: 'report',
    html_reports: [
      { url: '/report/histogram.html', name: 'histogram.html', folder: 'report' },
      { url: '/report/summary.html', name: 'summary.html', folder: 'report' },
    ],
  };

  assert.equal(context.htmlReportForDirectory(entry, false).name, 'summary.html');
});

test('compare button label omits the report count', () => {
  const buttons = Object.fromEntries(['openHtmlBtn', 'openHtml2Btn', 'compareHtmlBtn'].map(id => [id, {}]));
  const context = loadViewer(buttons);
  const entry = { html_reports: [{ url: '/a.html' }, { url: '/b.html' }, { url: '/c.html' }] };

  context.updateHtmlCompareButton(entry);

  assert.equal(buttons.compareHtmlBtn.textContent, 'Compare side by side');
  assert.equal(buttons.compareHtmlBtn.disabled, false);
});

test('completed fallback video is reused in this tab and scoped to user and cache root', () => {
  const info = {textContent: ''};
  const context = loadViewer({videoInfo: info});
  vm.runInContext("clusterStatusState = {net_id: 'alice', output_root: '/cache'}", context);
  const key = context.videoCacheKey('/hyperlink/data/video/a.mp4');
  const blob = new Blob(['video'], {type: 'video/mp4'});
  context.cacheVideo(key, blob);
  const video = {pause() {}, load() {}, src: ''};
  context.loadVideoIntoPlayer(video, {video: '/hyperlink/data/video/a.mp4'}, 'A', {slot: 'primary'});
  assert.equal(video.src, 'blob:test-report');
  assert.equal(context.getCachedVideo(key), blob);
  vm.runInContext("clusterStatusState = {net_id: 'bob', output_root: '/cache'}", context);
  assert.equal(context.getCachedVideo(context.videoCacheKey('/hyperlink/data/video/a.mp4')), null);
  assert.doesNotMatch(viewerJs, /'HTML 1 ·|'HTML 2 ·/);
  assert.match(viewerJs, /Ground Truth vs Tracker ·/);
  assert.match(viewerJs, /Vehicle vs Virtual ·/);
});

test('comments UI and browser functionality are absent', () => {
  assert.doesNotMatch(viewerHtml, /generateVlmBtn|hyperlinkAiEnabled|vlmStatus|AI video description/i);
  assert.doesNotMatch(viewerJs, /api\/vlm|generateVlmDescription|loadVlmStatus|hyperlink_ai_enabled|vlmEnabled/i);
  assert.doesNotMatch(viewerHtml, /commentBox|commentPath|editCommentBtn|saveCommentBtn|text-box/i);
  assert.doesNotMatch(viewerJs, /commentBox|commentPath|editCommentBtn|saveCommentBtn|loadExistingComment|saveComment|api\/(get|save)-comment/i);
});

test('comparison video panel requires a comparison video URL', () => {
  assert.match(viewerJs, /const hasOverlay = Boolean\(comparisonVideoUrl\);/);
  assert.match(viewerJs, /if \(!hasOverlay\) \{\s*resetVideoPlayer\(overlayVideo, 'overlayVideoInfo', 'No overlay', 'overlay'\);/);
  assert.doesNotMatch(viewerJs, /Boolean\(comparisonVideoUrl\s*\|\|\s*entry\.remote_overlay_path\)/);
  assert.match(viewerHtml, /id='overlayVideoPanel' class='video-panel hidden'/);
});

test('video is the only content panel and takes the available layout space', () => {
  assert.doesNotMatch(viewerHtml, /class='box text-box'/);
  const viewerCss = fs.readFileSync(path.join(staticDir, 'css/viewer.css'), 'utf8');
  assert.match(viewerCss, /\.video-box \{ flex: 1; \}/);
  assert.doesNotMatch(viewerCss, /text-box|text-path|commentBox/);
});

test('saved-list entries do not render a Saved/Local badge', () => {
  assert.doesNotMatch(viewerJs, /saved-item-badge|badge\.textContent = entry\.saved_id/);
  assert.match(viewerHtml, /Stream logs/);
});

test('saved-log count sits below the list and stays hidden until explicit data load', () => {
  const count = {hidden: true, textContent: ''};
  const context = loadViewer({savedLogCount: count});
  const listPosition = viewerHtml.indexOf("id='savedList'");
  const countPosition = viewerHtml.indexOf("id='savedLogCount'");
  const resizePosition = viewerHtml.indexOf("id='savedRailResizeHandle'");

  assert.ok(listPosition < countPosition && countPosition < resizePosition);
  assert.match(viewerHtml, /id='savedLogCount'[^>]*hidden/);
  vm.runInContext("mappings = {one: {}, two: {}}", context);
  context.updateSavedLogCount();
  assert.equal(count.hidden, true, 'startup-loaded saved mappings do not reveal the count');
  assert.equal(count.textContent, '2 logs in stream');
  context.revealSavedLogCount();
  assert.equal(count.hidden, false);
  assert.equal(count.textContent, '2 logs in stream');
});

test('Match Report button starts hidden and is placed beside Stream', () => {
  const streamPosition = viewerHtml.indexOf("id='goOnlineBtn'");
  const reportPosition = viewerHtml.indexOf("id='matchReportBtn'");
  assert.ok(streamPosition >= 0 && reportPosition >= 0);
  assert.ok(Math.abs(streamPosition - reportPosition) < 300);
  assert.match(viewerHtml, /id='matchReportBtn'[^>]*disabled hidden/);
  assert.match(viewerJs, /lastMatchReport = null;\s*setMatchReportButton\(false\);/);
  assert.match(viewerJs, /setMatchReportButton\(true\);/);
});

test('match report contains actual paths, per-scan missing statuses and counts', () => {
  const context = loadViewer();
  const report = context.buildMatchReportHtml({
    scannedAt: '2026-11-25T12:00:00Z',
    selectedPaths: { html: '/scan/html', video: '/scan/video', hdf: '/scan/hdf' },
    logs: {
      complete: { name: 'run A', html_path: '/scan/html/run A/index.html', video_path: '/scan/video/run_A.mp4', hdf_path: '/scan/hdf/run_A.h5' },
      missing: { name: 'run B', html_missing: true, video_path: '/scan/video/run_B.mp4', hdf_missing: true },
    },
  });

  assert.match(report, /Ground Truth vs Tracker/);
  assert.match(report, /Vehicle vs Virtual/);
  assert.match(report, /Matched video path\(s\)/);
  assert.match(report, /\/scan\/html\/run A\/index\.html/);
  assert.match(report, /\/scan\/video\/run_A\.mp4/);
  assert.match(report, /\/scan\/hdf\/run_A\.h5/);
  assert.match(report, /Missing HTML/);
  assert.match(report, /Missing HDF/);
  assert.match(report, /Total results: <strong>2<\/strong>/);
  assert.match(report, /Missing video: <strong>0<\/strong>/);
  assert.match(report, /value="hdf-missing"/);
  assert.match(report, /reportSearch.*type="search"/);
});

test('missing second directory is flagged but an unselected video is not', () => {
  const context = loadViewer();
  const report = context.buildMatchReportHtml({
    selectedPaths: {html: '/one', html2: '/two'},
    logs: {run: {html_path: '/one/run', html_missing: false, video_missing: true}},
  });
  assert.match(report, /Missing second HTML/);
  assert.match(report, /Missing video: <strong>0<\/strong>/);
  assert.match(report, /Not selected/);
});

test('report shows matched overlay paths only from the selected root', () => {
  const context = loadViewer();
  const report = context.buildMatchReportHtml({
    selectedPaths: {html: '/one', video: '/video', overlay: '/overlays'},
    logs: {
      match: {html_path: '/one/a', video_path: '/video/a.mp4', overlay_path: '/overlays/a.mp4'},
      stale: {html_path: '/one/b', video_path: '/video/b.mp4', overlay_path: '/other/b.mp4'},
    },
  });
  assert.match(report, /Matched overlay video/);
  assert.match(report, /\/overlays\/a\.mp4/);
  assert.doesNotMatch(report, /\/other\/b\.mp4/);
  assert.match(report, /Missing overlay: <strong>1<\/strong>/);
  assert.match(report, /value="overlay-missing"/);
});

test('untrusted report paths and labels are escaped as text', () => {
  const context = loadViewer();
  const report = context.buildMatchReportHtml({
    selectedPaths: { html: '</code><script>alert("root")</script>&' },
    logs: { '<img src=x onerror=alert(1)>': { name: '<svg onload=alert(1)>', html_path: 'x</code><script>alert(2)</script>&' } },
  });

  assert.match(report, /&lt;script&gt;alert\(&quot;root&quot;\)&lt;\/script&gt;&amp;/);
  assert.match(report, /&lt;svg onload=alert\(1\)&gt;/);
  assert.match(report, /x&lt;\/code&gt;&lt;script&gt;alert\(2\)&lt;\/script&gt;&amp;/);
  assert.doesNotMatch(report, /<script>alert\([12]\)/);
  assert.doesNotMatch(report, /<img src=x/);
});

test('report explicitly labels HDF as not selected when no HDF directory was scanned', () => {
  const context = loadViewer();
  const report = context.buildMatchReportHtml({ selectedPaths: {}, logs: { one: { html_path: '/a.html', video_path: '/a.mp4' } } });
  assert.match(report, /<span class="muted">Not selected<\/span>/);
  assert.match(report, /Missing HDF: <strong>0<\/strong>/);
});

test('popup blockers are reported without throwing', () => {
  const context = loadViewer({}, { open: () => null });
  let message = '';
  vm.runInContext('lastMatchReport = { selectedPaths: {}, logs: {} }', context);
  context.showNotification = text => { message = text; };
  context.openMatchReport();
  assert.match(message, /blocked.*Allow pop-ups/i);
});

test('report opens a real blob URL and shows inaccessible directories safely', () => {
  let opened = '';
  const context = loadViewer({}, {open: url => { opened = url; return {}; }});
  vm.runInContext('lastMatchReport = {selectedPaths: {}, logs: {}}', context);
  context.openMatchReport();
  assert.equal(opened, 'blob:test-report');
  const report = context.buildMatchReportHtml({scanErrors: [{path: '<bad>', error: 'Not readable'}], unreadableDirs: 1});
  assert.match(report, /&lt;bad&gt;/);
  assert.match(report, /could not be read/);
});
