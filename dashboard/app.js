// DUM-E & U dashboard (steps 33-35). Read-only: it only GETs public, already sanitized files.
// No keys, no writes, no third-party scripts. Fetched text is always set with textContent.
{
  'use strict';

  const SAFE_REPO = /^[\w.-]+\/[\w.-]+$/;
  const REPORT_NAME = /^[\w.-]+\.md$/;
  const NAME_KEY = 'dumeu-name';
  const CHANGELOGS = [['jarvis', 'Jarvis'], ['dume', 'DUM-E'], ['u', 'U'], ['fixes', 'Fixes']];

  function findRepo() {
    const asked = new URLSearchParams(location.search).get('repo');
    if (asked && SAFE_REPO.test(asked)) return asked;
    if (location.hostname.endsWith('.github.io')) {
      const owner = location.hostname.split('.')[0];
      const repo = location.pathname.split('/')[1] || '';
      if (repo && SAFE_REPO.test(owner + '/' + repo)) return owner + '/' + repo;
    }
    return '';
  }

  const REPO = findRepo();
  const raw = (branch, path) => `https://raw.githubusercontent.com/${REPO}/${branch}/${path}`;
  const api = path => `https://api.github.com/repos/${REPO}/${path}`;
  let data = {};
  let changelogTab = 'dume';

  // The repo only ever says "Sir". A name typed here stays in this browser's storage.
  const say = text => String(text).replace(/\bSir\b/g, localStorage.getItem(NAME_KEY) || 'Sir');

  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (k === 'class') el.className = v;
      else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v);
    }
    for (const kid of kids.flat()) {
      if (kid === null || kid === undefined || kid === false) continue;
      el.append(kid instanceof Node ? kid : document.createTextNode(say(kid)));
    }
    return el;
  }

  async function get(url, kind) {
    const res = await fetch(url, { cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer' });
    if (!res.ok) throw new Error(String(res.status));
    return kind === 'json' ? res.json() : res.text();
  }
  const jsonl = text => text.split('\n').filter(Boolean).flatMap(line => {
    try { return [JSON.parse(line)]; } catch { return []; }
  });

  async function load() {
    if (!REPO) { data = { error: 'Open this page from GitHub Pages, or add ?repo=owner/name.' }; return; }
    const jobs = {
      status: get(raw('status', 'latest_status.json'), 'json'),
      runs: get(raw('status', 'logs/dume_runs.jsonl')).then(jsonl),
      reports: get(api('contents/reports/dume?ref=status'), 'json'),
      config: get(raw('main', 'config.yaml')),
      keys: get(raw('main', 'bridge/key_metadata.json'), 'json'),
      sugg: get(raw('main', 'updates/u_suggestions.json'), 'json'),
      uActions: get(raw('main', 'logs/u_actions.jsonl')).then(jsonl),
      prs: get(api('pulls?state=open&per_page=50'), 'json'),
    };
    for (const [key] of CHANGELOGS) jobs['cl_' + key] = get(raw('main', `updates/changelog_${key}.md`));
    const names = Object.keys(jobs);
    const settled = await Promise.allSettled(Object.values(jobs));
    data = {};
    settled.forEach((r, i) => { data[names[i]] = r.status === 'fulfilled' ? r.value : null; });
    data.loadedAt = new Date();
    if (!navigator.onLine && settled.every(r => r.status === 'rejected')) {
      data.error = 'Offline. Nothing new can be shown. Reconnect and tap Refresh.';
    }
  }

  // ---------- derived facts ----------
  function ago(iso) {
    const t = Date.parse(iso);
    if (!t) return 'unknown';
    const min = Math.round((Date.now() - t) / 60000);
    if (min < 1) return 'just now';
    if (min < 60) return `${min} min ago`;
    if (min < 48 * 60) return `${Math.round(min / 60)} h ago`;
    return `${Math.round(min / 1440)} days ago`;
  }
  const when = iso => (Date.parse(iso) ? new Date(iso).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : 'unknown');
  const late = () => {
    const next = Date.parse(data.status?.dume_heartbeat?.next_expected_before);
    return Boolean(next) && Date.now() > next;
  };
  function overall() {
    if (!data.status) return { code: 'GREY', text: 'No data yet' };
    if (late()) return { code: 'AMBER', text: 'DUM-E is late' };
    const code = data.status.overall_status;
    const text = { GREEN: 'All systems green', AMBER: 'Something needs a look', RED: 'Something is broken' }[code] || 'Unknown';
    return { code: ['GREEN', 'AMBER', 'RED'].includes(code) ? code : 'GREY', text };
  }
  const checks = () => Object.entries(data.status?.checks || {});
  const nice = name => name.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase());
  const configFlag = (key) => (data.config || '').match(new RegExp(`^${key}:\\s*(\\S+)`, 'm'))?.[1] || '';
  const uPrs = () => (Array.isArray(data.prs) ? data.prs : []).filter(p => String(p?.head?.ref || '').startsWith('u/'));
  const safeLink = url => (typeof url === 'string' && url.startsWith('https://github.com/') ? url : '#');
  const reportNames = () => (Array.isArray(data.reports) ? data.reports : [])
    .map(f => f?.name).filter(n => typeof n === 'string' && REPORT_NAME.test(n)).sort().reverse();
  const latencies = () => (data.runs || []).slice(-30)
    .map(r => r?.checks?.api_reachable?.latency_ms).filter(v => typeof v === 'number');

  // ---------- limits and keys (step 34, U-014) ----------
  // DUM-E publishes the numbers in latest_status.json "limits". Before the first patrol
  // that has them, key dates fall back to bridge/key_metadata.json on main.
  const num = v => (typeof v === 'number' && Number.isFinite(v) ? v : null);
  function limits() {
    const pub = data.status?.limits || {};
    const warn = num(pub.warning_percent) ?? 80;
    const crit = num(pub.critical_percent) ?? 95;
    const keyWarn = num(pub.key_warning_days) ?? 7;
    let keys = Array.isArray(pub.keys) ? pub.keys : null;
    if (!keys) {
      keys = (data.keys?.keys || []).map(k => {
        const t = Date.parse(k?.expires_at);
        return { name: k?.name, due: t ? k.expires_at : null, days_left: t ? Math.ceil((t - Date.now()) / 864e5) : null,
          rotation_days: num(k?.rotation_days) };
      });
    }
    const quotas = (Array.isArray(pub.quotas) ? pub.quotas : []).map(q => ({
      model: String(q?.model || 'model'), role: String(q?.role || ''), used: num(q?.used_percent), limit: num(q?.daily_limit) }));
    keys = keys.map(k => ({ name: String(k?.name || 'key'), due: k?.due || null, days: num(k?.days_left), window: num(k?.rotation_days) }))
      .sort((a, b) => (a.days ?? 1e9) - (b.days ?? 1e9));
    return { warn, crit, keyWarn, quotas, keys };
  }
  const quotaCode = (used, L) => (used === null ? 'GREY' : used >= L.crit ? 'RED' : used >= L.warn ? 'AMBER' : 'GREEN');
  const keyCode = (days, L) => (days === null ? 'GREY' : days <= 0 ? 'RED' : days <= L.keyWarn ? 'AMBER' : 'GREEN');
  const daysText = d => (d === null ? 'No date set' : d < 0 ? `${-d} day${d === -1 ? '' : 's'} overdue` : d === 0 ? 'Due today' : `${d} day${d === 1 ? '' : 's'} left`);

  function alerts() {
    const list = [];
    if (late()) list.push(['AMBER', `DUM-E has not reported since ${when(data.status.dume_heartbeat.last_run_at)}.`]);
    for (const [name, c] of checks()) if (!c.ok) list.push(['RED', `${nice(name)} failed${c.detail ? ': ' + c.detail : ''}.`]);
    const week = Date.now() - 7 * 864e5;
    const red = (data.runs || []).filter(r => r.overall_status === 'RED' && Date.parse(r.run_at) > week).length;
    if (red) list.push(['AMBER', `${red} red run${red > 1 ? 's' : ''} in the last 7 days.`]);
    if (configFlag('paused') === 'true') list.push(['AMBER', 'Kill switch is on: U is paused.']);
    const L = limits();
    for (const q of L.quotas) if (q.used !== null && q.used >= L.warn) list.push([quotaCode(q.used, L), `${q.model} daily limit ${q.used}% used.`]);
    for (const k of L.keys) if (k.days !== null && k.days <= L.keyWarn) list.push([keyCode(k.days, L), `${nice(k.name)}: ${daysText(k.days).toLowerCase()}.`]);
    return list;
  }

  // ---------- small parts ----------
  const panel = (title, cls, ...kids) => h('section', { class: 'panel ' + (cls || '') }, h('h2', null, title), ...kids);
  const rows = items => (items.length ? h('ul', { class: 'rows' }, items) : h('p', { class: 'muted small' }, 'Nothing here yet.'));
  const row = (label, value, code) => h('li', null,
    h('span', null, code ? h('span', { class: 'dot ' + code }) : null, label), h('span', { class: 'v' }, value));

  function spark(values) {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('class', 'spark');
    svg.setAttribute('viewBox', '0 0 300 90');
    svg.setAttribute('preserveAspectRatio', 'none');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', 'Jarvis response time over recent runs');
    const base = document.createElementNS(ns, 'line');
    for (const [k, v] of Object.entries({ x1: 0, x2: 300, y1: 85, y2: 85, class: 'base' })) base.setAttribute(k, v);
    svg.append(base);
    if (values.length > 1) {
      const max = Math.max(...values, 1);
      const pts = values.map((v, i) => `${(i / (values.length - 1)) * 300},${85 - (v / max) * 75}`);
      const line = document.createElementNS(ns, 'polyline');
      line.setAttribute('points', pts.join(' '));
      line.setAttribute('vector-effect', 'non-scaling-stroke');
      svg.append(line);
    }
    return svg;
  }

  // Half-circle gauge. pct 0-100 fills the arc; colour comes from the status code.
  function gauge(pct, code, center, label) {
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('class', 'gauge ' + code);
    svg.setAttribute('viewBox', '0 0 120 70');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', label);
    const arc = cls => {
      const p = document.createElementNS(ns, 'path');
      p.setAttribute('d', 'M10 62 A50 50 0 0 1 110 62');
      p.setAttribute('pathLength', '100');
      p.setAttribute('class', cls);
      return p;
    };
    const fill = arc('fill');
    const v = Math.max(0, Math.min(100, pct || 0));
    fill.setAttribute('stroke-dasharray', `${v} 100`);
    const text = document.createElementNS(ns, 'text');
    for (const [k, val] of Object.entries({ x: 60, y: 58, 'text-anchor': 'middle' })) text.setAttribute(k, val);
    text.textContent = center;
    svg.append(arc('track'), ...(v > 0 ? [fill] : []), text);
    return svg;
  }

  const box = (title, cls, ...kids) => h('section', { class: 'panel box ' + (cls || '') }, h('h3', null, title), ...kids);

  function healthBox() {
    const pct = num(data.status?.weekly_reliability_pct);
    const code = pct === null ? 'GREY' : pct >= 95 ? 'GREEN' : pct >= 80 ? 'AMBER' : 'RED';
    return box('Health', '', gauge(pct, code, pct === null ? '--' : `${Math.round(pct)}%`, 'Weekly health'),
      h('p', { class: 'muted small' }, 'Green patrols this week.'));
  }

  function quotaRows(L) {
    if (!L.quotas.length) return h('p', { class: 'muted small' }, 'Shows after the next patrol.');
    return h('ul', { class: 'rows quotas' }, L.quotas.map(q => {
      const code = quotaCode(q.used, L);
      const bar = h('div', { class: 'bar' }, (() => { const i = h('i', { class: code }); i.style.width = `${q.used ?? 0}%`; return i; })());
      return h('li', null, h('div', { class: 'q' },
        h('div', { class: 'qline' }, h('span', null, q.model), h('span', { class: 'v ' + code }, q.used === null ? 'No use yet' : `${q.used}%`)), bar));
    }));
  }

  function quotaBox() {
    const L = limits();
    return box('Free AI quotas', 'quota', quotaRows(L), h('p', { class: 'muted small' }, `Today. Warns at ${L.warn}%.`));
  }

  function keyBox() {
    const L = limits();
    const first = L.keys.find(k => k.days !== null);
    if (!first) {
      return box('Key expiry', '', gauge(0, 'GREY', '--', 'No key dates set'),
        h('p', { class: 'muted small' }, L.keys.length ? `${L.keys.length} key${L.keys.length === 1 ? '' : 's'}, no dates set yet.` : 'No keys listed.'));
    }
    const pct = first.window ? (100 * Math.max(0, first.days)) / first.window : first.days > 30 ? 100 : (100 * Math.max(0, first.days)) / 30;
    const code = keyCode(first.days, L);
    return box('Key expiry', '', gauge(pct, code, first.days < 0 ? 'Late' : `${first.days}d`, `${nice(first.name)}: ${daysText(first.days)}`),
      h('p', { class: 'small' }, h('span', { class: 'dot ' + code }), `${nice(first.name)}: ${daysText(first.days).toLowerCase()}`));
  }

  function latencyBox() {
    const vals = latencies();
    const last = vals.length ? vals[vals.length - 1] : null;
    const warnMs = Number(configFlag('  warning_ms')) || 2500;
    const code = last === null ? 'GREY' : last >= warnMs ? 'AMBER' : 'GREEN';
    return box('Latency', '', h('div', { class: 'big ' + code }, last === null ? '--' : `${last} ms`), spark(vals),
      h('p', { class: 'muted small' }, `Jarvis. Slow above ${warnMs} ms.`));
  }

  function prBox() {
    const n = uPrs().length;
    return h('a', { class: 'panel box' + (n ? ' pr' : ''), href: '#u' }, h('h3', null, 'Pending PR'),
      h('div', { class: 'big' }, String(n)), h('p', { class: 'muted small' }, n ? 'Waiting for Sir to approve.' : 'Nothing to approve.'));
  }

  function jarvisPanel(big) {
    const api = data.status?.checks?.api_reachable;
    const vals = latencies();
    const last = vals.length ? `${vals[vals.length - 1]} ms` : 'no data';
    return panel('Jarvis', 'jarvis',
      rows([
        row('API', api ? (api.ok ? 'Reachable' : 'Down') : 'No data', api ? (api.ok ? 'GREEN' : 'RED') : 'GREY'),
        row('Latest response', last),
        row('Mode', configFlag('jarvis_mode') === 'live' ? 'Live Jarvis' : 'Fake Jarvis (before Gate A)'),
      ]),
      spark(vals),
      h('p', { class: 'muted small' }, big ? 'Response time over the last 30 patrols.' : 'Heartbeat: response time, last 30 patrols.'));
  }

  function reportsPanel(limit) {
    const names = reportNames().slice(0, limit);
    return panel('Reports', '', rows(names.map(n => h('li', null, h('a', { href: '#report/' + n }, n.replace('.md', '').replace(/_(\d\d)(\d\d)$/, ' $1:$2'))))));
  }

  function alertsPanel() {
    return panel('Alerts', '', rows(alerts().map(([code, text]) => h('li', null, h('span', null, h('span', { class: 'dot ' + code }), text)))));
  }

  function prPanel() {
    const prs = uPrs();
    return panel('Pending PR approval', prs.length ? 'pr' : '',
      rows(prs.map(p => h('li', null, h('a', { href: safeLink(p.html_url), target: '_blank', rel: 'noopener' }, `#${Number(p.number)} ${p.title || ''}`)))),
      h('p', { class: 'muted small' }, 'U never merges. Sir merges or closes these on GitHub.'));
  }

  function changelogPanel(only) {
    const tabs = only || CHANGELOGS.map(c => c[0]);
    if (!tabs.includes(changelogTab)) changelogTab = tabs[0];
    const text = data['cl_' + changelogTab];
    return panel('Changelogs', 'wide',
      tabs.length > 1 ? h('div', { class: 'tabs', role: 'tablist' }, CHANGELOGS.filter(c => tabs.includes(c[0])).map(([key, label]) =>
        h('button', { type: 'button', class: key === changelogTab ? 'on' : '', 'aria-selected': String(key === changelogTab),
          onclick: () => { changelogTab = key; render(); } }, label))) : null,
      text ? h('pre', null, text) : h('p', { class: 'muted small' }, 'No changelog yet. They are written weekly once U is live.'));
  }

  function bay(kind, title, img, bigText, lines) {
    return h('a', { class: `panel bay ${kind}`, href: '#' + kind },
      h('h2', null, title), h('img', { src: img, alt: `${title} robot arm` }),
      h('div', { class: 'big' }, bigText), lines.map(l => h('div', { class: 'muted small' }, l)));
  }

  // ---------- views ----------
  function home() {
    const list = checks();
    const passed = list.filter(([, c]) => c.ok).length;
    const hb = data.status?.dume_heartbeat;
    const paused = configFlag('paused') === 'true';
    const sugg = data.sugg?.suggestions?.length || 0;
    return [
      h('div', { class: 'grid home' },
        bay('dume', 'DUM-E', 'img/dume.png', list.length ? `${passed}/${list.length} checks pass` : 'No data',
          [hb ? `Last patrol ${ago(hb.last_run_at)}` : 'No patrol yet', data.status?.morning_line || '']),
        bay('u', 'U', 'img/u.png', paused ? 'Paused' : 'Standing by',
          [`${uPrs().length} fix PR${uPrs().length === 1 ? '' : 's'} waiting · ${sugg} suggestion${sugg === 1 ? '' : 's'}`, 'Fixes run only after Sir approves']),
        jarvisPanel(false)),
      h('div', { class: 'grid boxes' }, healthBox(), quotaBox(), keyBox(), latencyBox(), prBox()),
      h('div', { class: 'grid lists' }, alertsPanel(), reportsPanel(5), prPanel()),
      h('div', { class: 'grid', id: 'cl' }, changelogPanel()),
    ];
  }

  function hero(title, img, line, state) {
    const o = state || overall();
    return h('section', { class: 'panel hero' }, img ? h('img', { src: img, alt: `${title} robot arm` }) : null,
      h('h1', null, title), h('div', { class: 'status-pill ' + o.code }, o.text), h('p', { class: 'muted' }, line));
  }

  function jarvisPage() {
    const build = data.status?.checks?.android_build;
    const L = limits();
    const keyRows = L.keys.map(k => row(nice(k.name), daysText(k.days), keyCode(k.days, L)));
    return h('div', { class: 'grid page' },
      hero('Jarvis', null, 'Watched by DUM-E. Jarvis can never contact DUM-E or U.'),
      h('div', { class: 'cols' },
        jarvisPanel(true),
        panel('Android build', '', rows([build ? row('Latest main build', build.ok ? 'Passing' : 'Failing', build.ok ? 'GREEN' : 'RED')
          : row('Latest main build', 'Checked in live mode', 'GREY')])),
        panel('Key rotation', '', rows(keyRows), h('p', { class: 'muted small' }, 'Dates only. Keys live in GitHub Secrets.')),
        changelogPanel(['jarvis'])));
  }

  function dumePage() {
    const hb = data.status?.dume_heartbeat || {};
    const runs = (data.runs || []).slice(-24);
    const week = data.status?.weekly_reliability_pct;
    return h('div', { class: 'grid page' },
      hero('DUM-E', 'img/dume.png', 'Watchdog. No AI, and it cannot change U or Jarvis.'),
      h('div', { class: 'cols' },
        panel('Patrol checks', '', rows(checks().map(([n, c]) =>
          row(nice(n), c.ok ? (typeof c.latency_ms === 'number' ? `${c.latency_ms} ms` : 'OK') : (c.detail || 'Failed'), c.ok ? 'GREEN' : 'RED')))),
        panel('Watchdog heartbeat', '', rows([
          row('Last patrol', hb.last_run_at ? ago(hb.last_run_at) : 'None'),
          row('Next due before', hb.next_expected_before ? when(hb.next_expected_before) : 'Unknown', late() ? 'AMBER' : 'GREEN'),
          row('DUM-E self check', hb.dume_self_ok ? 'OK' : 'Problem', hb.dume_self_ok ? 'GREEN' : 'RED'),
        ])),
        panel('Reliability', '',
          h('div', { class: 'big' }, typeof week === 'number' ? `${week}%` : '--'),
          h('div', { class: 'bar' }, (() => { const i = h('i'); i.style.width = `${Math.max(0, Math.min(100, week || 0))}%`; return i; })()),
          h('p', { class: 'muted small' }, `This week. Last week: ${typeof data.status?.last_week_reliability_pct === 'number' ? data.status.last_week_reliability_pct + '%' : 'no data'}.`),
          h('div', { 'aria-label': 'Last runs, oldest first' }, runs.map(r => h('span', { class: 'dot ' + (r.overall_status || 'GREY'), title: when(r.run_at) })))),
        reportsPanel(12),
        changelogPanel(['dume'])));
  }

  function uPage() {
    const paused = configFlag('paused') === 'true';
    const sugg = data.sugg?.suggestions || [];
    const acts = (data.uActions || []).slice(-10).reverse();
    return h('div', { class: 'grid page' },
      hero('U', 'img/u.png', 'Mechanic. Opens fix PRs only; never merges, never edits itself or DUM-E.',
        paused ? { code: 'AMBER', text: 'Paused' } : { code: 'GREEN', text: 'Standing by' }),
      h('div', { class: 'cols' },
        panel('State', '', rows([
          row('Kill switch', paused ? 'On (paused)' : 'Off', paused ? 'AMBER' : 'GREEN'),
          row('Jarvis', configFlag('jarvis_mode') === 'live' ? 'Connected' : 'Not connected (Gate A)', 'GREY'),
        ])),
        panel('Fix suggestions', '', rows(sugg.map(s => h('li', null, h('span', null, s.text || ''), h('span', { class: 'v muted' }, s.evidence || '')))),
          h('p', { class: 'muted small' }, data.sugg?.note || 'Suggestions only. Nothing runs until Sir approves.')),
        prPanel(),
        panel('Free AI quotas', '', quotaRows(limits()), h('p', { class: 'muted small' }, 'U moves to the next free model before a limit runs out.')),
        panel('Recent U actions', '', rows(acts.map(a => row(`${a.action || ''}: ${a.detail || ''}`, a.outcome || '', a.outcome === 'failed' ? 'RED' : 'GREY')))),
        changelogPanel(['u', 'fixes'])));
  }

  async function reportPage(name) {
    const box = h('pre', null, 'Loading report...');
    if (!REPORT_NAME.test(name)) box.textContent = 'Unknown report.';
    else get(raw('status', 'reports/dume/' + name)).then(t => { box.textContent = say(t); }).catch(() => { box.textContent = 'Could not load this report.'; });
    return [h('p', null, h('a', { href: '#dume' }, 'Back to DUM-E')), panel(name.replace('.md', ''), '', box)];
  }

  async function render() {
    const view = document.getElementById('view');
    const route = (location.hash || '#home').slice(1);
    document.querySelectorAll('nav a').forEach(a => a.classList.toggle('on', a.getAttribute('href') === '#' + route.split('/')[0]));
    const o = overall();
    const pill = document.getElementById('pill');
    pill.className = 'status-pill ' + o.code;
    pill.textContent = o.text;
    const pct = data.status?.weekly_reliability_pct;
    document.getElementById('ring').style.setProperty('--p', typeof pct === 'number' ? pct : 0);
    document.getElementById('ring-num').textContent = typeof pct === 'number' ? `${Math.round(pct)}%` : '--';
    document.getElementById('updated').textContent = data.loadedAt ? `Updated ${data.loadedAt.toLocaleTimeString([], { timeStyle: 'short' })}` : '';
    if (data.error) { view.replaceChildren(h('p', { class: 'warn' }, data.error)); return; }
    let parts;
    if (route.startsWith('report/')) parts = await reportPage(decodeURIComponent(route.slice(7)));
    else parts = ({ jarvis: jarvisPage, dume: dumePage, u: uPage }[route] || home)();
    view.replaceChildren(...[parts].flat());
  }

  async function refresh() { await load(); render(); }

  const nameBox = document.getElementById('name');
  nameBox.value = localStorage.getItem(NAME_KEY) || '';
  nameBox.addEventListener('change', () => {
    const v = nameBox.value.trim();
    if (v) localStorage.setItem(NAME_KEY, v); else localStorage.removeItem(NAME_KEY);
    render();
  });
  document.getElementById('refresh').addEventListener('click', refresh);
  window.addEventListener('hashchange', render);
  window.addEventListener('online', refresh);
  setInterval(refresh, 5 * 60 * 1000);
  refresh();

  // Step 35: install as an app and open offline (only the page's own files are cached).
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});

  // Step 35: Web Push alerts (P-006). This only asks the browser for a device code; Sir copies it
  // into the WEB_PUSH_SUBSCRIPTIONS secret by hand. Nothing is sent anywhere from this page.
  const alertsBox = document.getElementById('alerts-box');
  const msg = document.getElementById('alerts-msg');
  const code = document.getElementById('alerts-code');
  const copyBtn = document.getElementById('alerts-copy');
  const tell = text => { alertsBox.hidden = false; msg.textContent = say(text); };

  function keyBytes(b64) {
    const pad = '='.repeat((4 - b64.length % 4) % 4);
    const bin = atob((b64 + pad).replace(/-/g, '+').replace(/_/g, '/'));
    return Uint8Array.from(bin, c => c.charCodeAt(0));
  }

  async function turnOnAlerts() {
    const appleDevice = /iPad|iPhone|Macintosh/.test(navigator.userAgent) && 'ontouchend' in document;
    const installed = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
    if (appleDevice && !installed) {
      tell('On iPad or iPhone, first tap Share, then Add to Home Screen. Open the app from there and tap Turn on alerts again.');
      return;
    }
    if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) {
      tell('This browser cannot get alerts. Try Chrome on Android or Mac, or the Home Screen app on iPad.');
      return;
    }
    let key = '';
    try { key = (await get('push.json', 'json')).vapid_public_key || ''; } catch { key = ''; }
    if (!key) { tell('Alerts are not set up yet: Sir still needs to add the VAPID_PUBLIC_KEY variable.'); return; }
    if (await Notification.requestPermission() !== 'granted') {
      tell('Notifications are blocked. Allow them for this app in the device settings, then try again.');
      return;
    }
    try {
      const reg = await navigator.serviceWorker.ready;
      const sub = await reg.pushManager.getSubscription()
        || await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(key) });
      code.value = JSON.stringify(sub);
      code.hidden = false;
      copyBtn.hidden = false;
      tell('Alerts are on for this device. Copy the code below and add it to the WEB_PUSH_SUBSCRIPTIONS secret.');
    } catch {
      tell('Could not turn on alerts here. Check the push key, then try again.');
    }
  }

  document.getElementById('alerts').addEventListener('click', turnOnAlerts);
  copyBtn.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(code.value); copyBtn.textContent = 'Copied'; }
    catch { code.select(); }
  });
}
