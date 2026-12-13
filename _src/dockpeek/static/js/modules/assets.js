// RADAR-FORK: the asset ledger as a lookup, not a page.
// One fetch feeds the two extra container columns and the click-to-filter chip.
import { apiUrl } from './config.js';
import { escapeHtml } from './sanitize.js';

export const assets = {
  byContainer: {},
  stats: {},
  orphans: [],
  loaded: false,
  at: '',
  error: ''
};

export function assetOf(name) {
  return assets.byContainer[name] || null;
}

// Same order as seed.CATEGORIES — sorting by the raw label would put 基础 after 资讯.
const CATEGORY_RANK = { basic: 0, media: 1, finance: 2, idol: 3, news: 4, other: 5 };

export function categoryRank(name) {
  const a = assetOf(name);
  if (!a) return 9;
  const r = CATEGORY_RANK[a.category];
  return r === undefined ? 8 : r;
}

export async function loadAssets(force = false) {
  try {
    const res = await fetch(apiUrl(`/radar/api/assets${force ? '?force=1' : ''}`), {
      credentials: 'same-origin'
    });
    const d = await res.json();
    if (!d.ok) {
      assets.error = d.error || '读取失败';
      return d;
    }
    assets.byContainer = d.byContainer || {};
    assets.stats = d.stats || {};
    assets.orphans = d.orphans || [];
    assets.at = d.generatedAt || '';
    assets.error = '';
    assets.loaded = true;
    renderNote();
    return d;
  } catch (e) {
    assets.error = String((e && e.message) || e);
    return { ok: false, error: assets.error };
  }
}

export function warnText(a) {
  return (a.warn || []).join('；');
}

export function categoryChip(a) {
  if (!a) return '<span class="radar-none">—</span>';
  const label = escapeHtml(a.categoryLabel || '其他');
  const title = (a.warn && a.warn.length)
    ? `${escapeHtml(a.title)} · 点一下只看${label}，再点取消 · ${escapeHtml(warnText(a))}`
    : `${escapeHtml(a.title)} · 点一下只看${label}，再点取消`;
  const dot = (a.warn && a.warn.length)
    ? `<span class="radar-warn-dot" aria-label="${escapeHtml(warnText(a))}"></span>` : '';
  return `<span class="radar-cat radar-cat-chip" data-cat="${escapeHtml(a.category || 'other')}"`
    + ` data-cat-label="${label}" title="${title}"><i class="radar-dot"></i>${label}${dot}</span>`;
}

export function functionText(a) {
  if (!a) return '<span class="radar-none">—</span>';
  const fn = a.function || '未登记功能';
  return `<span class="radar-fn" title="${escapeHtml(fn)}">${escapeHtml(fn)}</span>`;
}

function renderNote() {
  const el = document.getElementById('asset-note');
  if (!el) return;
  const s = assets.stats || {};
  if (!assets.loaded) { el.textContent = ''; return; }
  const warn = s.warned
    ? `<a href="#" id="asset-warn-link" class="radar-soft-warn" title="只看有规范告警的容器">${s.warned} 项规范告警</a>`
    : '无规范告警';
  el.innerHTML = `${s.containers || 0} 个容器 · ${s.projects || 0} 个项目 · 分类 ${s.categorized || 0}/${s.containers || 0} · ${warn}`;
  const link = document.getElementById('asset-warn-link');
  if (link) {
    link.addEventListener('click', (e) => {
      e.preventDefault();
      const input = document.getElementById('search-input');
      if (!input) return;
      input.value = 'warn:1';
      input.dispatchEvent(new Event('input', { bubbles: true }));
    });
  }
}

function applyCategoryFilter(label) {
  const input = document.getElementById('search-input');
  if (!input || !label) return;
  const token = `#${label}`;
  input.value = input.value.trim() === token ? '' : token;
  input.dispatchEvent(new Event('input', { bubbles: true }));
}

document.addEventListener('click', (e) => {
  const chip = e.target.closest && e.target.closest('.radar-cat-chip');
  if (!chip) return;
  e.preventDefault();
  e.stopPropagation();
  applyCategoryFilter(chip.dataset.catLabel);
}, true);
