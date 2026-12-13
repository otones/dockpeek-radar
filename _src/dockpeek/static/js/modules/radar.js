import { apiUrl } from './config.js';
import { escapeHtml } from './sanitize.js';
import { loadAssets } from './assets.js';
import { updateDisplay } from './filters.js';

const CAT_SHORT = { basic: '基础', media: '视音频', finance: '金融', idol: '偶活', news: '资讯', other: '其他' };
const KIND = { upstream: '上游', fork: '二开', self: '自建', unknown: '未登记' };

const state = {
  view: 'containers',
  projects: [],
  q: '',
  openKey: null,
  loading: false,
};

const $ = (id) => document.getElementById(id);

function fmtAt(iso) {
  if (!iso) return '—';
  return iso.slice(5, 16).replace('T', ' ');
}

function catOf(p) {
  return CAT_SHORT[p.category] || p.category || '其他';
}

function behindBadge(p) {
  if (p.check.error) return `<span class="radar-err" title="${escapeHtml(p.check.error)}">检查异常</span>`;
  if (p.behind === null || p.behind === undefined) return `<span class="radar-hint">未检查</span>`;
  if (p.behind > 0) return `<span class="radar-behind">落后 ${p.behind}</span>`;
  return `<span class="radar-ok">已最新</span>`;
}

function statusOrder(p) {
  if (p.check.error) return 3;
  if (p.behind > 0) return 0;
  if (!p.check.at) return 2;
  return 1;
}

function matches(p, q) {
  if (!q) return true;
  const raw = q.trim().toLowerCase();
  const tokens = raw.split(/\s+/);
  const hay = [p.title, p.key, p.repo, p.function, catOf(p), ...(p.containers || [])]
    .join(' ').toLowerCase();
  for (const t of tokens) {
    if (t.startsWith('#')) {
      if (!hay.includes(t.slice(1))) return false;
    } else if (t === 'behind:>0') {
      if (!(p.behind > 0)) return false;
    } else if (t.startsWith('upstream:') || t.startsWith('repo:')) {
      if (!(p.repo || '').toLowerCase().includes(t.split(':')[1])) return false;
    } else if (!hay.includes(t)) {
      return false;
    }
  }
  return true;
}

/* ---------------- upstream ---------------- */

function renderUpstream() {
  const rows = state.projects.slice()
    .sort((a, b) => (statusOrder(a) - statusOrder(b)) || ((b.behind || 0) - (a.behind || 0)) || a.title.localeCompare(b.title))
    .filter((p) => matches(p, state.q));

  const body = $('up-rows');
  if (!rows.length) {
    body.innerHTML = `<tr><td colspan="6"><div class="radar-empty">没有匹配的项目</div></td></tr>`;
    return;
  }

  body.innerHTML = rows.map((p) => {
    const live = p.live || { running: 0, total: 0 };
    const deployWarn = p.deploy && p.deploy.state === 'stale'
      ? `<span class="radar-warn" title="${escapeHtml(p.deploy.note)}">部署漂移</span>` : '';
    const latest = p.latest && p.latest.ref
      ? `<span class="radar-repo" title="最新 ${escapeHtml(p.latest.ref)}">${escapeHtml(p.latest.ref)}</span>` : '';
    return `
      <tr data-key="${escapeHtml(p.key)}">
        <td>
          <div class="radar-name">${escapeHtml(p.title)}<small>${escapeHtml(KIND[p.repoKind] || p.repoKind)}</small></div>
          <span class="radar-hint">${escapeHtml(p.key)}</span>
        </td>
        <td><span class="radar-cat" data-cat="${escapeHtml(p.category)}"><i class="radar-dot"></i>${escapeHtml(catOf(p))}</span></td>
        <td><code class="radar-chip" title="${escapeHtml(p.image || '')}">${escapeHtml(p.image || '—')}</code></td>
        <td>
          <span class="radar-repo" title="${escapeHtml(p.repo)}">${escapeHtml(p.repo)}</span>
          <span>${behindBadge(p)} ${deployWarn}</span>
          ${latest}
        </td>
        <td>${live.running}/${live.total}</td>
        <td style="text-align:right;color:#8b949e">›</td>
      </tr>`;
  }).join('');

  body.querySelectorAll('tr[data-key]').forEach((el) => {
    el.addEventListener('click', () => openDetail(el.dataset.key));
  });
}

async function loadProjects(force) {
  const meta = $('up-meta');
  if (state.loading) return;
  state.loading = true;
  meta.textContent = '读取中…';
  try {
    const res = await fetch(apiUrl('/radar/api/projects'), { headers: { Accept: 'application/json' } });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const d = await res.json();
    state.projects = d.projects || [];
    renderUpstream();
    const c = d.counts || {};
    const rate = d.rate || {};
    $('tabUpCount').textContent = c.updated ? String(c.updated) : '';
    meta.textContent = `上次检查 ${fmtAt(d.lastCheck)} · 落后 ${c.updated || 0} / ${d.total || 0}`
      + (rate.remaining !== null && rate.remaining !== undefined ? ` · GitHub 剩余 ${rate.remaining}` : '');
  } catch (e) {
    meta.innerHTML = `<span class="radar-err">读取失败：${escapeHtml(String(e.message || e))}</span>`;
  } finally {
    state.loading = false;
  }
}

