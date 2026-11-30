// Hyperlink Stream JavaScript

let mappings = {};
let currentKey = null;
let remoteLogs = {};
let savedLogCountVisible = false;
let connectMode = 'cluster';
let pendingClusterAction = null;
let savedRailOpen = true;
let toastTimer = null;
let clusterStatusState = null;
let clusterStatusRequest = null;
let mappingRevision = 0;
const videoLoadState = {
  primary: { token: 0, blobUrl: null },
  overlay: { token: 0, blobUrl: null },
};
// ponytail: keep completed fallback videos in this tab only, bounded to 128 MiB.
const videoMemoryCache = new Map();
const VIDEO_MEMORY_LIMIT = 128 * 1024 * 1024;
const SAVED_RAIL_WIDTH_KEY = 'hyperlink.savedRailWidth';
const SAVED_RAIL_DEFAULT_WIDTH = 320;
const SAVED_RAIL_MIN_WIDTH = 320;
const SAVED_RAIL_MAX_WIDTH = 780;
let savedRailResizeState = null;
let pathBrowserTarget = '';
let pathBrowserCurrent = '';
let lastMatchReport = null;
let validateEnabled = false;
let validationRevision = 0;
let verifiedValidation = {};

function validationBadge(summary) {
  return `Score ${summary.score.toFixed(1)}/100 · ${summary.passed_count}/${summary.total_count} (${summary.pass_percentage.toFixed(1)}%)`;
}

async function loadVerifiedValidation() {
  const revision = mappingRevision;
  const response = await fetch(apiPath('api/validation-index?dev_validate=1'), {cache: 'no-store', credentials: 'same-origin'});
  if (!response.ok) return;
  const data = await response.json();
  if (revision !== mappingRevision) return;
  verifiedValidation = data.results || {};
  const sort = document.getElementById('validationSort');
  const best = document.getElementById('validationBestLog');
  const any = Object.keys(verifiedValidation).length > 0;
  sort.hidden = best.hidden = !any;
  sort.onchange = renderSavedList;
  best.onclick = () => {
    sort.value = 'score';
    const top = getMappingEntries().find((item) => verifiedValidation[item[1].saved_id]);
    if (top) updateScenario(top[0]);
  };
  renderSavedList();
}

async function initializeValidation() {
  if (new URLSearchParams(window.location.search).get('dev_validate') !== '1') return;
  try {
    const response = await fetch(apiPath('api/validate-feature?dev_validate=1'), {cache: 'no-store', credentials: 'same-origin'});
    const data = await response.json();
    if (!response.ok || data.enabled !== true) return;
    validateEnabled = true;
    const button = document.getElementById('validateBtn');
    button.hidden = false;
    button.disabled = !(mappings[currentKey] && mappings[currentKey].saved_id);
  } catch (_) { /* Feature remains hidden on errors. */ }
}

async function validateCurrentLog() {
  const entry = mappings[currentKey];
  if (!validateEnabled || !entry || !entry.saved_id) return;
  const revision = ++validationRevision;
  const output = document.getElementById('validationResult');
  output.hidden = false;
  output.textContent = 'Checking offline result…';
  try {
    const response = await fetch(apiPath('api/saved-logs/' + encodeURIComponent(entry.saved_id) + '/validation?dev_validate=1'), {cache: 'no-store', credentials: 'same-origin'});
    const data = await response.json();
    if (revision !== validationRevision) return;
    if (response.ok && data.status === 'verified' && data.summary) {
      output.textContent = validationBadge(data.summary);
    } else {
      output.textContent = response.ok && data.status === 'unavailable'
        ? 'Validation unavailable: ' + data.reason : 'Validation unavailable.';
    }
    loadVerifiedValidation().catch(() => {});
  } catch (_) {
    if (revision === validationRevision) output.textContent = 'Validation unavailable.';
  }
}

function appBasePath() {
  const pathname = window.location.pathname || '/';
  if (pathname.endsWith('/')) {
    return pathname;
  }
  const lastSlash = pathname.lastIndexOf('/');
  return pathname.slice(0, lastSlash + 1);
}

function apiPath(path) {
  const clean = String(path || '').replace(/^\/+/, '');
  return appBasePath() + clean;
}

function browserVideoUrl(url) {
  // Use native MP4 byte-range requests. The 200-response chunk endpoint buffers
  // up to 64 MiB before replying, delaying metadata/playback on slower links.
  return url;
}

function comparisonVideoForEntry(entry) {
  const url = entry ? (entry.comparison_video || entry.overlay_video || '') : '';
  return url.startsWith('/data/') ? apiPath(url) : url;
}

function explicitOverlayVideo(entry, selectedPath) {
  const root = String(selectedPath || '').trim().replace(/\/+$/, '');
  const remote = String(entry && entry.remote_overlay_path || '').trim().replace(/\/+$/, '');
  if (!root || !remote || (remote !== root && !remote.startsWith(root + '/'))) return '';
  const url = String(entry.overlay_video || '');
  return url.startsWith('/data/') ? apiPath(url) : url;
}

function htmlReportUrl(url) {
  return String(url || '').startsWith('/data/') ? apiPath(url) : String(url || '');
}

function getVisibleLabel(entry, key) {
  if (!entry) {
    return key || 'Untitled log';
  }
  return entry.saved_label || entry.html_folder || entry.video_name || key || 'Untitled log';
}

function getMappingEntries() {
  const sort = document.getElementById('validationSort');
  const field = sort && sort.value;
  return Object.entries(mappings).sort(function (left, right) {
    const leftEntry = left[1] || {};
    const rightEntry = right[1] || {};
    if (validateEnabled && ['score', 'passed_count', 'pass_percentage'].includes(field)) {
      const a = verifiedValidation[leftEntry.saved_id]?.[field] ?? -1;
      const b = verifiedValidation[rightEntry.saved_id]?.[field] ?? -1;
      if (a !== b) return b - a;
    }
    const leftStamp = Date.parse(leftEntry.last_used_at || leftEntry.saved_at || '') || 0;
    const rightStamp = Date.parse(rightEntry.last_used_at || rightEntry.saved_at || '') || 0;
    if (leftStamp !== rightStamp) {
      return rightStamp - leftStamp;
    }
    return getVisibleLabel(leftEntry, left[0]).localeCompare(getVisibleLabel(rightEntry, right[0]));
  });
}

document.addEventListener('DOMContentLoaded', async function () {
  initializeUI();
  setupEventListeners();
  // These endpoints are independent. Parallel startup saves two round trips on
  // high-latency/mobile links before the saved-log list becomes usable.
  await Promise.allSettled([loadMappings(), checkClusterStatus(), initializeValidation()]);
});

