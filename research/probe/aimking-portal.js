/* ==========================================================================
   AIMKING MASTER KEY SERVER — Standalone Portal Controller (100% English)
   Shared by /aimking/index.php (Master Admin) & /aimking/reseller.php
   ========================================================================== */
(function () {
  'use strict';

  var THEME_KEY = 'aimking_hub_theme';

  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme === 'light' ? 'light' : 'dark');
    try { localStorage.setItem(THEME_KEY, theme === 'light' ? 'light' : 'dark'); } catch (_) {}
  }

  function initTheme() {
    var saved = 'dark';
    try { saved = localStorage.getItem(THEME_KEY) || 'dark'; } catch (_) {}
    applyTheme(saved);
    document.querySelectorAll('[data-theme-toggle]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var cur = document.documentElement.getAttribute('data-theme') || 'dark';
        applyTheme(cur === 'dark' ? 'light' : 'dark');
      });
    });
  }

  // Toast notification
  var toastTimer = null;
  function showToast(msg) {
    var el = document.getElementById('akToast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('is-show');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      el.classList.remove('is-show');
    }, 2400);
  }

  // Clipboard helper
  function copyText(text, label) {
    if (!text) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () {
        showToast((label || 'Copied') + ' to clipboard');
      }, function () {
        fallbackCopy(text, label);
      });
    } else {
      fallbackCopy(text, label);
    }
  }

  function fallbackCopy(text, label) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand('copy');
      showToast((label || 'Copied') + ' to clipboard');
    } catch (_) {
      showToast('Copy failed');
    }
    document.body.removeChild(ta);
  }

  function initCopyButtons() {
    document.addEventListener('click', function (e) {
      var btn = e.target.closest('[data-copy]');
      if (!btn) return;
      e.preventDefault();
      copyText(btn.getAttribute('data-copy'), btn.getAttribute('data-copy-label') || 'Copied');
    });
  }

  // Tab navigation (syncs desktop rail + mobile tabs + page title)
  function switchTab(tabId) {
    if (!tabId) return;
    var targetPane = document.querySelector('.ak-tab-pane[data-tab-pane="' + tabId + '"]');
    if (!targetPane) return;

    document.querySelectorAll('.ak-tab-pane').forEach(function (pane) {
      pane.classList.toggle('is-active', pane.getAttribute('data-tab-pane') === tabId);
    });
    document.querySelectorAll('[data-tab-btn]').forEach(function (btn) {
      var active = btn.getAttribute('data-tab-btn') === tabId;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });

    var titleEl = document.getElementById('akPageTitle');
    var activeBtn = document.querySelector('[data-tab-btn="' + tabId + '"][data-tab-title]');
    if (titleEl && activeBtn) {
      titleEl.textContent = activeBtn.getAttribute('data-tab-title');
    }

    try {
      var url = new URL(window.location.href);
      url.searchParams.set('tab', tabId);
      window.history.replaceState({}, '', url.toString());
    } catch (_) {}
  }

  function initTabs() {
    document.addEventListener('click', function (e) {
      var btn = e.target.closest('[data-tab-btn]');
      if (!btn) return;
      e.preventDefault();
      switchTab(btn.getAttribute('data-tab-btn'));
    });
  }

  // Modals
  function openModal(id) {
    var modal = document.getElementById(id);
    if (!modal) return;
    modal.classList.add('is-open');
    modal.setAttribute('aria-hidden', 'false');
    var first = modal.querySelector('input:not([type="hidden"]), select, textarea, button');
    if (first) setTimeout(function () { first.focus(); }, 30);
  }

  function closeAllModals() {
    document.querySelectorAll('.ak-modal-backdrop.is-open').forEach(function (m) {
      m.classList.remove('is-open');
      m.setAttribute('aria-hidden', 'true');
    });
  }

  function initModals() {
    document.addEventListener('click', function (e) {
      var closer = e.target.closest('[data-modal-close]');
      if (closer) {
        e.preventDefault();
        closeAllModals();
        return;
      }
      if (e.target.classList && e.target.classList.contains('ak-modal-backdrop')) {
        closeAllModals();
      }
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') closeAllModals();
    });
  }

  // Confirmations (safe dataset-based, zero inline quote bugs)
  function initConfirms() {
    document.addEventListener('submit', function (e) {
      var msg = e.target.getAttribute('data-confirm');
      if (msg && !window.confirm(msg)) {
        e.preventDefault();
      }
    });
  }

  // Live UTC clock
  function initClock() {
    var el = document.getElementById('akUtcClock');
    if (!el) return;
    function tick() {
      var d = new Date();
      var pad = function (n) { return n < 10 ? '0' + n : String(n); };
      el.textContent = d.getUTCFullYear() + '-' + pad(d.getUTCMonth() + 1) + '-' + pad(d.getUTCDate()) +
        ' ' + pad(d.getUTCHours()) + ':' + pad(d.getUTCMinutes()) + ':' + pad(d.getUTCSeconds()) + ' UTC';
    }
    tick();
    setInterval(tick, 1000);
  }

  // Duration presets & live duration preview
  function initDurationPresets() {
    var form = document.getElementById('akCreateKeyForm');
    if (!form) return;
    var daysInput = form.querySelector('input[name="days"]');
    var hoursInput = form.querySelector('input[name="hours"]');
    var modeSelect = form.querySelector('select[name="activate_mode"]');
    var preview = document.getElementById('akDurationPreview');

    function updatePreview() {
      if (!preview) return;
      var mode = modeSelect ? modeSelect.value : 'first_use';
      if (mode === 'forever') {
        preview.textContent = 'Duration: Lifetime (never expires)';
        return;
      }
      var d = parseInt(daysInput && daysInput.value ? daysInput.value : '0', 10) || 0;
      var h = parseInt(hoursInput && hoursInput.value ? hoursInput.value : '0', 10) || 0;
      if (d <= 0 && h <= 0) {
        preview.textContent = 'Enter days or hours (> 0)';
        return;
      }
      var parts = [];
      if (d > 0) parts.push(d + (d === 1 ? ' day' : ' days'));
      if (h > 0) parts.push(h + (h === 1 ? ' hour' : ' hours'));
      var modeLabel = mode === 'immediate_fixed' ? 'Starts immediately' : 'Starts on first login';
      preview.textContent = 'Duration: ' + parts.join(' ') + ' — ' + modeLabel;
    }

    form.querySelectorAll('[data-preset-days]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        form.querySelectorAll('[data-preset-days]').forEach(function (b) { b.classList.remove('is-active'); });
        btn.classList.add('is-active');
        var d = btn.getAttribute('data-preset-days');
        var h = btn.getAttribute('data-preset-hours');
        var m = btn.getAttribute('data-preset-mode');
        if (daysInput) daysInput.value = d;
        if (hoursInput) hoursInput.value = h;
        if (modeSelect && m) modeSelect.value = m;
        updatePreview();
      });
    });

    [daysInput, hoursInput, modeSelect].forEach(function (el) {
      if (el) el.addEventListener('input', updatePreview);
      if (el) el.addEventListener('change', updatePreview);
    });
    updatePreview();
  }

  // Instant search + status filter for tables
  function initTableFilters() {
    var search = document.getElementById('akKeySearch');
    var rows = document.querySelectorAll('[data-key-row]');
    var counter = document.getElementById('akKeyVisibleCount');
    var activeStatus = 'all';

    function applyFilter() {
      var q = search ? search.value.trim().toLowerCase() : '';
      var visible = 0;
      rows.forEach(function (row) {
        var hay = (row.getAttribute('data-search') || '').toLowerCase();
        var st = row.getAttribute('data-status') || '';
        var matchQ = !q || hay.indexOf(q) !== -1;
        var matchS = activeStatus === 'all' || st === activeStatus;
        var show = matchQ && matchS;
        row.style.display = show ? '' : 'none';
        if (show) visible++;
      });
      if (counter) counter.textContent = visible + ' shown';
    }

    if (search) {
      search.addEventListener('input', applyFilter);
      document.addEventListener('keydown', function (e) {
        if (e.key === '/' && document.activeElement && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) {
          e.preventDefault();
          search.focus();
        }
      });
    }

    document.querySelectorAll('[data-status-filter]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        activeStatus = btn.getAttribute('data-status-filter') || 'all';
        document.querySelectorAll('[data-status-filter]').forEach(function (b) {
          b.classList.toggle('is-active', b === btn);
        });
        applyFilter();
      });
    });

    if (rows.length > 0) applyFilter();
  }

  // Expose tiny namespace for page-specific modal wiring
  window.AimKingPortal = {
    openModal: openModal,
    closeAllModals: closeAllModals,
    switchTab: switchTab,
    showToast: showToast,
    copyText: copyText
  };

  document.addEventListener('DOMContentLoaded', function () {
    initTheme();
    initCopyButtons();
    initTabs();
    initModals();
    initConfirms();
    initClock();
    initDurationPresets();
    initTableFilters();
  });
})();