async function runCheck() {
  const btn = $('up-check');
  if (btn.disabled) return;
  btn.disabled = true;
  const old = btn.textContent;
  btn.textContent = 'Checking…';
  try {
    const res = await fetch(apiUrl('/radar/api/check'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ scope: 'all' }),
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || `HTTP ${res.status}`);
    state.projects = d.projects || [];
    renderUpstream();
    const c = d.counts || {};
    $('tabUpCount').textContent = c.updated ? String(c.updated) : '';
    $('up-meta').textContent = `刚检查完 · 落后 ${c.updated || 0} / ${d.total || 0}`;
  } catch (e) {
    $('up-meta').innerHTML = `<span class="radar-err">检查失败：${escapeHtml(String(e.message || e))}</span>`;
  } finally {
    btn.disabled = false;
    btn.textContent = old;
  }
}

/* ---------------- detail modal ---------------- */

function section(n, title, inner) {
  return `<div class="rm-sec">
    <div class="rm-sec-h"><span class="rm-sec-n">${n}</span><b>${title}</b></div>
    ${inner}
  </div>`;
}

function fileRows(changed) {
  if (!changed.length) return `<div class="rm-note">未登记改动清单</div>`;
  return `<ol class="rm-list">${changed.map((line) => {
    const i = line.indexOf('：');
    if (i > 0) {
      return `<li><code class="radar-chip">${escapeHtml(line.slice(0, i))}</code> ${escapeHtml(line.slice(i + 1))}</li>`;
    }
    return `<li>${escapeHtml(line)}</li>`;
  }).join('')}</ol>`;
}

function renderDetail(p) {
  $('rm-title').innerHTML = `${escapeHtml(p.title)}
    <span class="radar-cat" data-cat="${escapeHtml(p.category)}"><i class="radar-dot"></i>${escapeHtml(catOf(p))}</span>
    ${behindBadge(p)}`;
  $('rm-sub').textContent = `${p.repo} · ${p.image || '无镜像'} · 检查 ${fmtAt(p.check.at)}`;

  const base = p.baseline.ref || '未登记基线';
  const latest = p.latest.ref || '—';
  const local = p.local.ref || '未探到';
  const line = `<div class="rm-line">
      <span class="radar-chip">本地 ${escapeHtml(local)}</span>
      <span style="color:#8b949e">→</span>
      <span class="radar-chip">最新 ${escapeHtml(latest)}</span>
      <span class="radar-hint">基线 ${escapeHtml(base)}</span>
      ${p.deploy.state === 'stale' ? `<span class="radar-warn">部署漂移</span>` : ''}
    </div>`;

  const timeline = (p.items || []).slice(0, 5).map((it) => `
    <div class="rm-item">
      <span class="d">${escapeHtml(it.at || '—')}</span>
      <span><a href="${escapeHtml(it.url)}" target="_blank" rel="noopener" style="color:inherit">${escapeHtml(it.ref)}</a>
      ${it.fresh ? '<span class="radar-behind">新</span>' : ''}</span>
    </div>`).join('') || `<div class="rm-note">还没有 release 记录，点 Check upstream 拉一次</div>`;

  const riskColor = p.risk.code === 'source' ? '#cf313b' : p.risk.code === 'mount' ? '#bf8700' : '#57606a';
  const body = [
    line,
    section('01', '版本', timeline),
    section('02', '改动了什么', fileRows(p.changed || [])),
    section('03', '怎么合', (p.steps || []).length
      ? `<ol class="rm-list">${p.steps.map((s) => `<li>${escapeHtml(s)}</li>`).join('')}</ol>`
      : `<div class="rm-note">未登记合并步骤</div>`),
    section('04', '风险', `<div style="margin-bottom:6px"><span class="rm-risk" style="color:${riskColor}">${escapeHtml(p.risk.label)}</span></div>
      <div class="rm-note">${escapeHtml(p.risk.note || '—')}</div>
      ${p.baselineNote ? `<div class="rm-note" style="margin-top:8px">基线说明：${escapeHtml(p.baselineNote)}</div>` : ''}
      ${p.deploy.note ? `<div class="rm-note" style="margin-top:8px">部署：${escapeHtml(p.deploy.note)}</div>` : ''}
      ${p.check.error ? `<div class="rm-note radar-err" style="margin-top:8px">错误：${escapeHtml(p.check.error)}</div>` : ''}`),
  ].join('');

  $('rm-body').innerHTML = body;

  $('rm-foot').innerHTML = `
    <div class="rm-foot-group">
      <button class="radar-btn" id="rm-copy">复制步骤</button>
      <button class="radar-btn" id="rm-ignore">忽略此版本</button>
      <a class="radar-btn" href="${escapeHtml(p.check.url || `https://github.com/${p.repo}/releases`)}" target="_blank" rel="noopener" style="text-decoration:none">打开上游</a>
    </div>
    <div class="rm-foot-group">
      <button class="radar-btn primary" id="rm-baseline">已合入，前移基线</button>
    </div>`;

  $('rm-copy').addEventListener('click', () => {
    const text = [`# ${p.title} 合入 ${latest}`, `repo: ${p.repo}`, `baseline: ${base} -> ${latest}`, '',
      '## 改动文件', ...(p.changed || []), '', '## 步骤', ...(p.steps || [])].join('\n');
    copyText(text).then((ok) => {
      $('rm-copy').textContent = ok ? '已复制' : '复制失败';
      setTimeout(() => { $('rm-copy').textContent = '复制步骤'; }, 1600);
    });
  });

  $('rm-ignore').addEventListener('click', () => act(p.key, 'ignore', { ref: p.latest.ref }));
  $('rm-baseline').addEventListener('click', () => act(p.key, 'baseline', { ref: p.latest.ref || p.local.ref }));
}