async function fetchJson(path, options, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(function () { controller.abort(); }, timeoutMs || 30000);
  try {
    const response = await fetch(apiPath(path), { ...options, signal: controller.signal, cache: 'no-store' });
    const data = await response.json();
    if (!response.ok || !data.success) {
      throw new Error(data.error || 'Request failed (HTTP ' + response.status + ')');
    }
    return data;
  } catch (error) {
    if (error.name === 'AbortError') {
      throw new Error('Server took too long. Reload Saved Logs before retrying; the server may still finish the add.');
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

async function loadMappings(preferredKey) {
  const revision = ++mappingRevision;
  try {
    const data = await fetchJson('api/mappings');
    if (revision !== mappingRevision) return;
    if (!data.mappings || typeof data.mappings !== 'object' || Array.isArray(data.mappings)) {
      throw new Error('Invalid saved-list response');
    }
    mappings = data.mappings;
    verifiedValidation = {};
    for (const id of ['validationSort', 'validationBestLog']) {
      const control = document.getElementById(id);
      if (control) control.hidden = true;
    }
  } catch (error) {
    console.error('Failed to load mappings:', error);
    showNotification('Saved Logs could not refresh: ' + error.message, 'error');
    throw error;
  }

  const keys = Object.keys(mappings);
  if (keys.length === 0) {
    await updateScenario(null);
    return;
  }

  if (preferredKey && mappings[String(preferredKey)]) {
    currentKey = String(preferredKey);
  } else if (!currentKey || !mappings[currentKey]) {
    currentKey = keys[0];
  }
  await updateScenario(currentKey);
}

function initializeUI() {
  savedRailOpen = window.innerWidth > 1180;
  initializeSavedRailWidth();
  setSavedRailOpen(savedRailOpen);
  setupExpandButtons();
}

function setupEventListeners() {
  document.getElementById('validateBtn').addEventListener('click', validateCurrentLog);
  document.getElementById('savedRailToggle').addEventListener('click', function () {
    setSavedRailOpen(!savedRailOpen);
  });
  document.getElementById('savedRailClose').addEventListener('click', function () {
    setSavedRailOpen(false);
  });
  document.getElementById('savedSearchInput').addEventListener('input', renderSavedList);
  setupSavedRailResizer();
  window.addEventListener('resize', handleViewportResize);

  document.getElementById('openHtmlBtn').addEventListener('click', () => openHtmlPreview(false));
  document.getElementById('openHtml2Btn').addEventListener('click', () => openHtmlPreview(true));
  document.getElementById('compareHtmlBtn').addEventListener('click', openHtmlComparison);
  document.getElementById('htmlCompareClose').addEventListener('click', closeHtmlComparison);
  document.getElementById('htmlCompareModal').addEventListener('click', function (event) {
    if (event.target === this) closeHtmlComparison();
  });
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') {
      closeHtmlComparison();
      closeViewerPathBrowser();
    }
  });
  ['htmlCompareSelectA', 'htmlCompareSelectB'].forEach(function (id) {
    document.getElementById(id).addEventListener('change', updateHtmlComparisonFrames);
  });
  document.getElementById('goOnlineBtn').addEventListener('click', openClusterModal);
  document.getElementById('remoteOverlayPathInput').addEventListener('input', function () {
    if (!explicitOverlayVideo(mappings[currentKey], this.value)) {
      setOverlayPanelVisible(false);
      resetVideoPlayer(document.getElementById('overlayVideoPlayer'), 'overlayVideoInfo', 'No overlay', 'overlay');
    }
  });
  ['remoteHtmlPathInput', 'remoteHtmlPath2Input', 'remoteVideoPathInput', 'remoteOverlayPathInput', 'remoteHdfPathInput'].forEach(function (id) {
    document.getElementById(id).addEventListener('input', function () {
      lastMatchReport = null;
      setMatchReportButton(false);
    });
  });
  document.getElementById('matchReportBtn').addEventListener('click', openMatchReport);

  document.getElementById('clusterModalClose').addEventListener('click', closeClusterModal);
  document.getElementById('modeStreamBtn').addEventListener('click', function () {
    setConnectMode('cluster');
  });
  document.getElementById('modeLocalBtn').addEventListener('click', function () {
    setConnectMode('local');
  });
  document.querySelectorAll('[data-browse-path]').forEach(function (button) {
    button.addEventListener('click', function () { openViewerPathBrowser(button.dataset.browsePath); });
  });
  document.getElementById('pathBrowserClose').addEventListener('click', closeViewerPathBrowser);
  document.getElementById('pathBrowserCancel').addEventListener('click', closeViewerPathBrowser);
  document.getElementById('pathBrowserUp').addEventListener('click', browseViewerParent);
  document.getElementById('pathBrowserSelect').addEventListener('click', selectViewerPath);
  document.getElementById('pathBrowserModal').addEventListener('click', function (event) {
    if (event.target === this) closeViewerPathBrowser();
  });
  document.getElementById('clusterScanBtn').addEventListener('click', function () {
    scanRemoteLogs(false);
  });
  document.getElementById('clusterResetBtn').addEventListener('click', clusterDisconnect);
  document.getElementById('togglePasswordBtn').addEventListener('click', togglePassword);
  document.getElementById('clusterAuthBtn').addEventListener('click', clusterConnect);
  document.getElementById('clusterAuthCancelBtn').addEventListener('click', function () {
    hideClusterAuth(true);
  });
  document.getElementById('localUploadBtn').addEventListener('click', localUpload);

  document.getElementById('clusterModal').addEventListener('click', function (event) {
    if (event.target === this) {
      closeClusterModal();
    }
  });
}

function setSavedRailOpen(isOpen) {
  savedRailOpen = Boolean(isOpen);
  const rail = document.getElementById('savedRail');
  const toggle = document.getElementById('savedRailToggle');
  rail.classList.toggle('collapsed', !savedRailOpen);
  toggle.setAttribute('aria-expanded', savedRailOpen ? 'true' : 'false');
  if (savedRailOpen && window.innerWidth > 900) {
    initializeSavedRailWidth();
  }
}

function clampSavedRailWidth(width) {
  const viewportLimit = Math.max(SAVED_RAIL_MIN_WIDTH, window.innerWidth - 180);
  return Math.max(SAVED_RAIL_MIN_WIDTH, Math.min(SAVED_RAIL_MAX_WIDTH, Math.min(viewportLimit, Math.round(width))));
}

function savedRailWidthRoot() {
  return document.querySelector('.page') || document.documentElement;
}

function applySavedRailWidth(width, persist) {
  const root = savedRailWidthRoot();
  if (window.innerWidth <= 900) {
    root.style.removeProperty('--saved-rail-width');
    return;
  }
  const bounded = clampSavedRailWidth(width);
  root.style.setProperty('--saved-rail-width', bounded + 'px');
  if (persist) {
    window.localStorage.setItem(SAVED_RAIL_WIDTH_KEY, String(bounded));
  }
}

function initializeSavedRailWidth() {
  const root = savedRailWidthRoot();
  if (window.innerWidth <= 900) {
    root.style.removeProperty('--saved-rail-width');
    return;
  }
  const storedWidth = Number(window.localStorage.getItem(SAVED_RAIL_WIDTH_KEY) || SAVED_RAIL_DEFAULT_WIDTH);
  applySavedRailWidth(Number.isFinite(storedWidth) ? storedWidth : SAVED_RAIL_DEFAULT_WIDTH, false);
}

function endSavedRailResize() {
  if (!savedRailResizeState) {
    return;
  }
  const rail = document.getElementById('savedRail');
  if (rail && !rail.classList.contains('collapsed') && window.innerWidth > 900) {
    applySavedRailWidth(rail.getBoundingClientRect().width, true);
  }
  savedRailResizeState = null;
  document.body.classList.remove('saved-rail-resizing');
}

function handleViewportResize() {
  const root = savedRailWidthRoot();
  if (window.innerWidth <= 900) {
    endSavedRailResize();
    root.style.removeProperty('--saved-rail-width');
    return;
  }
  initializeSavedRailWidth();
}

function setupSavedRailResizer() {
  const handle = document.getElementById('savedRailResizeHandle');
  if (!handle) {
    return;
  }

  handle.addEventListener('pointerdown', function (event) {
    const rail = document.getElementById('savedRail');
    if (!rail || rail.classList.contains('collapsed') || window.innerWidth <= 900) {
      return;
    }
    savedRailResizeState = {
      startX: event.clientX,
      startWidth: rail.getBoundingClientRect().width,
    };
    document.body.classList.add('saved-rail-resizing');
    event.preventDefault();
  });

  window.addEventListener('pointermove', function (event) {
    if (!savedRailResizeState) {
      return;
    }
    applySavedRailWidth(savedRailResizeState.startWidth + (event.clientX - savedRailResizeState.startX), false);
  });

  window.addEventListener('pointerup', endSavedRailResize);
  window.addEventListener('pointercancel', endSavedRailResize);

  handle.addEventListener('keydown', function (event) {
    const rail = document.getElementById('savedRail');
    if (!rail || rail.classList.contains('collapsed') || window.innerWidth <= 900) {
      return;
    }
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') {
      return;
    }
    const delta = event.key === 'ArrowLeft' ? -24 : 24;
    applySavedRailWidth(rail.getBoundingClientRect().width + delta, true);
    event.preventDefault();
  });
}

function renderSavedList() {
  const list = document.getElementById('savedList');
  updateSavedLogCount();
  const query = (document.getElementById('savedSearchInput').value || '').trim().toLowerCase();
  list.innerHTML = '';

  const entries = getMappingEntries().filter(function (item) {
    const key = item[0];
    const entry = item[1] || {};
    const haystack = [
      getVisibleLabel(entry, key),
      entry.video_name || '',
      entry.overlay_video_name || '',
      entry.remote_html_path || '',
      entry.remote_video_path || '',
      entry.remote_overlay_path || '',
    ].join(' ').toLowerCase();
    return !query || haystack.indexOf(query) !== -1;
  });

  if (entries.length === 0) {
    const empty = document.createElement('div');
    empty.className = 'saved-empty';
    empty.textContent = query ? 'No logs match this search.' : 'No saved logs yet.';
    list.appendChild(empty);
    return;
  }

  entries.forEach(function (item) {
    const key = item[0];
    const entry = item[1] || {};
    const row = document.createElement('div');
    row.className = 'saved-item' + (key === currentKey ? ' active' : '');

    const main = document.createElement('button');
    main.type = 'button';
    main.className = 'saved-item-main';
    main.addEventListener('click', async function () {
      revealSavedLogCount();
      await updateScenario(key);
      if (window.innerWidth < 1180) {
        setSavedRailOpen(false);
      }
    });

    const title = document.createElement('div');
    title.className = 'saved-item-title';
    title.textContent = getVisibleLabel(entry, key);
    const verified = verifiedValidation[entry.saved_id];
    if (verified) title.textContent += ' · ' + validationBadge(verified);
    title.title = title.textContent;

    const meta = document.createElement('div');
    meta.className = 'saved-item-meta';
    const metaParts = [entry.video_name || entry.remote_video_path || 'Cached locally'];
    if (entry.has_overlay || entry.overlay_video_name || entry.remote_overlay_path) {
      metaParts.push('Overlay: ' + (entry.overlay_video_name || entry.remote_overlay_path || 'attached'));
    }
    meta.textContent = metaParts.join(' • ');
    meta.title = meta.textContent;

    main.appendChild(title);
    main.appendChild(meta);
    row.appendChild(main);

    if (entry.saved_id) {
      const actions = document.createElement('div');
      actions.className = 'saved-item-actions';

      const overlayBtn = document.createElement('button');
      overlayBtn.type = 'button';
      overlayBtn.className = 'saved-item-overlay';
      overlayBtn.textContent = entry.has_overlay ? 'Replace Overlay' : 'Attach Overlay';
      overlayBtn.addEventListener('click', async function (event) {
        event.stopPropagation();
        await attachOverlay(entry.saved_id, entry);
      });
      actions.appendChild(overlayBtn);

      const deleteBtn = document.createElement('button');
      deleteBtn.type = 'button';
      deleteBtn.className = 'saved-item-delete';
      deleteBtn.textContent = 'Delete';
      deleteBtn.addEventListener('click', async function (event) {
        event.stopPropagation();
        await deleteSavedLog(entry.saved_id);
      });
      actions.appendChild(deleteBtn);
      row.appendChild(actions);
    }

    list.appendChild(row);
  });
}

