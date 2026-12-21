/*! academy-core.js — Académie Lumière / Libellule ECO
 * Module partagé des pages de cours : progression, attestation imprimable, livret PDF.
 * IIFE, JS vanilla, 0 dépendance, localStorage préfixé al_.
 * Human seal: false. Aucune donnée envoyée : tout reste dans le navigateur.
 */
(function () {
  'use strict';

  if (typeof window === 'undefined' || window.__ALC_CORE__) return;
  window.__ALC_CORE__ = true;

  var STORE_KEY = 'al_core_v1';
  var ACADEMY_HREF = '/libellule-eco/academy.html';
  var MENTION = 'Attestation de participation, non accréditée, non affiliée à un organisme officiel';

  /* ------------------------------------------------------------------ */
  /* Utilitaires                                                        */
  /* ------------------------------------------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function readStore() {
    try {
      var raw = localStorage.getItem(STORE_KEY);
      var s = raw ? JSON.parse(raw) : null;
      if (!s || typeof s !== 'object') s = {};
      if (typeof s.prenom !== 'string') s.prenom = '';
      if (!s.viewed || typeof s.viewed !== 'object') s.viewed = {};
      if (!s.att || typeof s.att !== 'object') s.att = {};
      return s;
    } catch (e) {
      return { prenom: '', viewed: {}, att: {} };
    }
  }

  function writeStore(store) {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(store)); } catch (e) {}
  }

  function pageSlug() {
    var path = String(location.pathname || '/');
    var parts = path.split('/').filter(function (p) { return p !== ''; });
    if (parts.length && /\.html?$/i.test(parts[parts.length - 1])) parts.pop();
    var seg = parts.length ? parts[parts.length - 1] : 'accueil';
    return seg.toLowerCase().replace(/[^a-z0-9-]/g, '') || 'accueil';
  }

  /* Lit un objet JSON affecté à `var DATA = {...}` dans un script inline. */
  function extractJsonObject(text, marker) {
    var i = text.indexOf(marker);
    if (i === -1) return null;
    i += marker.length;
    while (i < text.length && /\s/.test(text.charAt(i))) i++;
    if (text.charAt(i) !== '{') return null;
    var depth = 0, inStr = false, escp = false;
    for (var j = i; j < text.length; j++) {
      var ch = text.charAt(j);
      if (inStr) {
        if (escp) escp = false;
        else if (ch === '\\') escp = true;
        else if (ch === '"') inStr = false;
      } else if (ch === '"') {
        inStr = true;
      } else if (ch === '{') {
        depth++;
      } else if (ch === '}') {
        depth--;
        if (depth === 0) return text.slice(i, j + 1);
      }
    }
    return null;
  }

  /* Récupère le cours de la page depuis le JSON inline (catalogue embarqué). */
  function readPageCourse() {
    var out = { key: null, course: null };
    var scripts = document.getElementsByTagName('script');
    for (var i = 0; i < scripts.length; i++) {
      var el = scripts[i];
      if (el.src) continue;
      var txt = el.textContent || '';
      if (!out.key) {
        var mk = /var\s+KEY\s*=\s*'([^']+)'/.exec(txt);
        if (mk) out.key = mk[1];
      }
      if (!out.course && txt.indexOf('var DATA = ') !== -1) {
        var jsonTxt = extractJsonObject(txt, 'var DATA = ');
        if (jsonTxt) {
          try {
            var data = JSON.parse(jsonTxt);
            if (data && data.courses && data.courses.length) out.course = data.courses[0];
          } catch (e) {}
        }
      }
      if (out.key && out.course) break;
    }
    return out;
  }

  function readEnrollment(key, course) {
    if (!key) return null;
    try {
      var raw = localStorage.getItem(key);
      if (!raw) return null;
      var st = JSON.parse(raw);
      if (!st || !st.enrollments || typeof st.enrollments !== 'object') return null;
      if (course && st.enrollments[course.slug]) return st.enrollments[course.slug];
      var keys = Object.keys(st.enrollments);
      return keys.length ? st.enrollments[keys[0]] : null;
    } catch (e) {
      return null;
    }
  }

  /* ------------------------------------------------------------------ */
  /* État de la page                                                    */
  /* ------------------------------------------------------------------ */
  var page = pageSlug();
  var info = readPageCourse();
  var course = info.course;
  var pageKey = info.key || ('al_v1_' + page);
  var allLessonIds = [];
  if (course && course.modules) {
    course.modules.forEach(function (m) {
      (m.lessons || []).forEach(function (l) { if (l && l.id) allLessonIds.push(String(l.id)); });
    });
  }
  var courseSlug = (course && course.slug) || page;

  function computeProgress() {
    var store = readStore();
    var enr = readEnrollment(pageKey, course);
    var done = {};
    if (enr && Object.prototype.toString.call(enr.lessons) === '[object Array]') {
      enr.lessons.forEach(function (id) { done[String(id)] = true; });
    }
    var viewed = store.viewed[page] || [];
    if (Object.prototype.toString.call(viewed) === '[object Array]') {
      viewed.forEach(function (id) { done[String(id)] = true; });
    }
    var quizPassed = !!(enr && enr.quiz && enr.quiz.passed);
    var quiz = (enr && enr.quiz && typeof enr.quiz === 'object') ? enr.quiz : null;
    var total = allLessonIds.length;
    var doneCount = 0;
    if (total) {
      allLessonIds.forEach(function (id) { if (done[id]) doneCount++; });
    } else {
      doneCount = Object.keys(done).length;
    }
    var units = total + 1; /* leçons + quiz final */
    var unitsDone = doneCount + (quizPassed ? 1 : 0);
    var percent = units ? Math.max(0, Math.min(100, Math.round(unitsDone / units * 100))) : 0;

    var nextLessonId = null;
    for (var i = 0; i < allLessonIds.length; i++) {
      if (!done[allLessonIds[i]]) { nextLessonId = allLessonIds[i]; break; }
    }
    if (!nextLessonId && !quizPassed) nextLessonId = null;

    return {
      total: total,
      done: doneCount,
      quizPassed: quizPassed,
      quiz: quiz && typeof quiz.score !== 'undefined' ? quiz : null,
      percent: percent,
      nextLessonId: nextLessonId
    };
  }

  /* Marque la leçon courante (#/lecon/<slug>/<id>) comme vue. */
  function trackHash() {
    var m = /^#\/lecon\/([^/]+)\/([^/?#]+)/.exec(String(location.hash || ''));
    if (!m) return false;
    var lid = decodeURIComponent(m[2]);
    if (allLessonIds.length && allLessonIds.indexOf(lid) === -1) {
      /* id inconnu du cours courant : on ignore */
      return false;
    }
    var store = readStore();
    var arr = store.viewed[page];
    if (Object.prototype.toString.call(arr) !== '[object Array]') arr = [];
    if (arr.indexOf(lid) === -1) {
      arr.push(lid);
      store.viewed[page] = arr;
      writeStore(store);
      return true;
    }
    return false;
  }

  function resume() {
    var st = computeProgress();
    var target;
    if (st.nextLessonId) target = '#/lecon/' + encodeURIComponent(courseSlug) + '/' + encodeURIComponent(st.nextLessonId);
    else if (!st.quizPassed) target = '#/quiz/' + encodeURIComponent(courseSlug);
    else target = '#/certificat/' + encodeURIComponent(courseSlug);
    if (location.hash === target) { window.scrollTo(0, 0); return; }
    location.hash = target;
  }

  /* ------------------------------------------------------------------ */
  /* Identifiant court d'attestation                                    */
  /* ------------------------------------------------------------------ */
  function genId() {
    var s = '';
    try {
      var buf = new Uint8Array(4);
      (window.crypto || window.msCrypto).getRandomValues(buf);
      for (var i = 0; i < buf.length; i++) s += ('0' + buf[i].toString(36)).slice(-2);
    } catch (e) {
      s = Math.random().toString(36).slice(2, 10);
    }
    s = String(s).replace(/[^a-z0-9]/gi, '').toUpperCase();
    while (s.length < 6) s += 'X';
    return 'ALC-' + s.slice(0, 6);
  }

  function frDate(d) {
    try { return d.toLocaleDateString('fr-CA', { year: 'numeric', month: 'long', day: 'numeric' }); }
    catch (e) { return d.toISOString().slice(0, 10); }
  }

  /* ------------------------------------------------------------------ */
  /* Styles                                                             */
  /* ------------------------------------------------------------------ */
  var CSS =
    '#alc-root{--alc-bg:#16121d;--alc-ink:#f1e9fb;--alc-violet:#d9b8ff;--alc-gold:#ffd58a;--alc-line:rgba(217,184,255,.28);font-family:inherit}' +
    '#alc-root *{box-sizing:border-box}' +
    /* --- badge flottant --- */
    '#alc-badge{position:fixed;right:18px;bottom:62px;z-index:9990;display:flex;align-items:center;gap:12px;' +
      'padding:10px 12px 10px 16px;border-radius:16px;background:rgba(22,18,29,.94);color:var(--alc-ink);' +
      'border:1px solid var(--alc-line);box-shadow:0 12px 34px rgba(0,0,0,.42),0 0 0 1px rgba(255,213,138,.06) inset;' +
      'backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);max-width:calc(100vw - 28px);font-size:13.5px;line-height:1.2}' +
    '#alc-badge .alc-badge-txt{display:flex;flex-direction:column;gap:5px;min-width:0}' +
    '#alc-badge .alc-badge-label{font-weight:700;letter-spacing:.01em;white-space:nowrap;color:var(--alc-ink)}' +
    '#alc-badge .alc-badge-label b{color:var(--alc-gold);font-variant-numeric:tabular-nums}' +
    '#alc-badge .alc-badge-sub{font-size:11px;color:rgba(241,233,251,.62);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}' +
    '#alc-badge .alc-track{width:132px;height:5px;border-radius:99px;background:rgba(217,184,255,.16);overflow:hidden}' +
    '#alc-badge .alc-fill{height:100%;width:0%;border-radius:99px;background:linear-gradient(90deg,var(--alc-violet),var(--alc-gold));transition:width .35s ease}' +
    /* --- boutons --- */
    '#alc-root .alc-btn{appearance:none;-webkit-appearance:none;font:inherit;cursor:pointer;border-radius:10px;' +
      'padding:7px 12px;border:1px solid var(--alc-line);background:rgba(217,184,255,.10);color:var(--alc-ink);' +
      'white-space:nowrap;text-decoration:none;display:inline-flex;align-items:center;gap:6px;transition:background .15s,border-color .15s,transform .15s}' +
    '#alc-root .alc-btn:hover{background:rgba(217,184,255,.20);border-color:var(--alc-violet)}' +
    '#alc-root .alc-btn:focus-visible{outline:2px solid var(--alc-gold);outline-offset:2px}' +
    '#alc-root .alc-btn:active{transform:translateY(1px)}' +
    '#alc-root .alc-btn-gold{background:linear-gradient(135deg,rgba(255,213,138,.22),rgba(217,184,255,.16));border-color:rgba(255,213,138,.45);color:var(--alc-gold);font-weight:700}' +
    '#alc-root .alc-btn-gold:hover{background:linear-gradient(135deg,rgba(255,213,138,.34),rgba(217,184,255,.24));border-color:var(--alc-gold)}' +
    '#alc-badge .alc-btn{padding:6px 11px;font-size:12.5px;font-weight:700}' +
    /* --- barre bas de page --- */
    '#alc-bar{position:fixed;left:0;right:0;bottom:0;z-index:9991;display:flex;align-items:center;justify-content:center;gap:8px;' +
      'padding:7px 12px;background:rgba(18,15,24,.94);border-top:1px solid var(--alc-line);color:var(--alc-ink);' +
      'backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);box-shadow:0 -8px 24px rgba(0,0,0,.28);' +
      'flex-wrap:wrap;font-size:12.5px;line-height:1.2}' +
    '#alc-bar .alc-bar-brand{font-weight:700;color:var(--alc-violet);letter-spacing:.06em;text-transform:uppercase;font-size:10.5px;margin-right:4px;white-space:nowrap}' +
    '#alc-bar .alc-btn{padding:6px 11px;font-size:12.5px}' +
    '#alc-bar .alc-link{color:var(--alc-gold);text-decoration:none;font-weight:700;padding:6px 10px;border-radius:10px;white-space:nowrap}' +
    '#alc-bar .alc-link:hover{background:rgba(255,213,138,.14)}' +
    '#alc-bar .alc-link:focus-visible{outline:2px solid var(--alc-gold);outline-offset:2px}' +
    'html.alc-bar-on body{padding-bottom:54px}' +
    /* --- modale --- */
    '#alc-modal{position:fixed;inset:0;z-index:9995;display:none;align-items:flex-start;justify-content:center;' +
      'padding:24px 14px 64px;background:rgba(8,6,12,.72);backdrop-filter:blur(4px);-webkit-backdrop-filter:blur(4px);overflow:auto}' +
    '#alc-modal.alc-open{display:flex}' +
    '#alc-modal .alc-modal-card{width:100%;max-width:760px;background:var(--alc-bg);color:var(--alc-ink);' +
      'border:1px solid var(--alc-line);border-radius:20px;box-shadow:0 30px 80px rgba(0,0,0,.6);padding:22px 22px 18px;position:relative}' +
    '#alc-modal .alc-modal-head{display:flex;align-items:baseline;justify-content:space-between;gap:12px;margin-bottom:14px}' +
    '#alc-modal .alc-modal-title{font-size:18px;font-weight:700;color:var(--alc-violet);margin:0}' +
    '#alc-modal .alc-x{appearance:none;-webkit-appearance:none;border:1px solid var(--alc-line);background:rgba(217,184,255,.10);color:var(--alc-ink);' +
      'border-radius:9px;width:32px;height:32px;font-size:17px;line-height:1;cursor:pointer;flex:none}' +
    '#alc-modal .alc-x:hover{background:rgba(217,184,255,.22)}' +
    '#alc-modal .alc-x:focus-visible{outline:2px solid var(--alc-gold);outline-offset:2px}' +
    '#alc-modal label.alc-label{display:block;font-size:13px;font-weight:700;margin:0 0 6px;color:var(--alc-ink)}' +
    '#alc-modal input.alc-input{width:100%;padding:12px 14px;border-radius:12px;border:1px solid var(--alc-line);' +
      'background:rgba(255,255,255,.06);color:var(--alc-ink);font:inherit;font-size:16px}' +
    '#alc-modal input.alc-input::placeholder{color:rgba(241,233,251,.42)}' +
    '#alc-modal input.alc-input:focus-visible{outline:2px solid var(--alc-gold);outline-offset:1px;border-color:var(--alc-violet)}' +
    '#alc-modal .alc-hint{font-size:12.5px;color:rgba(241,233,251,.62);margin:8px 0 0}' +
    '#alc-modal .alc-err{font-size:13px;color:#ffb3a7;margin:8px 0 0;min-height:1em}' +
    '#alc-modal .alc-actions{display:flex;flex-wrap:wrap;gap:10px;margin-top:16px;align-items:center}' +
    '#alc-modal .alc-btn{padding:10px 16px;font-size:14px}' +
    /* --- attestation (document) --- */
    '#alc-attestation{background:#fdfbf7;color:#1d1a16;border-radius:14px;padding:38px 40px 30px;border:2px solid #b08a3e;' +
      'position:relative;margin-top:6px;font-family:Georgia,"Times New Roman",serif}' +
    '#alc-attestation:before{content:"";position:absolute;inset:9px;border:1px solid rgba(176,138,62,.45);border-radius:8px;pointer-events:none}' +
    '#alc-attestation .alc-att-kicker{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-size:11px;letter-spacing:.18em;text-transform:uppercase;color:#7a5a1e;font-weight:700;margin:0 0 10px;text-align:center}' +
    '#alc-attestation .alc-att-title{font-size:30px;line-height:1.15;margin:0 0 4px;text-align:center;font-weight:700;color:#241f18;letter-spacing:.01em}' +
    '#alc-attestation .alc-att-rule{width:64px;height:2px;background:#b08a3e;margin:14px auto 22px}' +
    '#alc-attestation .alc-att-lead{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-size:13px;text-align:center;color:#5d5548;margin:0 0 4px}' +
    '#alc-attestation .alc-att-name{font-size:34px;text-align:center;font-weight:700;color:#14110d;margin:0 0 6px;word-break:break-word;line-height:1.15}' +
    '#alc-attestation .alc-att-course{text-align:center;font-size:17px;color:#2a251d;margin:14px auto 22px;max-width:560px;line-height:1.4}' +
    '#alc-attestation .alc-att-course strong{font-weight:700}' +
    '#alc-attestation .alc-att-meta{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px 18px;' +
      'border-top:1px solid #ddd2bd;border-bottom:1px solid #ddd2bd;padding:14px 4px;margin:0 0 18px;font-family:system-ui,-apple-system,"Segoe UI",sans-serif}' +
    '#alc-attestation .alc-att-meta span{display:block;font-size:10.5px;letter-spacing:.12em;text-transform:uppercase;color:#7a6d59;margin-bottom:3px}' +
    '#alc-attestation .alc-att-meta strong{font-size:14.5px;color:#1d1a16}' +
    '#alc-attestation .alc-att-mention{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-size:12.5px;line-height:1.45;color:#5d5548;text-align:center;margin:0}' +
    '#alc-attestation .alc-att-sign{display:flex;justify-content:space-between;gap:16px;margin-top:26px;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;font-size:12px;color:#5d5548}' +
    '#alc-attestation .alc-att-sign strong{display:block;color:#1d1a16;border-top:1px solid #b8ae9b;padding-top:5px;font-size:12.5px}' +
    /* --- impression --- */
    '@media print{' +
      'html.alc-print-livret #alc-root,html.alc-print-livret .site-header,html.alc-print-livret .site-footer,' +
      'html.alc-print-livret .skip-link,html.alc-print-livret .crumbs,html.alc-print-livret #toasts,' +
      'html.alc-print-livret .btn,html.alc-print-livret .no-print,html.alc-print-livret .buybox,' +
      'html.alc-print-livret [data-action]{display:none !important}' +
      'html.alc-print-livret body{background:#fff !important;padding-bottom:0 !important}' +
      'html.alc-print-attestation body>*:not(#alc-root){display:none !important}' +
      'html.alc-print-attestation body{padding-bottom:0 !important;background:#fff !important}' +
      'html.alc-print-attestation #alc-root>*:not(#alc-modal){display:none !important}' +
      'html.alc-print-attestation #alc-modal{position:static !important;display:block !important;background:#fff !important;' +
        'padding:0 !important;overflow:visible !important;inset:auto !important;backdrop-filter:none !important;-webkit-backdrop-filter:none !important}' +
      'html.alc-print-attestation #alc-modal .alc-modal-card{max-width:none !important;background:#fff !important;color:#000 !important;' +
        'border:none !important;box-shadow:none !important;padding:0 !important;border-radius:0 !important}' +
      'html.alc-print-attestation #alc-modal .alc-modal-head,html.alc-print-attestation #alc-modal .alc-actions,' +
      'html.alc-print-attestation #alc-modal .alc-att-form{display:none !important}' +
      'html.alc-print-attestation #alc-attestation{margin:0 !important;border-radius:0 !important;border-color:#8a6a2c !important;' +
        '-webkit-print-color-adjust:exact;print-color-adjust:exact}' +
      '@page{margin:14mm}' +
    '}';

  /* ------------------------------------------------------------------ */
  /* Construction du DOM                                                */
  /* ------------------------------------------------------------------ */
  var els = {};

  function build() {
    var style = document.createElement('style');
    style.id = 'alc-style';
    style.appendChild(document.createTextNode(CSS));
    (document.head || document.documentElement).appendChild(style);

    var root = document.createElement('div');
    root.id = 'alc-root';

    /* Badge flottant */
    var badge = document.createElement('div');
    badge.id = 'alc-badge';
    badge.setAttribute('role', 'status');
    badge.setAttribute('aria-live', 'polite');
    badge.innerHTML =
      '<div class="alc-badge-txt">' +
        '<span class="alc-badge-label">Progression : <b id="alc-pct">0 %</b></span>' +
        '<span class="alc-track" aria-hidden="true"><span class="alc-fill" id="alc-fill"></span></span>' +
        '<span class="alc-badge-sub" id="alc-sub"></span>' +
      '</div>' +
      '<button type="button" class="alc-btn alc-btn-gold" id="alc-resume" data-alc="resume">Reprendre</button>';
    root.appendChild(badge);

    /* Barre discrète en bas */
    var bar = document.createElement('div');
    bar.id = 'alc-bar';
    bar.setAttribute('role', 'navigation');
    bar.setAttribute('aria-label', 'Actions du cours');
    bar.innerHTML =
      '<span class="alc-bar-brand" aria-hidden="true">Académie Lumière</span>' +
      '<button type="button" class="alc-btn" id="alc-bar-resume" data-alc="resume">Reprendre</button>' +
      '<button type="button" class="alc-btn alc-btn-gold" id="alc-att-open" data-alc="attestation">Attestation</button>' +
      '<button type="button" class="alc-btn" id="alc-pdf" data-alc="livret">Livret PDF</button>' +
      '<a class="alc-link" id="alc-academy-link" href="' + ACADEMY_HREF + '">Academy &rarr;</a>';
    root.appendChild(bar);

    /* Modale attestation */
    var modal = document.createElement('div');
    modal.id = 'alc-modal';
    modal.setAttribute('role', 'dialog');
    modal.setAttribute('aria-modal', 'true');
    modal.setAttribute('aria-labelledby', 'alc-modal-title');
    modal.innerHTML =
      '<div class="alc-modal-card" role="document">' +
        '<div class="alc-modal-head">' +
          '<h2 class="alc-modal-title" id="alc-modal-title">Attestation de participation</h2>' +
          '<button type="button" class="alc-x" id="alc-close-x" data-alc="close" aria-label="Fermer">&times;</button>' +
        '</div>' +
        '<div id="alc-modal-body"></div>' +
      '</div>';
    root.appendChild(modal);

    document.body.appendChild(root);
    document.documentElement.className += ' alc-bar-on';

    els.root = root;
    els.badge = badge;
    els.pct = document.getElementById('alc-pct');
    els.fill = document.getElementById('alc-fill');
    els.sub = document.getElementById('alc-sub');
    els.modal = modal;
    els.modalBody = document.getElementById('alc-modal-body');
    els.modalTitle = document.getElementById('alc-modal-title');

    root.addEventListener('click', onClick);
    modal.addEventListener('click', function (e) {
      if (e.target === modal) closeModal();
    });
    document.addEventListener('keydown', function (e) {
      if ((e.key === 'Escape' || e.keyCode === 27) && modal.classList.contains('alc-open')) closeModal();
    });
    window.addEventListener('afterprint', clearPrintClasses);
  }

  function clearPrintClasses() {
    var cl = document.documentElement.classList;
    cl.remove('alc-print-attestation');
    cl.remove('alc-print-livret');
  }

  /* ------------------------------------------------------------------ */
  /* Rendu progression                                                  */
  /* ------------------------------------------------------------------ */
  function render() {
    if (!els.pct) return;
    var st = computeProgress();
    els.pct.textContent = st.percent + ' %';
    els.fill.style.width = st.percent + ' %';
    var sub = st.total
      ? st.done + ' / ' + st.total + ' leçons' + (st.quizPassed ? ' · quiz réussi' : '')
      : (st.quizPassed ? 'quiz réussi' : 'leçons marquées lues');
    els.sub.textContent = sub;
    els.badge.setAttribute('aria-label', 'Progression : ' + st.percent + ' %' + (st.total ? ' — ' + sub : ''));
  }

  /* ------------------------------------------------------------------ */
  /* Attestation                                                        */
  /* ------------------------------------------------------------------ */
  function openModal() {
    els.modal.classList.add('alc-open');
    document.body.style.overflow = 'hidden';
  }

  function closeModal() {
    els.modal.classList.remove('alc-open');
    document.body.style.overflow = '';
    clearPrintClasses();
  }

  function showForm() {
    var store = readStore();
    els.modalTitle.textContent = 'Attestation de participation';
    els.modalBody.innerHTML =
      '<form class="alc-att-form" id="alc-att-form" novalidate>' +
        '<label class="alc-label" for="alc-prenom">Prénom de l\'apprenant</label>' +
        '<input class="alc-input" id="alc-prenom" name="prenom" type="text" maxlength="80" autocomplete="given-name" ' +
          'placeholder="Ton prénom" value="' + esc(store.prenom || '') + '" aria-describedby="alc-hint">' +
        '<p class="alc-hint" id="alc-hint">Le prénom reste dans ton navigateur (localStorage). Aucune donnée n\'est envoyée.</p>' +
        '<p class="alc-err" id="alc-att-err" role="alert" aria-live="assertive"></p>' +
        '<div class="alc-actions">' +
          '<button type="submit" class="alc-btn alc-btn-gold" id="alc-att-generate">Générer l\'attestation</button>' +
          '<button type="button" class="alc-btn" data-alc="close">Annuler</button>' +
        '</div>' +
      '</form>';
    var inp = document.getElementById('alc-prenom');
    if (inp) { try { inp.focus(); } catch (e) {} }
  }

  function showAttestation(prenom) {
    var st = computeProgress();
    var store = readStore();
    var rec = store.att[page];
    if (!rec || typeof rec !== 'object' || !rec.id) {
      rec = { id: genId(), date: new Date().toISOString() };
      store.att[page] = rec;
    }
    store.prenom = prenom;
    writeStore(store);

    var now = new Date();
    var dateTxt = frDate(now);
    var courseTitle = document.title || courseSlug;
    var rows = '';
    rows += '<div><span>Date</span><strong>' + esc(dateTxt) + '</strong></div>';
    if (st.quiz) {
      rows += '<div><span>Score au quiz</span><strong>' + esc(st.quiz.score) + ' / ' + esc(st.quiz.total) + ' · ' + esc(st.quiz.percent) + ' %</strong></div>';
    }
    rows += '<div><span>Progression</span><strong>' + esc(st.percent) + ' %</strong></div>';
    rows += '<div><span>Identifiant</span><strong>' + esc(rec.id) + '</strong></div>';

    els.modalTitle.textContent = 'Attestation — aperçu imprimable';
    els.modalBody.innerHTML =
      '<article id="alc-attestation" aria-label="Attestation de participation">' +
        '<p class="alc-att-kicker">Académie Lumière · Libellule ECO</p>' +
        '<h1 class="alc-att-title">Attestation de participation</h1>' +
        '<div class="alc-att-rule" aria-hidden="true"></div>' +
        '<p class="alc-att-lead">Décernée à</p>' +
        '<p class="alc-att-name" id="alc-att-name">' + esc(prenom) + '</p>' +
        '<p class="alc-att-course">pour le cours<br><strong id="alc-att-course">' + esc(courseTitle) + '</strong></p>' +
        '<div class="alc-att-meta">' + rows + '</div>' +
        '<p class="alc-att-mention" id="alc-att-mention">' + esc(MENTION) + '</p>' +
        '<div class="alc-att-sign">' +
          '<div>Signature de l\'apprenant·e<strong>&nbsp;</strong></div>' +
          '<div>Libellule ECO · Académie Lumière<strong>' + esc(rec.id) + '</strong></div>' +
        '</div>' +
      '</article>' +
      '<div class="alc-actions">' +
        '<button type="button" class="alc-btn alc-btn-gold" id="alc-att-print" data-alc="print-att">Imprimer / PDF</button>' +
        '<button type="button" class="alc-btn" id="alc-att-edit" data-alc="att-edit">Modifier le prénom</button>' +
        '<button type="button" class="alc-btn" data-alc="close">Fermer</button>' +
      '</div>';
  }

  function printAttestation() {
    document.documentElement.classList.add('alc-print-attestation');
    try {
      window.focus();
      window.print();
    } catch (e) {}
    setTimeout(clearPrintClasses, 1500);
  }

  function printLivret() {
    document.documentElement.classList.add('alc-print-livret');
    try {
      window.focus();
      window.print();
    } catch (e) {}
    setTimeout(clearPrintClasses, 1500);
  }

  /* ------------------------------------------------------------------ */
  /* Événements                                                         */
  /* ------------------------------------------------------------------ */
  function onClick(e) {
    var t = e.target;
    while (t && t !== document && !(t.getAttribute && t.getAttribute('data-alc'))) t = t.parentNode;
    if (!t || t === document || !t.getAttribute) return;
    var act = t.getAttribute('data-alc');
    if (act === 'resume') {
      e.preventDefault();
      resume();
    } else if (act === 'attestation') {
      e.preventDefault();
      showForm();
      openModal();
    } else if (act === 'livret') {
      e.preventDefault();
      printLivret();
    } else if (act === 'close') {
      e.preventDefault();
      closeModal();
    } else if (act === 'print-att') {
      e.preventDefault();
      printAttestation();
    } else if (act === 'att-edit') {
      e.preventDefault();
      showForm();
    }
  }

  function onSubmit(e) {
    var f = e.target;
    if (!f || f.id !== 'alc-att-form') return;
    e.preventDefault();
    var inp = document.getElementById('alc-prenom');
    var err = document.getElementById('alc-att-err');
    var name = inp ? String(inp.value || '').trim().replace(/\s+/g, ' ') : '';
    if (name.length < 2) {
      if (err) err.textContent = 'Entre ton prénom (2 caractères minimum).';
      if (inp) { try { inp.focus(); } catch (er) {} }
      return;
    }
    showAttestation(name);
  }

  function refresh() {
    if (trackHash()) { /* hash suivi, progression mise à jour */ }
    render();
  }

  /* La page SPA change le hash sans recharger : on observe. */
  window.addEventListener('hashchange', function () { setTimeout(refresh, 0); });
  /* Cocher une leçon dans la page met à jour le localStorage de page : on rafraîchit après les clics. */
  document.addEventListener('click', function () { setTimeout(render, 60); }, false);
  document.addEventListener('submit', onSubmit, true);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) render(); });

  function init() {
    if (!document.body) return;
    build();
    refresh();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