async function openDetail(key) {
  state.openKey = key;
  $('rm-body').innerHTML = `<div class="radar-empty">读取中…</div>`;
  $('rm-foot').innerHTML = '';
  $('radar-modal').classList.remove('hidden');
  try {
    const res = await fetch(apiUrl(`/radar/api/projects/${encodeURIComponent(key)}`));
    const d = await res.json();
    if (!res.ok || !d.ok) throw new Error(d.error || `HTTP ${res.status}`);
    renderDetail(d.project);
    const i = state.projects.findIndex((x) => x.key === key);
    if (i >= 0) state.projects[i] = d.project;
  } catch (e) {
    $('rm-body').innerHTML = `<div class="radar-empty radar-err">${escapeHtml(String(e.message || e))}</div>`;
  }
}

async function act(key, action, payload) {
  const btn = action === 'baseline' ? $('rm-baseline') : $('rm-ignore');
  if (btn) { btn.disabled = true; btn.textContent = '处理中…'; }
  try {
    const res = await fetch(apiUrl(`/radar/api/projects/${encodeURIComponent(key)}/${action}`), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload || {}),
    });
    const d = await res.json();
    if (!res.ok || !d.ok) throw new Error(d.error || `HTTP ${res.status}`);
    const i = state.projects.findIndex((x) => x.key === key);
    if (i >= 0) state.projects[i] = d.project;
    renderUpstream();
    await loadProjects();
    await openDetail(key);
  } catch (e) {
    if (btn) { btn.disabled = false; btn.textContent = action === 'baseline' ? '已合入，前移基线' : '忽略此版本'; }
    $('rm-body').insertAdjacentHTML('afterbegin', `<div class="radar-err" style="font-size:12px;margin-bottom:8px">${escapeHtml(String(e.message || e))}</div>`);
  }
}

function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) {
    return navigator.clipboard.writeText(text).then(() => true, () => fallbackCopy(text));
  }
  return Promise.resolve(fallbackCopy(text));
}

function fallbackCopy(text) {
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.style.position = 'fixed';
  ta.style.opacity = '0';
  document.body.appendChild(ta);
  ta.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
  document.body.removeChild(ta);
  return ok;
}

/* ---------------- view switch ---------------- */

function showView(view) {
  state.view = view;
  const hideContainers = view !== 'containers';
  $('view-containers-controls').classList.toggle('hidden', hideContainers);
  $('container-table-wrapper').classList.toggle('hidden', hideContainers);
  $('view-upstream').classList.toggle('hidden', view !== 'upstream');
  document.querySelectorAll('.radar-tab').forEach((b) => b.classList.toggle('is-on', b.dataset.view === view));
  if (view === 'upstream' && !state.projects.length) loadProjects();
  if (location.hash.slice(1) !== view) history.replaceState(null, '', `#${view}`);
}

function boot() {
  document.querySelectorAll('.radar-tab').forEach((btn) => {
    btn.addEventListener('click', () => showView(btn.dataset.view));
  });
  $('up-check').addEventListener('click', runCheck);
  $('up-search').addEventListener('input', (e) => { state.q = e.target.value; renderUpstream(); });
  $('rm-close').addEventListener('click', () => $('radar-modal').classList.add('hidden'));
  $('radar-modal').addEventListener('click', (e) => {
    if (e.target === $('radar-modal')) $('radar-modal').classList.add('hidden');
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') $('radar-modal').classList.add('hidden');
  });

  const initial = location.hash.slice(1);
  showView(initial === 'upstream' ? 'upstream' : 'containers');
  loadProjects();
  // RADAR-FORK: assets arrive once, then the container rows re-render with category / function
  loadAssets().then(() => {
    if (typeof updateDisplay === 'function') updateDisplay();
  });
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', boot);
} else {
  boot();
}
