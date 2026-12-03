import * as library from './library.js';
import * as production from './production.js';
import {active, api, empty, escape, icon, jobRow, logo, request, status} from './ui.js';

const groups = [
  ['Workspace', [
    ['dashboard','Dashboard','home'], ['library','Reference library','library'], ['upload','Upload & import','upload'],
  ]],
  ['Analysis', [
    ['training','Training centre','training'], ['scenes','Scene explorer','frames'], ['motion','Motion analysis','motion'],
    ['styles','Style profiles','palette'], ['primitives','Animation primitives','blocks'], ['characters','Character & rigs','character'],
  ]],
  ['Production', [
    ['generator','Video generator','play'], ['benchmarks','Benchmarks','benchmark'], ['history','Training history','history'],
    ['settings','Settings','settings'],
  ]],
];
const names = Object.fromEntries(groups.flatMap(([, links]) => links.map(([page, name]) => [page, name])));
const pages = {
  dashboard: library.dashboard, library: library.library, upload: library.upload, training: production.training,
  scenes: library.scenes, motion: (key, params) => library.scenes(key, params, true), styles: library.styles,
  primitives: () => production.primitives(), characters: () => production.primitives(true),
  generator: production.generator, benchmarks: production.benchmarks, history: production.history, settings: production.settings,
};
const root = document.querySelector('#app');
root.innerHTML = `<div class="shell">
  <aside class="side" id="sidebar"><a href="#dashboard" class="brand">${logo}<span>Animation Intelligence<small>STUDIO</small></span></a>
    <nav class="nav" aria-label="Studio pages">${groups.map(([group, links]) => `<div class="navgroup">
      <div class="navlabel">${group}</div>${links.map(([page,name,symbol]) => `<a class="navlink" href="#${page}" data-nav="${page}">
          ${icon(symbol)}<span>${name}</span></a>`).join('')}</div>`).join('')}</nav>
    <div class="sidefoot">${icon('disk')}<div><strong>Local workspace</strong><small>Media and knowledge stored on disk</small></div></div>
  </aside>
  <div class="workspace">
    <header class="top"><div class="crumb">
      <button class="button ghost menubtn" id="menubtn" data-action="menu" aria-label="Toggle navigation" aria-expanded="false">${icon('menu')}</button>
      <span>Studio</span><span class="slash">/</span><strong id="crumb">Dashboard</strong>
    </div><div class="top-actions">
      <a class="mode-pill" href="#settings"><span class="dot"></span> Economy Mode</a>
      <a class="button" href="#upload">${icon('upload')} <span>Upload</span></a>
    </div></header>
    <main class="page" id="page" tabindex="-1"></main>
  </div>
</div>
<dialog id="confirm"><h2 id="confirm-title"></h2><p id="confirm-copy" class="muted"></p>
  <form method="dialog"><div class="actions"><button class="button ghost" value="cancel" autofocus>Cancel</button>
  <button id="confirm-button" class="button primary" value="ok">Continue</button></div></form></dialog>`;
const main = document.querySelector('#page');
const sidebar = document.querySelector('#sidebar');
let drawVersion = 0;
let knownJobs = new Map();
let polling = false;

function routeInfo() {
  const [address, query = ''] = location.hash.slice(1).split('?');
  const [name, key] = address.split('/');
  const page = Object.hasOwn(pages, name) ? name : 'dashboard';
  return {page, key: key && /^[\w-]+$/.test(key) ? key : '', params: new URLSearchParams(query)};
}

function toast(text, failed = false) {
  const notification = Object.assign(document.createElement('div'), {
    className: failed ? 'toast error' : 'toast', textContent: text,
  });
  document.querySelector('#toast').append(notification);
  setTimeout(() => notification.remove(), failed ? 6500 : 3700);
}

function menu(open) {
  sidebar.classList.toggle('open', open);
  document.querySelector('#menubtn').setAttribute('aria-expanded', String(open));
}

