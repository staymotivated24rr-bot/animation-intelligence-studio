const shapes = {
  home: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  library: '<path d="M4 7h16v13H4zM7 4h10M8 11l6 3-6 3z"/>',
  upload: '<path d="M12 16V4m-4 4 4-4 4 4M5 15v5h14v-5"/>',
  training: '<path d="M4 19V5m0 14h16M8 15l4-5 3 2 5-6"/><path d="M16 6h4v4"/>',
  frames: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 5v14M17 5v14M3 10h4m10 0h4M3 14h4m10 0h4"/>',
  motion: '<path d="M2 13h5l2-6 4 11 3-8 2 3h4"/>',
  palette: '<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16 4 4 0 0 1 0-8 4 4 0 0 0 0-8Z"/>',
  blocks: '<path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Zm0 9 8-4.5M12 12 4 7.5M12 12v9"/>',
  character: '<circle cx="12" cy="5" r="2"/><path d="M5 10l7 2 7-2m-7 2v4m0 0-4 5m4-5 4 5"/>',
  play: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m10 9 5 3-5 3z"/>',
  benchmark: '<path d="M3 20h18M7 16V9m5 7V4m5 12v-5"/><path d="M5 9h4m1-5h4m1 7h4"/>',
  history: '<path d="M4 4v5h5M4 9a8 8 0 1 1 .5 8m7.5-9v5l3 2"/>',
  settings: '<path d="M4 7h16M4 17h16M8 4v6m8 4v6"/>',
  disk: '<rect x="4" y="5" width="16" height="14" rx="2"/><path d="M4 13h16m-12 3h2m3 0h1"/>',
  arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
  chevron: '<path d="m9 6 6 6-6 6"/>',
  spark: '<path d="M12 2l2.4 7.6L22 12l-7.6 2.4L12 22l-2.4-7.6L2 12l7.6-2.4Z"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  check: '<path d="m5 12 4 4 10-10"/>',
  files: '<path d="M6 3h9l4 4v14H6zM15 3v5h4M9 12h7m-7 4h7"/>',
  search: '<circle cx="10.5" cy="10.5" r="5.5"/><path d="m15 15 5 5"/>',
  download: '<path d="M12 4v11m-4-4 4 4 4-4M5 16v4h14v-4"/>',
  trash: '<path d="M4 7h16M6 7l1 14h10l1-14M9 7V4h6v3m-4 4v6m2-6v6"/>',
};