function getVideoState(slot) {
  return slot === 'overlay' ? videoLoadState.overlay : videoLoadState.primary;
}

function updateSavedLogCount() {
  const count = document.getElementById('savedLogCount');
  if (!count) return;
  count.hidden = !savedLogCountVisible;
  count.textContent = Object.keys(mappings).length + ' logs in stream';
}

function revealSavedLogCount() {
  savedLogCountVisible = true;
  updateSavedLogCount();
}

function videoCacheKey(source) {
  const status = clusterStatusState;
  return status && status.net_id && status.output_root
    ? JSON.stringify([status.net_id, status.output_root, source]) : '';
}

function getCachedVideo(key) {
  if (!key || !videoMemoryCache.has(key)) return null;
  const blob = videoMemoryCache.get(key);
  videoMemoryCache.delete(key);
  videoMemoryCache.set(key, blob);
  return blob;
}

function cacheVideo(key, blob) {
  if (!key || blob.size > VIDEO_MEMORY_LIMIT) return;
  videoMemoryCache.delete(key);
  videoMemoryCache.set(key, blob);
  let total = Array.from(videoMemoryCache.values()).reduce((size, item) => size + item.size, 0);
  while (total > VIDEO_MEMORY_LIMIT) {
    const oldest = videoMemoryCache.keys().next().value;
    total -= videoMemoryCache.get(oldest).size;
    videoMemoryCache.delete(oldest);
  }
}

function clearVideoBlobUrl(slot) {
  const state = getVideoState(slot);
  if (state.fallbackTimer) clearTimeout(state.fallbackTimer);
  if (state.controller) state.controller.abort();
  state.fallbackTimer = null;
  state.controller = null;
  if (state.blobUrl) {
    URL.revokeObjectURL(state.blobUrl);
    state.blobUrl = null;
  }
}

function resetVideoPlayer(video, infoId, message, slot) {
  const state = getVideoState(slot);
  state.token += 1;
  clearVideoBlobUrl(slot);
  video.pause();
  video.removeAttribute('src');
  video.load();
  const info = document.getElementById(infoId);
  if (info) {
    info.textContent = message;
  }
}

function setOverlayPanelVisible(isVisible) {
  const stage = document.getElementById('videoStage');
  const panel = document.getElementById('overlayVideoPanel');
  if (!stage || !panel) {
    return;
  }
  stage.classList.toggle('has-overlay', Boolean(isVisible));
  panel.classList.toggle('hidden', !isVisible);
}

function loadVideoIntoPlayer(video, entry, label, options) {
  const slot = (options && options.slot) || 'primary';
  const infoId = (options && options.infoId) || 'videoInfo';
  const urlKey = (options && options.urlKey) || 'video';
  const state = getVideoState(slot);
  const token = ++state.token;
  clearVideoBlobUrl(slot);
  video.pause();
  const videoInfo = document.getElementById(infoId);
  videoInfo.textContent = 'Loading video...';

  video.preload = slot === 'primary' ? 'auto' : 'metadata';
  const source = browserVideoUrl(entry[urlKey]);
  const cached = getCachedVideo(videoCacheKey(source));
  if (cached) {
    state.blobUrl = URL.createObjectURL(cached);
    video.src = state.blobUrl;
    video.load();
    return;
  }
  video.src = source;
  video.load();
  state.fallbackTimer = setTimeout(() => loadVideoChunkFallback(video, source, slot, token, videoInfo), 3000);
  // Keep Loading visible until onloadedmetadata/onerror confirms the outcome.
}

async function loadVideoChunkFallback(video, source, slot, token, info) {
  const prefix = '/hyperlink/data/video/';
  if (!source.startsWith(prefix)) return;
  const state = getVideoState(slot);
  if (state.token !== token || video.readyState > 0) return;
  const controller = new AbortController();
  state.controller = controller;
  video.removeAttribute('src');
  video.load();
  info.textContent = 'Loading cached video using the network fallback…';
  try {
    const chunkSize = 256 * 1024;
    const endpoint = '/hyperlink/api/video-chunk/' + source.slice(prefix.length);
    async function chunk(start) {
      const response = await fetch(endpoint + '?start=' + start + '&size=' + chunkSize, {signal: controller.signal});
      if (!response.ok) throw new Error('Video cache request failed (' + response.status + ')');
      return {bytes: await response.arrayBuffer(), size: Number(response.headers.get('X-File-Size'))};
    }
    const first = await chunk(0);
    // ponytail: cap in-browser fallback memory; upgrade to fragmented MP4/MSE for larger videos.
    if (!Number.isSafeInteger(first.size) || first.size <= 0 || first.size > 128 * 1024 * 1024) throw new Error('Video is too large for the network fallback (128 MiB limit).');
    const parts = [first.bytes];
    for (let start = chunkSize; start < first.size; start += chunkSize * 4) {
      const batch = [];
      for (let offset = start; offset < Math.min(start + chunkSize * 4, first.size); offset += chunkSize) batch.push(chunk(offset));
      parts.push(...(await Promise.all(batch)).map(item => item.bytes));
    }
    if (state.token !== token || controller.signal.aborted) return;
    if (parts.reduce((sum, part) => sum + part.byteLength, 0) !== first.size) throw new Error('Incomplete video cache transfer.');
    const blob = new Blob(parts, {type: 'video/mp4'});
    cacheVideo(videoCacheKey(source), blob);
    state.blobUrl = URL.createObjectURL(blob);
    video.src = state.blobUrl;
    video.load();
  } catch (error) {
    if (state.token === token && error.name !== 'AbortError') info.textContent = 'Video unavailable: ' + error.message;
  }
}

async function deleteSavedLog(savedId) {
  try {
    const resp = await fetch(apiPath('api/saved-logs/' + savedId), { method: 'DELETE' });
    const data = await resp.json();
    if (!data.success) {
      throw new Error(data.error || 'Delete failed');
    }
    videoMemoryCache.clear();
    if (String(savedId) === String(currentKey)) {
      currentKey = null;
    }
    await loadMappings();
    showNotification('Removed from saved logs.', 'success');
  } catch (error) {
    showNotification('Delete failed: ' + error.message, 'error');
  }
}

function suggestOverlayPath(entry) {
  if (entry && entry.remote_overlay_path) {
    return entry.remote_overlay_path;
  }
  const overlayInput = document.getElementById('remoteOverlayPathInput');
  const overlayRoot = overlayInput ? overlayInput.value.trim().replace(/\/+$/, '') : '';
  const overlayName = entry && entry.overlay_video_name ? entry.overlay_video_name : '';
  if (overlayRoot && overlayName) {
    return overlayRoot + '/' + overlayName;
  }
  return overlayRoot;
}

async function attachOverlay(savedId, entry) {
  const overlayPath = window.prompt(
    entry && entry.has_overlay
      ? 'Enter the replacement overlay file or directory path for this saved log.'
      : 'Enter the overlay file or directory path for this saved log.',
    suggestOverlayPath(entry) || ''
  );
  if (overlayPath === null) {
    return;
  }

  const trimmedPath = overlayPath.trim();
  if (!trimmedPath) {
    showNotification('Overlay path is required.', 'error');
    return;
  }

  try {
    const resp = await fetch(apiPath('api/saved-logs/' + savedId + '/overlay'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ overlay_path: trimmedPath })
    });
    const data = await resp.json();
    if (!data.success) {
      throw new Error(data.error || 'Overlay attach failed');
    }
    videoMemoryCache.clear();
    await loadMappings();
    if (mappings[String(savedId)]) {
      await updateScenario(String(savedId));
    }
    showNotification('Overlay attached.', 'success');
  } catch (error) {
    showNotification('Overlay attach failed: ' + error.message, 'error');
  }
}

