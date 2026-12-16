(() => {
  const root = document.documentElement;
  const body = document.body;

  // 1. Unified Theme & 0% GPU Static Mode (default: 'light' / 霜雾白)
  const themeBtn = document.getElementById('theme-toggle');
  const themeLabel = document.getElementById('theme-label');

  function applyTheme(t) {
    const val = t === 'dark' ? 'dark' : 'light';
    root.dataset.theme = val;
    if (themeLabel) {
      themeLabel.textContent = val === 'dark' ? '虹彩黑' : '霜雾白';
    }
    if (themeBtn) {
      themeBtn.setAttribute('aria-pressed', val === 'dark' ? 'true' : 'false');
    }
    try {
      localStorage.setItem('lemer_theme', val);
      localStorage.setItem('portal_theme', val);
      localStorage.setItem('lemer-theme', val);
      localStorage.setItem('worklog_theme', val);
    } catch {}
  }

  function readStoredTheme() {
    try {
      return (
        localStorage.getItem('lemer_theme') ||
        localStorage.getItem('portal_theme') ||
        localStorage.getItem('lemer-theme') ||
        localStorage.getItem('worklog_theme') ||
        'light'
      );
    } catch {
      return 'light';
    }
  }

  function applyStaticMode() {
    try {
      root.classList.toggle('is-static', localStorage.getItem('lemer_static_mode') === '1');
    } catch {}
  }

  applyStaticMode();
  applyTheme(readStoredTheme());

  if (themeBtn) {
    themeBtn.addEventListener('click', () => {
      applyTheme(root.dataset.theme === 'dark' ? 'light' : 'dark');
    });
  }

  window.addEventListener('storage', (e) => {
    if (e.key === 'lemer_theme' || e.key === 'portal_theme' || e.key === 'lemer-theme' || e.key === 'worklog_theme') {
      if (e.newValue) applyTheme(e.newValue);
    } else if (e.key === 'lemer_static_mode') {
      applyStaticMode();
    }
  });

  // 2. Live clock
  const clockEl = document.getElementById('clock');
  if (clockEl) {
    const tick = () => {
      clockEl.textContent = new Date().toTimeString().slice(0, 8);
    };
    tick();
    setInterval(tick, 1000);
  }

  // 3. Measure topbar height for fixed 50vw half-reader alignment
  const topbar = document.querySelector('.topbar');
  const syncTopbar = () => {
    if (topbar) root.style.setProperty('--topbar-h', topbar.offsetHeight + 'px');
  };
  syncTopbar();
  window.addEventListener('resize', syncTopbar);

  // 4. Liquid spring segmented sliders (works across single-row & wrapped mobile grids)
  function initSlider(nav) {
    const slider = nav.querySelector('.seg-slider');
    if (!slider || nav.dataset.sliderInit === '1') return;
    nav.dataset.sliderInit = '1';
    const sync = (instant) => {
      const active = nav.querySelector('.seg-btn[aria-selected="true"]');
      if (!active) {
        slider.style.opacity = '0';
        return;
      }
      if (instant) slider.style.transition = 'none';
      slider.style.bottom = 'auto';
      slider.style.width = active.offsetWidth + 'px';
      slider.style.height = active.offsetHeight + 'px';
      slider.style.transform = `translate(${active.offsetLeft - 3}px, ${active.offsetTop - 3}px)`;
      slider.style.opacity = '1';
      if (instant) {
        slider.getBoundingClientRect();
        slider.style.transition = '';
      }
    };
    sync(true);
    if (typeof ResizeObserver !== 'undefined') {
      new ResizeObserver(() => sync(true)).observe(nav);
    }
    window.addEventListener('resize', () => sync(true));
  }
  document.querySelectorAll('.seg-nav').forEach(initSlider);

  // 5. Pointer-tracking radial glow on cards (disabled in static mode)
  if (window.matchMedia && window.matchMedia('(pointer:fine)').matches) {
    document.addEventListener('pointermove', (e) => {
      if (root.classList.contains('is-static')) return;
      const card = e.target.closest && e.target.closest('.glow-card');
      if (!card) return;
      const r = card.getBoundingClientRect();
      card.style.setProperty('--mx', (e.clientX - r.left) + 'px');
      card.style.setProperty('--my', (e.clientY - r.top) + 'px');
    }, { passive: true });
  }

  // 6. Toast & Copy-to-clipboard with green checkmark (zero inline style)
  const toastEl = document.getElementById('toast');
  let toastTimer = null;
  function showToast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove('show'), 1800);
  }

  document.addEventListener('click', (e) => {
    const btn = e.target.closest && e.target.closest('[data-copy]');
    if (!btn) return;
    const raw = btn.getAttribute('data-copy') || '';
    if (!raw) return;
    const text = raw.startsWith('/') ? (location.origin + raw) : raw;
    const done = () => {
      btn.classList.add('is-copied');
      showToast('已复制链接');
      setTimeout(() => btn.classList.remove('is-copied'), 1400);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(() => showToast('复制失败'));
    } else {
      const ta = document.createElement('textarea');
      ta.className = 'sr-copy-ta';
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand('copy');
        done();
      } catch {
        showToast('复制失败');
      }
      ta.remove();
    }
  });

  // 7. Inline preview accordion (0fr -> 1fr)
  document.addEventListener('click', (e) => {
    const btn = e.target.closest && e.target.closest('[data-toggle-preview]');
    if (!btn) return;
    const card = btn.closest('.glow-card');
    if (!card) return;
    const next = card.getAttribute('data-expanded') !== 'true';
    card.setAttribute('data-expanded', next ? 'true' : 'false');
    btn.classList.toggle('is-active', next);
  });

  // 8. Half-screen 50vw independent reader (AJAX + pushState + progress bar + A+ font)
  const readerScroll = document.getElementById('reader-scroll');
  const readerContent = document.getElementById('reader-content');
  const progressBar = document.getElementById('reader-progress-bar');
  const urlChip = document.getElementById('reader-url-chip');
  const urlText = document.getElementById('reader-url-text');
  const copyBtn = document.getElementById('reader-copy');
  const standaloneBtn = document.getElementById('reader-standalone');
  const closeBtn = document.getElementById('reader-close');
  const fontBtn = document.getElementById('reader-font') || document.getElementById('standalone-font');

  if (fontBtn) {
    const target = readerContent || document.getElementById('standalone-article');
    fontBtn.addEventListener('click', () => {
      if (!target) return;
      const on = target.classList.toggle('is-large');
      fontBtn.classList.toggle('is-active', on);
    });
  }

  function updateProgress() {
    if (!readerScroll || !progressBar) return;
    const max = readerScroll.scrollHeight - readerScroll.clientHeight;
    const pct = max > 0 ? Math.min(100, Math.max(0, (readerScroll.scrollTop / max) * 100)) : 0;
    progressBar.style.width = pct.toFixed(1) + '%';
  }
  if (readerScroll) {
    readerScroll.addEventListener('scroll', updateProgress, { passive: true });
    updateProgress();
  }

  function setSelectedCard(slug) {
    document.querySelectorAll('.glow-card[data-slug]').forEach((c) => {
      c.classList.toggle('is-selected', Boolean(slug && c.getAttribute('data-slug') === slug));
    });
  }

  let fetchSeq = 0;
  async function openHalf(apiUrl, splitHref, noteUrl, pushHistory) {
    if (!readerContent) {
      if (splitHref) location.href = splitHref;
      return;
    }
    const seq = ++fetchSeq;
    try {
      const res = await fetch(apiUrl, { cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const data = await res.json();
      if (seq !== fetchSeq) return;
      readerContent.innerHTML = data.html;
      if (urlChip) urlChip.href = data.url || noteUrl || '#';
      if (urlText) urlText.textContent = data.url || noteUrl || '';
      if (copyBtn) copyBtn.setAttribute('data-copy', data.url || noteUrl || '');
      if (standaloneBtn) standaloneBtn.href = data.url || noteUrl || '#';
      if (readerScroll) readerScroll.scrollTop = 0;
      updateProgress();
      setSelectedCard(data.slug);
      body.classList.add('is-half-open');
      if (pushHistory && splitHref) {
        history.pushState({ half: true, apiUrl, splitHref, noteUrl }, '', splitHref);
      }
    } catch {
      if (splitHref) location.href = splitHref;
    }
  }

  function closeHalf(pushHistory) {
    body.classList.remove('is-half-open');
    setSelectedCard('');
    if (pushHistory && closeBtn) {
      history.pushState({ half: false }, '', closeBtn.getAttribute('href') || location.pathname);
    }
  }

  document.addEventListener('click', (e) => {
    const trigger = e.target.closest && e.target.closest('[data-open-half]');
    if (!trigger) return;
    if (e.metaKey || e.ctrlKey || e.shiftKey) {
      const noteUrl = trigger.getAttribute('data-note-url');
      if (noteUrl) window.open(noteUrl, '_blank', 'noopener');
      return;
    }
    e.preventDefault();
    openHalf(
      trigger.getAttribute('data-open-half'),
      trigger.getAttribute('data-split-href'),
      trigger.getAttribute('data-note-url'),
      true
    );
  });

  if (closeBtn) {
    closeBtn.addEventListener('click', (e) => {
      if (e.metaKey || e.ctrlKey) return;
      e.preventDefault();
      closeHalf(true);
    });
  }

  window.addEventListener('popstate', (e) => {
    if (e.state && e.state.half && e.state.apiUrl) {
      openHalf(e.state.apiUrl, e.state.splitHref, e.state.noteUrl, false);
    } else if (new URLSearchParams(location.search).get('read')) {
      location.reload();
    } else {
      closeHalf(false);
    }
  });

  // 9. Standalone TOC active heading scroll sync
  const tocLinks = Array.from(document.querySelectorAll('.standalone-toc a[href^="#"]'));
  if (tocLinks.length > 0) {
    const tocPairs = tocLinks
      .map((a) => {
        const id = a.getAttribute('href').slice(1);
        const el = id ? document.getElementById(id) : null;
        return el ? { a, el } : null;
      })
      .filter(Boolean);

    const syncToc = () => {
      if (tocPairs.length === 0) return;
      let active = tocPairs[0];
      const offset = (topbar ? topbar.offsetHeight : 48) + 36;
      for (const pair of tocPairs) {
        if (pair.el.getBoundingClientRect().top <= offset) {
          active = pair;
        } else {
          break;
        }
      }
      for (const pair of tocPairs) {
        pair.a.classList.toggle('is-active', pair === active);
      }
    };
    window.addEventListener('scroll', syncToc, { passive: true });
    syncToc();
  }

  // 10. Instant client-side quick-filter + search bar fallback + keyboard stepping (j/k)
  let initialServerQuery = '';
  let baseSummaryText = '';

  function ensureStageFeatures() {
    document.querySelectorAll('.seg-nav').forEach(initSlider);

    const grid = document.querySelector('.card-grid, .ch-grid');
    if (!grid) return;

    let input = document.querySelector('.search-box input');
    if (!input) {
      const catRow = document.querySelector('.cat-row') || document.querySelector('.filter-shell');
      const stageCol = document.querySelector('.stage-col');
      const host = catRow || stageCol;
      if (host) {
        const form = document.createElement('form');
        form.className = 'search-controls';
        form.method = 'get';
        form.action = location.pathname;

        const box = document.createElement('div');
        box.className = 'search-box';

        const inp = document.createElement('input');
        inp.type = 'search';
        inp.name = 'q';
        inp.placeholder = '快速过滤…';
        inp.setAttribute('aria-label', '快速过滤');

        const kbd = document.createElement('span');
        kbd.className = 'search-kbd';
        kbd.textContent = '/';

        box.appendChild(inp);
        box.appendChild(kbd);
        form.appendChild(box);
        if (catRow) {
          catRow.appendChild(form);
        } else {
          const shell = document.createElement('div');
          shell.className = 'filter-shell';
          shell.appendChild(form);
          host.insertBefore(shell, grid);
        }
        input = inp;
      }
    }

    initialServerQuery = input ? input.value.trim() : '';
    const summaryEl = document.querySelector('.result-summary');
    baseSummaryText = summaryEl ? summaryEl.textContent : '';
  }

  function applyLiveFilter(rawQuery) {
    const grid = document.querySelector('.card-grid, .ch-grid');
    if (!grid) return;
    const cards = Array.from(grid.querySelectorAll('.glow-card'));
    if (cards.length === 0) return;

    const q = (rawQuery || '').trim().toLowerCase();
    const tokens = q ? q.split(/\s+/).filter(Boolean) : [];
    const serverQ = initialServerQuery.toLowerCase();

    // If user didn't change away from initial server-filtered query and query equals serverQ, keep all rendered cards visible
    let shown = 0;
    for (const card of cards) {
      if (!card.dataset.searchCache) {
        card.dataset.searchCache = ((card.getAttribute('data-slug') || '') + ' ' + (card.textContent || '')).toLowerCase();
      }
      const match = tokens.length === 0 || (serverQ && q === serverQ) || tokens.every((tk) => card.dataset.searchCache.includes(tk));
      card.classList.toggle('is-filter-hidden', !match);
      if (!match) card.classList.remove('is-kbd-focus');
      if (match) shown++;
    }

    // Update live count indicator
    const summaryEl = document.querySelector('.result-summary');
    if (summaryEl) {
      summaryEl.textContent = tokens.length > 0 ? `${shown} / ${cards.length}` : (baseSummaryText || `${cards.length} / ${cards.length}`);
    } else {
      const catRow = document.querySelector('.cat-row');
      if (catRow) {
        let badge = catRow.querySelector('.live-filter-count');
        if (tokens.length > 0) {
          if (!badge) {
            badge = document.createElement('span');
            badge.className = 'live-filter-count';
            catRow.appendChild(badge);
          }
          badge.textContent = `${shown} / ${cards.length}`;
        } else if (badge) {
          badge.remove();
        }
      }
    }

    // Toggle client-side empty state
    let emptyBox = grid.querySelector('.client-empty-state');
    if (shown === 0) {
      if (!emptyBox) {
        emptyBox = document.createElement('div');
        emptyBox.className = 'client-empty-state';
        const h3 = document.createElement('h3');
        h3.textContent = '暂无匹配条目';
        const p = document.createElement('p');
        p.textContent = '未找到与当前关键词匹配的记录。';
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'btn-primary';
        btn.textContent = '清空搜索';
        btn.addEventListener('click', () => {
          const inp = document.querySelector('.search-box input');
          if (inp) {
            inp.value = '';
            applyLiveFilter('');
            inp.focus();
          }
        });
        emptyBox.appendChild(h3);
        emptyBox.appendChild(p);
        emptyBox.appendChild(btn);
        grid.appendChild(emptyBox);
      }
    } else if (emptyBox) {
      emptyBox.remove();
    }
  }

  ensureStageFeatures();

  document.addEventListener('input', (e) => {
    const input = e.target.closest && e.target.closest('.search-box input');
    if (!input) return;
    applyLiveFilter(input.value);
  });

  // 11. Update learning filters in place so the topbar and theme stay painted.
  if (location.pathname === '/learn') {
    let filterRequest;
    function filterQuery(url) {
      const params = new URL(url).searchParams;
      params.delete('read');
      return params.toString();
    }
    let appliedQuery = filterQuery(location.href);
    async function updateFilters(url, push, focused) {
      filterRequest?.abort();
      const query = filterQuery(url);
      if (query === appliedQuery) return;
      const request = new AbortController();
      filterRequest = request;
      try {
        const response = await fetch(url, { signal: request.signal });
        if (!response.ok) throw new Error('HTTP ' + response.status);
        const page = new DOMParser().parseFromString(await response.text(), 'text/html');
        const stage = page.querySelector('.stage-col');
        if (request.signal.aborted || body.classList.contains('is-half-open')) return;
        if (!stage) throw new Error('Missing learning results');
        document.querySelector('.stage-col').replaceWith(stage);
        ensureStageFeatures();
        if (focused) {
          const controls = Array.from(stage.querySelectorAll('.cat-pill, .tag-chip'));
          (controls.find((link) => link.href === focused.href) ||
            controls.find((link) => link.textContent === focused.textContent) ||
            stage.querySelector('[name=q]'))?.focus({ preventScroll: true });
        }
        appliedQuery = query;
        if (closeBtn) closeBtn.href = query ? '/learn?' + query : '/learn';
        if (push) history.pushState(null, '', url);
      } catch {
        if (request.signal.aborted) return;
        if (push) location.assign(url);
        else location.reload();
      }
    }

    document.addEventListener('click', (event) => {
      const link = event.target.closest('.cat-pill, .tag-chip');
      if (!link || event.button !== 0 || event.metaKey || event.ctrlKey ||
          event.shiftKey || event.altKey || body.classList.contains('is-half-open')) return;
      event.preventDefault();
      updateFilters(link.href, true, document.activeElement === link ? link : null);
    });
    document.addEventListener('submit', (event) => {
      if (!event.target.matches('.search-controls') ||
          body.classList.contains('is-half-open')) return;
      event.preventDefault();
      const url = new URL(event.target.action);
      url.search = new URLSearchParams(new FormData(event.target));
      updateFilters(url, true);
    });
    window.addEventListener('popstate', (event) => {
      if (event.state?.half || new URLSearchParams(location.search).has('read')) {
        filterRequest?.abort();
      } else {
        updateFilters(location.href, false);
      }
    });
  }

  // 12. Keyboard shortcuts: '/', 'Escape', and 'j'/'k'/'ArrowDown'/'ArrowUp' card stepping
  document.addEventListener('keydown', (e) => {
    const activeEl = document.activeElement;
    const tag = (activeEl && activeEl.tagName) || '';
    const isTyping = /INPUT|TEXTAREA|SELECT/.test(tag) || Boolean(activeEl && activeEl.isContentEditable);

    if (e.key === 'Escape') {
      const searchInput = document.querySelector('.search-box input');
      if (searchInput && activeEl === searchInput && searchInput.value) {
        e.preventDefault();
        searchInput.value = '';
        applyLiveFilter('');
        return;
      }
      if (body.classList.contains('is-half-open')) {
        e.preventDefault();
        closeHalf(true);
        return;
      }
      if (searchInput && activeEl === searchInput) {
        searchInput.blur();
      }
      return;
    }

    if (e.metaKey || e.ctrlKey || e.altKey || isTyping) return;

    if (e.key === '/') {
      const input = document.querySelector('.search-box input');
      if (input) {
        e.preventDefault();
        input.focus();
        input.select();
      }
      return;
    }

    const isArrowStep = e.key === 'ArrowDown' || e.key === 'ArrowUp';
    const isJkStep = e.key === 'j' || e.key === 'k';

    if (isArrowStep && (body.classList.contains('is-half-open') || (e.target.closest && e.target.closest('#half-reader')))) {
      return;
    }

    if (isJkStep || isArrowStep) {
      const cards = Array.from(document.querySelectorAll('.card-grid .glow-card:not(.is-filter-hidden), .ch-grid .glow-card:not(.is-filter-hidden)'));
      if (cards.length === 0) return;
      e.preventDefault();
      let cur = cards.findIndex((c) => c.classList.contains('is-kbd-focus'));
      if (cur === -1) cur = cards.findIndex((c) => c.classList.contains('is-selected'));
      const forward = e.key === 'j' || e.key === 'ArrowDown';
      const nextIdx = forward
        ? (cur < 0 ? 0 : Math.min(cards.length - 1, cur + 1))
        : (cur <= 0 ? 0 : cur - 1);
      cards.forEach((c, idx) => c.classList.toggle('is-kbd-focus', idx === nextIdx));
      cards[nextIdx].scrollIntoView({
        block: 'nearest',
        behavior: root.classList.contains('is-static') ? 'auto' : 'smooth',
      });
      return;
    }

    if ((e.key === 'Enter' || e.key === 'o') && !(e.target.closest && e.target.closest('button, a'))) {
      const focusedCard = document.querySelector('.glow-card.is-kbd-focus:not(.is-filter-hidden)');
      if (!focusedCard) return;
      const openTarget = focusedCard.querySelector('[data-open-half]') || focusedCard.querySelector('.ch-name-link, a.ch-url');
      if (openTarget) {
        e.preventDefault();
        openTarget.click();
      }
    }
  });
})();