function bindPage() {
  const drop = document.querySelector('#drop');
  if (drop) {
    for (const event of ['dragover','dragenter']) drop.addEventListener(event, (e) => {
      e.preventDefault();
      drop.classList.add('drag');
    });
    drop.addEventListener('dragleave', () => drop.classList.remove('drag'));
    drop.addEventListener('drop', (e) => {
      e.preventDefault();
      drop.classList.remove('drag');
      document.querySelector('#video-files').files = e.dataTransfer.files;
    });
  }
  const player = document.querySelector('#reference-player');
  if (player) player.addEventListener('loadedmetadata', () => {
    player.currentTime = Number(player.dataset.start);
  }, {once: true});
}

async function render(navigation = false) {
  const version = ++drawVersion;
  const {page,key,params} = routeInfo();
  document.querySelector('#crumb').textContent = names[page];
  document.title = `${names[page]} · Animation Intelligence Studio`;
  document.querySelectorAll('[data-nav]').forEach((item) => {
    if (item.dataset.nav === page) item.setAttribute('aria-current','page');
    else item.removeAttribute('aria-current');
  });
  if (navigation) {
    menu(false);
    window.scrollTo(0,0);
    main.innerHTML = '<p class="working" role="status">Loading workspace…</p>';
  }
  try {
    const html = await pages[page](key,params);
    if (version !== drawVersion) return;
    main.innerHTML = html;
    bindPage();
  } catch (error) {
    if (version !== drawVersion) return;
    main.innerHTML = empty('files','Could not load this page',error.message,
      '<button type="button" class="button" data-action="reload">Try again</button>');
  }
}

function confirm(title, copy, label) {
  const dialog = document.querySelector('#confirm');
  document.querySelector('#confirm-title').textContent = title;
  document.querySelector('#confirm-copy').textContent = copy;
  document.querySelector('#confirm-button').textContent = label;
  dialog.returnValue = 'cancel';
  dialog.showModal();
  return new Promise((resolve) => dialog.addEventListener('close', () => resolve(dialog.returnValue === 'ok'), {once: true}));
}

function go(destination) {
  if (location.hash === destination) return render();
  location.hash = destination;
}

async function backup() {
  const response = await fetch('/api/backup', {method:'POST'});
  if (!response.ok) {
    const error = await response.json();
    throw new Error(error.detail || 'Backup failed.');
  }
  const file = URL.createObjectURL(await response.blob());
  const anchor = document.createElement('a');
  anchor.download = 'animation-intelligence-studio.zip';
  anchor.href = file;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(file),30000);
  toast('Backup exported.');
}