async function updateScenario(key) {
  currentKey = key && mappings[key] ? key : null;
  validationRevision++;
  document.getElementById('validationResult').hidden = true;
  document.getElementById('validateBtn').disabled = !validateEnabled || !(mappings[currentKey] && mappings[currentKey].saved_id);
  renderSavedList();

  const logNameDisplay = document.getElementById('logNameDisplay');
  const toolbarMeta = document.getElementById('toolbarMeta');
  const video = document.getElementById('videoPlayer');
  const overlayVideo = document.getElementById('overlayVideoPlayer');
  const videoInfo = document.getElementById('videoInfo');
  const overlayVideoInfo = document.getElementById('overlayVideoInfo');
  if (!currentKey) {
    resetVideoPlayer(video, 'videoInfo', 'No video', 'primary');
    resetVideoPlayer(overlayVideo, 'overlayVideoInfo', 'No overlay', 'overlay');
    setOverlayPanelVisible(false);
    logNameDisplay.textContent = 'No stream selected';
    toolbarMeta.textContent = 'Scan matching HTML and video paths, then add the logs you want to keep.';
    updateHtmlCompareButton(null);
    return;
  }

  const entry = mappings[currentKey];
  updateHtmlCompareButton(entry);
  const label = getVisibleLabel(entry, currentKey);
  logNameDisplay.textContent = label;
  const toolbarParts = [entry.remote_html_path || entry.video_name || 'Cached stream'];
  if (verifiedValidation[entry.saved_id]) toolbarParts.push(validationBadge(verifiedValidation[entry.saved_id]));
  const selectedOverlay = document.getElementById('remoteOverlayPathInput').value;
  if (explicitOverlayVideo(entry, selectedOverlay)) {
    toolbarParts.push(entry.remote_overlay_path ? 'Overlay attached' : 'Overlay ready');
  }
  toolbarMeta.textContent = toolbarParts.join(' • ');

  video.onloadedmetadata = function () {
    videoInfo.textContent = entry.video_name || label;
    videoInfo.title = videoInfo.textContent;
  };
  video.onerror = function () {
    videoInfo.textContent = entry.remote_video_path
      ? 'Video unavailable: ' + entry.remote_video_path
      : 'Video could not be loaded';
  };
  const primaryVideoUrl = entry.cached_video && entry.video_cache_name
    ? '/hyperlink/data/video/' + entry.video_cache_name.split('/').map(encodeURIComponent).join('/')
    : (entry.video || '');
  if (!primaryVideoUrl) {
    resetVideoPlayer(video, 'videoInfo', entry.remote_video_path ? 'Video not cached yet; use Add from scan results.' : 'No video', 'primary');
  } else {
    video.currentTime = 0;
    await loadVideoIntoPlayer(video, { ...entry, video: primaryVideoUrl }, label, {
      slot: 'primary',
      urlKey: 'video',
      nameKey: 'video_name',
      infoId: 'videoInfo'
    });
  }

  const comparisonVideoUrl = explicitOverlayVideo(entry, selectedOverlay);
  const comparisonVideoName = entry.comparison_video_name || entry.overlay_video_name || '';
  const hasOverlay = Boolean(comparisonVideoUrl);
  setOverlayPanelVisible(hasOverlay);
  overlayVideo.onloadedmetadata = function () {
    overlayVideoInfo.textContent = comparisonVideoName || 'Comparison video';
    overlayVideoInfo.title = overlayVideoInfo.textContent;
  };
  overlayVideo.onerror = function () {
    overlayVideoInfo.textContent = hasOverlay ? 'Overlay could not be loaded' : 'No overlay';
  };
  if (!hasOverlay) {
    resetVideoPlayer(overlayVideo, 'overlayVideoInfo', 'No overlay', 'overlay');
  } else if (!comparisonVideoUrl) {
    resetVideoPlayer(overlayVideo, 'overlayVideoInfo', 'Comparison video is not cached locally yet.', 'overlay');
  } else {
    overlayVideo.currentTime = 0;
    await loadVideoIntoPlayer(overlayVideo, { ...entry, comparison_video: comparisonVideoUrl }, comparisonVideoName || (label + ' comparison'), {
      slot: 'overlay',
      urlKey: 'comparison_video',
      nameKey: 'comparison_video_name',
      infoId: 'overlayVideoInfo'
    });
  }

}