export const icon = (name) => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${shapes[name] || shapes.files}</svg>`;
export const logo = '<img class="brand-mark" src="/static/studio-mark.svg" alt="">';
export const escape = (value = '') => String(value ?? '').replace(/[&<>"']/g, (char) => (
  {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[char]
));
export const url = (file) => '/media/' + String(file).split('/').map(encodeURIComponent).join('/');
export const clock = (seconds) => {
  const n = Math.max(0, Math.floor(Number(seconds) || 0));
  return `${Math.floor(n/60).toString().padStart(2,'0')}:${(n%60).toString().padStart(2,'0')}`;
};
export const decimal = (value, places = 2) => Number(value || 0).toFixed(places);
export const date = (value) => value ? new Date(value).toLocaleDateString(undefined, {month:'short',day:'numeric',year:'numeric'}) : '';
export const status = (value, label) => `<span class="status ${escape(value)}"><span class="dot"></span>${escape(label || value || 'Pending')}</span>`;
export const tag = (label) => `<span class="tag">${escape(label)}</span>`;
export const tags = (labels) => labels.filter(Boolean).map(tag).join(' ');
export const link = (href, label, symbol, type = '') => `<a class="button ${type}" href="${escape(href)}">${symbol ? icon(symbol) : ''}${escape(label)}</a>`;
export const action = (name, label, key = '', type = '', symbol = '', extra = '') => (
  `<button type="button" class="button ${type}" data-action="${name}" data-key="${escape(key)}" ${extra}>${symbol ? icon(symbol) : ''}${escape(label)}</button>`
);
export const heading = (title, copy, actions = '') => `<header class="page-heading"><div><h1>${escape(title)}</h1><p>${escape(copy)}</p></div>${actions ? `<div class="actions">${actions}</div>` : ''}</header>`;
export const empty = (symbol, title, text, actions = '') => `<div class="empty"><span class="iconbox">${icon(symbol)}</span><h3>${escape(title)}</h3><p class="small">${escape(text)}</p>${actions}</div>`;
export const checkList = (object) => `<ul class="checklist">${Object.entries(object || {}).map(([key, value]) =>
  `<li><strong>${escape(key)}</strong><span>${typeof value === 'boolean' ? status(value ? 'done' : 'failed', value ? 'Pass' : 'Review') : escape(value)}</span></li>`
).join('')}</ul>`;
export const panel = (title, body) => `<section class="panel"><h2>${escape(title)}</h2>${body}</section>`;
export const opts = (items, selected) => items.map((item) => {
  const [value, label] = Array.isArray(item) ? item : [item, item];
  return `<option value="${escape(value)}" ${String(value) === String(selected) ? 'selected' : ''}>${escape(label)}</option>`;
}).join('');
export const input = (label, name, other = '', value = '') => `<label class="field">${escape(label)}<input name="${name}" value="${escape(value)}" ${other}></label>`;
export const select = (label, name, items, selected, other = '') => `<label class="field">${escape(label)}<select name="${name}" ${other}>${opts(items, selected)}</select></label>`;
export const jsonView = (title, data) => `<details><summary>${escape(title)}</summary><pre>${escape(JSON.stringify(data, null, 2))}</pre></details>`;
export const swatches = (colors) => `<div class="swatches">${colors.filter((value) => /^#[0-9a-f]{6}$/i.test(value)).map((value) => `<span style="background:${value}" title="${value}"></span>`).join('')}</div>`;
export const video = (file, label, attrs = '') => {
  const poster = /^(renders|demos|checks)\/.+\.mp4$/.test(file) ? `poster="${url(file.replace(/\.mp4$/,'.jpg'))}"` : '';
  return `<figure class="canvas"><video controls preload="metadata" playsinline src="${url(file)}" ${poster} ${attrs}></video>${label ? `<figcaption>${escape(label)}</figcaption>` : ''}</figure>`;
};
export const photo = (file, label) => `<figure class="canvas"><img src="${url(file)}" alt="${escape(label)}"></figure>`;
export const active = (job) => ['queued','running','cancelling'].includes(job.status);

export function jobRow(job, buttons = true) {
  const percent = Math.round(job.progress*100);
  let commands = '';
  if (buttons && ['queued','running'].includes(job.status)) commands = action('job-cancel','Cancel',job.id,'ghost');
  if (buttons && ['cancelled','failed'].includes(job.status) && !['gemini','gemini_plan'].includes(job.kind)) commands = action('job-retry','Retry',job.id,'ghost');
  return `<div class="job" data-live-job="${escape(job.id)}">
    <div class="tilehead"><strong>${escape(job.stage || job.kind)}</strong>${status(job.status)}</div>
    <div class="bar" aria-label="${percent}%"><span style="width:${percent}%"></span></div>
    ${job.error ? `<p class="small alert error">${escape(job.error)}</p>` : ''}
    ${commands ? `<div class="actions">${commands}</div>` : ''}
  </div>`;
}

export async function api(endpoint, options = {}) {
  const response = await fetch('/api' + endpoint, options);
  if (!response.ok) {
    let error;
    try { error = (await response.json()).detail; } catch { error = `HTTP ${response.status}`; }
    throw new Error(typeof error === 'string' ? error : (error || []).map((item) => item.msg).join('; ') || 'The request failed.');
  }
  return response.json();
}

export const request = (endpoint, data, method = 'POST') => api(endpoint, {
  method, ...(data === undefined ? {} : {headers: {'Content-Type':'application/json'}, body: JSON.stringify(data)}),
});