const commands = {
  reload: () => render(),
  menu: () => menu(!sidebar.classList.contains('open')),
  seek: (time, button) => {
    const player = document.querySelector('#reference-player');
    if (player) player.currentTime = Number(time);
    else {
      const keyframe = main.querySelector('figure img');
      if (keyframe) {
        const sample = button.querySelector('img');
        keyframe.src = sample.src;
        keyframe.alt = sample.alt;
      }
    }
  },
  'job-cancel': async (key) => {
    await request(`/jobs/${key}/cancel`);
    toast('Cancellation requested.');
    await render();
  },
  'job-retry': async (key) => {
    await request(`/jobs/${key}/retry`);
    toast('Job queued again.');
    await render();
  },
  'delete-reference': async (key) => {
    if (!await confirm('Delete this reference?', 'The original video and extracted media will be deleted from this workspace.', 'Delete reference')) return;
    await request(`/references/${key}`,undefined,'DELETE');
    toast('Reference removed.');
    go('#library');
  },
  approve: async (key) => {
    const result = await request(`/candidates/${key}/approve`);
    toast(`Candidate approved in knowledge v${result.version}.`);
    await render();
  },
  reject: async (key) => {
    await request(`/candidates/${key}/reject`);
    toast('Candidate rejected.');
    await render();
  },
  'restore-version': async (key) => {
    if (!await confirm(`Restore knowledge v${key}?`,'A new version will use the selected library snapshot.','Restore version')) return;
    const result = await request(`/versions/${key}/restore`);
    toast(`Restored as knowledge v${result.version}.`);
    await render();
  },
  'play-comparison': async () => {
    const players = Array.from(main.querySelectorAll('[data-benchmark-video]'));
    if (!players.length) return;
    const time = players[0].ended ? 0 : players[0].currentTime;
    for (const player of players) player.currentTime = time;
    await Promise.all(players.map((player) => player.play()));
  },
  'pause-comparison': () => main.querySelectorAll('[data-benchmark-video]').forEach((player) => player.pause()),
  render: async (key) => {
    await request(`/generations/${key}/render`);
    toast('Full render queued.');
    await render();
  },
  preview: async (key) => {
    await request(`/generations/${key}/preview`);
    toast('Sequence preview queued.');
    await render();
  },
  'scene-preview': async (key) => {
    const [id,ordinal] = key.split(':');
    await request(`/generations/${id}/scenes/${ordinal}/preview`);
    toast('Scene preview queued.');
    await render();
  },
  'scene-regenerate': async (key) => {
    const [id,ordinal] = key.split(':');
    const revision = await request(`/generations/${id}/scenes/${ordinal}/revise`,{regenerate:true});
    await request(`/generations/${revision.id}/scenes/${ordinal}/preview`);
    toast('Scene revision created and preview queued.');
    go(`#generator/${revision.id}`);
  },
  'learn-reference': async (key) => {
    await request(`/references/${key}/learn`);
    toast('Cinematic technique extraction queued.');
    await render();
  },
  verify: async (name) => {
    await request(`/renderers/${name}/verify`);
    toast('Renderer verification queued. Watch Training history for progress.');
  },
  'gemini-quote': async (key) => {
    const quote = await request(`/providers/gemini/${key}/quote`);
    const text = `Estimated US $${quote.estimated_usd.toFixed(5)}. Google Gemini will receive ${quote.images} keyframes, ${Math.round(quote.audio_seconds)} seconds of audio, and up to ${quote.transcript_chars} transcript characters.`;
    if (!await confirm('Approve Gemini analysis?', text, 'Approve and queue')) return;
    await request(`/providers/gemini/${key}/approve/${quote.id}`);
    toast('Approved provider request queued.');
    await render();
  },
  backup,
};