function htmlReportForDirectory(entry, second) {
  const reports = htmlReportsForEntry(entry).filter(report => {
    const folder = report.folder || (entry && entry.html_folder) || '';
    return folder.startsWith('html2__') === second;
  });
  const rank = report => {
    const url = String(report.url || '').split(/[?#]/)[0];
    const relative = url.split('/data/html/')[1] || url;
    const depth = Math.max(0, relative.split('/').filter(Boolean).length - 2);
    const name = String(report.name || url).split(/[?#]/)[0].split(/[\\/]/).pop().toLowerCase();
    const stem = name.replace(/\.[^.]+$/, '');
    if (/histogram/i.test(url)) return 100 + depth;
    return depth * 10 + (/^(index|main)(?:$|[_-])/.test(stem) ? 0 : 1);
  };
  return reports.sort((left, right) => rank(left) - rank(right))[0];
}

function openHtmlPreview(second) {
  const entry = mappings[currentKey];
  const report = htmlReportForDirectory(entry, second);
  if (!report) {
    showNotification('No saved HTML report available for this directory.', 'error');
    return;
  }
  window.open(htmlReportUrl(report.url), '_blank', 'noopener');
}

function htmlReportType(report) {
  const name = ((report && report.folder) || '') + ' ' + ((report && report.name) || '');
  if (/ground[\s_-]*truth|\btruth\b|\bgt\b/i.test(name)) return 'Ground Truth';
  if (/\btracker\b/i.test(name)) return 'Tracker';
  if (/\bvehicle\b/i.test(name)) return 'Vehicle';
  if (/\bvirtual\b/i.test(name)) return 'Virtual';
  return '';
}

function htmlReportsForEntry(entry) {
  if (!entry) return [];
  const reports = Array.isArray(entry.html_reports) ? entry.html_reports : [];
  if (reports.length) return reports.filter(item => item && item.url);
  return (entry.html_files || []).map(url => ({ url: url, name: url.split('/').pop() || url }));
}

function updateHtmlCompareButton(entry) {
  [[false, 'openHtmlBtn'], [true, 'openHtml2Btn']].forEach(([second, id]) => {
    const button = document.getElementById(id);
    if (!button) return;
    button.disabled = !htmlReportForDirectory(entry, second);
    button.title = button.disabled ? 'Add a matching report from this directory first.' : 'Open the matching saved report.';
  });
  const button = document.getElementById('compareHtmlBtn');
  if (!button) return;
  const count = htmlReportsForEntry(entry).length;
  button.disabled = count < 2;
  button.title = count < 2 ? 'Two HTML reports are needed for comparison.' : 'Compare two HTML reports side by side.';
  button.textContent = 'Compare side by side';
}

function openHtmlComparison() {
  const entry = mappings[currentKey];
  const reports = htmlReportsForEntry(entry);
  if (reports.length < 2) {
    showNotification('At least two HTML reports for this session are required.', 'error');
    return;
  }
  ['A', 'B'].forEach(function (slot, index) {
    const select = document.getElementById('htmlCompareSelect' + slot);
    select.innerHTML = '';
    reports.forEach(function (report, reportIndex) {
      const option = document.createElement('option');
      option.value = htmlReportUrl(report.url);
      const reportFolder = report.folder || '';
      const folderLabel = reportFolder.startsWith('html2__')
        ? 'Vehicle vs Virtual · ' + reportFolder.slice('html2__'.length)
        : (reportFolder ? 'Ground Truth vs Tracker · ' + reportFolder : '');
      option.textContent = (folderLabel ? folderLabel + ' · ' : '') + report.name;
      select.appendChild(option);
      const preferred = htmlReportForDirectory(entry, index === 1);
      if (preferred && report.url === preferred.url) select.value = htmlReportUrl(report.url);
      else if (!preferred && reportIndex === index) select.value = htmlReportUrl(report.url);
    });
  });
  updateHtmlComparisonFrames();
  document.getElementById('htmlCompareModal').classList.add('active');
}

function updateHtmlComparisonFrames() {
  const selectA = document.getElementById('htmlCompareSelectA');
  const selectB = document.getElementById('htmlCompareSelectB');
  if (selectA && selectB && selectA.value && selectA.value === selectB.value && selectB.options.length > 1) {
    selectB.selectedIndex = (selectA.selectedIndex + 1) % selectB.options.length;
  }
  ['A', 'B'].forEach(function (slot) {
    const select = document.getElementById('htmlCompareSelect' + slot);
    const frame = document.getElementById('htmlCompareFrame' + slot);
    const heading = document.getElementById('htmlCompareHeading' + slot);
    const label = document.getElementById('htmlCompareLabel' + slot);
    if (!select || !frame) return;
    frame.src = select.value || 'about:blank';
    const selectedLabel = select.options[select.selectedIndex]?.textContent || '';
    const source = selectedLabel.startsWith('Vehicle vs Virtual · ') ? 'Vehicle vs Virtual'
      : (selectedLabel.startsWith('Ground Truth vs Tracker · ') ? 'Ground Truth vs Tracker' : 'Report');
    if (label) label.textContent = source;
    if (heading) {
      heading.textContent = selectedLabel || ('Report ' + slot);
    }
    frame.title = source + ' HTML report';
  });
}

function closeHtmlComparison() {
  const modal = document.getElementById('htmlCompareModal');
  if (!modal) return;
  modal.classList.remove('active');
  ['htmlCompareFrameA', 'htmlCompareFrameB'].forEach(function (id) {
    const frame = document.getElementById(id);
    if (frame) frame.src = 'about:blank';
  });
}

function setupExpandButtons() {
  document.querySelectorAll('.expand-btn').forEach(function (button) {
    button.addEventListener('click', function (event) {
      event.stopPropagation();
      const box = button.closest('.box');
      box.classList.toggle('expanded');
      button.textContent = box.classList.contains('expanded') ? '✕' : '⛶';
    });
  });
}

async function openClusterModal() {
  document.getElementById('clusterModal').classList.add('active');
  const modalContent = document.querySelector('#clusterModal .modal-content');
  if (modalContent) {
    modalContent.scrollTop = 0;
  }
  setConnectMode(connectMode);
  await checkClusterStatus(true);
}

function closeClusterModal() {
  hideClusterAuth(true);
  document.getElementById('clusterModal').classList.remove('active');
}

function applyClusterStatus(data) {
  if (!data || typeof data !== 'object') {
    return;
  }

  clusterStatusState = data;
  const htmlEl = document.getElementById('remoteHtmlPathInput');
  const html2El = document.getElementById('remoteHtmlPath2Input');
  const videoEl = document.getElementById('remoteVideoPathInput');
  const overlayEl = document.getElementById('remoteOverlayPathInput');
  const hdfEl = document.getElementById('remoteHdfPathInput');
  const outputEl = document.getElementById('outputPathInput');
  const netIdEl = document.getElementById('netIdInput');
  const authNetIdDisplay = document.getElementById('authNetIdDisplay');
  if (htmlEl && !htmlEl.value && data.html_path) {
    htmlEl.value = data.html_path;
  }
  if (html2El && !html2El.value && data.html_path_2) {
    html2El.value = data.html_path_2;
  }
  if (videoEl && !videoEl.value && data.video_path) {
    videoEl.value = data.video_path;
  }
  if (overlayEl && !overlayEl.value && data.overlay_path) {
    overlayEl.value = data.overlay_path;
  }
  if (hdfEl && !hdfEl.value && data.hdf_path) {
    hdfEl.value = data.hdf_path;
  }
  if (outputEl) {
    outputEl.value = data.output_root || '';
  }
  if (netIdEl && data.net_id) {
    netIdEl.value = data.net_id;
  }
  if (authNetIdDisplay) {
    let label = data.net_id ? 'Net ID: ' + data.net_id : '';
    if (label && data.has_saved_password) {
      label += ' - saved access ready';
    }
    authNetIdDisplay.textContent = label;
  }
  updateClusterUI(Boolean(data.connected), data.server || null);
}

async function checkClusterStatus(forceRefresh) {
  if (clusterStatusRequest) {
    return clusterStatusRequest;
  }
  if (!forceRefresh && clusterStatusState) {
    applyClusterStatus(clusterStatusState);
    return clusterStatusState;
  }

  clusterStatusRequest = (async function () {
    try {
      const resp = await fetch(apiPath('api/cluster/status'), { credentials: 'same-origin' });
      const data = await resp.json();
      applyClusterStatus(data);
      return data;
    } catch (error) {
      console.error('Failed to check cluster status:', error);
      return clusterStatusState || {};
    } finally {
      clusterStatusRequest = null;
    }
  })();
  return clusterStatusRequest;
}

async function openViewerPathBrowser(targetId) {
  pathBrowserTarget = targetId;
  const field = document.getElementById(targetId);
  const status = await checkClusterStatus();
  pathBrowserCurrent = (field && field.value.trim()) ||
    ((status && status.server === 'krakow') ? '/net' : '/mnt');
  document.getElementById('pathBrowserModal').classList.add('active');
  await loadViewerPathDirectory(pathBrowserCurrent);
}

async function loadViewerPathDirectory(path) {
  const list = document.getElementById('pathBrowserList');
  const pathLabel = document.getElementById('pathBrowserPath');
  pathBrowserCurrent = path || '/';
  pathLabel.textContent = pathBrowserCurrent;
  list.textContent = 'Loading directories…';
  try {
    const response = await fetch('/api/browse?path=' + encodeURIComponent(pathBrowserCurrent), { credentials: 'same-origin' });
    const data = await response.json();
    if (!response.ok || data.error) throw new Error(data.error || 'Directory browsing failed');
    pathBrowserCurrent = data.current_path || pathBrowserCurrent;
    pathLabel.textContent = pathBrowserCurrent;
    list.replaceChildren();
    (data.directories || []).forEach(function (directory) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'path-browser-item';
      button.textContent = '📁 ' + directory.name;
      button.addEventListener('click', function () { loadViewerPathDirectory(directory.path); });
      list.appendChild(button);
    });
    if (!(data.directories || []).length) list.textContent = 'No subdirectories in this folder.';
  } catch (error) {
    list.textContent = error.message || 'Could not list this folder.';
  }
}

function browseViewerParent() {
  const parent = pathBrowserCurrent.replace(/\/+$/, '').split('/').slice(0, -1).join('/') || '/';
  loadViewerPathDirectory(parent);
}

function selectViewerPath() {
  if (pathBrowserTarget) {
    const input = document.getElementById(pathBrowserTarget);
    input.value = pathBrowserCurrent;
    input.dispatchEvent(new Event('input', {bubbles: true}));
  }
  closeViewerPathBrowser();
}

function closeViewerPathBrowser() {
  const modal = document.getElementById('pathBrowserModal');
  if (modal) modal.classList.remove('active');
  pathBrowserTarget = '';
}

async function resolveClusterAuthContext(forceRefresh) {
  const status = await checkClusterStatus(forceRefresh);
  const netIdEl = document.getElementById('netIdInput');
  const passwordEl = document.getElementById('passwordInput');
  const netId = ((netIdEl && netIdEl.value) || (status && status.net_id) || '').trim();
  if (netIdEl && netId && !netIdEl.value) {
    netIdEl.value = netId;
  }
  return {
    status: status || {},
    netId: netId,
    password: passwordEl ? passwordEl.value : '',
    hasSavedPassword: Boolean(status && status.has_saved_password && status.net_id && status.net_id.trim() === netId),
  };
}

function updateClusterUI(connected, serverName) {
  const statusDot = document.getElementById('statusDot');
  const statusText = document.getElementById('statusText');
  const clusterPanel = document.getElementById('clusterPanel');
  const localPanel = document.getElementById('localPanel');
  const authSheet = document.getElementById('clusterCredentialsRow');

  statusDot.className = 'status-dot ' + (connected ? 'connected' : 'disconnected');
  if (connected) {
    statusText.textContent = 'Streaming from ' + serverName;
  } else if (clusterStatusState && clusterStatusState.has_saved_password) {
    statusText.textContent = 'Ready to scan with saved access';
  } else {
    statusText.textContent = 'Ready to scan';
  }

  if (connectMode === 'local') {
    clusterPanel.classList.remove('active');
    localPanel.classList.add('active');
    return;
  }

  localPanel.classList.remove('active');
  clusterPanel.classList.add('active');
  if (authSheet && (connected || (clusterStatusState && clusterStatusState.has_saved_password))) {
    authSheet.style.display = 'none';
  }
}

function setConnectMode(mode) {
  connectMode = mode === 'local' ? 'local' : 'cluster';
  document.getElementById('modeStreamBtn').classList.toggle('active', connectMode === 'cluster');
  document.getElementById('modeLocalBtn').classList.toggle('active', connectMode === 'local');
  updateClusterUI(Boolean(clusterStatusState && clusterStatusState.connected), clusterStatusState ? clusterStatusState.server || null : null);
}

function togglePassword() {
  const input = document.getElementById('passwordInput');
  const button = document.getElementById('togglePasswordBtn');
  if (input.type === 'password') {
    input.type = 'text';
    button.textContent = '🙈';
  } else {
    input.type = 'password';
    button.textContent = '👁';
  }
}

function showClusterAuth(actionName) {
  pendingClusterAction = actionName || null;
  const authSheet = document.getElementById('clusterCredentialsRow');
  authSheet.style.display = 'block';
  document.getElementById('passwordInput').focus();
}

function hideClusterAuth(resetPending) {
  if (resetPending) {
    pendingClusterAction = null;
  }
  document.getElementById('clusterCredentialsRow').style.display = 'none';
}

async function clusterConnect() {
  const htmlPath = document.getElementById('remoteHtmlPathInput').value.trim();
  const htmlPath2 = document.getElementById('remoteHtmlPath2Input').value.trim();
  const videoPath = document.getElementById('remoteVideoPathInput').value.trim();
  const overlayPath = document.getElementById('remoteOverlayPathInput').value.trim();
  const hdfPath = document.getElementById('remoteHdfPathInput').value.trim();
  const outputPath = document.getElementById('outputPathInput').value.trim();
  const authContext = await resolveClusterAuthContext(true);
  const netId = authContext.netId;
  const password = authContext.password;
  const usingSavedPassword = authContext.hasSavedPassword && !password;

  if (!htmlPath && !htmlPath2 && !videoPath) {
    showClusterMessage('Enter an HTML path, a video path, or both.', 'error');
    return false;
  }
  if (!netId) {
    showClusterMessage('No Net ID is available for this session. Open Hyperlink from your logged-in dashboard session and try again.', 'error');
    return false;
  }
  if (!password && !authContext.hasSavedPassword) {
    showClusterAuth(pendingClusterAction);
    showClusterMessage('Enter your cluster password to continue.', 'info');
    return false;
  }

  showLoading(usingSavedPassword ? 'Opening stream session with saved access...' : 'Opening stream session...');
  try {
    const resp = await fetch(apiPath('api/cluster/connect'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        html_path: htmlPath,
        html_path_2: htmlPath2,
        video_path: videoPath,
        overlay_path: overlayPath,
        hdf_path: hdfPath,
        output_path: outputPath,
        net_id: netId,
        password: password,
      })
    });
    const data = await resp.json();
    hideLoading();

    if (!data.success) {
      throw new Error(data.error || 'Connection failed');
    }

    document.getElementById('passwordInput').value = '';
    hideClusterAuth(false);
    clusterStatusState = null;
    const status = await checkClusterStatus(true);
    updateClusterUI(true, data.server || data.cluster || (status && status.server) || 'cluster');
    showClusterMessage(usingSavedPassword ? 'Stream session ready using saved access.' : 'Stream session ready.', 'success');

    const action = pendingClusterAction;
    pendingClusterAction = null;
    if (action === 'scan') {
      await scanRemoteLogs(true);
    }
    return true;
  } catch (error) {
    hideLoading();
    showClusterMessage('Connection error: ' + error.message, 'error');
    return false;
  }
}

async function ensureClusterConnected(actionName) {
  const authContext = await resolveClusterAuthContext(true);
  if (authContext.status && authContext.status.connected) {
    updateClusterUI(true, authContext.status.server || 'cluster');
    return true;
  }

  if (!authContext.netId) {
    showClusterMessage('No Net ID is available for this session. Open Hyperlink from your logged-in dashboard session and try again.', 'error');
    return false;
  }

  if (!authContext.password && !authContext.hasSavedPassword) {
    showClusterAuth(actionName);
    showClusterMessage('Enter your cluster password to scan remote logs.', 'info');
    return false;
  }
  return clusterConnect();
}

async function clusterDisconnect() {
  try {
    await fetch(apiPath('api/cluster/disconnect'), { method: 'POST' });
    remoteLogs = {};
    lastMatchReport = null;
    setMatchReportButton(false);
    document.getElementById('remoteLogsList').innerHTML = '';
    document.getElementById('remoteLogsSection').style.display = 'none';
    document.getElementById('passwordInput').value = '';
    hideClusterAuth(true);
    clusterStatusState = null;
    await checkClusterStatus(true);
    showClusterMessage('Session reset.', 'info');
  } catch (error) {
    console.error('Disconnect error:', error);
  }
}

async function scanRemoteLogs(skipConnect) {
  const htmlPath = document.getElementById('remoteHtmlPathInput').value.trim();
  const htmlPath2 = document.getElementById('remoteHtmlPath2Input').value.trim();
  const videoPath = document.getElementById('remoteVideoPathInput').value.trim();
  const overlayPath = document.getElementById('remoteOverlayPathInput').value.trim();
  const hdfPath = document.getElementById('remoteHdfPathInput').value.trim();
  const outputPath = document.getElementById('outputPathInput').value.trim();

  lastMatchReport = null;
  setMatchReportButton(false);

  if (!htmlPath && !htmlPath2 && !videoPath) {
    showClusterMessage('Enter an HTML path, a video path, or both.', 'error');
    return;
  }

  if (!skipConnect) {
    const connected = await ensureClusterConnected('scan');
    if (!connected) {
      return;
    }
  }

  showLoading((htmlPath || htmlPath2) && videoPath ? 'Scanning and matching reports and media...' : 'Scanning selected media...');
  try {
    const resp = await fetch(apiPath('api/cluster/scan-logs'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        html_path: htmlPath,
        html_path_2: htmlPath2,
        video_path: videoPath,
        overlay_path: overlayPath,
        hdf_path: hdfPath,
        output_path: outputPath,
      })
    });
    const data = await resp.json();
    hideLoading();
    if (!data.success) {
      throw new Error(data.error || 'Scan failed');
    }
    remoteLogs = data.logs || {};
    if (htmlPath || htmlPath2 || videoPath || overlayPath || hdfPath) {
      lastMatchReport = {
        scannedAt: new Date().toISOString(),
        selectedPaths: { html: htmlPath, html2: htmlPath2, video: videoPath, overlay: overlayPath, hdf: hdfPath },
        logs: remoteLogs,
        scanErrors: data.scan_errors || [],
        unreadableDirs: data.unreadable_dirs || 0,
      };
      setMatchReportButton(true);
    }
    displayRemoteLogs();
    revealSavedLogCount();
    const unreadableNote = data.scan_errors && data.scan_errors.length ? ' Some selected directories could not be read; see Match Report.' : (data.unreadable_dirs ? ' ' + data.unreadable_dirs + ' directories were unreadable.' : '');
    showClusterMessage((htmlPath || htmlPath2) && videoPath
      ? 'Loaded ' + Object.keys(remoteLogs).length + ' matched logs.' + unreadableNote
      : 'Loaded ' + Object.keys(remoteLogs).length + ' ' + (htmlPath || htmlPath2 ? 'HTML' : 'video') + ' entries.' + unreadableNote, 'success');
    setSavedRailOpen(true);
    closeClusterModal();
  } catch (error) {
    hideLoading();
    showClusterMessage('Scan error: ' + error.message, 'error');
  }
}

