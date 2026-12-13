// RADAR-FORK: one container, one page.
// The table answers "is it running"; this answers "what does it touch" —
// mounted host folders, ports, compose file, code repo, upstream version.
import { apiUrl } from './config.js';
import { escapeHtml, safeUrl } from './sanitize.js';

const KIND = { upstream: '上游', fork: '二开', self: '自建', unknown: '未登记' };
const STATE = {
  running: '运行中', exited: '已退出', paused: '已暂停', restarting: '重启中',
  created: '已创建', dead: '已死', removing: '删除中'
};
const MOUNT_TYPE = { bind: '目录', volume: '数据卷', tmpfs: '内存', npipe: '管道', cluster: '集群' };

const $ = (id) => document.getElementById(id);

function fmt(s) {
  if (!s) return '—';
  const d = new Date(s);
  if (Number.isNaN(d.getTime()) || d.getFullYear() < 1971) return '—';
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function ago(s) {
  const d = new Date(s);
  if (!s || Number.isNaN(d.getTime()) || d.getFullYear() < 1971) return '';
  const m = Math.max(0, Math.floor((Date.now() - d.getTime()) / 60000));
  if (m < 60) return `${m} 分钟`;
  if (m < 1440) return `${Math.floor(m / 60)} 小时`;
  return `${Math.floor(m / 1440)} 天`;
}

function sec(n, title, inner) {
  return `<div class="rm-sec">
    <div class="rm-sec-h"><span class="rm-sec-n">${n}</span><b>${title}</b></div>
    ${inner}
  </div>`;
}

function rows(list) {
  const items = list.filter(Boolean)
    .map(([k, v]) => `<div class="cd-row"><span class="cd-k">${escapeHtml(k)}</span><span class="cd-v">${v}</span></div>`)
    .join('');
  return `<div class="cd-grid">${items}</div>`;
}

function chips(list) {
  return list.map((x) => `<code class="radar-chip">${escapeHtml(x)}</code>`).join(' ');
}

function repoCell(p) {
  if (!p) return '<span class="radar-none">未登记项目</span>';
  if (!p.repo) return `<span class="radar-none">自建，无公开仓库</span>`;
  const url = safeUrl(p.repoUrl);
  const label = escapeHtml(p.repo);
  const link = url
    ? `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer" class="cd-link">${label}</a>`
    : label;
  return `${link} <span class="radar-hint">${escapeHtml(p.kindLabel || KIND[p.repoKind] || '')}</span>`;
}

function upstreamCell(p) {
  if (!p) return '—';
  const u = p.upstream;
  if (!u) return `<span class="radar-hint">不在雷达监控内</span>`;
  const parts = [];
  if (u.latest) parts.push(`<span class="radar-chip">最新 ${escapeHtml(u.latest)}</span>`);
  if (u.behind > 0) parts.push(`<span class="radar-behind">落后 ${u.behind}</span>`);
  else if (u.behind === 0) parts.push('<span class="radar-ok">已最新</span>');
  else parts.push('<span class="radar-hint">未检查</span>');
  if (u.baseline) parts.push(`<span class="radar-hint">基线 ${escapeHtml(u.baseline)}</span>`);
  if (u.checkedAt) parts.push(`<span class="radar-hint">检查 ${escapeHtml(fmt(u.checkedAt))}</span>`);
  return parts.join(' ');
}

function mountsBlock(facts) {
  const ms = facts.mounts || [];
  if (!ms.length) return `<div class="rm-note">没有挂载目录（数据随容器一起丢）</div>`;
  const body = ms.map((m) => {
    const kind = m.kind === 'file' ? '文件' : m.kind === 'dir' ? '目录'
      : m.type === 'bind' ? '路径' : (MOUNT_TYPE[m.type] || m.type);
    const src = m.type === 'volume'
      ? `<code class="radar-chip" title="卷名">${escapeHtml(m.name || m.source)}</code>`
      : `<code class="radar-chip" title="${escapeHtml(m.source)}">${escapeHtml(m.source)}</code>`;
    let flag = '<span class="rm-note">—</span>';
    if (m.exists === true) flag = '<span class="radar-ok">在</span>';
    else if (m.exists === false) flag = '<span class="radar-err">不存在</span>';
    return `<tr>
      <td>${src}<div class="cd-muted">${escapeHtml(kind)}</div></td>
      <td><code class="radar-chip" title="${escapeHtml(m.dest)}">${escapeHtml(m.dest)}</code></td>
      <td><span class="cd-mode ${m.rw ? '' : 'ro'}">${m.rw ? '读写' : '只读'}</span></td>
      <td>${flag}</td>
    </tr>`;
  }).join('');
  return `<div class="cd-mount-wrap"><table class="cd-mounts">
      <thead><tr><th>宿主机</th><th>容器内</th><th>模式</th><th>可读</th></tr></thead>
      <tbody>${body}</tbody>
    </table></div>
    <div class="rm-note" style="margin-top:6px">「可读」= 能否经 /host 只读挂载校验到，空则为不在校验根内。</div>`;
}

function portsBlock(facts) {
  const ps = facts.ports || [];
  const nets = facts.networks || [];
  const net = [];
  // A compose network name is its own networkMode; printing both repeats the same word
  const modeEchoesNet = nets.some((n) => n.name === facts.networkMode);
  if (facts.networkMode && !modeEchoesNet) {
    net.push(['网络模式', `<code class="radar-chip">${escapeHtml(facts.networkMode)}</code>`]);
  }
  for (const n of nets) {
    net.push(['网络', `<code class="radar-chip">${escapeHtml(n.name)}</code>`
      + (n.ip ? ` <code class="radar-chip">${escapeHtml(n.ip)}</code>` : '')]);
  }
  if (!nets.length && facts.networkMode) {
    net.push(['网络', `<code class="radar-chip">${escapeHtml(facts.networkMode)}</code>`]);
  }
  if (facts.privileged) net.push(['特权模式', '<span class="radar-warn">已开启</span>']);
  const list = ps.length
    ? ps.map((p) => p.host
      ? `<div class="cd-port"><b>${escapeHtml(p.host)}</b><span class="cd-arrow">→</span><code class="radar-chip">${escapeHtml(p.container)}</code>${p.ip && p.ip !== '0.0.0.0' ? `<span class="cd-muted">${escapeHtml(p.ip)}</span>` : ''}</div>`
      : `<div class="cd-port"><code class="radar-chip">${escapeHtml(p.container)}</code><span class="cd-muted">未发布</span></div>`
    ).join('')
    : `<div class="rm-note">没有暴露端口</div>`;
  return `<div class="cd-ports">${list}</div>${rows(net)}`;
}

function runtimeBlock(facts, p) {
  const exit = facts.state === 'exited' ? `${facts.exitCode ?? '—'}` : '';
  const compose = p && p.composePath
    ? `<code class="radar-chip" title="${escapeHtml(p.composePath)}">${escapeHtml(p.composePath)}</code>`
      + (p.composeExists === true ? ' <span class="radar-ok">在</span>'
        : p.composeExists === false ? ' <span class="radar-err">文件不存在</span>' : '')
    : '<span class="radar-err">无 compose（docker run 起的）</span>';
  return rows([
    ['状态', `${escapeHtml(STATE[facts.state] || facts.state || '未知')}${facts.health ? ` · ${escapeHtml(facts.health)}` : ''}${exit ? ` · 退出码 ${escapeHtml(exit)}` : ''}`],
    ['启动', `${escapeHtml(fmt(facts.started))}${facts.state === 'running' ? ` <span class="cd-muted">已运行 ${escapeHtml(ago(facts.started))}</span>` : ''}`],
    ['创建', escapeHtml(fmt(facts.created))],
    ['重启策略', `<code class="radar-chip">${escapeHtml(facts.restart)}</code>`],
    ['镜像', `<code class="radar-chip">${escapeHtml(facts.image)}</code> <span class="cd-muted">id ${escapeHtml(facts.imageId || '—')}</span>`],
    ['容器 ID', `<code class="radar-chip">${escapeHtml(facts.id)}</code>`],
    ['环境变量', `${facts.envCount} 项<span class="cd-muted">（值不显示）</span>`],
    ['Compose', `${compose}${p && p.workingDir ? `<div class="cd-muted">工作目录 ${escapeHtml(p.workingDir)}</div>` : ''}`],
  ]);
}

function projectBlock(p) {
  if (!p) return `<div class="rm-note">这个容器没有登记在资产台账里，分类 / 功能 / 仓库都为空。</div>`;
  return rows([
    ['项目', `<b>${escapeHtml(p.title || p.key)}</b> <span class="cd-muted">${escapeHtml(p.key)}</span>`],
    ['功能', escapeHtml(p.function || '未登记功能')],
    ['仓库', repoCell(p)],
    ['上游版本', upstreamCell(p)],
    ['端口规范', p.portDoc ? `<code class="radar-chip">${escapeHtml(p.portDoc)}</code>` : '<span class="radar-none">未登记</span>'],
    ['同栈容器', p.containers && p.containers.length > 1 ? chips(p.containers) : '<span class="radar-none">仅此一个</span>'],
    ['规范告警', (p.warn || []).length ? `<span class="radar-warn">${escapeHtml(p.warn.join('；'))}</span>` : '<span class="radar-ok">无</span>'],
    p.note ? ['说明', escapeHtml(p.note)] : null,
    p.deploy && p.deploy.state === 'stale' ? ['部署漂移', `<span class="radar-warn">${escapeHtml(p.deploy.note || '')}</span>`] : null,
  ]);
}

function render(facts, p) {
  const cat = p
    ? `<span class="radar-cat" data-cat="${escapeHtml(p.category || 'other')}"><i class="radar-dot"></i>${escapeHtml(p.categoryLabel || '其他')}</span>`
    : '';
  $('rm-title').innerHTML = `${escapeHtml(facts.name)} ${cat}
    <span class="cd-state">${escapeHtml(STATE[facts.state] || facts.state || '')}</span>`;
  $('rm-sub').textContent = `${facts.image || '无镜像'} · ${facts.id} · ${(facts.mounts || []).length} 个挂载`;

  $('rm-body').innerHTML = [
    sec('01', '项目', projectBlock(p)),
    sec('02', `挂载的文件夹（${(facts.mounts || []).length}）`, mountsBlock(facts)),
    sec('03', '端口与网络', portsBlock(facts)),
    sec('04', '运行', runtimeBlock(facts, p)),
  ].join('');

  const groups = [];
  if (p && p.repoUrl) {
    groups.push(`<a class="radar-btn" href="${escapeHtml(safeUrl(p.repoUrl))}" target="_blank" rel="noopener" style="text-decoration:none">打开 GitHub</a>`);
  }
  if (p && p.upstream) {
    groups.push('<button class="radar-btn" id="cd-upstream">看上游改动</button>');
  }
  groups.push('<button class="radar-btn" id="cd-copy">复制挂载</button>');
  $('rm-foot').innerHTML = `<div class="rm-foot-group">${groups.join('')}</div>`;

  const copy = $('cd-copy');
  if (copy) {
    copy.addEventListener('click', () => {
      const text = (facts.mounts || [])
        .map((m) => `${m.source} -> ${m.dest} (${m.rw ? 'rw' : 'ro'})`).join('\n');
      copyText(text).then((ok) => {
        copy.textContent = ok ? '已复制' : '复制失败';
        setTimeout(() => { copy.textContent = '复制挂载'; }, 1600);
      });
    });
  }
  const up = $('cd-upstream');
  if (up) {
    up.addEventListener('click', () => {
      $('radar-modal').classList.add('hidden');
      const input = $('up-search');
      if (input) {
        input.value = p.key;
        input.dispatchEvent(new Event('input', { bubbles: true }));
      }
      const tab = document.querySelector('.radar-tab[data-view="upstream"]');
      if (tab) tab.click();
    });
  }
}

async function open(name) {
  $('rm-title').textContent = name;
  $('rm-sub').textContent = '';
  $('rm-body').innerHTML = `<div class="radar-empty">读取中…</div>`;
  $('rm-foot').innerHTML = '';
  $('radar-modal').classList.remove('hidden');
  try {
    const res = await fetch(apiUrl(`/radar/api/containers/${encodeURIComponent(name)}`));
    const d = await res.json();
    if (!res.ok || !d.ok) throw new Error(d.error || `HTTP ${res.status}`);
    render(d.container, d.project);
  } catch (e) {
    $('rm-body').innerHTML = `<div class="radar-empty radar-err">${escapeHtml(String(e.message || e))}</div>`;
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

document.addEventListener('click', (e) => {
  const btn = e.target.closest && e.target.closest('.detail-button');
  if (!btn) return;
  e.preventDefault();
  e.stopPropagation();
  if (btn.dataset.container) open(btn.dataset.container);
}, true);