const formActions = {
  upload: async (form, data) => {
    const result = await api('/references',{method:'POST',body:data});
    document.querySelector('#upload-results').innerHTML = result.map((entry) =>
      `<div class="row"><div class="grow"><strong>${escape(entry.name)}</strong><small>${escape(entry.error || (entry.duplicate ? 'Duplicate content' : 'Queued for local analysis'))}</small></div>
      ${entry.id ? `<a class="link" href="#library/${escape(entry.id)}">Open reference</a>` : ''}</div>`).join('');
    if (result.some((entry) => !entry.error && !entry.duplicate)) {
      form.elements.files.value = '';
      toast('Reference processing queued.');
    }
  },
  import: async (_form, data) => {
    const result = await api('/imports',{method:'POST',body:data});
    await render();
    const output = document.querySelector('#archive-result');
    if (output) output.textContent = result.restored ? `Restored ${result.references} references and ${result.versions} versions.`
      : result.duplicate ? 'Package already imported.' : `Validated ${result.manifest.members.length} archive files.`;
    toast('Import complete.');
  },
  tags: async (form, data) => {
    await request(`/references/${form.dataset.key}`,Object.fromEntries(data),'PATCH');
    toast('Categories saved.');
  },
  search: async (_form, data) => go(`#scenes?q=${encodeURIComponent(data.get('q').trim())}`),
  style: async (_form, data) => {
    await request('/styles', {
      name: data.get('name').trim(), palette: data.get('palette').split(/[,\s]+/).filter(Boolean),
      sources: data.getAll('sources'), notes: data.get('notes'),
    });
    toast('Style profile saved.');
    await render();
  },
  primitive: async (form, data) => {
    await request(`/primitives/${form.dataset.key}/preview?mode=${encodeURIComponent(data.get('mode') || '')}`);
    toast('Primitive demo queued.');
    await render();
  },
  generate: async (_form, data) => {
    const payload = {
      ...Object.fromEntries(['topic','script','level','mode','aspect','language','renderer'].map((key) => [key,data.get(key)])),
      duration:Number(data.get('duration')), quality:Number(data.get('quality')), narration:data.has('narration'),
      styles:data.getAll('styles'), scenes:[],
      draft:true, references:data.getAll('references'), reference_mode:data.get('reference_mode'),
      fps:Number(data.get('fps')), visual_strength:Number(data.get('visual_strength')),
      motion_strength:Number(data.get('motion_strength')), story_strength:Number(data.get('story_strength')),
      planner:data.get('planner'), seed:Number(data.get('seed')), narration_speed:Number(data.get('narration_speed')),
      review_iterations:Number(data.get('review_iterations')),
    };
    for (const field of ['character_strength','camera_strength','transition_strength']) {
      if (data.get(field)) payload[field] = Number(data.get(field));
    }
    const scriptFile = data.get('script_file');
    if (scriptFile?.size) {
      if (payload.script.trim() || scriptFile.size > 48000) throw new Error('Choose a single script source up to 12,000 characters.');
      payload.script = await scriptFile.text();
      if (!payload.topic.trim()) payload.topic = scriptFile.name.replace(/\.(txt|md)$/i,'').slice(0,180);
    }
    const source = data.get('storyboard').trim();
    if (source) {
      const parsed = JSON.parse(source);
      const scenes = Array.isArray(parsed) ? parsed : parsed.scenes;
      if (!Array.isArray(scenes)) throw new Error('Provide a scene array or a storyboard with a scenes array.');
      payload.scenes = scenes.map((scene) => ({
        title:scene.title, narration:scene.narration, diagram:scene.diagram, weight:scene.weight,graph:scene.graph,
      }));
    }
    const file = data.get('document');
    if (file?.size && (source || payload.script.trim())) throw new Error('Choose one lesson source: PDF, storyboard, or script.');
    if (source && payload.script.trim()) throw new Error('Choose either a supplied storyboard or a script.');
    const recording = data.get('recording');
    if (recording?.size && file?.size) throw new Error('For recorded narration, paste or upload the script text.');
    let generation;
    if (payload.planner === 'gemini') {
      if (source || file?.size || recording?.size) throw new Error('Gemini planning takes script text. Use the local workflow for PDF, audio, or authored storyboard input.');
      const quote = await request('/providers/gemini-storyboard/quote',payload);
      const message = `Estimated US $${quote.estimated_usd.toFixed(5)} for one ${quote.model} request. This sends the title and ${quote.characters} script characters to Google. Reference footage and audio stay local.`;
      if (!await confirm('Approve Gemini storyboard planning?',message,'Approve and queue')) return;
      const job = await request(`/providers/gemini-storyboard/approve/${quote.id}`);
      go(`#generator/${job.generation}`);
      return;
    } else if (recording?.size) {
      const form = new FormData();
      form.append('recording',recording);
      form.append('options',JSON.stringify(payload));
      form.append('boundaries',data.get('boundaries'));
      generation = await api('/generations/narrated',{method:'POST',body:form});
    } else if (file?.size) {
      const form = new FormData();
      form.append('document', file);
      form.append('options',JSON.stringify(payload));
      generation = await api('/generations/document',{method:'POST',body:form});
    } else {
      generation = await request('/generations',payload);
    }
    if (data.get('production_action') === 'render') {
      await request(`/generations/${generation.id}/render`);
    }
    go(`#generator/${generation.id}`);
  },
  'scene-edit': async (form,data) => {
    const [id,ordinal]=form.dataset.key.split(':');
    const graph=data.get('graph');
    const revision=await request(`/generations/${id}/scenes/${ordinal}/revise`,
                                 {title:data.get('title'),...(graph ? {graph:JSON.parse(graph)} : {})});
    toast('Scene revision saved.');
    go(`#generator/${revision.id}`);
  },
  rate: async (form, data) => {
    const payload = Object.fromEntries(production.ratings.map(([key]) => [key,Number(data.get(key))]));
    const timestamp = data.get('seconds').trim();
    if (timestamp && !/^(?:\d+:)?\d+(?:\.\d+)?$/.test(timestamp)) {
      throw new Error('Enter seconds or a timestamp such as 00:14.');
    }
    payload.seconds = timestamp ? timestamp.split(':').reduce((time, part) => time*60+Number(part), 0) : null;
    payload.note = data.get('note');
    const result = await request(`/generations/${form.dataset.key}/feedback`,payload);
    toast(result.candidate ? 'Review saved and an improvement candidate queued.' : result.suggestion || 'Review saved.');
    await render();
  },
  benchmark: async (form, data) => {
    const run = await request(`/benchmarks/${form.dataset.key}?version=${Number(data.get('version'))}`);
    go(`#generator/${run.id}`);
  },
  compare: (form,data) => go(`#benchmarks?concept=${form.dataset.key}&a=${data.get('a')}&b=${data.get('b')}`),
  dataset: async (_form,data) => {
    await request('/datasets',{scenes:data.getAll('scenes'),training_rights_confirmed:data.has('training_rights')});
    toast('Dataset preparation queued.');
    await render();
  },
};