function setMatchReportButton(isAvailable) {
  const button = document.getElementById('matchReportBtn');
  if (!button) return;
  button.hidden = !isAvailable;
  button.disabled = !isAvailable;
}

function matchReportText(value) {
  if (value === null || value === undefined) return '';
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') return String(value);
  if (Array.isArray(value)) return value.map(matchReportText).filter(Boolean).join(', ');
  if (typeof value === 'object') return matchReportText(value.path || value.html_path || value.video_path || value.hdf_path || value.name || '');
  return '';
}

function matchReportPaths(log, keys) {
  const values = [];
  keys.forEach(function (key) {
    const value = log && log[key];
    if (Array.isArray(value)) values.push(...value);
    else if (value !== undefined && value !== null && value !== '') values.push(value);
  });
  return Array.from(new Set(values.map(matchReportText).filter(Boolean)));
}

function escapeReportHtml(value) {
  return matchReportText(value).replace(/[&<>"']/g, function (character) {
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[character];
  });
}

function matchReportRows(scan) {
  const logs = scan && scan.logs;
  const entries = Array.isArray(logs)
    ? logs.map(function (log, index) { return [String(index + 1), log || {}]; })
    : Object.entries(logs && typeof logs === 'object' ? logs : {});
  const selected = (scan && scan.selectedPaths) || {};
  return entries.map(function (entry) {
    const key = matchReportText(entry[0]);
    const log = entry[1] && typeof entry[1] === 'object' ? entry[1] : {};
    const html = matchReportPaths(log, ['source_html_paths', 'html_paths', 'html_files', 'source_html_path', 'html_path', 'other_html_path']);
    const video = matchReportPaths(log, ['matched_video_paths', 'video_paths', 'matched_video_path', 'video_path']);
    const hdf = matchReportPaths(log, ['matched_hdf_paths', 'hdf_paths', 'matched_hdf_path', 'hdf_path']);
    const overlayRoot = matchReportText(selected.overlay).replace(/\/+$/, '');
    const overlay = matchReportPaths(log, ['overlay_path']).filter(path => overlayRoot && (path === overlayRoot || path.startsWith(overlayRoot + '/')));
    const htmlMissing = Boolean(selected.html || selected.html2) && (log.html_missing === true || (log.html_missing !== false && html.length === 0));
    const videoMissing = Boolean(selected.video) && (log.video_missing === true || (log.video_missing !== false && video.length === 0));
    const hdfMissing = Boolean(selected.hdf) && (log.hdf_missing === true || (log.hdf_missing !== false && hdf.length === 0));
    const overlayMissing = Boolean(overlayRoot) && !overlay.length;
    const firstIsSecond = String(log.html_cache_name || '').startsWith('html2__');
    const html1 = matchReportText(firstIsSecond ? log.other_html_path : log.html_path);
    const html2 = matchReportText(firstIsSecond ? log.html_path : log.other_html_path);
    const secondMissing = Boolean(selected.html && selected.html2 && (!html1 || !html2));
    const flags = [];
    if (htmlMissing) flags.push('Missing HTML');
    if (secondMissing && !htmlMissing) flags.push('Missing second HTML');
    if (videoMissing) flags.push('Missing video');
    if (hdfMissing) flags.push('Missing HDF');
    if (overlayMissing) flags.push('Missing overlay');
    const status = matchReportText(log.status) || (flags.length ? flags.join('; ') : 'Matched');
    return {
      key: key,
      name: matchReportText(log.name || log.label || key) || key || 'Unnamed result',
      html: html,
      video: video,
      hdf: hdf,
      overlay: overlay,
      htmlMissing: htmlMissing,
      videoMissing: videoMissing,
      hdfMissing: hdfMissing,
      overlayMissing: overlayMissing,
      secondMissing: secondMissing,
      html1: html1,
      html2: html2,
      hdfNotSelected: !selected.hdf,
      status: status,
    };
  });
}

