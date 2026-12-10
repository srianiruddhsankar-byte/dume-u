// DUM-E & U dashboard (step 33). Read-only: it only GETs public, already sanitized files.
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

  function alerts() {
    const list = [];
    if (late()) list.push(['AMBER', `DUM-E has not reported since ${when(data.status.dume_heartbeat.last_run_at)}.`]);
    for (const [name, c] of checks()) if (!c.ok) list.push(['RED', `${nice(name)} failed${c.detail ? ': ' + c.detail : ''}.`]);
    const week = Date.now() - 7 * 864e5;
    const red = (data.runs || []).filter(r => r.overall_status === 'RED' && Date.parse(r.run_at) > week).length;
    if (red) list.push(['AMBER', `${red} red run${red > 1 ? 's' : ''} in the last 7 days.`]);
    if (configFlag('paused') === 'true') list.push(['AMBER', 'Kill switch is on: U is paused.']);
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
    const keys = data.keys?.keys || [];
    const keyRows = keys.map(k => {
      const t = Date.parse(k.expires_at);
      const days = t ? Math.ceil((t - Date.now()) / 864e5) : null;
      return row(nice(String(k.name || 'key')), days === null ? 'No date set' : `${days} days left`,
        days === null ? 'GREY' : days < 14 ? 'RED' : days < 30 ? 'AMBER' : 'GREEN');
    });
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
  setInterval(refresh, 5 * 60 * 1000);
  refresh();
}