document.addEventListener('click', async (event) => {
  const button = event.target.closest('[data-action]');
  if (!button) {
    if (sidebar.classList.contains('open') && !sidebar.contains(event.target)) menu(false);
    return;
  }
  const run = commands[button.dataset.action];
  if (!run) return;
  button.disabled = true;
  try {
    await run(button.dataset.key,button);
  } catch (error) {
    toast(error.message,true);
  } finally {
    button.disabled = false;
  }
});

document.addEventListener('submit', async (event) => {
  const form = event.target;
  const run = formActions[form.dataset.form];
  if (!run) return;
  event.preventDefault();
  const button = event.submitter || form.querySelector('button');
  button.disabled = true;
  try {
    const data = new FormData(form);
    if (button?.name) data.set(button.name, button.value);
    await run(form,data);
  } catch (error) {
    toast(error.message,true);
  } finally {
    button.disabled = false;
  }
});

document.addEventListener('input', (event) => {
  if (event.target.id !== 'reference-filter') return;
  const query = event.target.value.toLowerCase().trim();
  main.querySelectorAll('[data-filter]').forEach((row) => {row.hidden = !row.dataset.filter.includes(query);});
});
document.addEventListener('change', (event) => {
  if (event.target.id !== 'scene-ref') return;
  go(`#${routeInfo().page}?ref=${encodeURIComponent(event.target.value)}`);
});
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') menu(false);
});
window.addEventListener('hashchange', () => render(true));

async function poll() {
  if (polling || document.hidden) return;
  polling = true;
  try {
    const jobs = await api('/jobs');
    const completed = jobs.filter((job) => knownJobs.has(job.id) && active(knownJobs.get(job.id)) && !active(job));
    knownJobs = new Map(jobs.map((job) => [job.id,job]));
    for (const node of main.querySelectorAll('[data-live-job]')) {
      const job = knownJobs.get(node.dataset.liveJob);
      if (!job || node.contains(document.activeElement)) continue;
      node.outerHTML = jobRow(job);
    }
    for (const node of main.querySelectorAll('[data-ref-jobs]')) {
      const job = jobs.find((item) => item.kind === 'analyze' && item.target === node.dataset.refJobs);
      if (!job) continue;
      node.innerHTML = status(job.status,job.status === 'done' ? 'Indexed' : job.status) +
        `<div class="small muted">${escape(job.stage)}${active(job) ? ` · ${Math.round(job.progress*100)}%` : ''}</div>`;
    }
    const {page,key} = routeInfo();
    if (completed.length && page !== 'upload' && !['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName)) {
      const refresh = completed.some((job) => job.target === key || [
        'dashboard','library','training','history','settings','generator','benchmarks','primitives','characters',
      ].includes(page));
      if (refresh && !Array.from(main.querySelectorAll('video')).some((player) => !player.paused)) await render();
    }
  } catch {
    // The next poll reconnects after a local restart.
  } finally {
    polling = false;
  }
}

render(true);
poll();
setInterval(poll,1800);