function buildMatchReportHtml(scan) {
  const selected = (scan && scan.selectedPaths) || {};
  const rows = matchReportRows(scan);
  const counts = {
    total: rows.length,
    htmlMissing: rows.filter(row => row.htmlMissing || row.secondMissing).length,
    videoMissing: rows.filter(row => row.videoMissing).length,
    hdfMissing: rows.filter(row => row.hdfMissing).length,
    overlayMissing: rows.filter(row => row.overlayMissing).length,
    matched: rows.filter(row => !row.htmlMissing && !row.secondMissing && !row.videoMissing && !row.hdfMissing && !row.overlayMissing).length,
  };
  const paths = [
    ['HTML directory', selected.html], ['Second HTML directory', selected.html2],
    ['Video directory', selected.video], ['Overlay directory', selected.overlay], ['HDF directory', selected.hdf],
  ].filter(item => item[1]).map(item => '<li><strong>' + escapeReportHtml(item[0]) + ':</strong> <code>' + escapeReportHtml(item[1]) + '</code></li>').join('');
  const pathList = value => value.length ? value.map(path => '<code>' + escapeReportHtml(path) + '</code>').join('<br>') : '<span class="muted">Not matched</span>';
  const rowsHtml = rows.map(function (row) {
    const filters = [(row.htmlMissing || row.secondMissing) && 'html-missing', row.videoMissing && 'video-missing', row.hdfMissing && 'hdf-missing', row.overlayMissing && 'overlay-missing'].filter(Boolean).join(' ');
    const status = row.status + (row.htmlMissing && row.status.indexOf('Missing HTML') < 0 ? '; Missing HTML' : '') +
      (row.videoMissing && row.status.indexOf('Missing video') < 0 ? '; Missing video' : '') +
      (row.hdfMissing && row.status.indexOf('Missing HDF') < 0 ? '; Missing HDF' : '');
    const hdfText = row.hdfNotSelected ? '<span class="muted">Not selected</span>' : pathList(row.hdf);
    const html1Text = selected.html ? pathList(row.html1 ? [row.html1] : []) : '<span class="muted">Not selected</span>';
    const html2Text = selected.html2 ? pathList(row.html2 ? [row.html2] : []) : '<span class="muted">Not selected</span>';
    const videoText = selected.video ? pathList(row.video) : '<span class="muted">Not selected</span>';
    const overlayText = selected.overlay ? pathList(row.overlay) : '<span class="muted">Not selected</span>';
    return '<tr data-issues="' + filters + '"><th scope="row">' + escapeReportHtml(row.name) + '</th><td>' + html1Text + '</td><td>' + html2Text + '</td><td>' + videoText + '</td><td>' + overlayText + '</td><td>' + hdfText + '</td><td>' + escapeReportHtml(status) + '</td></tr>';
  }).join('');
  const scannedAt = escapeReportHtml(scan && scan.scannedAt || new Date().toISOString());
  const errors = Array.isArray(scan && scan.scanErrors) ? scan.scanErrors : [];
  const warnings = errors.map(item => '<li><code>' + escapeReportHtml(item.path) + '</code>: ' + escapeReportHtml(item.error) + '</li>').join('');
  const unreadable = Number(scan && scan.unreadableDirs) || 0;
  return '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Hyperlink Match Report</title>' +
    '<style>body{margin:0;background:#f8fafc;color:#172033;font:16px/1.5 system-ui,sans-serif}.wrap{max-width:1500px;margin:auto;padding:2rem}h1{margin:.1rem 0}.muted{color:#64748b}code{overflow-wrap:anywhere;white-space:pre-wrap}.summary{display:flex;gap:.7rem;flex-wrap:wrap;margin:1.2rem 0}.summary span{background:#e2e8f0;border-radius:.5rem;padding:.45rem .7rem}.controls{display:flex;gap:.75rem;align-items:end;flex-wrap:wrap;margin:1.25rem 0}.controls label{display:grid;gap:.25rem;font-weight:650}input,select{font:inherit;padding:.5rem;border:1px solid #94a3b8;border-radius:.35rem;background:#fff}.table-wrap{overflow:auto;background:#fff;border:1px solid #cbd5e1;border-radius:.6rem}table{border-collapse:collapse;width:100%;min-width:850px}th,td{text-align:left;vertical-align:top;padding:.7rem;border-bottom:1px solid #e2e8f0}thead{background:#eaf0f7}thead th{position:sticky;top:0}tbody th{min-width:140px}@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto!important}}</style></head><body><main class="wrap"><h1>Hyperlink Match Report</h1><p>Scan completed <time>' + scannedAt + '</time></p>' +
    '<section aria-labelledby="scan-paths-title"><h2 id="scan-paths-title">Selected scan paths</h2><ul>' + (paths || '<li>None recorded</li>') + '</ul></section>' +
    (warnings || unreadable ? '<section role="alert"><h2>Scan warnings</h2>' + (warnings ? '<ul>' + warnings + '</ul>' : '') + (unreadable ? '<p>' + unreadable + ' video/HDF directories could not be read. Results may be incomplete.</p>' : '') + '</section>' : '') +
    '<section class="summary" aria-label="Scan counts"><span>Total results: <strong>' + counts.total + '</strong></span><span>Matched: <strong>' + counts.matched + '</strong></span><span>Missing HTML: <strong>' + counts.htmlMissing + '</strong></span><span>Missing video: <strong>' + counts.videoMissing + '</strong></span><span>Missing overlay: <strong>' + counts.overlayMissing + '</strong></span><span>Missing HDF: <strong>' + counts.hdfMissing + '</strong></span></section>' +
    '<div class="controls"><label for="reportSearch">Search results<input id="reportSearch" type="search" autocomplete="off" placeholder="Name or any path"></label><label for="issueFilter">Filter status<select id="issueFilter"><option value="all">All results</option><option value="matched">Matched</option><option value="html-missing">Missing HTML</option><option value="video-missing">Missing video</option><option value="overlay-missing">Missing overlay</option><option value="hdf-missing">Missing HDF</option></select></label><span id="visibleCount" role="status" aria-live="polite"></span></div>' +
    '<div class="table-wrap"><table><caption class="muted">Each row is one scan result. Paths shown are the paths returned by the scan.</caption><thead><tr><th scope="col">Result</th><th scope="col">Ground Truth vs Tracker</th><th scope="col">Vehicle vs Virtual</th><th scope="col">Matched video path(s)</th><th scope="col">Matched overlay video</th><th scope="col">Matched HDF path(s)</th><th scope="col">Status</th></tr></thead><tbody id="results">' + (rowsHtml || '<tr><td colspan="7">No results were returned by this successful scan.</td></tr>') + '</tbody></table></div></main>' +
    '<script>(function(){const search=document.getElementById("reportSearch"),filter=document.getElementById("issueFilter"),rows=Array.from(document.querySelectorAll("#results tr[data-issues]")),count=document.getElementById("visibleCount");function update(){const q=search.value.trim().toLocaleLowerCase(),f=filter.value;let visible=0;rows.forEach(function(row){const issues=(row.dataset.issues||"").split(" ").filter(Boolean),matched=issues.length===0,show=(f==="all"||(f==="matched"&&matched)||issues.includes(f))&&(!q||row.textContent.toLocaleLowerCase().includes(q));row.hidden=!show;if(show)visible++;});count.textContent="Showing "+visible+" of "+rows.length+" results";}search.addEventListener("input",update);filter.addEventListener("change",update);update();})();</script></body></html>';
}

function openMatchReport() {
  if (!lastMatchReport) return;
  let reportUrl = '';
  try {
    reportUrl = URL.createObjectURL(new Blob([buildMatchReportHtml(lastMatchReport)], {type: 'text/html;charset=utf-8'}));
    const reportWindow = window.open(reportUrl, '_blank');
    if (!reportWindow) {
      URL.revokeObjectURL(reportUrl);
      showNotification('Match Report was blocked. Allow pop-ups for Hyperlink and try again.', 'error');
      return;
    }
    reportWindow.opener = null;
  } catch (error) {
    if (reportUrl) URL.revokeObjectURL(reportUrl);
    showNotification('Could not open Match Report: ' + error.message, 'error');
  }
}

