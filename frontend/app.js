/* Worklog Studio — Interactive Frontend Application
 * LEMER // WORKSPACE · Architectural Quartz · Zero external dependencies
 */
(function () {
  'use strict';

  const U = window.WorklogUtils;
  const BASE_PATH =
    typeof window.__WORKLOG_BASE__ === 'string'
      ? window.__WORKLOG_BASE__
      : window.location.pathname === '/worklog' ||
        window.location.pathname.startsWith('/worklog/')
      ? '/worklog'
      : '';

  const WEEKDAYS_ZH = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六'];
  const WEEKDAYS_SHORT = ['一', '二', '三', '四', '五', '六', '日'];

  const SVG = {
    doc: '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>',
    docLg: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>',
    searchLg: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>',
    calLg: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>',
    checkCircle: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>',
    edit: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>',
    trash: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>',
    lock: '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>',
    close: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>',
    spark: '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3z"/></svg>',
  };

  const SOURCE_META = {
    codex: { label: 'Codex', cls: 'src-codex' },
    antigravity: { label: '反重力', cls: 'src-antigravity' },
    manual: { label: '手动', cls: 'src-manual' },
    merged: { label: '融合', cls: 'src-merged' },
  };

  const CATEGORY_META = {
    feature: '功能',
    optimize: '优化',
    bugfix: '修复',
    ops: '运维',
    research: '调研',
    report: '报告',
    misc: '杂项',
  };

  const STATUS_META = {
    todo: { label: '未开始', shortLabel: '未开始', cls: 'st-todo', next: 'in_progress' },
    in_progress: { label: '进行中', shortLabel: '进行中', cls: 'st-in_progress', next: 'done' },
    done: { label: '已闭环', shortLabel: '已闭环', cls: 'st-done', next: 'blocked' },
    blocked: { label: '阻塞', shortLabel: '阻塞', cls: 'st-blocked', next: 'todo' },
  };

  const OPEN_STATUS_ORDER = ['blocked', 'in_progress', 'todo'];

  const OPEN_COLUMN_META = {
    blocked: {
      title: '阻塞任务',
      emptyText: '无阻塞项',
      outcomeLabel: '卡点',
    },
    in_progress: {
      title: '进行中',
      emptyText: '无进行中任务',
      outcomeLabel: '进展',
    },
    todo: {
      title: '未开始',
      emptyText: '无待办任务',
      outcomeLabel: '目标',
    },
  };

  const SYNC_MODE_LABEL = {
    microlog: '微记录',
    pre_sync: '预同步',
    daily_final: '日终归档',
    manual: '手动同步',
    backfill: '历史回填',
  };

  const PROJECT_EMOJIS = [
    '◆', '◇', '◈', '▣', '▤', '◫', '△', '▽', '○', '◎',
    '⊞', '⊠', '⌘', '❖', '✦', '✧', '01', '02', '03', '04',
  ];

  const PROJECT_COLORS = [
    '#2c5be0', '#0284c7', '#6366f1', '#7c3aed', '#c4364a', '#b4690e',
    '#0d8a5f', '#0f766e', '#0891b2', '#be185d', '#475569', '#334155',
  ];

  function getProjectGlyph(p) {
    const raw = String((p && p.icon) || '').trim();
    if (raw && /^[A-Za-z0-9◆◇◈▣▤◫△▽○◎⊞⊠⌘❖✦✧/#+\-]{1,3}$/.test(raw)) {
      return raw;
    }
    const name = String((p && (p.name || p.id)) || 'W').trim();
    const ascii = name.match(/^[A-Za-z0-9]{1,2}/);
    if (ascii) return ascii[0].toUpperCase();
    return name.slice(0, 1).toUpperCase() || '◆';
  }

  function renderProjPillHtml(p, extraStyle) {
    const style =
      'background:' + hexToRgba(p.color, 0.12) +
      ';color:' + U.escapeHtml(p.color) +
      ';border-color:' + hexToRgba(p.color, 0.26) +
      (extraStyle ? ';' + extraStyle : '');
    return (
      '<span class="proj-pill" style="' + style + '">' +
        '<span class="proj-dot" style="background:' + U.escapeHtml(p.color) + '"></span>' +
        '<span>' + U.escapeHtml(p.name) + '</span>' +
      '</span>'
    );
  }

  // =========================================================================
  // Date & Parsing Helpers
  // =========================================================================

  function pad2(n) {
    return String(n).padStart(2, '0');
  }

  function formatDateLocal(d) {
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }

  function todayStr() {
    return formatDateLocal(new Date());
  }

  function parseDateStr(str) {
    const parts = String(str || '').split('-').map(Number);
    if (parts.length !== 3 || parts.some(isNaN)) return new Date();
    return new Date(parts[0], parts[1] - 1, parts[2]);
  }

  function shiftDate(dateStr, deltaDays) {
    const d = parseDateStr(dateStr);
    d.setDate(d.getDate() + deltaDays);
    return formatDateLocal(d);
  }

  function shiftMonth(monthStr, deltaMonths) {
    const parts = String(monthStr || '').split('-').map(Number);
    const d = new Date(parts[0], (parts[1] || 1) - 1 + deltaMonths, 1);
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1);
  }

  function getMonthRange(year, monthIndex0) {
    const start = new Date(year, monthIndex0, 1);
    const end = new Date(year, monthIndex0 + 1, 0);
    return { from: formatDateLocal(start), to: formatDateLocal(end) };
  }

  function getRelativeDayLabel(dateStr) {
    const t = parseDateStr(todayStr());
    const d = parseDateStr(dateStr);
    const diff = Math.round((d - t) / 86400000);
    if (diff === 0) return '今天';
    if (diff === -1) return '昨天';
    if (diff === -2) return '前天';
    if (diff === 1) return '明天';
    if (diff < 0) return Math.abs(diff) + ' 天前';
    return diff + ' 天后';
  }

  function getWeekdayZh(dateStr) {
    return WEEKDAYS_ZH[parseDateStr(dateStr).getDay()] || '';
  }

  function computeMinutesBetween(startHHMM, endHHMM) {
    if (!startHHMM || !endHHMM) return 0;
    const sp = startHHMM.split(':').map(Number);
    const ep = endHHMM.split(':').map(Number);
    if (sp.length < 2 || ep.length < 2 || sp.some(isNaN) || ep.some(isNaN)) return 0;
    return ep[0] * 60 + ep[1] - (sp[0] * 60 + sp[1]);
  }

  function parseJsonArray(val) {
    if (Array.isArray(val)) return val;
    if (typeof val === 'string' && val.trim()) {
      try {
        const parsed = JSON.parse(val);
        if (Array.isArray(parsed)) return parsed;
      } catch (_) {}
    }
    return [];
  }

  function parseJsonObject(val) {
    if (val && typeof val === 'object' && !Array.isArray(val)) return val;
    if (typeof val === 'string' && val.trim()) {
      try {
        const parsed = JSON.parse(val);
        if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) return parsed;
      } catch (_) {}
    }
    return {};
  }

  function hexToRgba(hex, alpha) {
    const clean = String(hex || '#6366f1').replace('#', '');
    if (clean.length !== 6) return 'rgba(99, 102, 241, ' + alpha + ')';
    const r = parseInt(clean.slice(0, 2), 16);
    const g = parseInt(clean.slice(2, 4), 16);
    const b = parseInt(clean.slice(4, 6), 16);
    if ([r, g, b].some(isNaN)) return 'rgba(99, 102, 241, ' + alpha + ')';
    return 'rgba(' + r + ', ' + g + ', ' + b + ', ' + alpha + ')';
  }

  function formatTimestampShort(iso) {
    if (!iso) return '—';
    const str = String(iso).replace('T', ' ').replace(/\.\d+/, '').replace(/Z$/, '');
    return str.slice(0, 16);
  }

  function debounce(fn, wait) {
    let timer = null;
    return function () {
      const ctx = this;
      const args = arguments;
      clearTimeout(timer);
      timer = setTimeout(function () {
        fn.apply(ctx, args);
      }, wait);
    };
  }

  // =========================================================================
  // API Client
  // =========================================================================

  async function apiFetch(path, options) {
    const opts = Object.assign({ headers: {} }, options || {});
    if (opts.body && typeof opts.body === 'object' && !(opts.body instanceof FormData)) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(opts.body);
    }
    const resp = await fetch(BASE_PATH + path, opts);
    const contentType = resp.headers.get('content-type') || '';
    let data = null;
    if (contentType.includes('application/json')) {
      data = await resp.json().catch(function () { return null; });
    } else {
      data = await resp.text();
    }
    if (!resp.ok) {
      const msg =
        (data && typeof data === 'object' && (data.error || data.message || data.detail)) ||
        (typeof data === 'string' && data.slice(0, 140)) ||
        '请求失败 (' + resp.status + ')';
      const err = new Error(msg);
      err.status = resp.status;
      throw err;
    }
    return data;
  }

  // =========================================================================
  // Application State
  // =========================================================================

  const initToday = todayStr();
  const initNow = new Date();
  const initMonthRange = getMonthRange(initNow.getFullYear(), initNow.getMonth());
  let savedOpenLayout = 'kanban';
  try {
    if (localStorage.getItem('worklog-studio-open-layout') === 'list') {
      savedOpenLayout = 'list';
    }
  } catch (_) {}

  const state = {
    activeView: 'open',
    projects: [],
    // Open Tasks Hub (View 0)
    openTasksData: null,
    openTasksLoading: false,
    openReconciling: false,
    openAutoClosedExpanded: true,
    openFilters: {
      project_id: '',
      status: '',
      source: '',
      q: '',
      layout: savedOpenLayout,
    },
    taskDrawerTimeTouched: false,
    selectedDate: initToday,
    calendarMonth: initToday.slice(0, 7),
    calendarData: null,
    dayData: null,
    dayLoading: false,
    dayFilters: {
      project: '',
      source: '',
      status: '',
      viewMode: 'timeline',
    },
    highlightTaskId: null,
    // Projects view
    selectedProjectId: null,
    projectSubTab: 'timeline',
    projectFilterStatus: '',
    projectFilterQ: '',
    projectTasks: [],
    projectReports: [],
    projectDetailLoading: false,
    // Reports vault
    reportsList: [],
    reportsLoading: false,
    reportsFilters: { project_id: '', from: '', to: '', q: '' },
    selectedReportId: null,
    selectedReportFull: null,
    reportViewMode: 'preview',
    reportDraft: '',
    reportDirty: false,
    // Report slide-over drawer
    drawerReport: {
      report: null,
      mode: 'preview',
      draft: '',
      dirty: false,
    },
    // Rollup & AI studio
    rollup: {
      rangeKey: 'this_month',
      from: initMonthRange.from,
      to: initMonthRange.to,
      project_id: '',
      include_reports: true,
      format: 'ai_md',
      previewMode: 'raw',
      exportEnvelope: null,
      exportLoading: false,
      aiStyle: 'executive',
      aiResult: null,
      aiViewMode: 'rendered',
      aiLoading: false,
    },
    // Day quick export modal
    dayExport: {
      date: initToday,
      format: 'human_md',
      envelope: null,
    },
    // Sync & ops
    syncStatus: null,
    // Confirm dialog callback
    confirmCallback: null,
  };

  function getProject(id) {
    const found = state.projects.find(function (p) { return p.id === id; });
    if (found) return found;
    return {
      id: id || 'misc',
      name: id || '杂项',
      color: '#64748b',
      icon: '◆',
      description: '',
      match_keywords: [],
    };
  }

  function resolveTaskProject(task) {
    if (!task) return getProject('misc');
    const found = state.projects.find(function (p) { return p.id === task.project_id; });
    if (found) return found;
    return {
      id: task.project_id || 'misc',
      name: task.project_name || task.project_id || '杂项',
      color: task.project_color || '#64748b',
      icon: task.project_icon || '◆',
      description: '',
      match_keywords: [],
    };
  }

  function findTaskById(taskId) {
    if (!taskId) return null;
    if (state.openTasksData) {
      if (Array.isArray(state.openTasksData.tasks)) {
        const hit = state.openTasksData.tasks.find(function (t) { return t.id === taskId; });
        if (hit) return hit;
      }
      const groups = state.openTasksData.groups || {};
      for (let i = 0; i < OPEN_STATUS_ORDER.length; i++) {
        const list = groups[OPEN_STATUS_ORDER[i]];
        if (Array.isArray(list)) {
          const hit = list.find(function (t) { return t.id === taskId; });
          if (hit) return hit;
        }
      }
    }
    if (state.dayData && Array.isArray(state.dayData.tasks)) {
      const hit = state.dayData.tasks.find(function (t) { return t.id === taskId; });
      if (hit) return hit;
    }
    if (Array.isArray(state.projectTasks)) {
      const hit = state.projectTasks.find(function (t) { return t.id === taskId; });
      if (hit) return hit;
    }
    return null;
  }

  function getLatestWorkdayDate() {
    const sum = state.openTasksData && state.openTasksData.summary;
    if (sum) {
      if (sum.today_stats && sum.today_stats.date) return sum.today_stats.date;
      if (sum.latest_day) return sum.latest_day;
    }
    return todayStr();
  }

  function hasScheduledTime(task) {
    if (!task) return false;
    return Boolean((task.start_time || '').trim() || (task.end_time || '').trim());
  }

  function getDefaultTimeRange() {
    const now = new Date();
    const endMins = now.getHours() * 60 + now.getMinutes();
    const roundedEnd = Math.min(23 * 60 + 59, Math.ceil(endMins / 15) * 15);
    const startMins = Math.max(0, roundedEnd - 60);
    return {
      start: pad2(Math.floor(startMins / 60)) + ':' + pad2(startMins % 60),
      end: pad2(Math.floor(roundedEnd / 60)) + ':' + pad2(roundedEnd % 60),
    };
  }

  // =========================================================================
  // Toast Notifications
  // =========================================================================

  function showToast(message, type, opts) {
    const stack = document.getElementById('toast-stack');
    if (!stack) return;
    const cfg = opts || {};
    const el = document.createElement('div');
    const kind = type || 'info';
    const icon = kind === 'success' ? '✓' : kind === 'error' ? '×' : '◆';
    el.className = 'toast is-' + kind;
    el.innerHTML = '<span class="toast-mark">' + icon + '</span><span style="flex:1">' + U.escapeHtml(message) + '</span>';

    let dismissed = false;
    function dismiss() {
      if (dismissed) return;
      dismissed = true;
      el.style.opacity = '0';
      el.style.transform = 'translateY(8px)';
      el.style.transition = 'all 0.2s ease';
      setTimeout(function () {
        if (el.parentNode) el.parentNode.removeChild(el);
      }, 220);
    }

    if (cfg.actionLabel && typeof cfg.onAction === 'function') {
      const actionBtn = document.createElement('button');
      actionBtn.type = 'button';
      actionBtn.className = 'toast-action-btn';
      actionBtn.textContent = cfg.actionLabel;
      actionBtn.addEventListener('click', function () {
        dismiss();
        cfg.onAction();
      });
      el.appendChild(actionBtn);
    }

    stack.appendChild(el);
    const ttl = cfg.duration || (cfg.actionLabel ? 5500 : 3200);
    setTimeout(dismiss, ttl);
  }

  // =========================================================================
  // Theme & Static Mode Management (Unified LEMER // WORKSPACE Keys)
  // =========================================================================

  function readStoredTheme() {
    try {
      const raw =
        localStorage.getItem('lemer_theme') ||
        localStorage.getItem('portal_theme') ||
        localStorage.getItem('lemer-theme') ||
        localStorage.getItem('worklog_theme') ||
        'light';
      return raw === 'dark' ? 'dark' : 'light';
    } catch (_) {
      return 'light';
    }
  }

  function applyTheme(theme) {
    const normalized = theme === 'dark' ? 'dark' : 'light';
    document.documentElement.setAttribute('data-theme', normalized);
    syncThemeButtonMeta(normalized);
  }

  function syncThemeButtonMeta(theme) {
    const btn = document.getElementById('btn-theme-toggle');
    if (!btn) return;
    const cur = theme || document.documentElement.getAttribute('data-theme') || 'light';
    btn.title = cur === 'dark' ? '当前：虹彩黑 · 点击切换霜雾白 (T)' : '当前：霜雾白 · 点击切换虹彩黑 (T)';
    btn.setAttribute('aria-label', btn.title);
  }

  function syncStaticMode() {
    try {
      const isStatic = localStorage.getItem('lemer_static_mode') === '1';
      document.documentElement.classList.toggle('is-static', isStatic);
    } catch (_) {}
  }

  function toggleTheme() {
    const cur = document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
    const next = cur === 'dark' ? 'light' : 'dark';
    applyTheme(next);
    try {
      localStorage.setItem('lemer_theme', next);
      localStorage.setItem('portal_theme', next);
      localStorage.setItem('lemer-theme', next);
      localStorage.setItem('worklog_theme', next);
    } catch (_) {}
    showToast('已切换为' + (next === 'dark' ? '虹彩黑' : '霜雾白') + '主题', 'info');
  }

  // =========================================================================
  // Navigation & View Switching
  // =========================================================================

  function resolveHashView() {
    const raw = (window.location.hash || '').replace(/^#\/?/, '').trim().toLowerCase();
    if (!raw) return 'open';
    if (raw === 'daily') return 'timeline';
    if (raw === 'open-tasks') return 'open';
    if (['open', 'timeline', 'projects', 'reports', 'rollup'].includes(raw)) {
      return raw;
    }
    return 'open';
  }

  function switchView(viewName, opts) {
    const valid = ['open', 'timeline', 'projects', 'reports', 'rollup'];
    if (!valid.includes(viewName)) return;
    const cfg = opts || {};
    state.activeView = viewName;

    if (!cfg.skipHash && window.history && typeof window.history.replaceState === 'function') {
      try {
        window.history.replaceState(null, '', '#' + viewName);
      } catch (_) {}
    }

    document.querySelectorAll('.nav-tab').forEach(function (btn) {
      const active = btn.getAttribute('data-view') === viewName;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });

    document.querySelectorAll('.view-section').forEach(function (sec) {
      sec.classList.toggle('is-active', sec.id === 'view-' + viewName);
    });

    if (viewName === 'open') {
      loadOpenTasks(false);
    } else if (viewName === 'timeline') {
      loadCalendar(state.selectedDate.slice(0, 7));
      loadDay(state.selectedDate);
    } else if (viewName === 'projects') {
      loadProjects().then(function () {
        if (!state.selectedProjectId && state.projects.length) {
          state.selectedProjectId = state.projects[0].id;
        }
        renderProjectsGrid();
        if (state.selectedProjectId) loadProjectDetail(state.selectedProjectId);
      });
    } else if (viewName === 'reports') {
      loadReportsList();
    } else if (viewName === 'rollup') {
      loadRollupExport();
    }
  }

  // =========================================================================
  // Core Data Loaders & Cross-View Sync
  // =========================================================================

  async function refreshAfterTaskMutation(affectedDate) {
    const targetDate = affectedDate || state.selectedDate || todayStr();
    const jobs = [loadOpenTasks(true), loadProjects()];
    if (state.activeView === 'timeline') {
      jobs.push(loadCalendar(targetDate.slice(0, 7)));
      jobs.push(loadDay(state.selectedDate));
    } else if (state.activeView === 'projects' && state.selectedProjectId) {
      jobs.push(loadProjectDetail(state.selectedProjectId));
    }
    await Promise.all(jobs);
    if (state.activeView === 'projects') {
      renderProjectsGrid();
    }
  }

  async function loadOpenTasks(silent) {
    if (!silent && !state.openTasksData) {
      state.openTasksLoading = true;
      renderOpenTasksSkeleton();
    }
    try {
      const res = await apiFetch('/api/open-tasks');
      state.openTasksData = res || { summary: {}, groups: {}, tasks: [] };
      state.openTasksLoading = false;
      updateOpenNavBadge();
      if (state.activeView === 'open') {
        renderOpenTasksView();
      }
    } catch (err) {
      state.openTasksLoading = false;
      if (!silent) {
        const container = document.getElementById('open-board-container');
        if (container) {
          container.innerHTML =
            '<div class="empty-state compact">' +
              '<div class="empty-title">加载待完成任务失败</div>' +
              '<div class="empty-desc">' + U.escapeHtml(err.message) + '</div>' +
              '<div class="empty-actions"><button type="button" class="btn btn-secondary btn-sm" id="btn-open-retry">重新加载</button></div>' +
            '</div>';
        }
        showToast('加载待完成任务失败: ' + err.message, 'error');
      }
    }
  }

  function updateOpenNavBadge() {
    const badge = document.getElementById('badge-open-count');
    if (!badge) return;
    const sum = (state.openTasksData && state.openTasksData.summary) || {};
    const total = Number(sum.total_open || 0);
    const blocked = Number(sum.blocked_count || 0);
    const inProg = Number(sum.in_progress_count || 0);
    const todo = Number(sum.todo_count || 0);

    badge.classList.remove('is-blocked', 'is-in_progress', 'is-todo', 'is-clear');
    if (blocked > 0) {
      badge.classList.add('is-blocked');
      badge.textContent = String(total);
      badge.title = total + ' 项待完成（含 ' + blocked + ' 项阻塞）';
    } else if (inProg > 0) {
      badge.classList.add('is-in_progress');
      badge.textContent = String(total);
      badge.title = total + ' 项待完成（含 ' + inProg + ' 项未完成）';
    } else if (todo > 0) {
      badge.classList.add('is-todo');
      badge.textContent = String(total);
      badge.title = total + ' 项未开始待办';
    } else {
      badge.classList.add('is-clear');
      badge.textContent = '✓';
      badge.title = '当前无待完成任务';
    }
  }

  async function loadProjects() {
    try {
      const res = await apiFetch('/api/projects');
      state.projects = (res && res.projects) || [];
      updateProjectSelects();
      const projBadge = document.getElementById('badge-projects-count');
      if (projBadge) projBadge.textContent = String(state.projects.length);
      const totalReports = state.projects.reduce(function (acc, p) {
        return acc + Number((p.stats && p.stats.total_reports) || 0);
      }, 0);
      const repBadge = document.getElementById('badge-reports-count');
      if (repBadge) repBadge.textContent = String(totalReports);
    } catch (err) {
      showToast('加载项目列表失败: ' + err.message, 'error');
    }
  }

  function updateProjectSelects() {
    const selects = [
      { id: 'tf-project', withAll: false },
      { id: 'mr-project', withAll: false },
      { id: 'reports-filter-project', withAll: true },
      { id: 'rollup-project', withAll: true },
    ];
    selects.forEach(function (cfg) {
      const el = document.getElementById(cfg.id);
      if (!el) return;
      const prev = el.value;
      let html = cfg.withAll ? '<option value="">全部项目</option>' : '';
      state.projects.forEach(function (p) {
        html +=
          '<option value="' +
          U.escapeHtml(p.id) +
          '">' +
          U.escapeHtml(p.name) +
          '</option>';
      });
      el.innerHTML = html;
      if (prev && Array.from(el.options).some(function (o) { return o.value === prev; })) {
        el.value = prev;
      } else if (!cfg.withAll && state.projects.length) {
        el.value = state.projects[0].id;
      }
    });
  }

  async function loadCalendar(monthStr) {
    state.calendarMonth = monthStr;
    try {
      const res = await apiFetch('/api/calendar?month=' + encodeURIComponent(monthStr));
      state.calendarData = res;
      renderCalendarSidebar();
    } catch (err) {
      showToast('加载月历失败: ' + err.message, 'error');
    }
  }

  async function loadDay(dateStr) {
    state.selectedDate = dateStr;
    const mobileInd = document.getElementById('mobile-date-indicator');
    if (mobileInd) mobileInd.textContent = dateStr + ' · ' + getWeekdayZh(dateStr);

    if (dateStr.slice(0, 7) !== state.calendarMonth) {
      loadCalendar(dateStr.slice(0, 7));
    } else if (state.calendarData) {
      renderCalendarSidebar();
    }

    state.dayLoading = true;
    renderDaySkeleton();
    try {
      const res = await apiFetch('/api/days/' + encodeURIComponent(dateStr));
      state.dayData = res;
      state.dayLoading = false;
      renderDailyView();
      if (state.highlightTaskId) {
        const target = document.querySelector(
          '[data-task-card-id="' + CSS.escape(state.highlightTaskId) + '"]'
        );
        if (target) {
          target.classList.add('is-highlighted');
          target.scrollIntoView({ behavior: 'smooth', block: 'center' });
          setTimeout(function () {
            target.classList.remove('is-highlighted');
          }, 2600);
        }
        state.highlightTaskId = null;
      }
    } catch (err) {
      state.dayLoading = false;
      showToast('加载日报失败: ' + err.message, 'error');
    }
  }

  async function loadSyncStatus(silent) {
    try {
      const res = await apiFetch('/api/sync-status');
      state.syncStatus = res;
      updateOpsHeaderPill();
      if (!silent) renderOpsModalBody();
    } catch (err) {
      const dot = document.getElementById('ops-status-dot');
      if (dot) dot.className = 'status-dot is-warn';
      if (!silent) {
        const body = document.getElementById('ops-modal-body');
        if (body) {
          body.innerHTML =
            '<div class="empty-state compact"><div class="empty-title">无法获取同步状态</div><div class="empty-desc">' +
            U.escapeHtml(err.message) +
            '</div></div>';
        }
      }
    }
  }

  function updateOpsHeaderPill() {
    const dot = document.getElementById('ops-status-dot');
    const pill = document.getElementById('btn-ops-modal');
    if (!dot || !pill || !state.syncStatus) return;
    const runs = state.syncStatus.runs || [];
    const latest = runs[0];
    if (!latest) {
      dot.className = 'status-dot';
      pill.title = '尚无同步推送记录，点击查看存储状态';
      return;
    }
    const ok = latest.status === 'ok';
    dot.className = 'status-dot' + (ok ? '' : ' is-error');
    pill.title =
      '最近同步: ' +
      formatTimestampShort(latest.run_at) +
      ' (' +
      (SYNC_MODE_LABEL[latest.mode] || latest.mode) +
      ') · 状态: ' +
      latest.status;
  }

  // =========================================================================
  // VIEW 0 RENDERING: Open Tasks Command Hub
  // =========================================================================

  function renderOpenTasksSkeleton() {
    const kpi = document.getElementById('open-kpi-strip');
    if (kpi && !kpi.innerHTML.trim()) {
      kpi.innerHTML =
        '<div class="skeleton-block" style="height:92px"></div>' +
        '<div class="skeleton-block" style="height:92px"></div>' +
        '<div class="skeleton-block" style="height:92px"></div>' +
        '<div class="skeleton-block" style="height:92px"></div>';
    }
    const board = document.getElementById('open-board-container');
    if (board) {
      board.innerHTML =
        '<div class="open-kanban-grid">' +
          '<div class="skeleton-block" style="height:220px"></div>' +
          '<div class="skeleton-block" style="height:220px"></div>' +
          '<div class="skeleton-block" style="height:220px"></div>' +
        '</div>';
    }
  }

  function getNormalizedOpenGroups(data) {
    const rawGroups = (data && data.groups) || {};
    const allTasks = (data && Array.isArray(data.tasks) && data.tasks) || [];
    const groups = {
      blocked: Array.isArray(rawGroups.blocked) ? rawGroups.blocked.slice() : [],
      in_progress: Array.isArray(rawGroups.in_progress) ? rawGroups.in_progress.slice() : [],
      todo: Array.isArray(rawGroups.todo) ? rawGroups.todo.slice() : [],
    };
    if (!groups.blocked.length && !groups.in_progress.length && !groups.todo.length && allTasks.length) {
      allTasks.forEach(function (t) {
        if (groups[t.status]) groups[t.status].push(t);
      });
    }
    return groups;
  }

  function computeTaskAgeDays(task) {
    if (typeof task.age_days === 'number' && !isNaN(task.age_days)) {
      return Math.max(0, Math.floor(task.age_days));
    }
    if (!task.date) return 0;
    const t = parseDateStr(todayStr());
    const d = parseDateStr(task.date);
    return Math.max(0, Math.round((t - d) / 86400000));
  }

  function filterOpenTaskList(list) {
    const f = state.openFilters;
    const q = (f.q || '').trim().toLowerCase();
    return list.filter(function (t) {
      if (f.project_id && t.project_id !== f.project_id) return false;
      if (f.status && t.status !== f.status) return false;
      if (f.source && t.source !== f.source) return false;
      if (q) {
        const p = resolveTaskProject(t);
        const tags = parseJsonArray(t.tags).join(' ');
        const hay = (
          (t.title || '') + ' ' +
          (t.summary || '') + ' ' +
          (t.outcome || '') + ' ' +
          (p.name || '') + ' ' +
          tags
        ).toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function renderOpenTasksView() {
    const data = state.openTasksData || { summary: {}, groups: {}, tasks: [] };
    const summary = data.summary || {};
    const groups = getNormalizedOpenGroups(data);

    const totalOpen =
      summary.total_open !== undefined
        ? Number(summary.total_open)
        : groups.blocked.length + groups.in_progress.length + groups.todo.length;
    const blockedCount =
      summary.blocked_count !== undefined ? Number(summary.blocked_count) : groups.blocked.length;
    const inProgressCount =
      summary.in_progress_count !== undefined ? Number(summary.in_progress_count) : groups.in_progress.length;
    const todoCount =
      summary.todo_count !== undefined ? Number(summary.todo_count) : groups.todo.length;

    // Hero accent mood & live dot
    const hero = document.getElementById('open-hero-card');
    const dot = document.getElementById('open-live-dot');
    const syncHint = document.getElementById('open-sync-hint');
    const gotoTodayBtn = document.getElementById('btn-open-goto-today');

    if (hero) {
      hero.classList.remove('has-blocked', 'has-progress', 'is-clear');
      if (blockedCount > 0) hero.classList.add('has-blocked');
      else if (inProgressCount > 0) hero.classList.add('has-progress');
      else if (totalOpen === 0) hero.classList.add('is-clear');
    }
    if (dot) {
      dot.className =
        'open-live-dot' +
        (blockedCount > 0
          ? ' is-blocked'
          : inProgressCount > 0
          ? ' is-in_progress'
          : todoCount > 0
          ? ' is-todo'
          : '');
    }
    if (syncHint) {
      syncHint.textContent =
        totalOpen > 0
          ? '共 ' + totalOpen + ' 项待闭环 · 最新记录 ' + (summary.latest_day || todayStr())
          : '全部已清零 · 最新记录 ' + (summary.latest_day || todayStr());
    }
    if (gotoTodayBtn) {
      const targetDay = getLatestWorkdayDate();
      const label = targetDay === todayStr() ? '进入今日日报 →' : '进入 ' + targetDay.slice(5) + ' 日报 →';
      gotoTodayBtn.innerHTML = '<span>' + U.escapeHtml(label) + '</span>';
    }

    renderOpenKpiStrip({
      blockedCount: blockedCount,
      inProgressCount: inProgressCount,
      todoCount: todoCount,
      todayStats: summary.today_stats || null,
      latestDay: summary.latest_day || todayStr(),
    });
    renderOpenToolbar(summary, groups, {
      totalOpen: totalOpen,
      blockedCount: blockedCount,
      inProgressCount: inProgressCount,
      todoCount: todoCount,
    });
    renderOpenBoard(groups, totalOpen);
    renderAutoClosedPanel(summary);
  }

  function renderOpenKpiStrip(info) {
    const el = document.getElementById('open-kpi-strip');
    if (!el) return;
    const activeStatus = state.openFilters.status;
    const ts = info.todayStats || {};
    const tsDate = ts.date || info.latestDay || todayStr();
    const tsTotal = Number(ts.total || 0);
    const tsDone = Number(ts.done || 0);
    const tsMins = Number(ts.total_minutes || 0);
    const tsPct = tsTotal > 0 ? Math.round((tsDone / tsTotal) * 100) : 0;

    el.innerHTML =
      '<button type="button" class="open-kpi-card kpi-blocked' + (activeStatus === 'blocked' ? ' is-active' : '') + '" data-kpi-status="blocked">' +
        '<div class="open-kpi-head">' +
          '<span class="open-kpi-label"><span class="open-kpi-dot dot-blocked"></span>阻塞任务</span>' +
          '<span class="open-kpi-filter-tag">' + (activeStatus === 'blocked' ? '已筛选 ×' : '01') + '</span>' +
        '</div>' +
        '<div class="open-kpi-val-row">' +
          '<span class="open-kpi-val' + (info.blockedCount > 0 ? ' is-nonzero' : '') + '">' + info.blockedCount + '</span>' +
          '<span class="open-kpi-unit">' + (info.blockedCount > 0 ? '待解除' : '正常') + '</span>' +
        '</div>' +
      '</button>' +

      '<button type="button" class="open-kpi-card kpi-in_progress' + (activeStatus === 'in_progress' ? ' is-active' : '') + '" data-kpi-status="in_progress">' +
        '<div class="open-kpi-head">' +
          '<span class="open-kpi-label"><span class="open-kpi-dot dot-in_progress"></span>进行中</span>' +
          '<span class="open-kpi-filter-tag">' + (activeStatus === 'in_progress' ? '已筛选 ×' : '02') + '</span>' +
        '</div>' +
        '<div class="open-kpi-val-row">' +
          '<span class="open-kpi-val' + (info.inProgressCount > 0 ? ' is-nonzero' : '') + '">' + info.inProgressCount + '</span>' +
          '<span class="open-kpi-unit">' + (info.inProgressCount > 0 ? '推进中' : '已清零') + '</span>' +
        '</div>' +
      '</button>' +

      '<button type="button" class="open-kpi-card kpi-todo' + (activeStatus === 'todo' ? ' is-active' : '') + '" data-kpi-status="todo">' +
        '<div class="open-kpi-head">' +
          '<span class="open-kpi-label"><span class="open-kpi-dot dot-todo"></span>未开始</span>' +
          '<span class="open-kpi-filter-tag">' + (activeStatus === 'todo' ? '已筛选 ×' : '03') + '</span>' +
        '</div>' +
        '<div class="open-kpi-val-row">' +
          '<span class="open-kpi-val' + (info.todoCount > 0 ? ' is-nonzero' : '') + '">' + info.todoCount + '</span>' +
          '<span class="open-kpi-unit">待启动</span>' +
        '</div>' +
      '</button>' +

      '<button type="button" class="open-kpi-card kpi-today" data-kpi-goto-day="' + U.escapeHtml(tsDate) + '">' +
        '<div class="open-kpi-head">' +
          '<span class="open-kpi-label"><span class="open-kpi-dot dot-today"></span>' + U.escapeHtml(tsDate) + ' · ' + U.escapeHtml(getRelativeDayLabel(tsDate)) + '</span>' +
          '<span class="open-kpi-filter-tag">日报 →</span>' +
        '</div>' +
        '<div class="open-kpi-today-metrics">' + tsDone + ' / ' + tsTotal + ' 已闭环 · ' + U.formatHoursCompact(tsMins) + '</div>' +
        '<div class="open-kpi-progress"><div class="open-kpi-progress-fill" style="width:' + tsPct + '%"></div></div>' +
      '</button>';
  }

  function renderOpenToolbar(summary, groups, counts) {
    const el = document.getElementById('open-toolbar');
    if (!el) return;
    const f = state.openFilters;

    const byProjectRaw = (summary && summary.by_project) || {};
    const projCounts = {};
    Object.keys(byProjectRaw).forEach(function (pid) {
      const val = byProjectRaw[pid];
      const n = typeof val === 'object' && val !== null ? Number(val.count || val.tasks || 0) : Number(val || 0);
      if (n > 0) projCounts[pid] = n;
    });
    if (!Object.keys(projCounts).length) {
      OPEN_STATUS_ORDER.forEach(function (st) {
        (groups[st] || []).forEach(function (t) {
          projCounts[t.project_id] = (projCounts[t.project_id] || 0) + 1;
        });
      });
    }

    const sortedProjIds = Object.keys(projCounts).sort(function (a, b) {
      return projCounts[b] - projCounts[a];
    });

    let projChipsHtml =
      '<button type="button" class="chip-btn' + (f.project_id === '' ? ' is-active' : '') + '" data-open-filter-project="">' +
        '<span>全部项目</span><span class="chip-count">' + counts.totalOpen + '</span>' +
      '</button>';

    sortedProjIds.forEach(function (pid) {
      const p = getProject(pid);
      projChipsHtml +=
        '<button type="button" class="chip-btn' + (f.project_id === pid ? ' is-active' : '') + '" data-open-filter-project="' + U.escapeHtml(pid) + '">' +
          '<span class="chip-dot" style="background:' + U.escapeHtml(p.color) + '"></span>' +
          '<span>' + U.escapeHtml(p.name) + '</span>' +
          '<span class="chip-count">' + projCounts[pid] + '</span>' +
        '</button>';
    });

    const hasAnyFilter = Boolean(f.project_id || f.status || f.source || (f.q || '').trim());

    el.innerHTML =
      '<div class="open-toolbar-row">' +
        '<div class="open-toolbar-group">' + projChipsHtml + '</div>' +
        '<div class="segmented-control segmented-sm" id="open-layout-toggle">' +
          '<button type="button" class="seg-btn' + (f.layout === 'kanban' ? ' is-active' : '') + '" data-open-layout="kanban">三列看板</button>' +
          '<button type="button" class="seg-btn' + (f.layout === 'list' ? ' is-active' : '') + '" data-open-layout="list">列表视图</button>' +
        '</div>' +
      '</div>' +
      '<div class="open-toolbar-row">' +
        '<div class="open-toolbar-group">' +
          '<button type="button" class="chip-btn open-status-filter-chip' + (f.status === '' ? ' is-active' : '') + '" data-open-filter-status="">' +
            '<span>全部状态</span><span class="chip-count">' + counts.totalOpen + '</span>' +
          '</button>' +
          '<button type="button" class="chip-btn open-status-filter-chip is-blocked' + (f.status === 'blocked' ? ' is-active' : '') + '" data-open-filter-status="blocked">' +
            '<span class="chip-dot" style="background:var(--rose)"></span><span>阻塞</span><span class="chip-count">' + counts.blockedCount + '</span>' +
          '</button>' +
          '<button type="button" class="chip-btn open-status-filter-chip is-in_progress' + (f.status === 'in_progress' ? ' is-active' : '') + '" data-open-filter-status="in_progress">' +
            '<span class="chip-dot" style="background:var(--amber)"></span><span>未完成</span><span class="chip-count">' + counts.inProgressCount + '</span>' +
          '</button>' +
          '<button type="button" class="chip-btn open-status-filter-chip is-todo' + (f.status === 'todo' ? ' is-active' : '') + '" data-open-filter-status="todo">' +
            '<span class="chip-dot" style="background:var(--accent)"></span><span>未开始</span><span class="chip-count">' + counts.todoCount + '</span>' +
          '</button>' +
        '</div>' +
        '<div class="open-toolbar-group">' +
          '<select id="open-filter-source" class="form-select form-select-sm" aria-label="按来源筛选">' +
            '<option value=""' + (f.source === '' ? ' selected' : '') + '>全部来源</option>' +
            '<option value="codex"' + (f.source === 'codex' ? ' selected' : '') + '>Codex</option>' +
            '<option value="antigravity"' + (f.source === 'antigravity' ? ' selected' : '') + '>反重力</option>' +
            '<option value="manual"' + (f.source === 'manual' ? ' selected' : '') + '>手动</option>' +
            '<option value="merged"' + (f.source === 'merged' ? ' selected' : '') + '>融合</option>' +
          '</select>' +
          '<div class="inline-search-box">' +
            '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>' +
            '<input type="text" id="open-filter-q" class="form-input form-input-sm" placeholder="筛选标题或卡点..." value="' + U.escapeHtml(f.q) + '" />' +
          '</div>' +
          '<button type="button" id="btn-open-reset-filters" class="btn btn-ghost btn-xs"' + (hasAnyFilter ? '' : ' hidden') + '>重置筛选</button>' +
        '</div>' +
      '</div>';
  }

  function renderOpenTaskCardHtml(task) {
    const p = resolveTaskProject(task);
    const src = SOURCE_META[task.source] || { label: task.source || '手动', cls: 'src-manual' };
    const statusKey = OPEN_COLUMN_META[task.status] ? task.status : 'in_progress';
    const colMeta = OPEN_COLUMN_META[statusKey];
    const ageDays = computeTaskAgeDays(task);

    let ageText = '今日';
    let ageCls = 'age-today';
    if (ageDays >= 7) {
      ageText = '挂起 ' + ageDays + 'd';
      ageCls = 'age-critical';
    } else if (ageDays >= 3) {
      ageText = '挂起 ' + ageDays + 'd';
      ageCls = 'age-stale';
    } else if (ageDays >= 1) {
      ageText = ageDays + 'd';
      ageCls = 'age-recent';
    }

    const summaryText = (task.summary || '').trim();
    const summaryHtml = summaryText
      ? '<div class="open-card-summary md-prose md-compact' + (summaryText.length > 150 ? ' is-clamped' : '') + '">' +
          U.renderMarkdown(summaryText) +
        '</div>'
      : '';

    const outcomeText = (task.outcome || '').trim();
    const outcomeHtml = outcomeText
      ? '<div class="open-outcome-callout is-' + statusKey + '">' +
          '<span class="open-outcome-tag">' + U.escapeHtml(colMeta.outcomeLabel) + '</span>' +
          '<span>' + U.escapeHtml(outcomeText) + '</span>' +
        '</div>'
      : '';

    const reports = Array.isArray(task.reports) ? task.reports : [];
    const reportsHtml = reports.length
      ? '<div class="task-embedded-reports">' +
          reports
            .map(function (r) {
              const fmt = (r.format || 'markdown').toLowerCase();
              const fmtShort = fmt === 'html' ? 'HTML' : fmt === 'text' ? 'TXT' : 'MD';
              return (
                '<button type="button" class="report-chip" data-open-report-drawer="' + U.escapeHtml(r.id) + '">' +
                  SVG.doc +
                  '<span>' + U.escapeHtml(r.title) + '</span>' +
                  '<span class="fmt-pill">' + fmtShort + '</span>' +
                '</button>'
              );
            })
            .join('') +
        '</div>'
      : '';

    const tags = parseJsonArray(task.tags).filter(Boolean);
    const tagsHtml = tags.length
      ? '<div class="task-tags">' +
          tags.slice(0, 5).map(function (tg) { return '<span class="tag-pill">#' + U.escapeHtml(tg) + '</span>'; }).join('') +
        '</div>'
      : '';

    return (
      '<article class="open-task-card" data-open-task-id="' + U.escapeHtml(task.id) + '" style="--proj-color:' + U.escapeHtml(p.color) + '">' +
        '<div class="open-card-meta">' +
          '<div class="open-card-meta-left">' +
            renderProjPillHtml(p) +
            '<span class="source-badge ' + src.cls + '">' + U.escapeHtml(src.label) + '</span>' +
          '</div>' +
          '<div class="open-card-meta-right">' +
            '<button type="button" class="open-date-link" data-jump-date-task="' + U.escapeHtml(task.date) + '|' + U.escapeHtml(task.id) + '" title="跳转至该日日报时间轴">' +
              U.escapeHtml(task.date) + ' ↗' +
            '</button>' +
            '<span class="age-pill ' + ageCls + '">' + U.escapeHtml(ageText) + '</span>' +
          '</div>' +
        '</div>' +
        '<h3 class="open-card-title">' + U.escapeHtml(task.title) + '</h3>' +
        summaryHtml +
        outcomeHtml +
        reportsHtml +
        tagsHtml +
        '<div class="open-card-footer">' +
          '<div class="open-card-primary-row">' +
            '<button type="button" class="btn-complete-task" data-open-complete="' + U.escapeHtml(task.id) + '">' +
              '<span>✓ 标为已闭环</span>' +
            '</button>' +
            '<div class="open-card-ops">' +
              '<button type="button" class="btn btn-ghost btn-xs" data-edit-task="' + U.escapeHtml(task.id) + '">编辑</button>' +
              '<button type="button" class="btn btn-danger-ghost btn-xs" data-delete-task="' + U.escapeHtml(task.id) + '">删除</button>' +
            '</div>' +
          '</div>' +
          '<div class="open-card-secondary-row">' +
            '<div class="open-status-switcher" role="group" aria-label="快速切换状态">' +
              '<button type="button" class="open-status-pill st-blocked' + (statusKey === 'blocked' ? ' is-active' : '') + '" data-open-set-status="' + U.escapeHtml(task.id) + '|blocked">阻塞</button>' +
              '<button type="button" class="open-status-pill st-in_progress' + (statusKey === 'in_progress' ? ' is-active' : '') + '" data-open-set-status="' + U.escapeHtml(task.id) + '|in_progress">未完成</button>' +
              '<button type="button" class="open-status-pill st-todo' + (statusKey === 'todo' ? ' is-active' : '') + '" data-open-set-status="' + U.escapeHtml(task.id) + '|todo">未开始</button>' +
            '</div>' +
          '</div>' +
        '</div>' +
      '</article>'
    );
  }

  function renderOpenBoard(groups, totalOpen) {
    const container = document.getElementById('open-board-container');
    if (!container) return;

    if (totalOpen === 0) {
      const targetDay = getLatestWorkdayDate();
      container.innerHTML =
        '<div class="open-inbox-zero">' +
          '<div class="inbox-zero-emblem">' +
            '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>' +
          '</div>' +
          '<h2 class="inbox-zero-title">当前无待完成任务</h2>' +
          '<div class="empty-actions">' +
            '<button type="button" class="btn btn-primary btn-sm" data-open-quick-todo="1">+ 新增待办</button>' +
            '<button type="button" class="btn btn-secondary btn-sm" data-kpi-goto-day="' + U.escapeHtml(targetDay) + '">进入今日日报 →</button>' +
          '</div>' +
        '</div>';
      return;
    }

    const filteredGroups = {
      blocked: filterOpenTaskList(groups.blocked || []),
      in_progress: filterOpenTaskList(groups.in_progress || []),
      todo: filterOpenTaskList(groups.todo || []),
    };
    const filteredTotal =
      filteredGroups.blocked.length +
      filteredGroups.in_progress.length +
      filteredGroups.todo.length;

    if (filteredTotal === 0) {
      container.innerHTML =
        '<div class="empty-state">' +
          '<div class="empty-icon">' + SVG.searchLg + '</div>' +
          '<div class="empty-title">无匹配任务</div>' +
          '<div class="empty-desc">总控台共 ' + totalOpen + ' 项待完成任务</div>' +
          '<div class="empty-actions">' +
            '<button type="button" class="btn btn-secondary btn-sm" id="btn-open-reset-empty">重置筛选</button>' +
          '</div>' +
        '</div>';
      return;
    }

    const activeStatus = state.openFilters.status;

    if (state.openFilters.layout === 'list') {
      const visibleStatuses = activeStatus ? [activeStatus] : OPEN_STATUS_ORDER;
      const sectionsHtml = visibleStatuses
        .map(function (stKey) {
          const list = filteredGroups[stKey] || [];
          if (!list.length && !activeStatus) return '';
          const meta = OPEN_COLUMN_META[stKey];
          return (
            '<div class="open-list-group col-' + stKey + '">' +
              '<div class="open-col-head">' +
                '<div class="open-col-title-wrap">' +
                  '<span class="open-kpi-dot dot-' + stKey + '"></span>' +
                  '<span class="open-col-title">' + U.escapeHtml(meta.title) + '</span>' +
                  '<span class="open-col-count' + (list.length ? ' is-nonzero' : '') + '">' + list.length + '</span>' +
                '</div>' +
                (stKey === 'todo'
                  ? '<button type="button" class="btn btn-ghost btn-xs" data-open-quick-todo="1">+ 快速添加</button>'
                  : '') +
              '</div>' +
              '<div class="open-list-stack">' +
                (list.length
                  ? list.map(renderOpenTaskCardHtml).join('')
                  : '<div class="open-col-empty">' + U.escapeHtml(meta.emptyText) + '</div>') +
              '</div>' +
            '</div>'
          );
        })
        .join('');
      container.innerHTML = '<div class="open-list-sections">' + sectionsHtml + '</div>';
      return;
    }

    // Kanban Mode: Focused single-status grid when filtered to 1 status
    if (activeStatus && OPEN_COLUMN_META[activeStatus]) {
      const meta = OPEN_COLUMN_META[activeStatus];
      const list = filteredGroups[activeStatus] || [];
      container.innerHTML =
        '<div class="open-focused-head">' +
          '<div class="open-col-title-wrap">' +
            '<span class="open-kpi-dot dot-' + activeStatus + '"></span>' +
            '<span class="open-col-title">' + U.escapeHtml(meta.title) + '</span>' +
            '<span class="open-col-count is-nonzero">' + list.length + '</span>' +
          '</div>' +
          '<div style="display:flex;gap:6px;align-items:center">' +
            (activeStatus === 'todo'
              ? '<button type="button" class="btn btn-primary btn-xs" data-open-quick-todo="1">+ 快速添加</button>'
              : '') +
            '<button type="button" class="btn btn-ghost btn-xs" data-open-filter-status="">显示全部三列</button>' +
          '</div>' +
        '</div>' +
        '<div class="open-focused-grid">' +
          list.map(renderOpenTaskCardHtml).join('') +
        '</div>';
      return;
    }

    // Kanban Mode: Default 3-Column Board
    const colsHtml = OPEN_STATUS_ORDER.map(function (stKey) {
      const meta = OPEN_COLUMN_META[stKey];
      const list = filteredGroups[stKey] || [];
      return (
        '<div class="open-kanban-col col-' + stKey + '">' +
          '<div class="open-col-head">' +
            '<div class="open-col-title-wrap">' +
              '<span class="open-kpi-dot dot-' + stKey + '"></span>' +
              '<span class="open-col-title">' + U.escapeHtml(meta.title) + '</span>' +
              '<span class="open-col-count' + (list.length ? ' is-nonzero' : '') + '">' + list.length + '</span>' +
            '</div>' +
            (stKey === 'todo'
              ? '<button type="button" class="btn btn-ghost btn-xs" data-open-quick-todo="1">+ 快速添加</button>'
              : '') +
          '</div>' +
          '<div class="open-col-body">' +
            (list.length
              ? list.map(renderOpenTaskCardHtml).join('')
              : '<div class="open-col-empty">' +
                  '<span>' + U.escapeHtml(meta.emptyText) + '</span>' +
                  (stKey === 'todo'
                    ? '<button type="button" class="btn btn-secondary btn-xs" data-open-quick-todo="1">+ 规划待办</button>'
                    : '') +
                '</div>') +
          '</div>' +
        '</div>'
      );
    }).join('');

    container.innerHTML = '<div class="open-kanban-grid">' + colsHtml + '</div>';
  }

  function renderAutoClosedPanel(summary) {
    const wrap = document.getElementById('open-auto-closed-panel');
    if (!wrap) return;
    const list = (summary && Array.isArray(summary.recently_auto_closed) && summary.recently_auto_closed) || [];
    if (!list.length) {
      wrap.hidden = true;
      wrap.innerHTML = '';
      return;
    }

    wrap.hidden = false;
    const rowsHtml = list
      .map(function (item) {
        const p = resolveTaskProject(item);
        const closedDate = item.auto_closed_date || todayStr();
        const reason = (item.auto_closed_reason || '后续日报检测到对应事项已闭环').trim();
        return (
          '<div class="auto-closed-row">' +
            '<div class="auto-closed-main">' +
              '<div class="auto-closed-meta">' +
                renderProjPillHtml(p) +
                '<button type="button" class="open-date-link" data-jump-date-task="' + U.escapeHtml(item.date) + '|' + U.escapeHtml(item.id) + '" title="查看原始日期日报">' +
                  U.escapeHtml(item.date) + ' ↗' +
                '</button>' +
                '<span class="auto-closed-task-title">' + U.escapeHtml(item.title) + '</span>' +
              '</div>' +
              '<div class="auto-closed-reason">' +
                '<span class="auto-closed-reason-badge">' + U.escapeHtml(closedDate) + ' 联动闭环</span>' +
                '<span>' + U.escapeHtml(reason) + '</span>' +
              '</div>' +
            '</div>' +
            '<button type="button" class="btn btn-secondary btn-xs btn-revert-closed" data-revert-autoclosed="' + U.escapeHtml(item.id) + '" title="撤销自动闭环并恢复为进行中">' +
              '↩ 撤销恢复' +
            '</button>' +
          '</div>'
        );
      })
      .join('');

    wrap.innerHTML =
      '<details class="auto-closed-panel" id="auto-closed-details"' + (state.openAutoClosedExpanded ? ' open' : '') + '>' +
        '<summary class="auto-closed-summary">' +
          '<span class="auto-closed-title-group">' +
            '<span class="auto-closed-chevron">▸</span>' +
            SVG.checkCircle +
            '<span>近期自动闭环</span>' +
            '<span class="meta-pill">' + list.length + '</span>' +
          '</span>' +
        '</summary>' +
        '<div class="auto-closed-list">' + rowsHtml + '</div>' +
      '</details>';

    const detailsEl = document.getElementById('auto-closed-details');
    if (detailsEl) {
      detailsEl.addEventListener('toggle', function () {
        state.openAutoClosedExpanded = detailsEl.open;
      });
    }
  }

  function applyOptimisticOpenStatusChange(taskId, newStatus) {
    if (!state.openTasksData) return null;
    const data = state.openTasksData;
    const groups = data.groups || {};
    let movedTask = null;
    let prevStatus = null;

    OPEN_STATUS_ORDER.forEach(function (stKey) {
      if (!Array.isArray(groups[stKey])) return;
      const idx = groups[stKey].findIndex(function (t) { return t.id === taskId; });
      if (idx !== -1) {
        movedTask = groups[stKey][idx];
        prevStatus = stKey;
        groups[stKey].splice(idx, 1);
      }
    });

    if (Array.isArray(data.tasks)) {
      const tIdx = data.tasks.findIndex(function (t) { return t.id === taskId; });
      if (tIdx !== -1) {
        if (!movedTask) {
          movedTask = data.tasks[tIdx];
          prevStatus = movedTask.status;
        }
        if (newStatus === 'done') {
          data.tasks.splice(tIdx, 1);
        } else {
          data.tasks[tIdx].status = newStatus;
        }
      }
    }

    if (movedTask && newStatus !== 'done') {
      movedTask.status = newStatus;
      if (!Array.isArray(groups[newStatus])) groups[newStatus] = [];
      groups[newStatus].unshift(movedTask);
    }

    if (data.summary) {
      data.summary.blocked_count = (groups.blocked || []).length;
      data.summary.in_progress_count = (groups.in_progress || []).length;
      data.summary.todo_count = (groups.todo || []).length;
      data.summary.total_open =
        data.summary.blocked_count + data.summary.in_progress_count + data.summary.todo_count;
      const byProj = {};
      OPEN_STATUS_ORDER.forEach(function (stKey) {
        (groups[stKey] || []).forEach(function (t) {
          byProj[t.project_id] = (byProj[t.project_id] || 0) + 1;
        });
      });
      data.summary.by_project = byProj;
    }

    updateOpenNavBadge();
    if (state.activeView === 'open') renderOpenTasksView();
    return { task: movedTask, prevStatus: prevStatus };
  }

  async function completeOpenTask(taskId) {
    const task = findTaskById(taskId);
    const prevStatus = (task && task.status) || 'in_progress';
    const taskTitle = (task && task.title) || '该任务';
    const taskDate = task && task.date;

    applyOptimisticOpenStatusChange(taskId, 'done');

    try {
      await apiFetch('/api/tasks/' + encodeURIComponent(taskId), {
        method: 'PATCH',
        body: { status: 'done' },
      });
      showToast('已闭环「' + taskTitle + '」', 'success', {
        actionLabel: '撤销',
        onAction: function () {
          setTaskStatusDirect(taskId, prevStatus, '已撤销闭环，任务已恢复');
        },
      });
      await refreshAfterTaskMutation(taskDate);
    } catch (err) {
      showToast('标为已闭环失败: ' + err.message, 'error');
      loadOpenTasks(true);
    }
  }

  async function setTaskStatusDirect(taskId, newStatus, customMsg) {
    const task = findTaskById(taskId);
    if (task && task.status === newStatus) return;
    const taskDate = task && task.date;

    if (task && state.openTasksData) {
      applyOptimisticOpenStatusChange(taskId, newStatus);
    }

    try {
      await apiFetch('/api/tasks/' + encodeURIComponent(taskId), {
        method: 'PATCH',
        body: { status: newStatus },
      });
      const stMeta = STATUS_META[newStatus] || { shortLabel: newStatus };
      showToast(customMsg || ('已切换状态为「' + stMeta.shortLabel + '」'), 'success');
      await refreshAfterTaskMutation(taskDate);
    } catch (err) {
      showToast('切换状态失败: ' + err.message, 'error');
      loadOpenTasks(true);
    }
  }

  async function revertAutoClosedTask(taskId) {
    try {
      await apiFetch('/api/tasks/' + encodeURIComponent(taskId), {
        method: 'PATCH',
        body: { status: 'in_progress' },
      });
      showToast('已撤销自动闭环，任务已恢复为「进行中」并受手动编辑保护', 'success');
      await refreshAfterTaskMutation();
    } catch (err) {
      showToast('撤销恢复失败: ' + err.message, 'error');
    }
  }

  async function runOpenTasksReconcile() {
    if (state.openReconciling) return;
    const btn = document.getElementById('btn-open-reconcile');
    const iconEl = btn ? btn.querySelector('.reconcile-icon') : null;
    const labelEl = btn ? btn.querySelector('.reconcile-label') : null;
    state.openReconciling = true;
    if (btn) btn.disabled = true;
    if (iconEl) iconEl.classList.add('is-spinning');
    if (labelEl) labelEl.textContent = '对账扫描中...';

    try {
      const res = await apiFetch('/api/open-tasks/reconcile', {
        method: 'POST',
        body: {},
      });
      const closedCount = Number((res && res.closed_count) || 0);
      if (closedCount > 0) {
        showToast('智能对账完成：自动闭环 ' + closedCount + ' 项任务', 'success');
      } else {
        showToast('智能对账完成：无新增可闭环任务', 'info');
      }
      await Promise.all([
        loadOpenTasks(true),
        loadProjects(),
        state.calendarData ? loadCalendar(state.calendarMonth) : Promise.resolve(),
        state.dayData ? loadDay(state.selectedDate) : Promise.resolve(),
      ]);
    } catch (err) {
      showToast('智能对账失败: ' + err.message, 'error');
    } finally {
      state.openReconciling = false;
      if (btn) btn.disabled = false;
      if (iconEl) iconEl.classList.remove('is-spinning');
      if (labelEl) labelEl.textContent = '智能对账闭环';
    }
  }

  // =========================================================================
  // VIEW 1 RENDERING: Sidebar Calendar, Monthly Stats & Recent Days
  // =========================================================================

  function renderCalendarSidebar() {
    renderCalendarCard();
    renderMonthlyStatsCard();
    renderRecentDaysCard();
  }

  function renderCalendarCard() {
    const container = document.getElementById('calendar-card');
    if (!container) return;
    const parts = state.calendarMonth.split('-').map(Number);
    const year = parts[0];
    const month = parts[1];
    const firstDay = new Date(year, month - 1, 1);
    const daysInMonth = new Date(year, month, 0).getDate();
    // Monday = 0 ... Sunday = 6
    const leadingBlanks = (firstDay.getDay() + 6) % 7;

    const dayMap = {};
    const daysArr = (state.calendarData && state.calendarData.days) || [];
    daysArr.forEach(function (d) {
      dayMap[d.date] = d;
    });

    const today = todayStr();

    let cellsHtml = '';
    for (let b = 0; b < leadingBlanks; b++) {
      cellsHtml += '<div class="cal-cell is-empty"></div>';
    }

    for (let dayNum = 1; dayNum <= daysInMonth; dayNum++) {
      const dateStr = year + '-' + pad2(month) + '-' + pad2(dayNum);
      const info = dayMap[dateStr];
      const count = info ? Number(info.task_count || 0) : 0;
      let heat = 0;
      if (count >= 7) heat = 4;
      else if (count >= 4) heat = 3;
      else if (count >= 2) heat = 2;
      else if (count >= 1) heat = 1;

      const classes = ['cal-cell', 'heat-' + heat];
      if (dateStr === today) classes.push('is-today');
      if (dateStr === state.selectedDate) classes.push('is-selected');

      const projIds = (info && info.projects) || [];
      let dotsHtml = '';
      if (projIds.length) {
        dotsHtml = '<div class="cal-dots">';
        projIds.slice(0, 4).forEach(function (pid) {
          const p = getProject(pid);
          dotsHtml +=
            '<span class="cal-dot" style="background:' +
            U.escapeHtml(p.color || '#6366f1') +
            '"></span>';
        });
        dotsHtml += '</div>';
      }

      const reportPip =
        info && Number(info.report_count || 0) > 0
          ? '<span class="cal-report-pip" title="含 ' + info.report_count + ' 份报告"></span>'
          : '';

      const tip = info
        ? dateStr +
          ' · ' +
          count +
          '项任务 · ' +
          U.formatDuration(info.total_minutes || 0) +
          (info.report_count ? ' · ' + info.report_count + '份报告' : '')
        : dateStr + ' · 暂无记录';

      cellsHtml +=
        '<button type="button" class="' +
        classes.join(' ') +
        '" data-cal-date="' +
        dateStr +
        '" title="' +
        U.escapeHtml(tip) +
        '">' +
        reportPip +
        '<span>' +
        dayNum +
        '</span>' +
        dotsHtml +
        '</button>';
    }

    container.innerHTML =
      '<div class="cal-head">' +
        '<div class="cal-month-label">' + year + '年 ' + pad2(month) + '月</div>' +
        '<div class="cal-nav">' +
          '<button type="button" class="icon-btn icon-btn-sm" data-cal-nav="-1" title="上个月">‹</button>' +
          '<button type="button" class="btn btn-ghost btn-xs" data-cal-today="1">今天</button>' +
          '<button type="button" class="icon-btn icon-btn-sm" data-cal-nav="1" title="下个月">›</button>' +
        '</div>' +
      '</div>' +
      '<div class="cal-weekdays">' +
        WEEKDAYS_SHORT.map(function (w) { return '<span>' + w + '</span>'; }).join('') +
      '</div>' +
      '<div class="cal-grid">' + cellsHtml + '</div>' +
      '<div class="cal-legend">' +
        '<span>活跃热力</span>' +
        '<div class="cal-legend-swatches">' +
          '<span>少</span>' +
          '<span class="cal-legend-swatch" style="background:var(--heat-0)"></span>' +
          '<span class="cal-legend-swatch" style="background:var(--heat-1)"></span>' +
          '<span class="cal-legend-swatch" style="background:var(--heat-2)"></span>' +
          '<span class="cal-legend-swatch" style="background:var(--heat-3)"></span>' +
          '<span class="cal-legend-swatch" style="background:var(--heat-4)"></span>' +
          '<span>多</span>' +
        '</div>' +
      '</div>';
  }

  function renderMonthlyStatsCard() {
    const container = document.getElementById('monthly-stats-card');
    if (!container) return;
    const stats = (state.calendarData && state.calendarData.stats) || {};
    const total = Number(stats.total_tasks || 0);
    const done = Number(stats.done_tasks || 0);
    const rate = total > 0 ? Math.round((done / total) * 100) : 0;
    const mins = Number(stats.total_minutes || 0);
    const reports = Number(stats.total_reports || 0);
    const activeDays = Number(stats.active_days || 0);
    const byProject = stats.by_project || {};

    const distEntries = Object.keys(byProject)
      .map(function (pid) {
        const val = byProject[pid];
        const count = typeof val === 'object' && val !== null ? Number(val.tasks || val.count || 0) : Number(val || 0);
        return { pid: pid, count: count };
      })
      .filter(function (item) { return item.count > 0; })
      .sort(function (a, b) { return b.count - a.count; });

    let distHtml = '';
    if (distEntries.length) {
      const maxCount = distEntries[0].count || 1;
      distHtml = '<div class="proj-dist-list">';
      distEntries.slice(0, 6).forEach(function (entry) {
        const p = getProject(entry.pid);
        const pct = Math.max(8, Math.round((entry.count / maxCount) * 100));
        distHtml +=
          '<div class="proj-dist-row" data-jump-project="' + U.escapeHtml(p.id) + '" title="点击查看该项目看板">' +
            '<div class="proj-dist-top">' +
              '<span class="proj-dist-name">' +
                '<span class="chip-dot" style="background:' + U.escapeHtml(p.color) + '"></span>' +
                '<span>' + U.escapeHtml(p.name) + '</span>' +
              '</span>' +
              '<span class="proj-dist-num">' + entry.count + '</span>' +
            '</div>' +
            '<div class="proj-dist-track"><div class="proj-dist-fill" style="width:' + pct + '%;background:' + U.escapeHtml(p.color) + '"></div></div>' +
          '</div>';
      });
      distHtml += '</div>';
    } else {
      distHtml = '<div style="font-size:12px;color:var(--text-muted)">本月暂无项目分布数据</div>';
    }

    container.innerHTML =
      '<div class="panel-mini-title">' +
        '<span>月度概览</span>' +
        '<span class="meta-pill">' + activeDays + ' 活跃天</span>' +
      '</div>' +
      '<div class="kpi-mini-grid">' +
        '<div class="kpi-mini"><div class="kpi-mini-label">总任务</div><div class="kpi-mini-val">' + total + '</div></div>' +
        '<div class="kpi-mini"><div class="kpi-mini-label">闭环率</div><div class="kpi-mini-val" style="color:var(--emerald)">' + rate + '%</div></div>' +
        '<div class="kpi-mini"><div class="kpi-mini-label">累计时长</div><div class="kpi-mini-val">' + U.formatHoursCompact(mins) + '</div></div>' +
        '<div class="kpi-mini"><div class="kpi-mini-label">内嵌报告</div><div class="kpi-mini-val">' + reports + '</div></div>' +
      '</div>' +
      distHtml;
  }

  function renderRecentDaysCard() {
    const container = document.getElementById('recent-days-card');
    if (!container) return;
    const days = ((state.calendarData && state.calendarData.days) || [])
      .filter(function (d) { return Number(d.task_count || 0) > 0 || Number(d.report_count || 0) > 0; })
      .slice()
      .sort(function (a, b) { return b.date.localeCompare(a.date); });

    let listHtml = '';
    if (!days.length) {
      listHtml = '<div style="font-size:12px;color:var(--text-muted);padding:6px 2px">本月暂无活跃记录</div>';
    } else {
      listHtml = '<div class="recent-days-list">';
      days.slice(0, 12).forEach(function (d) {
        const active = d.date === state.selectedDate ? ' is-active' : '';
        listHtml +=
          '<button type="button" class="recent-day-item' + active + '" data-cal-date="' + d.date + '">' +
            '<span><span class="recent-day-date">' + d.date.slice(5) + '</span> <span style="opacity:.7">' + getWeekdayZh(d.date).replace('星期', '周') + '</span></span>' +
            '<span class="recent-day-meta">' +
              '<span>' + d.task_count + '项</span>' +
              '<span>·</span>' +
              '<span>' + U.formatHoursCompact(d.total_minutes || 0) + '</span>' +
            '</span>' +
          '</button>';
      });
      listHtml += '</div>';
    }

    container.innerHTML =
      '<div class="panel-mini-title"><span>本月活跃日期</span><span style="font-family:var(--font-mono);font-size:11px;color:var(--text-muted)">' + days.length + ' 天</span></div>' +
      listHtml;
  }

  // =========================================================================
  // VIEW 1 RENDERING: Daily Hero, Digest, Toolbar, Timeline & Reports Strip
  // =========================================================================

  function renderDaySkeleton() {
    const tasksEl = document.getElementById('daily-tasks-container');
    if (tasksEl) {
      tasksEl.innerHTML =
        '<div class="skeleton-stack"><div class="skeleton-block"></div><div class="skeleton-block"></div></div>';
    }
  }

  function renderDailyView() {
    const data = state.dayData || {
      date: state.selectedDate,
      day: {},
      tasks: [],
      reports: [],
      stats: {},
    };
    renderDailyHeader(data);
    renderDailyDigest(data);
    renderDailyToolbar(data);
    renderDailyTasks(data);
    renderDailyReportsStrip(data);
  }

  function renderDailyHeader(data) {
    const el = document.getElementById('daily-header');
    if (!el) return;
    const date = data.date || state.selectedDate;
    const day = data.day || {};
    const stats = data.stats || {};
    const syncMeta = parseJsonObject(day.sync_meta);
    const totalTasks = Number(stats.total_tasks || (data.tasks || []).length);
    const doneTasks = Number(stats.done_tasks || 0);
    const todoTasks =
      stats.todo_tasks !== undefined
        ? Number(stats.todo_tasks)
        : stats.todo_count !== undefined
        ? Number(stats.todo_count)
        : (data.tasks || []).filter(function (t) { return t.status === 'todo'; }).length;
    const totalMins = Number(stats.total_minutes || 0);

    let badges =
      '<span class="meta-pill">' +
      totalTasks + ' 项任务 · ' + doneTasks + ' 已闭环' +
      (todoTasks > 0 ? ' · ' + todoTasks + ' 未开始' : '') +
      ' · ' + U.formatDuration(totalMins) +
      '</span>';
    if (day.is_edited) {
      badges += '<span class="meta-pill is-edited">已编辑</span>';
    } else if (syncMeta.ai_refined || day.ai_summary_md) {
      badges += '<span class="meta-pill is-ai">AI 已整理</span>';
    }
    if (day.updated_at) {
      badges += '<span class="meta-pill" title="最后更新时间">' + U.escapeHtml(formatTimestampShort(day.updated_at)) + '</span>';
    }

    el.innerHTML =
      '<div class="daily-date-block">' +
        '<div class="daily-date-top">' +
          '<h1 class="daily-date-heading">' + U.escapeHtml(date) + '</h1>' +
          '<span class="weekday-pill">' + U.escapeHtml(getWeekdayZh(date)) + '</span>' +
          '<span class="rel-day-pill">' + U.escapeHtml(getRelativeDayLabel(date)) + '</span>' +
          '<div class="day-nav-arrows">' +
            '<button type="button" class="icon-btn icon-btn-sm" data-shift-day="-1" title="前一天 (←)">←</button>' +
            '<button type="button" class="icon-btn icon-btn-sm" data-shift-day="1" title="后一天 (→)">→</button>' +
          '</div>' +
        '</div>' +
        '<div class="daily-meta-row">' +
          (day.title ? '<span class="daily-custom-title">' + U.escapeHtml(day.title) + '</span>' : '') +
          badges +
        '</div>' +
      '</div>' +
      '<div class="daily-actions-bar">' +
        '<button type="button" class="btn btn-secondary btn-sm" id="btn-day-regen" title="重新生成日报摘要">' + SVG.spark + '<span>AI 整理</span></button>' +
        '<button type="button" class="btn btn-secondary btn-sm" id="btn-day-edit">编辑</button>' +
        '<button type="button" class="btn btn-secondary btn-sm" id="btn-day-export">导出</button>' +
        '<button type="button" class="btn btn-danger-ghost btn-sm" id="btn-day-delete">删除</button>' +
      '</div>';
  }

  function renderDailyDigest(data) {
    const el = document.getElementById('daily-digest');
    if (!el) return;
    const day = data.day || {};
    const overview = (day.overview || '').trim();
    const highlights = parseJsonArray(day.highlights).filter(Boolean);
    const blockers = parseJsonArray(day.blockers).filter(Boolean);
    const aiMd = (day.ai_summary_md || '').trim();

    if (!overview && !highlights.length && !blockers.length && !aiMd) {
      el.innerHTML =
        '<div class="digest-empty">' +
          '<span>当日暂无摘要</span>' +
          '<div style="display:flex;gap:6px">' +
            '<button type="button" class="btn btn-secondary btn-xs" data-trigger-regen="1">' + SVG.spark + '<span>生成摘要</span></button>' +
            '<button type="button" class="btn btn-ghost btn-xs" data-trigger-day-edit="1">手动填写</button>' +
          '</div>' +
        '</div>';
      return;
    }

    let columnsHtml = '';
    if (highlights.length || blockers.length) {
      columnsHtml =
        '<div class="digest-columns">' +
          '<div class="digest-col">' +
            '<div class="digest-col-title is-done"><span class="st-dot st-dot-done"></span>关键闭环 (' + highlights.length + ')</div>' +
            (highlights.length
              ? '<ul class="digest-list">' +
                highlights.map(function (h) { return '<li>' + U.escapeHtml(h) + '</li>'; }).join('') +
                '</ul>'
              : '<div style="font-size:12px;color:var(--text-muted)">无</div>') +
          '</div>' +
          '<div class="digest-col">' +
            '<div class="digest-col-title is-blocker"><span class="st-dot st-dot-in_progress"></span>待跟进 (' + blockers.length + ')</div>' +
            (blockers.length
              ? '<ul class="digest-list">' +
                blockers.map(function (b) { return '<li>' + U.escapeHtml(b) + '</li>'; }).join('') +
                '</ul>'
              : '<div style="font-size:12px;color:var(--text-muted)">无阻塞项</div>') +
          '</div>' +
        '</div>';
    }

    const aiDetailsHtml = aiMd
      ? '<details class="digest-ai-details">' +
          '<summary>完整复盘正文 (Markdown)</summary>' +
          '<div class="md-prose">' + U.renderMarkdown(aiMd) + '</div>' +
        '</details>'
      : '';

    el.innerHTML =
      '<div class="digest-head">' +
        '<span class="digest-kicker">DAILY DIGEST // 当日摘要</span>' +
        '<button type="button" class="btn btn-ghost btn-xs" data-trigger-day-edit="1">编辑</button>' +
      '</div>' +
      (overview ? '<p class="digest-overview">' + U.escapeHtml(overview) + '</p>' : '') +
      columnsHtml +
      aiDetailsHtml;
  }

  function renderDailyToolbar(data) {
    const el = document.getElementById('daily-toolbar');
    if (!el) return;
    const tasks = data.tasks || [];
    const counts = {};
    tasks.forEach(function (t) {
      counts[t.project_id] = (counts[t.project_id] || 0) + 1;
    });

    let chipsHtml =
      '<button type="button" class="chip-btn' +
      (state.dayFilters.project === '' ? ' is-active' : '') +
      '" data-filter-project="">' +
      '<span>全部</span><span class="chip-count">' + tasks.length + '</span></button>';

    Object.keys(counts).forEach(function (pid) {
      const p = getProject(pid);
      const active = state.dayFilters.project === pid ? ' is-active' : '';
      chipsHtml +=
        '<button type="button" class="chip-btn' + active + '" data-filter-project="' + U.escapeHtml(pid) + '">' +
          '<span class="chip-dot" style="background:' + U.escapeHtml(p.color) + '"></span>' +
          '<span>' + U.escapeHtml(p.name) + '</span>' +
          '<span class="chip-count">' + counts[pid] + '</span>' +
        '</button>';
    });

    const stCounts = { todo: 0, in_progress: 0, blocked: 0, done: 0 };
    tasks.forEach(function (t) {
      if (stCounts[t.status] !== undefined) stCounts[t.status] += 1;
    });

    const dayStatusPillsHtml =
      '<div class="day-status-pills" role="group" aria-label="按状态筛选">' +
        '<button type="button" class="day-status-pill' + (state.dayFilters.status === '' ? ' is-active' : '') + '" data-day-filter-status="">全部</button>' +
        '<button type="button" class="day-status-pill st-todo' + (state.dayFilters.status === 'todo' ? ' is-active' : '') + '" data-day-filter-status="todo"><span class="st-dot st-dot-todo"></span>未开始' + (stCounts.todo ? ' <span class="chip-count">' + stCounts.todo + '</span>' : '') + '</button>' +
        '<button type="button" class="day-status-pill st-in_progress' + (state.dayFilters.status === 'in_progress' ? ' is-active' : '') + '" data-day-filter-status="in_progress"><span class="st-dot st-dot-in_progress"></span>进行中' + (stCounts.in_progress ? ' <span class="chip-count">' + stCounts.in_progress + '</span>' : '') + '</button>' +
        '<button type="button" class="day-status-pill st-blocked' + (state.dayFilters.status === 'blocked' ? ' is-active' : '') + '" data-day-filter-status="blocked"><span class="st-dot st-dot-blocked"></span>阻塞' + (stCounts.blocked ? ' <span class="chip-count">' + stCounts.blocked + '</span>' : '') + '</button>' +
        '<button type="button" class="day-status-pill st-done' + (state.dayFilters.status === 'done' ? ' is-active' : '') + '" data-day-filter-status="done"><span class="st-dot st-dot-done"></span>已闭环' + (stCounts.done ? ' <span class="chip-count">' + stCounts.done + '</span>' : '') + '</button>' +
      '</div>';

    el.innerHTML =
      '<div class="toolbar-chips">' + chipsHtml + '</div>' +
      '<div class="toolbar-right">' +
        dayStatusPillsHtml +
        '<select id="day-filter-source" class="form-select form-select-sm" aria-label="按来源筛选">' +
          '<option value=""' + (state.dayFilters.source === '' ? ' selected' : '') + '>全部来源</option>' +
          '<option value="codex"' + (state.dayFilters.source === 'codex' ? ' selected' : '') + '>Codex</option>' +
          '<option value="antigravity"' + (state.dayFilters.source === 'antigravity' ? ' selected' : '') + '>反重力</option>' +
          '<option value="manual"' + (state.dayFilters.source === 'manual' ? ' selected' : '') + '>手动</option>' +
          '<option value="merged"' + (state.dayFilters.source === 'merged' ? ' selected' : '') + '>融合</option>' +
        '</select>' +
        '<div class="segmented-control segmented-sm">' +
          '<button type="button" class="seg-btn' + (state.dayFilters.viewMode === 'timeline' ? ' is-active' : '') + '" data-view-mode="timeline">时间轴</button>' +
          '<button type="button" class="seg-btn' + (state.dayFilters.viewMode === 'grouped' ? ' is-active' : '') + '" data-view-mode="grouped">按项目</button>' +
        '</div>' +
        '<button type="button" class="btn btn-primary btn-sm" data-quick-add-task="' + U.escapeHtml(state.selectedDate) + '">+ 记一笔</button>' +
      '</div>';
  }

  function renderTaskCardHtml(task, showInlineTime) {
    const p = getProject(task.project_id);
    const src = SOURCE_META[task.source] || { label: task.source || '手动', cls: 'src-manual' };
    const cat = CATEGORY_META[task.category] || task.category || '杂项';
    const st = STATUS_META[task.status] || STATUS_META.done;
    const tags = parseJsonArray(task.tags).filter(Boolean);
    const reports = Array.isArray(task.reports) ? task.reports : [];
    const dur =
      task.duration_minutes !== undefined
        ? Number(task.duration_minutes)
        : Math.max(0, computeMinutesBetween(task.start_time, task.end_time));

    const summaryHtml = task.summary
      ? '<div class="task-summary md-prose md-compact">' + U.renderMarkdown(task.summary) + '</div>'
      : '';

    const outcomeHtml = task.outcome
      ? '<div class="task-outcome-box">' +
          '<span class="outcome-label">交付/结论</span>' +
          '<span>' + U.escapeHtml(task.outcome) + '</span>' +
        '</div>'
      : '';

    const reportsHtml = reports.length
      ? '<div class="task-embedded-reports">' +
        reports
          .map(function (r) {
            const fmt = (r.format || 'markdown').toLowerCase();
            const fmtShort = fmt === 'html' ? 'HTML' : fmt === 'text' ? 'TXT' : 'MD';
            return (
              '<button type="button" class="report-chip" data-open-report-drawer="' +
              U.escapeHtml(r.id) +
              '">' +
              SVG.doc +
              '<span>' + U.escapeHtml(r.title) + '</span>' +
              '<span class="fmt-pill">' + fmtShort + '</span>' +
              '</button>'
            );
          })
          .join('') +
        '</div>'
      : '';

    const hasTime = hasScheduledTime(task);
    let timeInlineHtml = '';
    if (showInlineTime) {
      if (task.status === 'todo' && !hasTime) {
        timeInlineHtml = '<span class="meta-pill is-todo-slot">待开始 · 未排时段</span>';
      } else if (!hasTime) {
        timeInlineHtml = '<span class="meta-pill">未排时段</span>';
      } else {
        timeInlineHtml =
          '<span class="meta-pill">' +
          U.escapeHtml((task.start_time || '--:--') + ' – ' + (task.end_time || '--:--')) +
          ' · ' + U.formatDuration(dur) +
          '</span>';
      }
    }

    const stKey = STATUS_META[task.status] ? task.status : 'done';
    return (
      '<article class="task-card" data-task-card-id="' + U.escapeHtml(task.id) + '" style="--proj-color:' + U.escapeHtml(p.color) + '">' +
        '<div class="task-card-top">' +
          '<div class="task-badges">' +
            renderProjPillHtml(p) +
            timeInlineHtml +
            '<span class="source-badge ' + src.cls + '">' + U.escapeHtml(src.label) + '</span>' +
            '<span class="cat-badge">' + U.escapeHtml(cat) + '</span>' +
            (task.is_user_edited ? '<span class="edited-flag">· 已编辑</span>' : '') +
          '</div>' +
          '<button type="button" class="status-cycle-btn ' + st.cls + '" data-cycle-status="' + U.escapeHtml(task.id) + '" title="点击切换状态">' +
            '<span class="st-dot st-dot-' + stKey + '"></span>' +
            '<span>' + U.escapeHtml(st.label) + '</span>' +
          '</button>' +
        '</div>' +
        '<h3 class="task-title">' + U.escapeHtml(task.title) + '</h3>' +
        summaryHtml +
        outcomeHtml +
        reportsHtml +
        '<div class="task-card-footer">' +
          '<div class="task-tags">' +
            tags.map(function (tg) { return '<span class="tag-pill">#' + U.escapeHtml(tg) + '</span>'; }).join('') +
          '</div>' +
          '<div class="task-actions">' +
            '<button type="button" class="btn btn-ghost btn-xs" data-edit-task="' + U.escapeHtml(task.id) + '">编辑</button>' +
            '<button type="button" class="btn btn-ghost btn-xs" data-attach-report-task="' + U.escapeHtml(task.id) + '">+ 嵌入报告</button>' +
            '<button type="button" class="btn btn-danger-ghost btn-xs" data-delete-task="' + U.escapeHtml(task.id) + '">删除</button>' +
          '</div>' +
        '</div>' +
      '</article>'
    );
  }

  function renderDailyTasks(data) {
    const container = document.getElementById('daily-tasks-container');
    if (!container) return;
    const allTasks = data.tasks || [];
    const filtered = allTasks.filter(function (t) {
      if (state.dayFilters.project && t.project_id !== state.dayFilters.project) return false;
      if (state.dayFilters.source && t.source !== state.dayFilters.source) return false;
      if (state.dayFilters.status && t.status !== state.dayFilters.status) return false;
      return true;
    });

    if (!allTasks.length) {
      container.innerHTML =
        '<div class="empty-state">' +
          '<div class="empty-icon">' + SVG.calLg + '</div>' +
          '<div class="empty-title">' + U.escapeHtml(state.selectedDate) + ' 暂无工作记录</div>' +
          '<div class="empty-actions">' +
            '<button type="button" class="btn btn-primary btn-sm" data-quick-add-task="' + U.escapeHtml(state.selectedDate) + '">+ 记录任务</button>' +
            '<button type="button" class="btn btn-secondary btn-sm" data-quick-add-report="' + U.escapeHtml(state.selectedDate) + '">+ 上传报告</button>' +
          '</div>' +
        '</div>';
      return;
    }

    if (!filtered.length) {
      container.innerHTML =
        '<div class="empty-state compact">' +
          '<div class="empty-title">当前筛选条件下没有匹配的任务</div>' +
          '<div class="empty-actions"><button type="button" class="btn btn-secondary btn-xs" id="btn-reset-day-filters">重置筛选条件</button></div>' +
        '</div>';
      return;
    }

    if (state.dayFilters.viewMode === 'grouped') {
      const groups = {};
      filtered.forEach(function (t) {
        if (!groups[t.project_id]) groups[t.project_id] = [];
        groups[t.project_id].push(t);
      });
      let html = '';
      Object.keys(groups).forEach(function (pid) {
        const p = getProject(pid);
        const list = groups[pid];
        const mins = list.reduce(function (sum, t) {
          return sum + Number(t.duration_minutes || Math.max(0, computeMinutesBetween(t.start_time, t.end_time)));
        }, 0);
        html +=
          '<div class="project-group-block">' +
            '<div class="project-group-header">' +
              '<div class="project-group-title">' +
                '<span class="chip-dot" style="background:' + U.escapeHtml(p.color) + '"></span>' +
                '<span>' + U.escapeHtml(p.name) + '</span>' +
              '</div>' +
              '<span class="meta-pill">' + list.length + ' 项 · ' + U.formatDuration(mins) + '</span>' +
            '</div>' +
            '<div class="project-group-cards">' +
              list.map(function (t) { return renderTaskCardHtml(t, true); }).join('') +
            '</div>' +
          '</div>';
      });
      container.innerHTML = html;
      return;
    }

    // Chronological Timeline Rail Mode
    const sorted = filtered.slice().sort(function (a, b) {
      return (a.start_time || '').localeCompare(b.start_time || '');
    });

    let railHtml = '<div class="timeline-rail-list">';
    sorted.forEach(function (t) {
      const p = getProject(t.project_id);
      const hasTime = hasScheduledTime(t);
      const isUnscheduledTodo = t.status === 'todo' && !hasTime;
      const dur =
        t.duration_minutes !== undefined
          ? Number(t.duration_minutes)
          : Math.max(0, computeMinutesBetween(t.start_time, t.end_time));
      let timeColHtml = '';
      if (isUnscheduledTodo) {
        timeColHtml = '<span class="todo-slot-badge">待开始</span>';
      } else if (!hasTime) {
        timeColHtml = '<span class="duration-pill">未排时段</span>';
      } else {
        timeColHtml =
          '<span class="time-slot-text">' + U.escapeHtml((t.start_time || '--:--') + ' – ' + (t.end_time || '--:--')) + '</span>' +
          '<span class="duration-pill">' + U.formatDuration(dur) + '</span>';
      }
      const nodeStyle = isUnscheduledTodo
        ? 'border-color:' + U.escapeHtml(p.color)
        : 'background:' + U.escapeHtml(p.color);
      railHtml +=
        '<div class="timeline-row">' +
          '<div class="timeline-time-col">' + timeColHtml + '</div>' +
          '<div class="timeline-axis-col">' +
            '<span class="timeline-axis-line"></span>' +
            '<span class="timeline-axis-node' + (isUnscheduledTodo ? ' is-todo' : '') + '" style="' + nodeStyle + '"></span>' +
          '</div>' +
          '<div class="timeline-card-col">' + renderTaskCardHtml(t, false) + '</div>' +
        '</div>';
    });
    railHtml += '</div>';
    container.innerHTML = railHtml;
  }

  function renderDailyReportsStrip(data) {
    const el = document.getElementById('daily-reports-strip');
    if (!el) return;
    const reports = data.reports || [];
    if (!reports.length) {
      el.innerHTML = '';
      return;
    }

    el.innerHTML =
      '<div class="strip-head">' +
        '<div class="strip-title">' + SVG.doc + '<span>当日报告</span><span class="meta-pill">' + reports.length + '</span></div>' +
        '<button type="button" class="btn btn-ghost btn-xs" data-quick-add-report="' + U.escapeHtml(state.selectedDate) + '">+ 新增报告</button>' +
      '</div>' +
      '<div class="day-reports-grid">' +
        reports
          .map(function (r) {
            const p = getProject(r.project_id);
            const fmt = (r.format || 'markdown').toLowerCase();
            const fmtShort = fmt === 'html' ? 'HTML' : fmt === 'text' ? 'TXT' : 'MD';
            return (
              '<div class="day-report-card" data-open-report-drawer="' + U.escapeHtml(r.id) + '">' +
                '<div class="day-report-card-top">' +
                  renderProjPillHtml(p) +
                  '<span class="fmt-pill">' + fmtShort + '</span>' +
                '</div>' +
                '<div class="day-report-title">' + U.escapeHtml(r.title) + '</div>' +
                (r.snippet ? '<div class="day-report-snippet">' + U.escapeHtml(r.snippet) + '</div>' : '') +
              '</div>'
            );
          })
          .join('') +
      '</div>';
  }

  // =========================================================================
  // Optimistic Status Toggle
  // =========================================================================

  async function cycleTaskStatus(taskId) {
    let task = null;
    if (state.dayData && Array.isArray(state.dayData.tasks)) {
      task = state.dayData.tasks.find(function (t) { return t.id === taskId; });
    }
    let projTask = state.projectTasks.find(function (t) { return t.id === taskId; });
    const target = task || projTask;
    if (!target) return;

    const prevStatus = target.status || 'done';
    const nextStatus = (STATUS_META[prevStatus] && STATUS_META[prevStatus].next) || 'done';

    if (task) task.status = nextStatus;
    if (projTask) projTask.status = nextStatus;

    if (state.activeView === 'timeline' && state.dayData) renderDailyView();
    if (state.activeView === 'projects') renderProjectDetail();

    try {
      await apiFetch('/api/tasks/' + encodeURIComponent(taskId), {
        method: 'PATCH',
        body: { status: nextStatus },
      });
      showToast('已切换状态为「' + STATUS_META[nextStatus].shortLabel + '」', 'success');
      loadOpenTasks(true);
      loadProjects();
      if (state.activeView === 'timeline') loadCalendar(state.calendarMonth);
    } catch (err) {
      if (task) task.status = prevStatus;
      if (projTask) projTask.status = prevStatus;
      if (state.activeView === 'timeline' && state.dayData) renderDailyView();
      if (state.activeView === 'projects') renderProjectDetail();
      showToast('状态更新失败: ' + err.message, 'error');
    }
  }

  // =========================================================================
  // VIEW 2: Projects & Categories Board
  // =========================================================================

  function renderProjectsGrid() {
    const grid = document.getElementById('projects-grid');
    if (!grid) return;

    if (!state.projects.length) {
      grid.innerHTML =
        '<div class="empty-state"><div class="empty-title">暂无项目分类</div></div>';
      return;
    }

    grid.innerHTML = state.projects
      .map(function (p) {
        const stats = p.stats || {};
        const total = Number(stats.total_tasks || 0);
        const done = Number(stats.done_tasks || 0);
        const openCnt =
          stats.open_tasks !== undefined
            ? Number(stats.open_tasks)
            : Number(stats.in_progress_tasks || 0) +
              Number(stats.blocked_tasks || 0) +
              Number(stats.todo_tasks || stats.todo_count || 0);
        const reports = Number(stats.total_reports || 0);
        const mins = Number(stats.total_minutes || 0);
        const rate = total > 0 ? Math.round((done / total) * 100) : 0;
        const selected = p.id === state.selectedProjectId ? ' is-selected' : '';
        const isMisc = p.id === 'misc';

        return (
          '<div class="project-card' + selected + '" data-select-project="' + U.escapeHtml(p.id) + '" style="--proj-color:' + U.escapeHtml(p.color) + ';--proj-glow:' + hexToRgba(p.color, 0.16) + '">' +
            '<div class="project-card-head">' +
              '<div class="project-identity">' +
                '<div class="project-icon-box" style="background:' + hexToRgba(p.color, 0.13) + ';color:' + U.escapeHtml(p.color) + ';border-color:' + hexToRgba(p.color, 0.28) + '">' + U.escapeHtml(getProjectGlyph(p)) + '</div>' +
                '<div style="min-width:0">' +
                  '<div class="project-name">' + U.escapeHtml(p.name) + '</div>' +
                  '<div class="project-id-code">' + U.escapeHtml(p.id) + '</div>' +
                '</div>' +
              '</div>' +
              '<div class="project-card-actions">' +
                '<button type="button" class="icon-btn icon-btn-sm" data-edit-project="' + U.escapeHtml(p.id) + '" title="编辑项目">' + SVG.edit + '</button>' +
                '<button type="button" class="icon-btn icon-btn-sm" data-delete-project="' + U.escapeHtml(p.id) + '"' + (isMisc ? ' disabled title="系统默认分类不可删除"' : ' title="删除项目"') + '>' + SVG.trash + '</button>' +
              '</div>' +
            '</div>' +
            '<p class="project-desc">' + U.escapeHtml(p.description || '暂无简介') + '</p>' +
            '<div class="project-progress-wrap">' +
              '<div class="project-progress-meta"><span>闭环进度</span><span>' + rate + '% (' + done + '/' + total + ')</span></div>' +
              '<div class="progress-track"><div class="progress-fill" style="width:' + rate + '%;background:' + U.escapeHtml(p.color) + '"></div></div>' +
            '</div>' +
            '<div class="project-metrics-row">' +
              '<div class="proj-metric"><div class="proj-metric-val">' + total + '</div><div class="proj-metric-lbl">总任务</div></div>' +
              '<div class="proj-metric"><div class="proj-metric-val" style="color:var(--amber)">' + openCnt + '</div><div class="proj-metric-lbl">待完成</div></div>' +
              '<div class="proj-metric"><div class="proj-metric-val">' + U.formatHoursCompact(mins) + '</div><div class="proj-metric-lbl">投入时长</div></div>' +
              '<div class="proj-metric"><div class="proj-metric-val" style="color:var(--accent-hover)">' + reports + '</div><div class="proj-metric-lbl">报告</div></div>' +
            '</div>' +
          '</div>'
        );
      })
      .join('');
  }

  async function loadProjectDetail(projectId) {
    state.selectedProjectId = projectId;
    renderProjectsGrid();
    state.projectDetailLoading = true;
    renderProjectDetail();

    try {
      const [tasksRes, reportsRes] = await Promise.all([
        apiFetch('/api/tasks?project_id=' + encodeURIComponent(projectId) + '&limit=200'),
        apiFetch('/api/reports?project_id=' + encodeURIComponent(projectId)),
      ]);
      state.projectTasks = (tasksRes && tasksRes.tasks) || [];
      state.projectReports = (reportsRes && reportsRes.reports) || [];
      state.projectDetailLoading = false;
      renderProjectDetail();
    } catch (err) {
      state.projectDetailLoading = false;
      showToast('加载项目详情失败: ' + err.message, 'error');
    }
  }

  function renderProjectDetail() {
    const panel = document.getElementById('project-detail-panel');
    if (!panel) return;
    const p = getProject(state.selectedProjectId);
    const kws = parseJsonArray(p.match_keywords);

    let bodyHtml = '';
    if (state.projectDetailLoading) {
      bodyHtml = '<div class="skeleton-stack"><div class="skeleton-block"></div></div>';
    } else if (state.projectSubTab === 'reports') {
      if (!state.projectReports.length) {
        bodyHtml =
          '<div class="empty-state compact">' +
            '<div class="empty-title">该项目下暂无沉淀报告</div>' +
            '<div class="empty-actions"><button type="button" class="btn btn-primary btn-sm" data-project-add-report="' + U.escapeHtml(p.id) + '">+ 为该项目上传报告</button></div>' +
          '</div>';
      } else {
        bodyHtml =
          '<div class="day-reports-grid">' +
          state.projectReports
            .map(function (r) {
              const fmt = (r.format || 'markdown').toLowerCase();
              const fmtShort = fmt === 'html' ? 'HTML' : fmt === 'text' ? 'TXT' : 'MD';
              return (
                '<div class="day-report-card" data-open-report-drawer="' + U.escapeHtml(r.id) + '">' +
                  '<div class="day-report-card-top">' +
                    '<span class="meta-pill">' + U.escapeHtml(r.date) + '</span>' +
                    '<span class="fmt-pill">' + fmtShort + '</span>' +
                  '</div>' +
                  '<div class="day-report-title">' + U.escapeHtml(r.title) + '</div>' +
                  (r.snippet ? '<div class="day-report-snippet">' + U.escapeHtml(r.snippet) + '</div>' : '') +
                '</div>'
              );
            })
            .join('') +
          '</div>';
      }
    } else {
      const q = (state.projectFilterQ || '').trim().toLowerCase();
      const filtered = state.projectTasks.filter(function (t) {
        if (state.projectFilterStatus && t.status !== state.projectFilterStatus) return false;
        if (q) {
          const hay = ((t.title || '') + ' ' + (t.summary || '') + ' ' + (t.outcome || '')).toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

      if (!filtered.length) {
        bodyHtml =
          '<div class="empty-state compact">' +
            '<div class="empty-title">暂无匹配的项目任务</div>' +
            '<div class="empty-actions"><button type="button" class="btn btn-primary btn-sm" data-project-add-task="' + U.escapeHtml(p.id) + '">+ 为该项目记一笔</button></div>' +
          '</div>';
      } else {
        const byDate = {};
        filtered.forEach(function (t) {
          if (!byDate[t.date]) byDate[t.date] = [];
          byDate[t.date].push(t);
        });
        const dates = Object.keys(byDate).sort(function (a, b) { return b.localeCompare(a); });
        bodyHtml = dates
          .map(function (d) {
            const list = byDate[d];
            return (
              '<div class="project-date-group">' +
                '<div class="project-date-heading">' +
                  '<button type="button" class="date-jump-btn" data-jump-date="' + d + '">' + d + ' · ' + getWeekdayZh(d) + ' ↗</button>' +
                  '<span class="meta-pill">' + list.length + ' 项</span>' +
                '</div>' +
                '<div class="project-group-cards">' +
                  list.map(function (t) { return renderTaskCardHtml(t, true); }).join('') +
                '</div>' +
              '</div>'
            );
          })
          .join('');
      }
    }

    panel.innerHTML =
      '<div class="project-detail-head">' +
        '<div>' +
          '<div style="display:flex;align-items:center;gap:10px">' +
            '<span class="project-icon-box project-icon-box-sm" style="background:' + hexToRgba(p.color, 0.13) + ';color:' + U.escapeHtml(p.color) + ';border-color:' + hexToRgba(p.color, 0.28) + '">' + U.escapeHtml(getProjectGlyph(p)) + '</span>' +
            '<h2 style="margin:0;font-size:17px;font-weight:700">' + U.escapeHtml(p.name) + '</h2>' +
            '<span class="meta-pill" style="color:' + U.escapeHtml(p.color) + '">' + U.escapeHtml(p.id) + '</span>' +
          '</div>' +
          (p.description ? '<p style="margin:5px 0 0;font-size:12.5px;color:var(--text-secondary)">' + U.escapeHtml(p.description) + '</p>' : '') +
          (kws.length
            ? '<div class="project-keywords-bar"><span style="font-size:11px;color:var(--text-muted)">关键词:</span>' +
              kws.map(function (k) { return '<span class="tag-pill">' + U.escapeHtml(k) + '</span>'; }).join('') +
              '</div>'
            : '') +
        '</div>' +
        '<div style="display:flex;gap:6px;flex-wrap:wrap">' +
          '<button type="button" class="btn btn-primary btn-sm" data-project-add-task="' + U.escapeHtml(p.id) + '">+ 记一笔</button>' +
          '<button type="button" class="btn btn-secondary btn-sm" data-project-add-report="' + U.escapeHtml(p.id) + '">+ 添加报告</button>' +
          '<button type="button" class="btn btn-ai btn-sm" data-project-rollup="' + U.escapeHtml(p.id) + '">' + SVG.spark + '<span>AI 总结</span></button>' +
        '</div>' +
      '</div>' +
      '<div class="project-detail-toolbar">' +
        '<div class="segmented-control segmented-sm">' +
          '<button type="button" class="seg-btn' + (state.projectSubTab === 'timeline' ? ' is-active' : '') + '" data-proj-subtab="timeline">项目时间线 (' + state.projectTasks.length + ')</button>' +
          '<button type="button" class="seg-btn' + (state.projectSubTab === 'reports' ? ' is-active' : '') + '" data-proj-subtab="reports">项目报告 (' + state.projectReports.length + ')</button>' +
        '</div>' +
        (state.projectSubTab === 'timeline'
          ? '<div style="display:flex;gap:8px;flex-wrap:wrap">' +
              '<select id="proj-detail-status" class="form-select form-select-sm">' +
                '<option value=""' + (state.projectFilterStatus === '' ? ' selected' : '') + '>全部状态</option>' +
                '<option value="todo"' + (state.projectFilterStatus === 'todo' ? ' selected' : '') + '>未开始</option>' +
                '<option value="in_progress"' + (state.projectFilterStatus === 'in_progress' ? ' selected' : '') + '>进行中</option>' +
                '<option value="blocked"' + (state.projectFilterStatus === 'blocked' ? ' selected' : '') + '>阻塞</option>' +
                '<option value="done"' + (state.projectFilterStatus === 'done' ? ' selected' : '') + '>已闭环</option>' +
              '</select>' +
              '<input type="text" id="proj-detail-q" class="form-input form-input-sm" placeholder="筛选该项目任务..." value="' + U.escapeHtml(state.projectFilterQ) + '" />' +
            '</div>'
          : '') +
      '</div>' +
      bodyHtml;
  }

  // =========================================================================
  // VIEW 3: Embedded Reports Vault (Split-Pane Master-Detail Studio)
  // =========================================================================

  async function loadReportsList() {
    state.reportsLoading = true;
    renderReportsListPane();
    const params = new URLSearchParams();
    if (state.reportsFilters.project_id) params.set('project_id', state.reportsFilters.project_id);
    if (state.reportsFilters.from) params.set('from', state.reportsFilters.from);
    if (state.reportsFilters.to) params.set('to', state.reportsFilters.to);
    if (state.reportsFilters.q) params.set('q', state.reportsFilters.q);

    try {
      const res = await apiFetch('/api/reports?' + params.toString());
      state.reportsList = (res && res.reports) || [];
      state.reportsLoading = false;
      renderReportsListPane();

      if (state.selectedReportId) {
        const stillExists = state.reportsList.some(function (r) {
          return r.id === state.selectedReportId;
        });
        if (stillExists) {
          selectVaultReport(state.selectedReportId, true);
        } else {
          state.selectedReportId = state.reportsList[0] ? state.reportsList[0].id : null;
          if (state.selectedReportId) selectVaultReport(state.selectedReportId);
          else {
            state.selectedReportFull = null;
            renderReportsViewerPane();
          }
        }
      } else if (state.reportsList.length) {
        selectVaultReport(state.reportsList[0].id);
      } else {
        state.selectedReportFull = null;
        renderReportsViewerPane();
      }
    } catch (err) {
      state.reportsLoading = false;
      showToast('加载报告库失败: ' + err.message, 'error');
    }
  }

  function renderReportsListPane() {
    const pane = document.getElementById('reports-list-pane');
    if (!pane) return;
    if (state.reportsLoading) {
      pane.innerHTML = '<div class="skeleton-stack"><div class="skeleton-block"></div><div class="skeleton-block"></div></div>';
      return;
    }
    if (!state.reportsList.length) {
      pane.innerHTML =
        '<div class="empty-state compact">' +
          '<div class="empty-icon">' + SVG.docLg + '</div>' +
          '<div class="empty-title">暂无匹配报告</div>' +
        '</div>';
      return;
    }

    pane.innerHTML = state.reportsList
      .map(function (r) {
        const p = getProject(r.project_id);
        const active = r.id === state.selectedReportId ? ' is-active' : '';
        const fmt = (r.format || 'markdown').toLowerCase();
        const fmtShort = fmt === 'html' ? 'HTML' : fmt === 'text' ? 'TXT' : 'MD';
        return (
          '<button type="button" class="report-list-item' + active + '" data-select-vault-report="' + U.escapeHtml(r.id) + '">' +
            '<div class="report-list-top">' +
              renderProjPillHtml(p, 'font-size:11px;padding:1px 6px') +
              '<span class="fmt-pill">' + fmtShort + '</span>' +
            '</div>' +
            '<div class="report-list-title">' + U.escapeHtml(r.title) + '</div>' +
            '<div class="report-list-meta">' +
              '<span>' + U.escapeHtml(r.date) + '</span>' +
              '<span>·</span>' +
              '<span>' + U.formatChars(r.char_count || (r.snippet || '').length) + '</span>' +
            '</div>' +
            (r.task_title ? '<div class="report-list-task">↳ ' + U.escapeHtml(r.task_title) + '</div>' : '') +
          '</button>'
        );
      })
      .join('');
  }

  async function selectVaultReport(reportId, keepDraftIfSame) {
    state.selectedReportId = reportId;
    renderReportsListPane();
    const pane = document.getElementById('reports-viewer-pane');
    if (pane && !keepDraftIfSame) {
      pane.innerHTML = '<div style="padding:20px"><div class="skeleton-block"></div></div>';
    }
    try {
      const res = await apiFetch('/api/reports/' + encodeURIComponent(reportId));
      const full = res && res.report;
      if (!full) return;
      state.selectedReportFull = full;
      if (!keepDraftIfSame || !state.reportDirty) {
        state.reportDraft = full.content || '';
        state.reportDirty = false;
      }
      renderReportsViewerPane();
    } catch (err) {
      showToast('读取报告全文失败: ' + err.message, 'error');
    }
  }

  function renderReportStudioInto(container, opts) {
    // Shared renderer for both Vault Right Pane and Slide-Over Report Drawer
    const r = opts.report;
    const mode = opts.mode;
    const draft = opts.draft;
    const dirty = opts.dirty;
    const scope = opts.scope; // 'vault' or 'drawer'
    const p = getProject(r.project_id);
    const fmt = (r.format || 'markdown').toLowerCase();
    const isHtml = fmt === 'html';

    const modeButtons = isHtml
      ? '<button type="button" class="seg-btn' + (mode === 'preview' ? ' is-active' : '') + '" data-rep-mode="' + scope + ':preview">沙箱预览</button>' +
        '<button type="button" class="seg-btn' + (mode === 'edit' ? ' is-active' : '') + '" data-rep-mode="' + scope + ':edit">源码编辑</button>' +
        '<button type="button" class="seg-btn' + (mode === 'split' ? ' is-active' : '') + '" data-rep-mode="' + scope + ':split">分屏对照</button>'
      : '<button type="button" class="seg-btn' + (mode === 'preview' ? ' is-active' : '') + '" data-rep-mode="' + scope + ':preview">预览模式</button>' +
        '<button type="button" class="seg-btn' + (mode === 'edit' ? ' is-active' : '') + '" data-rep-mode="' + scope + ':edit">编辑模式</button>' +
        '<button type="button" class="seg-btn' + (mode === 'split' ? ' is-active' : '') + '" data-rep-mode="' + scope + ':split">分屏对照</button>';

    const headerHtml =
      '<div class="viewer-header">' +
        '<div style="min-width:0;flex:1">' +
          '<h2 class="viewer-title">' + U.escapeHtml(r.title) + '</h2>' +
          '<div class="viewer-meta-bar">' +
            renderProjPillHtml(p) +
            '<button type="button" class="date-jump-btn" data-jump-date="' + U.escapeHtml(r.date) + '">' + U.escapeHtml(r.date) + ' ↗</button>' +
            '<span class="fmt-pill">' + U.escapeHtml(fmt.toUpperCase()) + '</span>' +
            '<span>' + U.formatChars(draft.length) + '</span>' +
            (r.updated_at ? '<span>' + U.escapeHtml(formatTimestampShort(r.updated_at)) + '</span>' : '') +
          '</div>' +
        '</div>' +
        (scope === 'drawer'
          ? '<div style="display:flex;gap:6px;align-items:center">' +
              '<button type="button" class="btn btn-ghost btn-xs" data-open-in-vault="' + U.escapeHtml(r.id) + '">在报告库打开 ↗</button>' +
              '<button type="button" class="icon-btn icon-btn-sm" data-close-drawer="report-drawer" aria-label="关闭">' + SVG.close + '</button>' +
            '</div>'
          : '') +
      '</div>';

    const toolbarHtml =
      '<div class="viewer-toolbar">' +
        '<div class="segmented-control segmented-sm">' + modeButtons + '</div>' +
        '<div class="viewer-actions">' +
          '<button type="button" class="btn ' + (dirty ? 'btn-primary' : 'btn-secondary') + ' btn-xs" data-rep-save="' + scope + '"' + (dirty ? '' : ' disabled') + '>' +
            (dirty ? '<span class="dirty-dot"></span> ' : '') + '保存修改' +
          '</button>' +
          '<button type="button" class="btn btn-secondary btn-xs" data-rep-copy="' + scope + '">复制全文</button>' +
          '<button type="button" class="btn btn-secondary btn-xs" data-rep-download="' + scope + '">下载</button>' +
          '<button type="button" class="btn btn-ghost btn-xs" data-rep-meta="' + U.escapeHtml(r.id) + '">元数据</button>' +
          '<button type="button" class="btn btn-danger-ghost btn-xs" data-rep-delete="' + U.escapeHtml(r.id) + '">删除</button>' +
        '</div>' +
      '</div>';

    function renderPreviewHtml() {
      if (isHtml) {
        return (
          '<div class="sandbox-iframe-wrap">' +
            '<div class="sandbox-notice">' + SVG.lock + '<span>沙箱预览 · 已禁用脚本与跨域访问</span></div>' +
            '<iframe class="report-sandbox-iframe" sandbox="" referrerpolicy="no-referrer" data-sandbox-iframe="' + scope + '"></iframe>' +
          '</div>'
        );
      }
      if (fmt === 'text') {
        return '<pre class="code-export-preview">' + U.escapeHtml(draft) + '</pre>';
      }
      return (
        '<div class="report-render-pad md-prose" data-live-md-preview="' + scope + '">' +
        (draft.trim()
          ? U.renderMarkdown(draft)
          : '<div class="empty-state compact"><div class="empty-desc">暂无正文</div></div>') +
        '</div>'
      );
    }

    let bodyHtml = '';
    if (mode === 'preview') {
      bodyHtml = '<div class="viewer-body">' + renderPreviewHtml() + '</div>';
    } else if (mode === 'edit') {
      bodyHtml =
        '<div class="viewer-body">' +
          '<textarea class="report-editor-textarea" data-rep-editor="' + scope + '" spellcheck="false">' +
            U.escapeHtml(draft) +
          '</textarea>' +
        '</div>';
    } else {
      bodyHtml =
        '<div class="viewer-body is-split">' +
          '<div class="viewer-split-col">' +
            '<textarea class="report-editor-textarea" data-rep-editor="' + scope + '" spellcheck="false">' +
              U.escapeHtml(draft) +
            '</textarea>' +
          '</div>' +
          '<div class="viewer-split-col">' + renderPreviewHtml() + '</div>' +
        '</div>';
    }

    container.innerHTML = headerHtml + toolbarHtml + bodyHtml;

    // Safely assign HTML srcdoc via DOM property (never string-interpolated)
    if (isHtml && (mode === 'preview' || mode === 'split')) {
      const iframe = container.querySelector('[data-sandbox-iframe="' + scope + '"]');
      if (iframe) iframe.srcdoc = draft || '';
    }
  }

  function renderReportsViewerPane() {
    const pane = document.getElementById('reports-viewer-pane');
    if (!pane) return;
    if (!state.selectedReportFull) {
      pane.innerHTML =
        '<div class="empty-state compact" style="margin:auto">' +
          '<div class="empty-icon">' + SVG.docLg + '</div>' +
          '<div class="empty-title">选择左侧报告</div>' +
        '</div>';
      return;
    }
    renderReportStudioInto(pane, {
      report: state.selectedReportFull,
      mode: state.reportViewMode,
      draft: state.reportDraft,
      dirty: state.reportDirty,
      scope: 'vault',
    });
  }

  async function saveInlineReport(scope) {
    const isDrawer = scope === 'drawer';
    const report = isDrawer ? state.drawerReport.report : state.selectedReportFull;
    const draft = isDrawer ? state.drawerReport.draft : state.reportDraft;
    if (!report) return;

    try {
      const res = await apiFetch('/api/reports/' + encodeURIComponent(report.id), {
        method: 'PATCH',
        body: { content: draft },
      });
      const updated = (res && res.report) || Object.assign({}, report, { content: draft });
      if (isDrawer) {
        state.drawerReport.report = updated;
        state.drawerReport.draft = updated.content || draft;
        state.drawerReport.dirty = false;
        renderReportDrawer();
      } else {
        state.selectedReportFull = updated;
        state.reportDraft = updated.content || draft;
        state.reportDirty = false;
        renderReportsViewerPane();
      }
      showToast('报告修改已保存', 'success');
      if (state.activeView === 'reports') loadReportsList();
      if (state.activeView === 'timeline') loadDay(state.selectedDate);
      if (state.activeView === 'open') loadOpenTasks(true);
    } catch (err) {
      showToast('保存报告失败: ' + err.message, 'error');
    }
  }

  // =========================================================================
  // Slide-Over Report Reader / Editor Drawer
  // =========================================================================

  async function openReportDrawer(reportId) {
    openDrawer('report-drawer');
    const head = document.getElementById('report-drawer-header');
    const body = document.getElementById('report-drawer-body');
    if (head) head.style.display = 'none';
    if (body) {
      body.innerHTML = '<div style="padding:24px"><div class="skeleton-block"></div></div>';
    }
    try {
      const res = await apiFetch('/api/reports/' + encodeURIComponent(reportId));
      const full = res && res.report;
      if (!full) throw new Error('报告不存在');
      state.drawerReport = {
        report: full,
        mode: 'preview',
        draft: full.content || '',
        dirty: false,
      };
      renderReportDrawer();
    } catch (err) {
      showToast('打开报告失败: ' + err.message, 'error');
      closeAllDrawers();
    }
  }

  function renderReportDrawer() {
    const body = document.getElementById('report-drawer-body');
    if (!body || !state.drawerReport.report) return;
    renderReportStudioInto(body, {
      report: state.drawerReport.report,
      mode: state.drawerReport.mode,
      draft: state.drawerReport.draft,
      dirty: state.drawerReport.dirty,
      scope: 'drawer',
    });
  }

  // =========================================================================
  // VIEW 4: AI Month-End Rollup & Export Studio
  // =========================================================================

  function applyRollupQuickRange(rangeKey) {
    state.rollup.rangeKey = rangeKey;
    const now = new Date();
    const today = todayStr();
    let from = today;
    let to = today;

    if (rangeKey === 'this_month') {
      const r = getMonthRange(now.getFullYear(), now.getMonth());
      from = r.from;
      to = r.to;
    } else if (rangeKey === 'last_month') {
      const r = getMonthRange(now.getFullYear(), now.getMonth() - 1);
      from = r.from;
      to = r.to;
    } else if (rangeKey === 'last_7') {
      from = shiftDate(today, -6);
      to = today;
    } else if (rangeKey === 'last_30') {
      from = shiftDate(today, -29);
      to = today;
    } else if (rangeKey === 'today') {
      from = today;
      to = today;
    }

    state.rollup.from = from;
    state.rollup.to = to;

    const fromEl = document.getElementById('rollup-from');
    const toEl = document.getElementById('rollup-to');
    if (fromEl) fromEl.value = from;
    if (toEl) toEl.value = to;

    document.querySelectorAll('#rollup-quick-ranges .chip-btn').forEach(function (b) {
      b.classList.toggle('is-active', b.getAttribute('data-range') === rangeKey);
    });

    loadRollupExport();
  }

  async function loadRollupExport() {
    const previewEl = document.getElementById('rollup-export-preview');
    const teleEl = document.getElementById('rollup-telemetry');
    if (previewEl) {
      previewEl.innerHTML = '<div style="padding:16px"><div class="skeleton-block"></div></div>';
    }
    state.rollup.exportLoading = true;

    const params = new URLSearchParams();
    params.set('from', state.rollup.from);
    params.set('to', state.rollup.to);
    if (state.rollup.project_id) params.set('project_id', state.rollup.project_id);
    params.set('format', state.rollup.format);
    params.set('include_reports', state.rollup.include_reports ? '1' : '0');
    params.set('envelope', '1');

    try {
      const res = await apiFetch('/api/export?' + params.toString());
      let envelope = null;
      if (res && typeof res === 'object' && typeof res.content === 'string') {
        envelope = res;
      } else if (typeof res === 'string') {
        envelope = {
          filename: 'worklog-' + state.rollup.from + '-to-' + state.rollup.to + '.md',
          format: state.rollup.format,
          content: res,
          stats: {},
        };
      } else {
        envelope = {
          filename: 'worklog-' + state.rollup.from + '-to-' + state.rollup.to + '.json',
          format: 'json',
          content: JSON.stringify(res, null, 2),
          stats: {},
        };
      }
      state.rollup.exportEnvelope = envelope;
      state.rollup.exportLoading = false;
      renderRollupExportPreview();
    } catch (err) {
      state.rollup.exportLoading = false;
      if (teleEl) teleEl.textContent = '加载失败';
      if (previewEl) {
        previewEl.innerHTML =
          '<div class="empty-state compact"><div class="empty-title">导出生成失败</div><div class="empty-desc">' +
          U.escapeHtml(err.message) +
          '</div></div>';
      }
    }
  }

  function renderRollupExportPreview() {
    const previewEl = document.getElementById('rollup-export-preview');
    const teleEl = document.getElementById('rollup-telemetry');
    const env = state.rollup.exportEnvelope;
    if (!previewEl || !env) return;

    const content = env.content || '';
    const stats = env.stats || {};
    const tokens = U.estimateTokens(content);

    if (teleEl) {
      const chips = [];
      if (stats.total_tasks !== undefined) chips.push('<span class="meta-pill">' + stats.total_tasks + ' 任务</span>');
      if (stats.total_minutes !== undefined) chips.push('<span class="meta-pill">' + U.formatHoursCompact(stats.total_minutes) + '</span>');
      if (stats.total_reports !== undefined) chips.push('<span class="meta-pill">' + stats.total_reports + ' 报告</span>');
      chips.push('<span class="meta-pill">' + content.length.toLocaleString() + ' 字符</span>');
      chips.push('<span class="meta-pill is-ai">~' + tokens.toLocaleString() + ' tokens</span>');
      teleEl.innerHTML = chips.join('');
    }

    if (state.rollup.previewMode === 'rendered' && state.rollup.format !== 'json') {
      previewEl.innerHTML = '<div class="report-render-pad md-prose">' + U.renderMarkdown(content) + '</div>';
    } else {
      previewEl.innerHTML = '<pre class="code-export-preview">' + U.escapeHtml(content) + '</pre>';
    }
  }

  async function generateServerAiSummary() {
    const btn = document.getElementById('btn-ai-generate');
    const body = document.getElementById('ai-result-body');
    const bar = document.getElementById('ai-result-toolbar');
    state.rollup.aiLoading = true;
    if (btn) btn.disabled = true;
    if (bar) bar.hidden = true;
    if (body) {
      body.innerHTML =
        '<div class="skeleton-stack"><div class="skeleton-block"></div><div class="skeleton-block"></div></div>' +
        '<p style="text-align:center;font-size:12.5px;color:var(--text-muted);margin-top:12px">正在聚合区间记录并提炼总结，请稍候...</p>';
    }

    try {
      const payload = {
        from: state.rollup.from,
        to: state.rollup.to,
        style: state.rollup.aiStyle,
      };
      if (state.rollup.project_id) payload.project_id = state.rollup.project_id;
      const res = await apiFetch('/api/ai/monthly-summary', {
        method: 'POST',
        body: payload,
      });
      state.rollup.aiResult = res;
      state.rollup.aiLoading = false;
      if (btn) btn.disabled = false;
      renderServerAiResult();
      showToast(res && res.ai_refined ? '服务端 AI 总结已生成' : '已按结构化模板生成阶段总结', 'success');
    } catch (err) {
      state.rollup.aiLoading = false;
      if (btn) btn.disabled = false;
      if (body) {
        body.innerHTML =
          '<div class="empty-state compact"><div class="empty-title">生成失败</div><div class="empty-desc">' +
          U.escapeHtml(err.message) +
          '</div></div>';
      }
      showToast('AI 总结生成失败: ' + err.message, 'error');
    }
  }

  function renderServerAiResult() {
    const res = state.rollup.aiResult;
    const bar = document.getElementById('ai-result-toolbar');
    const body = document.getElementById('ai-result-body');
    if (!res || !bar || !body) return;

    const md = res.markdown || '';
    bar.hidden = false;
    bar.innerHTML =
      '<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">' +
        (res.ai_refined
          ? '<span class="meta-pill is-ai">AI 智能提炼</span>'
          : '<span class="meta-pill">规则模板</span>') +
        '<span class="meta-pill">' + md.length.toLocaleString() + ' 字</span>' +
      '</div>' +
      '<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">' +
        '<div class="segmented-control segmented-sm">' +
          '<button type="button" class="seg-btn' + (state.rollup.aiViewMode === 'rendered' ? ' is-active' : '') + '" data-ai-view="rendered">渲染</button>' +
          '<button type="button" class="seg-btn' + (state.rollup.aiViewMode === 'raw' ? ' is-active' : '') + '" data-ai-view="raw">源码</button>' +
        '</div>' +
        '<button type="button" class="btn btn-secondary btn-xs" id="btn-ai-copy">复制</button>' +
        '<button type="button" class="btn btn-secondary btn-xs" id="btn-ai-download">下载 .md</button>' +
        '<button type="button" class="btn btn-primary btn-xs" id="btn-ai-save-report">存为报告</button>' +
      '</div>';

    if (state.rollup.aiViewMode === 'raw') {
      body.innerHTML = '<pre class="code-export-preview">' + U.escapeHtml(md) + '</pre>';
    } else {
      body.innerHTML = '<div class="md-prose">' + U.renderMarkdown(md) + '</div>';
    }
  }

  async function saveAiSummaryAsReport() {
    const res = state.rollup.aiResult;
    if (!res || !res.markdown) return;
    const styleNames = { executive: '高管精炼版', detailed: '项目详述版', okr: 'OKR 复盘版' };
    const projName = state.rollup.project_id ? getProject(state.rollup.project_id).name + ' · ' : '';
    const title =
      projName +
      state.rollup.from +
      ' 至 ' +
      state.rollup.to +
      ' 阶段总结 (' +
      (styleNames[state.rollup.aiStyle] || '总结') +
      ')';

    try {
      await apiFetch('/api/reports', {
        method: 'POST',
        body: {
          date: state.rollup.to || todayStr(),
          project_id: state.rollup.project_id || 'misc',
          title: title,
          format: 'markdown',
          content: res.markdown,
        },
      });
      showToast('已归档至 Worklog 专属报告库', 'success');
      loadProjects();
    } catch (err) {
      showToast('归档报告失败: ' + err.message, 'error');
    }
  }

  // =========================================================================
  // Drawers & Modals Lifecycle
  // =========================================================================

  function openDrawer(drawerId) {
    closeAllDrawers();
    const backdrop = document.getElementById('drawer-backdrop');
    const drawer = document.getElementById(drawerId);
    if (backdrop) backdrop.hidden = false;
    if (drawer) {
      drawer.classList.add('is-open');
      drawer.setAttribute('aria-hidden', 'false');
    }
  }

  function closeAllDrawers() {
    const backdrop = document.getElementById('drawer-backdrop');
    if (backdrop) backdrop.hidden = true;
    document.querySelectorAll('.slide-drawer').forEach(function (d) {
      d.classList.remove('is-open');
      d.setAttribute('aria-hidden', 'true');
    });
  }

  function openModal(modalId) {
    closeAllModals();
    const backdrop = document.getElementById('modal-backdrop');
    const modal = document.getElementById(modalId);
    if (backdrop) backdrop.hidden = false;
    if (modal) modal.hidden = false;
  }

  function closeAllModals() {
    const backdrop = document.getElementById('modal-backdrop');
    if (backdrop) backdrop.hidden = true;
    document.querySelectorAll('.modal-dialog').forEach(function (m) {
      m.hidden = true;
    });
  }

  function openConfirmDialog(opts) {
    document.getElementById('mc-title').textContent = opts.title || '确认操作';
    document.getElementById('mc-message').textContent = opts.message || '';
    const extraWrap = document.getElementById('mc-extra-wrap');
    const extraCb = document.getElementById('mc-extra-checkbox');
    const extraLbl = document.getElementById('mc-extra-label');
    if (opts.extraCheckLabel) {
      extraWrap.hidden = false;
      extraCb.checked = Boolean(opts.extraChecked);
      extraLbl.textContent = opts.extraCheckLabel;
    } else {
      extraWrap.hidden = true;
      extraCb.checked = false;
    }
    const confirmBtn = document.getElementById('btn-mc-confirm');
    confirmBtn.textContent = opts.confirmText || '确认';
    state.confirmCallback = function () {
      return opts.onConfirm(extraCb.checked);
    };
    openModal('modal-confirm');
  }

  // =========================================================================
  // Task Drawer (Create / Edit)
  // =========================================================================

  function updateTaskDurationBadge() {
    const s = (document.getElementById('tf-start').value || '').trim();
    const e = (document.getElementById('tf-end').value || '').trim();
    const status = document.getElementById('tf-status').value || 'done';
    const badge = document.getElementById('tf-duration-badge');
    if (!badge) return;
    if (!s && !e) {
      if (status === 'todo') {
        badge.textContent = '待开始 · 未排时段';
        badge.style.color = 'var(--accent-hover)';
      } else {
        badge.textContent = '未填写时段';
        badge.style.color = 'var(--text-muted)';
      }
      return;
    }
    if (!s || !e) {
      badge.textContent = '请补全起止时间';
      badge.style.color = 'var(--amber)';
      return;
    }
    const mins = computeMinutesBetween(s, e);
    if (mins < 0) {
      badge.textContent = '结束时间早于开始时间';
      badge.style.color = 'var(--rose)';
    } else {
      badge.textContent = '耗时 ' + U.formatDuration(mins);
      badge.style.color = '';
    }
  }

  function updateTaskTagsPreview() {
    const val = document.getElementById('tf-tags').value || '';
    const wrap = document.getElementById('tf-tags-preview');
    if (!wrap) return;
    const tags = val
      .split(/[,，\s]+/)
      .map(function (s) { return s.trim().replace(/^#/, ''); })
      .filter(Boolean);
    wrap.innerHTML = tags
      .map(function (t) { return '<span class="tag-pill">#' + U.escapeHtml(t) + '</span>'; })
      .join('');
  }

  function setTaskDrawerStatus(status, userTriggered) {
    const prevStatus = document.getElementById('tf-status').value;
    const startEl = document.getElementById('tf-start');
    const endEl = document.getElementById('tf-end');
    const isEdit = Boolean(document.getElementById('tf-id').value.trim());

    document.getElementById('tf-status').value = status;
    document.querySelectorAll('#tf-status-group .seg-btn').forEach(function (b) {
      b.classList.toggle('is-active', b.getAttribute('data-status') === status);
    });

    const isTodo = status === 'todo';
    const startHint = document.getElementById('tf-start-opt-hint');
    const endHint = document.getElementById('tf-end-opt-hint');
    const noteHint = document.getElementById('tf-status-time-note');
    const clearBtn = document.getElementById('btn-tf-clear-time');

    if (startHint) startHint.hidden = !isTodo;
    if (endHint) endHint.hidden = !isTodo;
    if (noteHint) noteHint.hidden = !isTodo;
    if (clearBtn) clearBtn.hidden = !isTodo;

    if (userTriggered) {
      if (isTodo && !isEdit && !state.taskDrawerTimeTouched) {
        startEl.value = '';
        endEl.value = '';
      } else if (!isTodo && prevStatus === 'todo' && !startEl.value && !endEl.value) {
        const defRange = getDefaultTimeRange();
        startEl.value = defRange.start;
        endEl.value = defRange.end;
      }
    }

    startEl.required = !isTodo && !isEdit;
    endEl.required = !isTodo && !isEdit;
    updateTaskDurationBadge();
  }

  function openTaskDrawer(options) {
    const opts = options || {};
    const task = opts.task || null;
    const isEdit = Boolean(task);
    const initialStatus = isEdit ? task.status || 'done' : opts.status || 'done';
    const isNewTodo = !isEdit && initialStatus === 'todo';

    state.taskDrawerTimeTouched = false;

    document.getElementById('task-drawer-title').textContent = isEdit
      ? '编辑任务'
      : isNewTodo
      ? '新增待办'
      : '记录任务';
    document.getElementById('task-drawer-subtitle').textContent = isEdit
      ? '手动编辑受保护'
      : isNewTodo
      ? '待办目标 · 时段可选'
      : '时间段 · 交付物 · 标签';

    document.getElementById('tf-id').value = isEdit ? task.id : '';
    document.getElementById('tf-date').value = isEdit
      ? task.date
      : opts.date || (state.activeView === 'timeline' ? state.selectedDate : todayStr());

    const defRange = getDefaultTimeRange();
    if (isEdit) {
      document.getElementById('tf-start').value = task.start_time || '';
      document.getElementById('tf-end').value = task.end_time || '';
    } else if (isNewTodo) {
      document.getElementById('tf-start').value = '';
      document.getElementById('tf-end').value = '';
    } else {
      document.getElementById('tf-start').value = opts.start_time !== undefined ? opts.start_time : defRange.start;
      document.getElementById('tf-end').value = opts.end_time !== undefined ? opts.end_time : defRange.end;
    }

    document.getElementById('tf-title').value = isEdit ? task.title || '' : '';
    document.getElementById('tf-project').value = isEdit
      ? task.project_id
      : opts.project_id || (state.projects[0] ? state.projects[0].id : 'misc');
    document.getElementById('tf-source').value = isEdit ? task.source || 'manual' : 'manual';
    document.getElementById('tf-category').value = isEdit ? task.category || 'feature' : 'feature';
    setTaskDrawerStatus(initialStatus, false);

    document.getElementById('tf-summary').value = isEdit ? task.summary || '' : '';
    document.getElementById('tf-outcome').value = isEdit ? task.outcome || '' : '';
    document.getElementById('tf-tags').value = isEdit ? parseJsonArray(task.tags).join(', ') : '';

    // Reset summary tab to edit
    document.getElementById('tf-summary').hidden = false;
    document.getElementById('tf-summary-preview').hidden = true;
    document.querySelectorAll('#tf-summary-tabs button').forEach(function (b) {
      b.classList.toggle('is-active', b.getAttribute('data-tab') === 'edit');
    });

    const delBtn = document.getElementById('btn-tf-delete');
    delBtn.hidden = !isEdit;
    delBtn.setAttribute('data-task-id', isEdit ? task.id : '');

    updateTaskDurationBadge();
    updateTaskTagsPreview();
    openDrawer('task-drawer');

    setTimeout(function () {
      document.getElementById('tf-title').focus();
    }, 120);
  }

  async function submitTaskForm(e) {
    e.preventDefault();
    const id = document.getElementById('tf-id').value.trim();
    const tagsRaw = document.getElementById('tf-tags').value || '';
    const tags = tagsRaw
      .split(/[,，]+/)
      .map(function (s) { return s.trim().replace(/^#/, ''); })
      .filter(Boolean);

    const status = document.getElementById('tf-status').value || 'done';
    const startVal = (document.getElementById('tf-start').value || '').trim();
    const endVal = (document.getElementById('tf-end').value || '').trim();

    const payload = {
      date: document.getElementById('tf-date').value,
      start_time: startVal,
      end_time: endVal,
      project_id: document.getElementById('tf-project').value,
      source: document.getElementById('tf-source').value,
      category: document.getElementById('tf-category').value,
      status: status,
      title: document.getElementById('tf-title').value.trim(),
      summary: document.getElementById('tf-summary').value,
      outcome: document.getElementById('tf-outcome').value.trim(),
      tags: tags,
    };

    if (!payload.title) {
      showToast('请填写任务标题', 'error');
      return;
    }

    if ((startVal && !endVal) || (!startVal && endVal)) {
      showToast('开始与结束时间请成对填写，或同时留空', 'error');
      return;
    }

    const submitBtn = document.getElementById('btn-tf-submit');
    submitBtn.disabled = true;

    try {
      if (id) {
        await apiFetch('/api/tasks/' + encodeURIComponent(id), {
          method: 'PATCH',
          body: payload,
        });
        showToast('任务已更新', 'success');
      } else {
        await apiFetch('/api/tasks', {
          method: 'POST',
          body: payload,
        });
        showToast(status === 'todo' ? '未开始任务已加入待办池' : '新任务已记录', 'success');
      }
      submitBtn.disabled = false;
      closeAllDrawers();
      await refreshAfterTaskMutation(payload.date);
    } catch (err) {
      submitBtn.disabled = false;
      showToast('保存任务失败: ' + err.message, 'error');
    }
  }

  function promptDeleteTask(taskId) {
    const task = findTaskById(taskId);
    const hasReports = task && Array.isArray(task.reports) && task.reports.length > 0;

    openConfirmDialog({
      title: '删除任务确认',
      message: '确定删除任务「' + ((task && task.title) || taskId) + '」吗？',
      extraCheckLabel: hasReports ? '同时删除关联的 ' + task.reports.length + ' 份内嵌报告' : null,
      extraChecked: false,
      confirmText: '确认删除',
      onConfirm: async function (deleteReports) {
        try {
          await apiFetch(
            '/api/tasks/' + encodeURIComponent(taskId) + '?delete_reports=' + (deleteReports ? '1' : '0'),
            { method: 'DELETE' }
          );
          closeAllModals();
          closeAllDrawers();
          showToast('任务已删除', 'success');
          await refreshAfterTaskMutation(task && task.date);
        } catch (err) {
          showToast('删除任务失败: ' + err.message, 'error');
        }
      },
    });
  }

  // =========================================================================
  // Daily Digest Edit, Regenerate, Quick Export & Delete Modals
  // =========================================================================

  function openDayEditModal() {
    const day = (state.dayData && state.dayData.day) || {};
    document.getElementById('mde-date-label').textContent =
      state.selectedDate + ' · ' + getWeekdayZh(state.selectedDate);
    document.getElementById('mde-title').value = day.title || '';
    document.getElementById('mde-overview').value = day.overview || '';
    document.getElementById('mde-highlights').value = parseJsonArray(day.highlights).join('\n');
    document.getElementById('mde-blockers').value = parseJsonArray(day.blockers).join('\n');
    document.getElementById('mde-ai-md').value = day.ai_summary_md || '';
    openModal('modal-day-edit');
  }

  async function submitDayEditForm(e) {
    e.preventDefault();
    const lines = function (id) {
      return (document.getElementById(id).value || '')
        .split('\n')
        .map(function (s) { return s.trim(); })
        .filter(Boolean);
    };
    const payload = {
      title: document.getElementById('mde-title').value.trim(),
      overview: document.getElementById('mde-overview').value.trim(),
      highlights: lines('mde-highlights'),
      blockers: lines('mde-blockers'),
      ai_summary_md: document.getElementById('mde-ai-md').value,
    };
    try {
      await apiFetch('/api/days/' + encodeURIComponent(state.selectedDate), {
        method: 'PUT',
        body: payload,
      });
      closeAllModals();
      showToast('日报摘要已保存', 'success');
      loadDay(state.selectedDate);
    } catch (err) {
      showToast('保存日报失败: ' + err.message, 'error');
    }
  }

  async function regenerateDailyReport() {
    const btn = document.getElementById('btn-day-regen');
    if (btn) {
      btn.disabled = true;
      btn.textContent = '整理中...';
    }
    try {
      const res = await apiFetch(
        '/api/days/' + encodeURIComponent(state.selectedDate) + '/regenerate',
        { method: 'POST' }
      );
      showToast(
        res && res.ai_refined ? 'AI 已重新整理当日日报' : '已基于当日任务重新生成结构化日报',
        'success'
      );
      loadDay(state.selectedDate);
      loadCalendar(state.calendarMonth);
    } catch (err) {
      showToast('重新整理日报失败: ' + err.message, 'error');
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = SVG.spark + '<span>AI 整理</span>';
      }
    }
  }

  function openDayDeleteModal() {
    const stats = (state.dayData && state.dayData.stats) || {};
    document.getElementById('mdd-date-label').textContent =
      state.selectedDate + ' · ' + getWeekdayZh(state.selectedDate);
    document.getElementById('mdd-stats-desc').textContent =
      '当前日期包含 ' +
      Number(stats.total_tasks || 0) +
      ' 项任务、' +
      Number(stats.report_count || 0) +
      ' 份关联报告。请选择删除范围：';
    const defaultRadio = document.querySelector('input[name="day-delete-mode"][value="0"]');
    if (defaultRadio) defaultRadio.checked = true;
    openModal('modal-day-delete');
  }

  async function confirmDayDelete() {
    const checked = document.querySelector('input[name="day-delete-mode"]:checked');
    const withTasks = checked ? checked.value : '0';
    try {
      const res = await apiFetch(
        '/api/days/' + encodeURIComponent(state.selectedDate) + '?with_tasks=' + withTasks,
        { method: 'DELETE' }
      );
      closeAllModals();
      const msg =
        withTasks === '1'
          ? '已清空当日日报（移除 ' + ((res && res.deleted_tasks) || 0) + ' 项任务、' + ((res && res.deleted_reports) || 0) + ' 份报告）'
          : '已删除当日日报摘要，任务与报告已保留';
      showToast(msg, 'success');
      loadOpenTasks(true);
      loadProjects();
      loadCalendar(state.calendarMonth);
      loadDay(state.selectedDate);
    } catch (err) {
      showToast('删除日报失败: ' + err.message, 'error');
    }
  }

  async function openDayExportModal() {
    state.dayExport.date = state.selectedDate;
    document.getElementById('mdex-date-label').textContent =
      state.selectedDate + ' · ' + getWeekdayZh(state.selectedDate);
    openModal('modal-day-export');
    loadDayExportContent();
  }

  async function loadDayExportContent() {
    const pre = document.getElementById('mdex-preview');
    if (pre) pre.textContent = '正在生成导出内容...';
    const d = state.dayExport.date;
    const fmt = state.dayExport.format;
    try {
      const res = await apiFetch(
        '/api/export?from=' + encodeURIComponent(d) +
          '&to=' + encodeURIComponent(d) +
          '&format=' + encodeURIComponent(fmt) +
          '&include_reports=1&envelope=1'
      );
      let env = null;
      if (res && typeof res === 'object' && typeof res.content === 'string') {
        env = res;
      } else if (typeof res === 'string') {
        env = { filename: 'worklog-' + d + '.md', format: fmt, content: res };
      } else {
        env = { filename: 'worklog-' + d + '.json', format: 'json', content: JSON.stringify(res, null, 2) };
      }
      state.dayExport.envelope = env;
      if (pre) pre.textContent = env.content || '(空)';
    } catch (err) {
      if (pre) pre.textContent = '导出失败: ' + err.message;
    }
  }

  // =========================================================================
  // Project Create / Edit / Delete Modal
  // =========================================================================

  function initProjectModalPickers() {
    const emojiGrid = document.getElementById('mp-emoji-grid');
    if (emojiGrid) {
      emojiGrid.innerHTML = PROJECT_EMOJIS.map(function (em) {
        return '<button type="button" class="emoji-btn" data-pick-emoji="' + em + '">' + em + '</button>';
      }).join('');
    }
    const swatches = document.getElementById('mp-color-swatches');
    if (swatches) {
      swatches.innerHTML = PROJECT_COLORS.map(function (hex) {
        return '<button type="button" class="swatch-btn" data-pick-color="' + hex + '" style="background:' + hex + '" title="' + hex + '"></button>';
      }).join('');
    }
  }

  function syncProjectColorUI(hex) {
    const safe = /^#[0-9a-fA-F]{6}$/.test(hex) ? hex : '#2c5be0';
    document.getElementById('mp-color').value = safe;
    document.getElementById('mp-color-native').value = safe;
    document.querySelectorAll('#mp-color-swatches .swatch-btn').forEach(function (b) {
      b.classList.toggle('is-active', b.getAttribute('data-pick-color').toLowerCase() === safe.toLowerCase());
    });
  }

  function openProjectModal(projectId) {
    const isEdit = Boolean(projectId);
    const p = isEdit ? getProject(projectId) : null;
    document.getElementById('mp-modal-title').textContent = isEdit ? '编辑项目' : '新建项目';
    document.getElementById('mp-id').value = isEdit ? p.id : '';
    document.getElementById('mp-name').value = isEdit ? p.name : '';
    document.getElementById('mp-sort').value = isEdit ? Number(p.sort_order || 50) : 50;
    document.getElementById('mp-desc').value = isEdit ? p.description || '' : '';
    document.getElementById('mp-icon').value = isEdit ? getProjectGlyph(p) : '◆';
    syncProjectColorUI(isEdit ? p.color || '#2c5be0' : '#2c5be0');
    document.getElementById('mp-keywords').value = isEdit ? parseJsonArray(p.match_keywords).join(', ') : '';
    openModal('modal-project');
    setTimeout(function () { document.getElementById('mp-name').focus(); }, 80);
  }

  async function submitProjectForm(e) {
    e.preventDefault();
    const id = document.getElementById('mp-id').value.trim();
    const kws = (document.getElementById('mp-keywords').value || '')
      .split(/[,，]+/)
      .map(function (s) { return s.trim(); })
      .filter(Boolean);
    const payload = {
      name: document.getElementById('mp-name').value.trim(),
      description: document.getElementById('mp-desc').value.trim(),
      icon: document.getElementById('mp-icon').value.trim() || '◆',
      color: document.getElementById('mp-color').value.trim() || '#2c5be0',
      sort_order: Number(document.getElementById('mp-sort').value) || 50,
      match_keywords: kws,
    };
    if (!payload.name) {
      showToast('请输入项目名称', 'error');
      return;
    }

    try {
      if (id) {
        await apiFetch('/api/projects/' + encodeURIComponent(id), {
          method: 'PATCH',
          body: payload,
        });
        showToast('项目分类已更新', 'success');
      } else {
        const res = await apiFetch('/api/projects', {
          method: 'POST',
          body: payload,
        });
        if (res && res.project && res.project.id) {
          state.selectedProjectId = res.project.id;
        }
        showToast('新项目分类已创建', 'success');
      }
      closeAllModals();
      await loadProjects();
      loadOpenTasks(true);
      if (state.activeView === 'projects') {
        renderProjectsGrid();
        if (state.selectedProjectId) loadProjectDetail(state.selectedProjectId);
      } else if (state.activeView === 'timeline') {
        renderCalendarSidebar();
        if (state.dayData) renderDailyView();
      }
    } catch (err) {
      showToast('保存项目失败: ' + err.message, 'error');
    }
  }

  function promptDeleteProject(projectId) {
    if (projectId === 'misc') {
      showToast('系统兜底分类「杂项」不可删除', 'error');
      return;
    }
    const p = getProject(projectId);
    openConfirmDialog({
      title: '删除项目分类确认',
      message:
        '确定删除项目「' + p.name + '」吗？该项目下的所有历史任务与报告将自动迁移至「杂项」，不会丢失数据。',
      confirmText: '确认删除并迁移',
      onConfirm: async function () {
        try {
          await apiFetch('/api/projects/' + encodeURIComponent(projectId), {
            method: 'DELETE',
          });
          closeAllModals();
          showToast('已删除项目「' + p.name + '」，关联记录已迁至「杂项」', 'success');
          if (state.selectedProjectId === projectId) state.selectedProjectId = 'misc';
          await loadProjects();
          loadOpenTasks(true);
          renderProjectsGrid();
          if (state.selectedProjectId) loadProjectDetail(state.selectedProjectId);
        } catch (err) {
          showToast('删除项目失败: ' + err.message, 'error');
        }
      },
    });
  }

  // =========================================================================
  // Report Create / Upload / Metadata Edit Modal
  // =========================================================================

  async function populateReportTaskOptions(dateStr, selectedTaskId) {
    const sel = document.getElementById('mr-task');
    if (!sel) return;
    sel.innerHTML = '<option value="">不关联具体任务</option>';
    if (!dateStr) return;
    try {
      const res = await apiFetch('/api/tasks?date=' + encodeURIComponent(dateStr) + '&limit=100');
      const tasks = (res && res.tasks) || [];
      tasks.forEach(function (t) {
        const opt = document.createElement('option');
        opt.value = t.id;
        opt.textContent = (t.start_time ? t.start_time + ' ' : '[待开始] ') + t.title;
        sel.appendChild(opt);
      });
      if (selectedTaskId) sel.value = selectedTaskId;
    } catch (_) {}
  }

  async function openReportCreateModal(opts) {
    const cfg = opts || {};
    const editId = cfg.editReportId || '';
    let existing = null;
    if (editId) {
      try {
        const res = await apiFetch('/api/reports/' + encodeURIComponent(editId));
        existing = res && res.report;
      } catch (err) {
        showToast('读取报告信息失败: ' + err.message, 'error');
        return;
      }
    }

    const isEdit = Boolean(existing);
    document.getElementById('mr-modal-title').textContent = isEdit
      ? '修改报告元数据与关联'
      : '新建 / 上传工作报告';
    document.getElementById('btn-mr-submit').textContent = isEdit ? '保存元数据' : '保存到报告库';
    document.getElementById('mr-id').value = isEdit ? existing.id : '';
    document.getElementById('mr-dropzone').hidden = isEdit;
    document.getElementById('mr-content-field').hidden = isEdit;

    const targetDate = isEdit ? existing.date : cfg.date || state.selectedDate || todayStr();
    document.getElementById('mr-title').value = isEdit ? existing.title || '' : '';
    document.getElementById('mr-date').value = targetDate;
    document.getElementById('mr-project').value = isEdit
      ? existing.project_id
      : cfg.project_id || (state.projects[0] ? state.projects[0].id : 'misc');
    document.getElementById('mr-format').value = isEdit ? existing.format || 'markdown' : 'markdown';
    document.getElementById('mr-content').value = isEdit ? existing.content || '' : '';
    document.getElementById('mr-content').required = !isEdit;

    openModal('modal-report-create');
    await populateReportTaskOptions(targetDate, isEdit ? existing.task_id : cfg.task_id || '');
  }

  function handleReportFileImport(file) {
    if (!file) return;
    const ext = (file.name.split('.').pop() || '').toLowerCase();
    let fmt = 'markdown';
    if (ext === 'html' || ext === 'htm') fmt = 'html';
    else if (ext === 'txt') fmt = 'text';

    const reader = new FileReader();
    reader.onload = function () {
      const text = String(reader.result || '');
      document.getElementById('mr-format').value = fmt;
      document.getElementById('mr-content').value = text;
      const titleInput = document.getElementById('mr-title');
      if (!titleInput.value.trim()) {
        titleInput.value = file.name.replace(/\.(md|markdown|html|htm|txt)$/i, '');
      }
      showToast('已导入文件「' + file.name + '」(' + U.formatChars(text.length) + ')', 'success');
    };
    reader.onerror = function () {
      showToast('读取本地文件失败', 'error');
    };
    reader.readAsText(file, 'utf-8');
  }

  async function submitReportCreateForm(e) {
    e.preventDefault();
    const id = document.getElementById('mr-id').value.trim();
    const taskVal = document.getElementById('mr-task').value.trim();
    const payload = {
      title: document.getElementById('mr-title').value.trim(),
      date: document.getElementById('mr-date').value,
      project_id: document.getElementById('mr-project').value,
      format: document.getElementById('mr-format').value,
      task_id: taskVal || null,
    };
    if (!id) {
      payload.content = document.getElementById('mr-content').value;
      if (!payload.content.trim()) {
        showToast('请填写或导入报告正文内容', 'error');
        return;
      }
    }
    if (!payload.title) {
      showToast('请填写报告标题', 'error');
      return;
    }

    try {
      if (id) {
        const res = await apiFetch('/api/reports/' + encodeURIComponent(id), {
          method: 'PATCH',
          body: payload,
        });
        const updated = res && res.report;
        if (updated) {
          if (state.selectedReportFull && state.selectedReportFull.id === id) {
            state.selectedReportFull = updated;
            renderReportsViewerPane();
          }
          if (state.drawerReport.report && state.drawerReport.report.id === id) {
            state.drawerReport.report = updated;
            renderReportDrawer();
          }
        }
        showToast('报告元数据已更新', 'success');
      } else {
        const res = await apiFetch('/api/reports', {
          method: 'POST',
          body: payload,
        });
        if (res && res.report && res.report.id && state.activeView === 'reports') {
          state.selectedReportId = res.report.id;
        }
        showToast('报告已保存到专属报告库', 'success');
      }
      closeAllModals();
      loadProjects();
      loadOpenTasks(true);
      if (state.activeView === 'reports') loadReportsList();
      if (state.activeView === 'timeline') {
        loadDay(state.selectedDate);
        loadCalendar(state.calendarMonth);
      }
      if (state.activeView === 'projects' && state.selectedProjectId) {
        loadProjectDetail(state.selectedProjectId);
      }
    } catch (err) {
      showToast('保存报告失败: ' + err.message, 'error');
    }
  }

  function promptDeleteReport(reportId) {
    openConfirmDialog({
      title: '删除报告确认',
      message: '确定从 Worklog 专属报告库中删除该报告吗？',
      confirmText: '确认删除',
      onConfirm: async function () {
        try {
          await apiFetch('/api/reports/' + encodeURIComponent(reportId), { method: 'DELETE' });
          closeAllModals();
          if (state.drawerReport.report && state.drawerReport.report.id === reportId) {
            closeAllDrawers();
          }
          if (state.selectedReportId === reportId) {
            state.selectedReportId = null;
            state.selectedReportFull = null;
          }
          showToast('报告已删除', 'success');
          loadProjects();
          loadOpenTasks(true);
          if (state.activeView === 'reports') loadReportsList();
          if (state.activeView === 'timeline') {
            loadDay(state.selectedDate);
            loadCalendar(state.calendarMonth);
          }
          if (state.activeView === 'projects' && state.selectedProjectId) {
            loadProjectDetail(state.selectedProjectId);
          }
        } catch (err) {
          showToast('删除报告失败: ' + err.message, 'error');
        }
      },
    });
  }

  // =========================================================================
  // Sync & Cache Ops Modal
  // =========================================================================

  function renderOpsModalBody() {
    const body = document.getElementById('ops-modal-body');
    if (!body) return;
    const st = state.syncStatus;
    if (!st) {
      body.innerHTML = '<div class="skeleton-block"></div>';
      return;
    }

    const storage = st.storage || {};
    const runs = st.runs || [];
    const lastCleanup = st.last_cleanup;

    const runsRows = runs.length
      ? runs
          .map(function (r) {
            const dates = parseJsonArray(r.target_dates).join(', ') || '—';
            const ok = r.status === 'ok';
            return (
              '<tr>' +
                '<td>' + U.escapeHtml(formatTimestampShort(r.run_at)) + '</td>' +
                '<td>' + U.escapeHtml(SYNC_MODE_LABEL[r.mode] || r.mode) + '</td>' +
                '<td>' + U.escapeHtml(dates) + '</td>' +
                '<td>+' + Number(r.tasks_upserted || 0) + '</td>' +
                '<td>+' + Number(r.reports_upserted || 0) + '</td>' +
                '<td>' + (r.ai_refined ? '是' : '—') + '</td>' +
                '<td style="color:' + (ok ? 'var(--emerald)' : 'var(--rose)') + '">' + U.escapeHtml(r.status + (r.message ? ' · ' + r.message : '')) + '</td>' +
              '</tr>'
            );
          })
          .join('')
      : '<tr><td colspan="7" style="text-align:center;padding:18px;color:var(--text-muted)">暂无同步运行记录</td></tr>';

    body.innerHTML =
      '<div class="ops-storage-grid">' +
        '<div class="ops-stat-card"><div class="ops-stat-label">数据库体积</div><div class="ops-stat-val">' + U.formatBytes(storage.db_bytes || 0) + '</div></div>' +
        '<div class="ops-stat-card"><div class="ops-stat-label">缓存占用</div><div class="ops-stat-val">' + U.formatBytes(storage.cache_bytes || 0) + '</div></div>' +
        '<div class="ops-stat-card"><div class="ops-stat-label">自动备份</div><div class="ops-stat-val">' + U.formatBytes(storage.backup_bytes || 0) + '</div></div>' +
        '<div class="ops-stat-card"><div class="ops-stat-label">磁盘可用</div><div class="ops-stat-val" style="color:var(--emerald)">' + Number(storage.disk_free_mb || 0).toLocaleString() + ' MB</div></div>' +
      '</div>' +
      '<div class="ops-meta-banner">' +
        '<span>服务端 AI 精炼引擎：<strong>' + (st.llm_configured ? '已就绪' : '未配置 (自动降级为结构化规则)') + '</strong></span>' +
        '<span style="color:var(--text-muted);font-family:var(--font-mono);font-size:11.5px">' +
          (lastCleanup && lastCleanup.at ? '上次清理: ' + U.escapeHtml(formatTimestampShort(lastCleanup.at)) : '自动清理策略: 保留 14 天内备份') +
        '</span>' +
      '</div>' +
      '<div class="ops-table-wrap">' +
        '<table class="ops-table">' +
          '<thead><tr><th>时间</th><th>模式</th><th>目标日期</th><th>任务</th><th>报告</th><th>AI 精炼</th><th>状态 / 说明</th></tr></thead>' +
          '<tbody>' + runsRows + '</tbody>' +
        '</table>' +
      '</div>';
  }

  async function runMaintenanceCleanup() {
    const btn = document.getElementById('btn-ops-cleanup');
    if (btn) btn.disabled = true;
    try {
      const res = await apiFetch('/api/maintenance/cleanup', { method: 'POST' });
      showToast(
        '清理完成：释放 ' +
          U.formatBytes((res && res.freed_bytes) || 0) +
          '，移除 ' +
          Number((res && res.removed_files) || 0) +
          ' 个过期文件，裁剪 ' +
          Number((res && res.pruned_runs) || 0) +
          ' 条旧日志',
        'success'
      );
      await loadSyncStatus(false);
    } catch (err) {
      showToast('缓存清理失败: ' + err.message, 'error');
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  // =========================================================================
  // Global Live Search Popover
  // =========================================================================

  const handleGlobalSearch = debounce(async function (query) {
    const pop = document.getElementById('global-search-popover');
    if (!pop) return;
    const q = (query || '').trim();
    if (!q) {
      pop.hidden = true;
      pop.innerHTML = '';
      return;
    }

    pop.hidden = false;
    pop.innerHTML = '<div class="search-pop-empty">正在检索全库记录...</div>';

    try {
      const [tasksRes, reportsRes] = await Promise.all([
        apiFetch('/api/tasks?q=' + encodeURIComponent(q) + '&limit=8'),
        apiFetch('/api/reports?q=' + encodeURIComponent(q)),
      ]);
      const tasks = (tasksRes && tasksRes.tasks) || [];
      const reports = ((reportsRes && reportsRes.reports) || []).slice(0, 6);

      if (!tasks.length && !reports.length) {
        pop.innerHTML = '<div class="search-pop-empty">未找到与「' + U.escapeHtml(q) + '」匹配的任务或报告</div>';
        return;
      }

      let html = '';
      if (tasks.length) {
        html += '<div class="search-pop-group-title">工作任务 (' + tasks.length + ')</div>';
        tasks.forEach(function (t) {
          const p = getProject(t.project_id);
          const st = STATUS_META[t.status] || STATUS_META.done;
          const timeText = hasScheduledTime(t)
            ? (t.start_time || '--:--') + '–' + (t.end_time || '--:--')
            : '待开始 · 未排时段';
          html +=
            '<button type="button" class="search-pop-item" data-search-jump-task="' + U.escapeHtml(t.date) + '|' + U.escapeHtml(t.id) + '">' +
              '<div class="search-pop-item-top">' +
                '<span class="search-pop-title">' + U.escapeHtml(t.title) + '</span>' +
                '<span class="search-pop-meta">' + U.escapeHtml(t.date) + '</span>' +
              '</div>' +
              '<div class="search-pop-meta">' +
                '<span class="proj-dot" style="background:' + U.escapeHtml(p.color) + '"></span>' +
                '<span style="color:' + U.escapeHtml(p.color) + '">' + U.escapeHtml(p.name) + '</span>' +
                '<span>·</span>' +
                '<span>' + U.escapeHtml(st.shortLabel) + '</span>' +
                '<span>·</span>' +
                '<span>' + U.escapeHtml(timeText) + '</span>' +
              '</div>' +
            '</button>';
        });
      }

      if (reports.length) {
        html += '<div class="search-pop-group-title">报告库 (' + reports.length + ')</div>';
        reports.forEach(function (r) {
          const p = getProject(r.project_id);
          html +=
            '<button type="button" class="search-pop-item" data-search-open-report="' + U.escapeHtml(r.id) + '">' +
              '<div class="search-pop-item-top">' +
                '<span class="search-pop-title" style="display:inline-flex;align-items:center;gap:6px">' + SVG.doc + '<span>' + U.escapeHtml(r.title) + '</span></span>' +
                '<span class="search-pop-meta">' + U.escapeHtml(r.date) + '</span>' +
              '</div>' +
              '<div class="search-pop-meta">' +
                '<span style="color:' + U.escapeHtml(p.color) + '">' + U.escapeHtml(p.name) + '</span>' +
                '<span>·</span>' +
                '<span>' + U.escapeHtml((r.format || 'MD').toUpperCase()) + '</span>' +
              '</div>' +
            '</button>';
        });
      }

      pop.innerHTML = html;
    } catch (err) {
      pop.innerHTML = '<div class="search-pop-empty">检索出错: ' + U.escapeHtml(err.message) + '</div>';
    }
  }, 220);

  // =========================================================================
  // Event Binding & Delegation
  // =========================================================================

  const updateLiveSplitPreview = debounce(function (scope, content) {
    if (scope === 'vault' && state.selectedReportFull) {
      const isHtml = (state.selectedReportFull.format || '').toLowerCase() === 'html';
      const pane = document.getElementById('reports-viewer-pane');
      if (!pane) return;
      if (isHtml) {
        const iframe = pane.querySelector('[data-sandbox-iframe="vault"]');
        if (iframe) iframe.srcdoc = content;
      } else {
        const mdEl = pane.querySelector('[data-live-md-preview="vault"]');
        if (mdEl) mdEl.innerHTML = U.renderMarkdown(content);
      }
    } else if (scope === 'drawer' && state.drawerReport.report) {
      const isHtml = (state.drawerReport.report.format || '').toLowerCase() === 'html';
      const body = document.getElementById('report-drawer-body');
      if (!body) return;
      if (isHtml) {
        const iframe = body.querySelector('[data-sandbox-iframe="drawer"]');
        if (iframe) iframe.srcdoc = content;
      } else {
        const mdEl = body.querySelector('[data-live-md-preview="drawer"]');
        if (mdEl) mdEl.innerHTML = U.renderMarkdown(content);
      }
    }
  }, 90);

  function bindEvents() {
    // Topbar Navigation
    document.querySelectorAll('.nav-tab').forEach(function (btn) {
      btn.addEventListener('click', function () {
        switchView(btn.getAttribute('data-view'));
      });
    });

    const brandEl = document.querySelector('.brand-lockup');
    if (brandEl) {
      brandEl.addEventListener('click', function () {
        switchView('open');
      });
    }

    // Cross-tab theme & static mode sync
    window.addEventListener('storage', function (ev) {
      if (!ev || !ev.key) return;
      if (['lemer_theme', 'portal_theme', 'lemer-theme', 'worklog_theme'].includes(ev.key)) {
        applyTheme(readStoredTheme());
      } else if (ev.key === 'lemer_static_mode') {
        syncStaticMode();
      }
    });

    // Open Tasks Hero CTAs
    document.getElementById('btn-open-new-todo').addEventListener('click', function () {
      openTaskDrawer({
        status: 'todo',
        date: todayStr(),
        project_id: state.openFilters.project_id || undefined,
      });
    });

    document.getElementById('btn-open-reconcile').addEventListener('click', runOpenTasksReconcile);

    document.getElementById('btn-open-goto-today').addEventListener('click', function () {
      state.selectedDate = getLatestWorkdayDate();
      switchView('timeline');
    });

    window.addEventListener('hashchange', function () {
      const target = resolveHashView();
      if (target !== state.activeView) {
        switchView(target, { skipHash: true });
      }
    });

    document.getElementById('btn-new-task').addEventListener('click', function () {
      openTaskDrawer();
    });

    document.getElementById('btn-theme-toggle').addEventListener('click', toggleTheme);

    document.getElementById('btn-shortcuts').addEventListener('click', function () {
      openModal('modal-shortcuts');
    });

    document.getElementById('btn-ops-modal').addEventListener('click', function () {
      openModal('modal-ops');
      loadSyncStatus(false);
    });

    document.getElementById('btn-ops-refresh').addEventListener('click', function () {
      loadSyncStatus(false);
    });

    document.getElementById('btn-ops-cleanup').addEventListener('click', runMaintenanceCleanup);

    document.getElementById('btn-toggle-sidebar').addEventListener('click', function () {
      document.getElementById('timeline-sidebar').classList.toggle('is-mobile-open');
    });

    // Global Search
    const searchInput = document.getElementById('global-search-input');
    searchInput.addEventListener('input', function () {
      handleGlobalSearch(searchInput.value);
    });
    searchInput.addEventListener('focus', function () {
      if (searchInput.value.trim()) handleGlobalSearch(searchInput.value);
    });

    // Close search popover when clicking outside
    document.addEventListener('click', function (e) {
      const pop = document.getElementById('global-search-popover');
      if (pop && !pop.hidden && !e.target.closest('.global-search-wrap')) {
        pop.hidden = true;
      }
    });

    // Drawers & Modals Backdrops
    document.getElementById('drawer-backdrop').addEventListener('click', closeAllDrawers);
    document.getElementById('modal-backdrop').addEventListener('click', closeAllModals);

    // Forms
    document.getElementById('task-form').addEventListener('submit', submitTaskForm);
    document.getElementById('day-edit-form').addEventListener('submit', submitDayEditForm);
    document.getElementById('project-form').addEventListener('submit', submitProjectForm);
    document.getElementById('report-create-form').addEventListener('submit', submitReportCreateForm);
    document.getElementById('btn-confirm-day-delete').addEventListener('click', confirmDayDelete);
    document.getElementById('btn-mc-confirm').addEventListener('click', function () {
      if (typeof state.confirmCallback === 'function') state.confirmCallback();
    });

    // Task Drawer Interactive Helpers
    document.getElementById('tf-start').addEventListener('input', function () {
      state.taskDrawerTimeTouched = true;
      updateTaskDurationBadge();
    });
    document.getElementById('tf-end').addEventListener('input', function () {
      state.taskDrawerTimeTouched = true;
      updateTaskDurationBadge();
    });
    document.getElementById('tf-tags').addEventListener('input', updateTaskTagsPreview);
    document.getElementById('btn-tf-delete').addEventListener('click', function () {
      const tid = this.getAttribute('data-task-id');
      if (tid) promptDeleteTask(tid);
    });

    // Task Drawer Cmd/Ctrl+Enter submit
    document.getElementById('task-form').addEventListener('keydown', function (e) {
      if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
        e.preventDefault();
        document.getElementById('task-form').requestSubmit();
      }
    });

    // Project Modal Color Sync
    document.getElementById('mp-color-native').addEventListener('input', function () {
      syncProjectColorUI(this.value);
    });
    document.getElementById('mp-color').addEventListener('input', function () {
      if (/^#[0-9a-fA-F]{6}$/.test(this.value)) syncProjectColorUI(this.value);
    });
    document.getElementById('btn-create-project').addEventListener('click', function () {
      openProjectModal(null);
    });

    // Report Create / Upload Dropzone & Date Change
    const dropzone = document.getElementById('mr-dropzone');
    const fileInput = document.getElementById('mr-file-input');
    dropzone.addEventListener('click', function () { fileInput.click(); });
    fileInput.addEventListener('change', function () {
      if (fileInput.files && fileInput.files[0]) {
        handleReportFileImport(fileInput.files[0]);
        fileInput.value = '';
      }
    });
    dropzone.addEventListener('dragover', function (e) {
      e.preventDefault();
      dropzone.classList.add('is-dragover');
    });
    dropzone.addEventListener('dragleave', function () {
      dropzone.classList.remove('is-dragover');
    });
    dropzone.addEventListener('drop', function (e) {
      e.preventDefault();
      dropzone.classList.remove('is-dragover');
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
        handleReportFileImport(e.dataTransfer.files[0]);
      }
    });
    document.getElementById('mr-date').addEventListener('change', function () {
      populateReportTaskOptions(this.value, '');
    });

    // Reports Vault Filters
    const reloadVaultDebounced = debounce(loadReportsList, 200);
    document.getElementById('reports-filter-project').addEventListener('change', function () {
      state.reportsFilters.project_id = this.value;
      loadReportsList();
    });
    document.getElementById('reports-filter-from').addEventListener('change', function () {
      state.reportsFilters.from = this.value;
      loadReportsList();
    });
    document.getElementById('reports-filter-to').addEventListener('change', function () {
      state.reportsFilters.to = this.value;
      loadReportsList();
    });
    document.getElementById('reports-filter-q').addEventListener('input', function () {
      state.reportsFilters.q = this.value;
      reloadVaultDebounced();
    });
    document.getElementById('btn-reports-filter-reset').addEventListener('click', function () {
      state.reportsFilters = { project_id: '', from: '', to: '', q: '' };
      document.getElementById('reports-filter-project').value = '';
      document.getElementById('reports-filter-from').value = '';
      document.getElementById('reports-filter-to').value = '';
      document.getElementById('reports-filter-q').value = '';
      loadReportsList();
    });
    document.getElementById('btn-new-report').addEventListener('click', function () {
      openReportCreateModal({});
    });

    // Rollup Studio Controls
    document.getElementById('rollup-from').value = state.rollup.from;
    document.getElementById('rollup-to').value = state.rollup.to;

    document.getElementById('rollup-from').addEventListener('change', function () {
      state.rollup.from = this.value;
      state.rollup.rangeKey = 'custom';
      document.querySelectorAll('#rollup-quick-ranges .chip-btn').forEach(function (b) {
        b.classList.remove('is-active');
      });
      loadRollupExport();
    });
    document.getElementById('rollup-to').addEventListener('change', function () {
      state.rollup.to = this.value;
      state.rollup.rangeKey = 'custom';
      document.querySelectorAll('#rollup-quick-ranges .chip-btn').forEach(function (b) {
        b.classList.remove('is-active');
      });
      loadRollupExport();
    });
    document.getElementById('rollup-project').addEventListener('change', function () {
      state.rollup.project_id = this.value;
      loadRollupExport();
    });
    document.getElementById('rollup-include-reports').addEventListener('change', function () {
      state.rollup.include_reports = this.checked;
      loadRollupExport();
    });
    document.getElementById('btn-rollup-refresh').addEventListener('click', loadRollupExport);
    document.getElementById('btn-rollup-copy').addEventListener('click', function () {
      const env = state.rollup.exportEnvelope;
      if (!env || !env.content) return;
      U.copyToClipboard(env.content).then(function () {
        showToast('已复制汇总数据包到剪贴板', 'success');
      });
    });
    document.getElementById('btn-rollup-download').addEventListener('click', function () {
      const env = state.rollup.exportEnvelope;
      if (!env || !env.content) return;
      const mime = state.rollup.format === 'json' ? 'application/json;charset=utf-8' : 'text/markdown;charset=utf-8';
      U.downloadFile(env.filename || 'worklog-export.md', env.content, mime);
      showToast('已开始下载 ' + (env.filename || '导出文件'), 'success');
    });
    document.getElementById('btn-ai-generate').addEventListener('click', generateServerAiSummary);

    // Day Quick Export Modal Buttons
    document.getElementById('btn-mdex-copy').addEventListener('click', function () {
      if (state.dayExport.envelope && state.dayExport.envelope.content) {
        U.copyToClipboard(state.dayExport.envelope.content).then(function () {
          showToast('已复制当日导出内容', 'success');
        });
      }
    });
    document.getElementById('btn-mdex-download').addEventListener('click', function () {
      if (state.dayExport.envelope && state.dayExport.envelope.content) {
        U.downloadFile(
          state.dayExport.envelope.filename || 'worklog-' + state.dayExport.date + '.md',
          state.dayExport.envelope.content
        );
      }
    });
    document.getElementById('btn-mdex-open-studio').addEventListener('click', function () {
      closeAllModals();
      state.rollup.from = state.dayExport.date;
      state.rollup.to = state.dayExport.date;
      state.rollup.rangeKey = 'custom';
      document.getElementById('rollup-from').value = state.rollup.from;
      document.getElementById('rollup-to').value = state.rollup.to;
      document.querySelectorAll('#rollup-quick-ranges .chip-btn').forEach(function (b) {
        b.classList.remove('is-active');
      });
      switchView('rollup');
    });

    // Dynamic Delegated Change / Input Listeners
    document.addEventListener('change', function (e) {
      if (e.target.id === 'open-filter-source') {
        state.openFilters.source = e.target.value;
        renderOpenTasksView();
      } else if (e.target.id === 'day-filter-source') {
        state.dayFilters.source = e.target.value;
        if (state.dayData) renderDailyTasks(state.dayData);
      } else if (e.target.id === 'proj-detail-status') {
        state.projectFilterStatus = e.target.value;
        renderProjectDetail();
      }
    });

    document.addEventListener('input', function (e) {
      if (e.target.id === 'open-filter-q') {
        state.openFilters.q = e.target.value;
        const f = state.openFilters;
        const resetBtn = document.getElementById('btn-open-reset-filters');
        if (resetBtn) {
          resetBtn.hidden = !Boolean(f.project_id || f.status || f.source || (f.q || '').trim());
        }
        const data = state.openTasksData || { summary: {}, groups: {}, tasks: [] };
        const groups = getNormalizedOpenGroups(data);
        const sum = data.summary || {};
        const totalOpen =
          sum.total_open !== undefined
            ? Number(sum.total_open)
            : groups.blocked.length + groups.in_progress.length + groups.todo.length;
        renderOpenBoard(groups, totalOpen);
      } else if (e.target.id === 'proj-detail-q') {
        state.projectFilterQ = e.target.value;
        renderProjectDetail();
        const restored = document.getElementById('proj-detail-q');
        if (restored) {
          restored.focus();
          restored.setSelectionRange(restored.value.length, restored.value.length);
        }
      } else if (e.target.hasAttribute('data-rep-editor')) {
        const scope = e.target.getAttribute('data-rep-editor');
        const val = e.target.value;
        if (scope === 'vault') {
          state.reportDraft = val;
          const dirty = val !== ((state.selectedReportFull && state.selectedReportFull.content) || '');
          if (dirty !== state.reportDirty) {
            state.reportDirty = dirty;
            const saveBtn = document.querySelector('[data-rep-save="vault"]');
            if (saveBtn) {
              saveBtn.disabled = !dirty;
              saveBtn.className = 'btn ' + (dirty ? 'btn-primary' : 'btn-secondary') + ' btn-xs';
              saveBtn.innerHTML = (dirty ? '<span class="dirty-dot"></span> ' : '') + '保存修改';
            }
          }
          if (state.reportViewMode === 'split') updateLiveSplitPreview('vault', val);
        } else if (scope === 'drawer') {
          state.drawerReport.draft = val;
          const dirty = val !== ((state.drawerReport.report && state.drawerReport.report.content) || '');
          if (dirty !== state.drawerReport.dirty) {
            state.drawerReport.dirty = dirty;
            const saveBtn = document.querySelector('[data-rep-save="drawer"]');
            if (saveBtn) {
              saveBtn.disabled = !dirty;
              saveBtn.className = 'btn ' + (dirty ? 'btn-primary' : 'btn-secondary') + ' btn-xs';
              saveBtn.innerHTML = (dirty ? '<span class="dirty-dot"></span> ' : '') + '保存修改';
            }
          }
          if (state.drawerReport.mode === 'split') updateLiveSplitPreview('drawer', val);
        }
      }
    });

    // Unified Click Delegation
    document.addEventListener('click', function (e) {
      const el = e.target.closest('button, [data-open-report-drawer], [data-select-project], [data-jump-project]');
      if (!el) return;

      // Code block copy inside rendered markdown
      if (el.getAttribute('data-action') === 'copy-code') {
        const block = el.closest('.md-code-block');
        const code = block ? block.querySelector('code') : null;
        if (code) {
          U.copyToClipboard(code.textContent).then(function () {
            el.textContent = '已复制 ✓';
            setTimeout(function () { el.textContent = '复制代码'; }, 1500);
          });
        }
        return;
      }

      // Close drawer / modal buttons
      if (el.hasAttribute('data-close-drawer')) {
        closeAllDrawers();
        return;
      }
      if (el.hasAttribute('data-close-modal')) {
        closeAllModals();
        return;
      }

      // Open Tasks Hub Interactions (View 0)
      if (el.id === 'btn-open-retry') {
        loadOpenTasks(false);
        return;
      }
      if (el.hasAttribute('data-kpi-status')) {
        const st = el.getAttribute('data-kpi-status');
        state.openFilters.status = state.openFilters.status === st ? '' : st;
        renderOpenTasksView();
        return;
      }
      if (el.hasAttribute('data-kpi-goto-day')) {
        const d = el.getAttribute('data-kpi-goto-day') || getLatestWorkdayDate();
        state.selectedDate = d;
        switchView('timeline');
        return;
      }
      if (el.hasAttribute('data-open-filter-project')) {
        state.openFilters.project_id = el.getAttribute('data-open-filter-project');
        renderOpenTasksView();
        return;
      }
      if (el.hasAttribute('data-open-filter-status')) {
        state.openFilters.status = el.getAttribute('data-open-filter-status');
        renderOpenTasksView();
        return;
      }
      if (el.hasAttribute('data-open-layout')) {
        const layout = el.getAttribute('data-open-layout') === 'list' ? 'list' : 'kanban';
        state.openFilters.layout = layout;
        try {
          localStorage.setItem('worklog-studio-open-layout', layout);
        } catch (_) {}
        renderOpenTasksView();
        return;
      }
      if (el.id === 'btn-open-reset-filters' || el.id === 'btn-open-reset-empty') {
        state.openFilters.project_id = '';
        state.openFilters.status = '';
        state.openFilters.source = '';
        state.openFilters.q = '';
        renderOpenTasksView();
        return;
      }
      if (el.hasAttribute('data-open-quick-todo')) {
        openTaskDrawer({
          status: 'todo',
          date: todayStr(),
          project_id: state.openFilters.project_id || undefined,
        });
        return;
      }
      if (el.hasAttribute('data-open-complete')) {
        completeOpenTask(el.getAttribute('data-open-complete'));
        return;
      }
      if (el.hasAttribute('data-open-set-status')) {
        const parts = el.getAttribute('data-open-set-status').split('|');
        if (parts[0] && parts[1]) {
          setTaskStatusDirect(parts[0], parts[1]);
        }
        return;
      }
      if (el.hasAttribute('data-revert-autoclosed')) {
        revertAutoClosedTask(el.getAttribute('data-revert-autoclosed'));
        return;
      }
      if (el.hasAttribute('data-jump-date-task')) {
        const parts = el.getAttribute('data-jump-date-task').split('|');
        closeAllDrawers();
        state.dayFilters.project = '';
        state.dayFilters.source = '';
        state.dayFilters.status = '';
        state.selectedDate = parts[0] || todayStr();
        state.highlightTaskId = parts[1] || null;
        switchView('timeline');
        return;
      }

      // Calendar interactions
      if (el.hasAttribute('data-cal-date')) {
        const d = el.getAttribute('data-cal-date');
        document.getElementById('timeline-sidebar').classList.remove('is-mobile-open');
        loadDay(d);
        return;
      }
      if (el.hasAttribute('data-cal-nav')) {
        const delta = Number(el.getAttribute('data-cal-nav'));
        loadCalendar(shiftMonth(state.calendarMonth, delta));
        return;
      }
      if (el.hasAttribute('data-cal-today')) {
        const t = todayStr();
        loadCalendar(t.slice(0, 7));
        loadDay(t);
        return;
      }

      // Day Header Actions
      if (el.hasAttribute('data-shift-day')) {
        loadDay(shiftDate(state.selectedDate, Number(el.getAttribute('data-shift-day'))));
        return;
      }
      if (el.id === 'btn-day-regen' || el.hasAttribute('data-trigger-regen')) {
        regenerateDailyReport();
        return;
      }
      if (el.id === 'btn-day-edit' || el.hasAttribute('data-trigger-day-edit')) {
        openDayEditModal();
        return;
      }
      if (el.id === 'btn-day-export') {
        openDayExportModal();
        return;
      }
      if (el.id === 'btn-day-delete') {
        openDayDeleteModal();
        return;
      }

      // Day Filter Chips & View Mode
      if (el.hasAttribute('data-filter-project')) {
        state.dayFilters.project = el.getAttribute('data-filter-project');
        if (state.dayData) {
          renderDailyToolbar(state.dayData);
          renderDailyTasks(state.dayData);
        }
        return;
      }
      if (el.hasAttribute('data-day-filter-status')) {
        state.dayFilters.status = el.getAttribute('data-day-filter-status');
        if (state.dayData) {
          renderDailyToolbar(state.dayData);
          renderDailyTasks(state.dayData);
        }
        return;
      }
      if (el.hasAttribute('data-view-mode')) {
        state.dayFilters.viewMode = el.getAttribute('data-view-mode');
        if (state.dayData) {
          renderDailyToolbar(state.dayData);
          renderDailyTasks(state.dayData);
        }
        return;
      }
      if (el.id === 'btn-reset-day-filters') {
        state.dayFilters.project = '';
        state.dayFilters.source = '';
        state.dayFilters.status = '';
        if (state.dayData) renderDailyView();
        return;
      }

      // Quick Add Task / Report
      if (el.hasAttribute('data-quick-add-task')) {
        openTaskDrawer({ date: el.getAttribute('data-quick-add-task') });
        return;
      }
      if (el.hasAttribute('data-quick-add-report')) {
        openReportCreateModal({ date: el.getAttribute('data-quick-add-report') });
        return;
      }

      // Task Card Actions
      if (el.hasAttribute('data-cycle-status')) {
        cycleTaskStatus(el.getAttribute('data-cycle-status'));
        return;
      }
      if (el.hasAttribute('data-edit-task')) {
        const tid = el.getAttribute('data-edit-task');
        const task = findTaskById(tid);
        if (task) openTaskDrawer({ task: task });
        return;
      }
      if (el.hasAttribute('data-attach-report-task')) {
        const tid = el.getAttribute('data-attach-report-task');
        const task = findTaskById(tid);
        openReportCreateModal({
          date: (task && task.date) || state.selectedDate,
          project_id: (task && task.project_id) || 'misc',
          task_id: tid,
        });
        return;
      }
      if (el.hasAttribute('data-delete-task')) {
        promptDeleteTask(el.getAttribute('data-delete-task'));
        return;
      }

      // Task Drawer Controls
      if (el.closest('#tf-status-group') && el.hasAttribute('data-status')) {
        setTaskDrawerStatus(el.getAttribute('data-status'), true);
        return;
      }
      if (el.hasAttribute('data-clear-time')) {
        state.taskDrawerTimeTouched = true;
        document.getElementById('tf-start').value = '';
        document.getElementById('tf-end').value = '';
        updateTaskDurationBadge();
        return;
      }
      if (el.hasAttribute('data-add-mins')) {
        state.taskDrawerTimeTouched = true;
        const mins = Number(el.getAttribute('data-add-mins'));
        const startEl = document.getElementById('tf-start');
        const startVal = startEl.value || '09:00';
        if (!startEl.value) startEl.value = startVal;
        const parts = startVal.split(':').map(Number);
        const total = Math.min(23 * 60 + 59, parts[0] * 60 + parts[1] + mins);
        document.getElementById('tf-end').value = pad2(Math.floor(total / 60)) + ':' + pad2(total % 60);
        updateTaskDurationBadge();
        return;
      }
      if (el.hasAttribute('data-set-now')) {
        state.taskDrawerTimeTouched = true;
        const now = new Date();
        const end = pad2(now.getHours()) + ':' + pad2(now.getMinutes());
        const startMins = Math.max(0, now.getHours() * 60 + now.getMinutes() - 45);
        document.getElementById('tf-start').value = pad2(Math.floor(startMins / 60)) + ':' + pad2(startMins % 60);
        document.getElementById('tf-end').value = end;
        updateTaskDurationBadge();
        return;
      }
      if (el.closest('#tf-summary-tabs') && el.hasAttribute('data-tab')) {
        const tab = el.getAttribute('data-tab');
        document.querySelectorAll('#tf-summary-tabs button').forEach(function (b) {
          b.classList.toggle('is-active', b === el);
        });
        const ta = document.getElementById('tf-summary');
        const prev = document.getElementById('tf-summary-preview');
        if (tab === 'preview') {
          ta.hidden = true;
          prev.hidden = false;
          prev.innerHTML = ta.value.trim()
            ? U.renderMarkdown(ta.value)
            : '<span style="color:var(--text-muted)">暂无内容可预览</span>';
        } else {
          ta.hidden = false;
          prev.hidden = true;
        }
        return;
      }

      // Project Board Actions
      if (el.hasAttribute('data-edit-project')) {
        e.stopPropagation();
        openProjectModal(el.getAttribute('data-edit-project'));
        return;
      }
      if (el.hasAttribute('data-delete-project')) {
        e.stopPropagation();
        promptDeleteProject(el.getAttribute('data-delete-project'));
        return;
      }
      if (el.hasAttribute('data-select-project')) {
        loadProjectDetail(el.getAttribute('data-select-project'));
        return;
      }
      if (el.hasAttribute('data-jump-project')) {
        state.selectedProjectId = el.getAttribute('data-jump-project');
        switchView('projects');
        return;
      }
      if (el.hasAttribute('data-proj-subtab')) {
        state.projectSubTab = el.getAttribute('data-proj-subtab');
        renderProjectDetail();
        return;
      }
      if (el.hasAttribute('data-project-add-task')) {
        openTaskDrawer({ project_id: el.getAttribute('data-project-add-task'), date: todayStr() });
        return;
      }
      if (el.hasAttribute('data-project-add-report')) {
        openReportCreateModal({ project_id: el.getAttribute('data-project-add-report'), date: todayStr() });
        return;
      }
      if (el.hasAttribute('data-project-rollup')) {
        const pid = el.getAttribute('data-project-rollup');
        state.rollup.project_id = pid;
        const sel = document.getElementById('rollup-project');
        if (sel) sel.value = pid;
        switchView('rollup');
        return;
      }
      if (el.hasAttribute('data-jump-date')) {
        const d = el.getAttribute('data-jump-date');
        closeAllDrawers();
        state.selectedDate = d;
        switchView('timeline');
        return;
      }

      // Project Modal Pickers
      if (el.hasAttribute('data-pick-emoji')) {
        document.getElementById('mp-icon').value = el.getAttribute('data-pick-emoji');
        return;
      }
      if (el.hasAttribute('data-pick-color')) {
        syncProjectColorUI(el.getAttribute('data-pick-color'));
        return;
      }

      // Report Vault & Report Drawer
      if (el.hasAttribute('data-open-report-drawer')) {
        openReportDrawer(el.getAttribute('data-open-report-drawer'));
        return;
      }
      if (el.hasAttribute('data-select-vault-report')) {
        selectVaultReport(el.getAttribute('data-select-vault-report'));
        return;
      }
      if (el.hasAttribute('data-open-in-vault')) {
        const rid = el.getAttribute('data-open-in-vault');
        closeAllDrawers();
        state.selectedReportId = rid;
        switchView('reports');
        return;
      }
      if (el.hasAttribute('data-rep-mode')) {
        const parts = el.getAttribute('data-rep-mode').split(':');
        if (parts[0] === 'vault') {
          state.reportViewMode = parts[1];
          renderReportsViewerPane();
        } else {
          state.drawerReport.mode = parts[1];
          renderReportDrawer();
        }
        return;
      }
      if (el.hasAttribute('data-rep-save')) {
        saveInlineReport(el.getAttribute('data-rep-save'));
        return;
      }
      if (el.hasAttribute('data-rep-copy')) {
        const scope = el.getAttribute('data-rep-copy');
        const txt = scope === 'drawer' ? state.drawerReport.draft : state.reportDraft;
        U.copyToClipboard(txt).then(function () {
          showToast('报告全文已复制', 'success');
        });
        return;
      }
      if (el.hasAttribute('data-rep-download')) {
        const scope = el.getAttribute('data-rep-download');
        const rep = scope === 'drawer' ? state.drawerReport.report : state.selectedReportFull;
        const txt = scope === 'drawer' ? state.drawerReport.draft : state.reportDraft;
        if (rep) {
          const ext = rep.format === 'html' ? '.html' : rep.format === 'text' ? '.txt' : '.md';
          const safeName = (rep.title || 'report').replace(/[\\/:*?"<>|]/g, '_') + ext;
          U.downloadFile(safeName, txt);
        }
        return;
      }
      if (el.hasAttribute('data-rep-meta')) {
        openReportCreateModal({ editReportId: el.getAttribute('data-rep-meta') });
        return;
      }
      if (el.hasAttribute('data-rep-delete')) {
        promptDeleteReport(el.getAttribute('data-rep-delete'));
        return;
      }

      // Rollup Studio Segmented Controls
      if (el.closest('#rollup-quick-ranges') && el.hasAttribute('data-range')) {
        applyRollupQuickRange(el.getAttribute('data-range'));
        return;
      }
      if (el.closest('#rollup-format-tabs') && el.hasAttribute('data-format')) {
        state.rollup.format = el.getAttribute('data-format');
        document.querySelectorAll('#rollup-format-tabs .seg-btn').forEach(function (b) {
          b.classList.toggle('is-active', b === el);
        });
        loadRollupExport();
        return;
      }
      if (el.closest('#rollup-preview-mode') && el.hasAttribute('data-mode')) {
        state.rollup.previewMode = el.getAttribute('data-mode');
        document.querySelectorAll('#rollup-preview-mode .seg-btn').forEach(function (b) {
          b.classList.toggle('is-active', b === el);
        });
        renderRollupExportPreview();
        return;
      }
      if (el.closest('#ai-style-selector') && el.hasAttribute('data-style')) {
        state.rollup.aiStyle = el.getAttribute('data-style');
        document.querySelectorAll('#ai-style-selector .seg-btn').forEach(function (b) {
          b.classList.toggle('is-active', b === el);
        });
        return;
      }
      if (el.hasAttribute('data-ai-view')) {
        state.rollup.aiViewMode = el.getAttribute('data-ai-view');
        renderServerAiResult();
        return;
      }
      if (el.id === 'btn-ai-copy') {
        if (state.rollup.aiResult && state.rollup.aiResult.markdown) {
          U.copyToClipboard(state.rollup.aiResult.markdown).then(function () {
            showToast('AI 总结已复制', 'success');
          });
        }
        return;
      }
      if (el.id === 'btn-ai-download') {
        if (state.rollup.aiResult && state.rollup.aiResult.markdown) {
          U.downloadFile(
            'worklog-summary-' + state.rollup.from + '-to-' + state.rollup.to + '.md',
            state.rollup.aiResult.markdown,
            'text/markdown;charset=utf-8'
          );
        }
        return;
      }
      if (el.id === 'btn-ai-save-report') {
        saveAiSummaryAsReport();
        return;
      }

      // Day Export Modal Format Tabs
      if (el.closest('#mdex-format-tabs') && el.hasAttribute('data-format')) {
        state.dayExport.format = el.getAttribute('data-format');
        document.querySelectorAll('#mdex-format-tabs .seg-btn').forEach(function (b) {
          b.classList.toggle('is-active', b === el);
        });
        loadDayExportContent();
        return;
      }

      // Global Search Popover Actions
      if (el.hasAttribute('data-search-jump-task')) {
        const parts = el.getAttribute('data-search-jump-task').split('|');
        document.getElementById('global-search-popover').hidden = true;
        state.dayFilters.project = '';
        state.dayFilters.source = '';
        state.dayFilters.status = '';
        state.highlightTaskId = parts[1] || null;
        state.selectedDate = parts[0];
        switchView('timeline');
        return;
      }
      if (el.hasAttribute('data-search-open-report')) {
        document.getElementById('global-search-popover').hidden = true;
        openReportDrawer(el.getAttribute('data-search-open-report'));
        return;
      }
    });

    // Global Keyboard Shortcuts
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        const pop = document.getElementById('global-search-popover');
        if (pop && !pop.hidden) {
          pop.hidden = true;
          return;
        }
        const anyModalOpen = Array.from(document.querySelectorAll('.modal-dialog')).some(function (m) {
          return !m.hidden;
        });
        if (anyModalOpen) {
          closeAllModals();
          return;
        }
        const anyDrawerOpen = document.querySelector('.slide-drawer.is-open');
        if (anyDrawerOpen) {
          closeAllDrawers();
          return;
        }
        return;
      }

      const tag = (document.activeElement && document.activeElement.tagName) || '';
      const typing =
        tag === 'INPUT' ||
        tag === 'TEXTAREA' ||
        tag === 'SELECT' ||
        (document.activeElement && document.activeElement.isContentEditable);

      if (typing || e.metaKey || e.ctrlKey || e.altKey) return;

      const anyOverlay =
        !document.getElementById('modal-backdrop').hidden ||
        !document.getElementById('drawer-backdrop').hidden;

      if (e.key === '/') {
        e.preventDefault();
        const inp = document.getElementById('global-search-input');
        if (inp) inp.focus();
      } else if ((e.key === 'n' || e.key === 'N') && !anyOverlay) {
        e.preventDefault();
        openTaskDrawer();
      } else if ((e.key === 't' || e.key === 'T') && !anyOverlay) {
        e.preventDefault();
        toggleTheme();
      } else if (e.key === '?' && !anyOverlay) {
        e.preventDefault();
        openModal('modal-shortcuts');
      } else if (e.key === '1' && !anyOverlay) {
        switchView('open');
      } else if (e.key === '2' && !anyOverlay) {
        switchView('timeline');
      } else if (e.key === '3' && !anyOverlay) {
        switchView('projects');
      } else if (e.key === '4' && !anyOverlay) {
        switchView('reports');
      } else if (e.key === '5' && !anyOverlay) {
        switchView('rollup');
      } else if (e.key === 'ArrowLeft' && state.activeView === 'timeline' && !anyOverlay) {
        e.preventDefault();
        loadDay(shiftDate(state.selectedDate, -1));
      } else if (e.key === 'ArrowRight' && state.activeView === 'timeline' && !anyOverlay) {
        e.preventDefault();
        loadDay(shiftDate(state.selectedDate, 1));
      }
    });
  }

  // =========================================================================
  // Bootstrap
  // =========================================================================

  async function init() {
    applyTheme(readStoredTheme());
    syncStaticMode();
    initProjectModalPickers();
    bindEvents();
    const initialView = resolveHashView();
    await loadProjects();
    loadSyncStatus(true);
    if (initialView === 'open') {
      switchView('open', { skipHash: !window.location.hash });
    } else {
      loadOpenTasks(true);
      switchView(initialView, { skipHash: true });
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
