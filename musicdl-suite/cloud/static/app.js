(function () {
  'use strict';

  var $ = function (id) { return document.getElementById(id); };
  var state = { sources: [], selected: {}, searchId: '', cfg: null, poll: null };

  function base() {
    return (localStorage.getItem('musicdl.base') || '').replace(/\/$/, '');
  }
  function token() {
    return localStorage.getItem('musicdl.token') || '';
  }
  function api(path) {
    return base() + path + (base() && token() ? (path.indexOf('?') >= 0 ? '&' : '?') + 'token=' + encodeURIComponent(token()) : (token() && !base() ? (path.indexOf('?') >= 0 ? '&' : '?') + 'token=' + encodeURIComponent(token()) : ''));
  }
  function headers() {
    return token() ? { 'X-API-Key': token() } : {};
  }
  function request(path, options) {
    options = options || {};
    options.headers = Object.assign({ 'Content-Type': 'application/json' }, headers(), options.headers || {});
    return fetch(api(path), options).then(function (r) {
      return r.json().then(function (data) {
        if (!r.ok) throw new Error(data.detail || r.statusText);
        return data;
      });
    });
  }
  function toast(message) {
    var el = $('toast');
    el.textContent = message;
    el.classList.remove('hidden');
    setTimeout(function () { el.classList.add('hidden'); }, 2600);
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function loadSettings() {
    $('apiBase').value = localStorage.getItem('musicdl.base') || '';
    $('apiToken').value = localStorage.getItem('musicdl.token') || '';
  }
  $('settingsBtn').onclick = function () { $('settings').classList.toggle('hidden'); };
  $('saveSettings').onclick = function () {
    localStorage.setItem('musicdl.base', $('apiBase').value.trim());
    localStorage.setItem('musicdl.token', $('apiToken').value.trim());
    $('settings').classList.add('hidden');
    toast('设置已保存');
    init();
  };

  function renderSources() {
    var box = $('sources');
    box.innerHTML = '';
    var names = state.cfg ? state.cfg.sources : [];
    names.forEach(function (name) {
      var on = state.sources.indexOf(name) >= 0;
      var b = document.createElement('button');
      b.className = 'chip' + (on ? ' on' : '');
      b.textContent = name.replace('MusicClient', '');
      b.onclick = function () {
        if (on) state.sources = state.sources.filter(function (s) { return s !== name; });
        else state.sources.push(name);
        renderSources();
      };
      box.appendChild(b);
    });
  }

  function renderResults(data) {
    state.searchId = data.search_id;
    state.selected = {};
    var box = $('results');
    var html = '';
    Object.keys(data.groups || {}).forEach(function (source) {
      var songs = data.groups[source] || [];
      if (!songs.length) return;
      html += '<div class="group"><div class="group-title">' + esc(source) + ' (' + songs.length + ')</div>';
      songs.forEach(function (song, index) {
        var title = song.title || song.song_name || song.songname || song.name || '未知标题';
        var sub = [song.singer || song.singers || song.artist || '', song.album || ''].filter(Boolean).join(' - ');
        if (Array.isArray(sub)) sub = sub.join(', ');
        html += '<label class="song"><input type="checkbox" data-source="' + esc(source) + '" data-index="' + index + '">' +
          '<span class="meta"><span class="title">' + esc(title) + '</span><br><span class="sub">' + esc(sub) + '</span></span></label>';
      });
      html += '</div>';
    });
    box.innerHTML = html || '<p class="muted">没有找到歌曲</p>';
    Array.prototype.forEach.call(box.querySelectorAll('input[type=checkbox]'), function (cb) {
      cb.onchange = function () {
        var s = cb.getAttribute('data-source'), i = parseInt(cb.getAttribute('data-index'), 10);
        if (!state.selected[s]) state.selected[s] = [];
        if (cb.checked) state.selected[s].push(i);
        else state.selected[s] = state.selected[s].filter(function (x) { return x !== i; });
        updateSelectedInfo();
      };
    });
    updateSelectedInfo();
  }
  function updateSelectedInfo() {
    var total = 0;
    Object.keys(state.selected).forEach(function (s) { total += state.selected[s].length; });
    $('selectedInfo').textContent = total ? '已选 ' + total + ' 首' : '';
    $('downloadBtn').disabled = !total || !state.searchId;
  }

  $('searchBtn').onclick = function () {
    var keyword = $('keyword').value.trim();
    if (!keyword) return toast('请输入关键词');
    $('results').innerHTML = '<p class="muted">搜索中...</p>';
    request('/api/search', {
      method: 'POST',
      body: JSON.stringify({ keyword: keyword, sources: state.sources })
    }).then(renderResults).catch(function (e) {
      $('results').innerHTML = '<p class="muted">搜索失败</p>';
      toast(e.message);
    });
  };
  $('downloadBtn').onclick = function () {
    request('/api/download', {
      method: 'POST',
      body: JSON.stringify({ search_id: state.searchId, selections: state.selected })
    }).then(function () { toast('任务已提交'); loadTasks(); }).catch(function (e) { toast(e.message); });
  };
  $('playlistBtn').onclick = function () {
    var url = $('playlistUrl').value.trim();
    if (!url) return toast('请输入歌单链接');
    request('/api/download-playlist', {
      method: 'POST',
      body: JSON.stringify({ playlist_url: url, sources: state.sources })
    }).then(function () { toast('歌单任务已提交'); loadTasks(); }).catch(function (e) { toast(e.message); });
  };

  function renderTasks(data) {
    var box = $('tasks');
    var tasks = data.tasks || [];
    if (!tasks.length) { box.innerHTML = '<p class="muted">暂无任务</p>'; return; }
    box.innerHTML = tasks.map(function (t) {
      return '<div class="task"><span>' + esc(t.message || t.status) + '</span>' +
        '<span class="status ' + esc(t.status) + '">' + esc(t.status) + '</span>' +
        '<div class="muted">' + esc(t.succeeded + '/' + t.total) + '</div></div>';
    }).join('');
  }
  function loadTasks() {
    request('/api/tasks').then(renderTasks).catch(function () {});
  }
  function renderFiles(data) {
    var box = $('files');
    var files = data.files || [];
    if (!files.length) { box.innerHTML = '<p class="muted">暂无文件</p>'; return; }
    box.innerHTML = files.map(function (f) {
      return '<div class="file"><a href="' + api('/api/files/download?path=' + encodeURIComponent(f.path)) + '">' +
        esc(f.name) + '</a> <span class="muted">' + (f.size / 1024 / 1024).toFixed(1) + ' MB</span></div>';
    }).join('');
  }
  function loadFiles() {
    request('/api/files').then(renderFiles).catch(function () {});
  }
  $('refreshTasks').onclick = loadTasks;
  $('refreshFiles').onclick = loadFiles;

  function init() {
    request('/api/config').then(function (cfg) {
      state.cfg = cfg;
      if (!state.sources.length) state.sources = cfg.sources.slice();
      renderSources();
      loadTasks();
      loadFiles();
      if (state.poll) clearInterval(state.poll);
      state.poll = setInterval(loadTasks, 4000);
    }).catch(function (e) {
      toast('连接失败: ' + e.message);
    });
  }
  loadSettings();
  init();
})();