function displayRemoteLogs() {
  const section = document.getElementById('remoteLogsSection');
  const list = document.getElementById('remoteLogsList');
  list.innerHTML = '';

  const logKeys = Object.keys(remoteLogs).sort(function (left, right) {
    const leftName = (remoteLogs[left] && remoteLogs[left].name) || left;
    const rightName = (remoteLogs[right] && remoteLogs[right].name) || right;
    return leftName.localeCompare(rightName);
  });
  const heading = document.getElementById('remoteLogsHeading');
  if (heading) heading.textContent = 'Scan Results (' + logKeys.length + ')';

  if (!logKeys.length) {
    section.style.display = 'flex';
    const empty = document.createElement('div');
    empty.className = 'remote-log-status';
    empty.textContent = 'No supported media found in the selected root.';
    list.appendChild(empty);
    return;
  }

  section.style.display = 'flex';
  const fragment = document.createDocumentFragment();
  logKeys.forEach(function (key, index) {
    const log = remoteLogs[key];
    const item = document.createElement('div');
    item.className = 'remote-log-item' + (log.saved ? ' cached' : '');
    item.id = 'log-' + key;

    const body = document.createElement('div');
    body.className = 'remote-log-body';

    const title = document.createElement('div');
    title.className = 'remote-log-title';
    title.textContent = (index + 1) + '. ' + (log.name || key);
    title.title = title.textContent;

    const path = document.createElement('div');
    path.className = 'remote-log-path';
    path.textContent = log.video_name || log.video_path || log.html_path || '';
    path.title = path.textContent;

    const overlay = document.createElement('div');
    overlay.className = 'remote-log-overlay';
    overlay.textContent = log.html_missing ? 'HTML not selected' : (log.video_missing ? 'Video not selected' : (log.has_overlay
      ? 'Comparison video: ' + (log.overlay_name || log.overlay_path || 'matched')
      : 'Single video'));
    overlay.title = overlay.textContent;

    const status = document.createElement('div');
    status.className = 'remote-log-status';
    status.textContent = log.saved
      ? (log.needs_html_pair || log.needs_overlay_update ? 'Matching media ready to update' : 'Ready to open')
      : (log.downloaded
        ? 'Downloaded to local cache'
        : (log.html_missing || log.video_missing
          ? 'Single media: add downloads available files only'
          : (log.has_overlay ? 'Ready to add with overlay' : 'Ready to add')));

    const hdf = document.createElement('div');
    hdf.className = 'remote-log-hdf';
    hdf.textContent = log.hdf_path ? 'HDF match: ' + log.hdf_path : (document.getElementById('remoteHdfPathInput').value.trim() ? 'No confident HDF match' : '');
    hdf.title = hdf.textContent;

    body.appendChild(title);
    body.appendChild(path);
    body.appendChild(overlay);
    if (hdf.textContent) body.appendChild(hdf);
    body.appendChild(status);

    const actions = document.createElement('div');
    actions.className = 'remote-log-actions';

    const actionButton = document.createElement('button');
    actionButton.type = 'button';
    actionButton.className = 'remote-log-action' + (log.saved ? ' open' : ' add');
    actionButton.textContent = log.saved && !log.needs_html_pair && !log.needs_overlay_update ? 'Open' : (log.saved ? 'Update' : 'Add');
    actionButton.addEventListener('click', async function () {
      await downloadLog(key);
    });

    actions.appendChild(actionButton);
    if (log.saved && log.saved_id) {
      const overlayButton = document.createElement('button');
      overlayButton.type = 'button';
      overlayButton.className = 'remote-log-overlay-action';
      overlayButton.textContent = log.has_overlay ? 'Replace Overlay' : 'Attach Overlay';
      overlayButton.addEventListener('click', function () {
        attachOverlay(log.saved_id, {
          saved_id: log.saved_id,
          has_overlay: log.has_overlay,
          remote_overlay_path: log.overlay_path || '',
          overlay_video_name: log.overlay_name || '',
        });
      });
      actions.appendChild(overlayButton);
    }
    item.appendChild(body);
    item.appendChild(actions);
    fragment.appendChild(item);
  });

  list.appendChild(fragment);
}

async function downloadLog(key) {
  const log = remoteLogs[key];
  if (!log) {
    return;
  }

  if (log.saved && log.saved_id && !log.needs_html_pair && !log.needs_overlay_update) {
    try {
      document.getElementById('savedSearchInput').value = '';
      if (!mappings[String(log.saved_id)]) await loadMappings(log.saved_id);
      if (!mappings[String(log.saved_id)]) throw new Error('Saved item missing; retry Add.');
      void updateScenario(String(log.saved_id)).catch(function (error) { showNotification(error.message, 'error'); });
      closeClusterModal();
    } catch (error) {
      showClusterMessage(error.message, 'error');
    }
    return;
  }

  const item = document.getElementById('log-' + key);
  const actionButton = item ? item.querySelector('.remote-log-action') : null;
  if (actionButton) {
    actionButton.disabled = true;
    actionButton.textContent = 'Adding...';
  }

  showLoading('Adding ' + (log.name || key) + '...');
  try {
    const data = await fetchJson('api/cluster/download-log', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        key: key,
        html_path: log.html_missing ? '' : log.html_path,
        html_cache_name: log.html_cache_name || '',
        other_html_path: log.other_html_path || '',
        other_html_cache_name: log.other_html_cache_name || '',
        video_path: log.video_missing ? '' : log.video_path,
        video_cache_name: log.video_cache_name || '',
        overlay_path: log.overlay_path || '',
        overlay_cache_name: log.overlay_cache_name || '',
        output_path: document.getElementById('outputPathInput').value.trim(),
      })
    }, 120000);
    if (!data.saved_id) throw new Error('Media downloaded but not saved to the list. Reload the page and retry Add.');
    videoMemoryCache.clear();
    const savedKey = String(data.saved_id);
    document.getElementById('savedSearchInput').value = '';
    if (data.entry && String(data.entry.saved_id) === savedKey) {
      ++mappingRevision; // An older startup/refresh response must not erase this add.
      mappings[savedKey] = data.entry;
    } else {
      await loadMappings(savedKey);
    }
    if (!mappings[savedKey]) throw new Error('Saved, but list refresh failed. Reload Saved Logs before retrying.');
    currentKey = savedKey;
    renderSavedList();
    log.saved = true;
    log.needs_html_pair = false;
    log.needs_overlay_update = false;
    log.cached = true;
    log.saved_id = data.saved_id;
    displayRemoteLogs();
    setSavedRailOpen(true);
    hideLoading();
    showClusterMessage(data.message || 'Added to your stream list.', 'success');
    // Saving/list insertion is complete; comment/media loading must not block Add.
    void updateScenario(savedKey).catch(function (error) { showNotification('Saved; preview error: ' + error.message, 'error'); });
  } catch (error) {
    hideLoading();
    if (actionButton) {
      actionButton.disabled = false;
      actionButton.textContent = 'Add';
    }
    showClusterMessage('Add error: ' + error.message, 'error');
  }
}

async function localUpload() {
  const htmlInput = document.getElementById('localHtmlFolderInput');
  const videoInput = document.getElementById('localVideoFilesInput');
  const outputPath = document.getElementById('localOutputPathInput').value.trim();
  const htmlFiles = Array.from(htmlInput.files || []);
  const videoFiles = Array.from(videoInput.files || []);

  if (!htmlFiles.length && !videoFiles.length) {
    showClusterMessage('Please select HTML files or videos to upload.', 'error');
    return;
  }

  const formData = new FormData();
  formData.append('output_path', outputPath);
  htmlFiles.forEach(function (file) {
    const rel = file.webkitRelativePath || file.name;
    formData.append('html_files', file, rel);
  });
  videoFiles.forEach(function (file) {
    formData.append('video_files', file, file.name);
  });

  showLoading('Uploading files to the server...');
  try {
    const resp = await fetch(apiPath('api/local/upload'), { method: 'POST', body: formData });
    const data = await resp.json();
    hideLoading();
    if (!data.success) {
      throw new Error(data.error || 'Upload failed');
    }
    closeClusterModal();
    await loadMappings();
    revealSavedLogCount();
    showNotification('Upload complete.', 'success');
  } catch (error) {
    hideLoading();
    showClusterMessage('Upload error: ' + error.message, 'error');
  }
}

function showLoading(text) {
  document.getElementById('loadingText').textContent = text || 'Loading...';
  document.getElementById('loadingOverlay').style.display = 'flex';
}

function hideLoading() {
  document.getElementById('loadingOverlay').style.display = 'none';
}

function showClusterMessage(message, type) {
  const el = document.getElementById('clusterMessage');
  el.textContent = message;
  el.className = 'cluster-message ' + type;
  el.style.display = 'block';
  window.clearTimeout(el._timer);
  el._timer = window.setTimeout(function () {
    el.style.display = 'none';
  }, 4000);
}

function showNotification(message, type) {
  let toast = document.getElementById('viewerToast');
  if (!toast) {
    toast = document.createElement('div');
    toast.id = 'viewerToast';
    document.body.appendChild(toast);
  }
  toast.className = 'viewer-toast ' + (type || 'info');
  toast.textContent = message;
  toast.classList.add('visible');
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(function () {
    toast.classList.remove('visible');
  }, 2600);
}
