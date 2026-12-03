import {
  action, active, api, checkList, clock, date, decimal, empty, escape, heading, icon,
  input, jobRow, jsonView, link, panel, photo, select, status, swatches, tags, url, video,
} from './ui.js';

export async function dashboard() {
  const [data, jobs] = await Promise.all([api('/dashboard'), api('/jobs')]);
  const metrics = [
    ['References',data.counts.references,'library','library','','Original videos'],
    ['Indexed scenes',data.counts.scenes,'frames','scenes','purple','Available for retrieval'],
    ['Ready for review',data.counts.review,'training','training','gold','Tested improvement candidates'],
    ['Rendered videos',data.counts.renders,'play','generator','','Completed MP4 exports'],
  ];
  const recent = data.recent.map((ref) => `
    <a class="row" href="#library/${escape(ref.id)}"><span class="iconbox">${icon('library')}</span>
    <div class="grow"><strong>${escape(ref.name)}</strong><small>${clock(ref.meta.duration)} · ${escape(date(ref.created))}</small></div>${icon('chevron')}</a>
  `).join('');
  const queue = jobs.filter(active).slice(0,3);
  const operations = queue.length ? queue.map((job) => jobRow(job)).join('') : `
    <div class="rows">
      <a class="row" href="#scenes"><span class="iconbox purple">${icon('frames')}</span>
        <div class="grow"><strong>Inspect a visual reference</strong><small>Browse keyframes and motion measurements.</small></div>${icon('chevron')}</a>
      <a class="row" href="#training"><span class="iconbox gold">${icon('training')}</span>
        <div class="grow"><strong>Review technique candidates</strong><small>Compare demos and approve passing changes.</small></div>${icon('chevron')}</a>
      <a class="row" href="#benchmarks"><span class="iconbox">${icon('benchmark')}</span>
        <div class="grow"><strong>Compare benchmarks</strong><small>Run the same lesson at two knowledge versions.</small></div>${icon('chevron')}</a>
    </div>`;
  return heading('Studio overview', 'Analyze reference footage, develop animation techniques, and render educational videos.') + `
    <div class="stack">
      <section class="hero">
        <img class="hero-art" src="/static/backtracking.svg" alt="">
        <div class="hero-content">
          <h2>Generate an<br>explainer</h2>
          <p>Build a storyboard and see the first eight seconds before you render the full lesson.</p>
          ${link('#generator', 'Open generator', 'arrow', 'primary')}
        </div>
      </section>
      <section class="metrics" aria-label="Workspace metrics">${metrics.map(([label, count, symbol, page, color, copy]) =>
        `<a class="metric" href="#${page}"><div><span class="metric-label">${label}</span><strong>${count}</strong></div>
           <span class="iconbox ${color}">${icon(symbol)}</span><small>${copy}</small></a>`).join('')}</section>
      <div class="split">
        <section class="panel"><div class="section-title"><h2>Recent references</h2><a class="link" href="#library">View library ${icon('chevron')}</a></div>
          ${recent || empty('upload','Your reference library starts here','Import a video to extract scenes, colors, and motion tracks.',link('#upload','Import video','upload'))}</section>
        <section class="panel"><div class="section-title"><h2>${queue.length ? 'Active jobs' : 'Studio workflow'}</h2>
          <a class="link" href="#history">Knowledge v${data.version.id}</a></div>${operations}</section>
      </div>
    </div>`;
}

export async function upload() {
  const imports = await api('/imports');
  return heading('Upload & import', 'Add reference videos, import a style training pack, or restore a Studio backup.') + `
    <div class="split"><section class="panel"><h2>Reference videos</h2>
      <form data-form="upload">
        <label class="drop" id="drop"><span class="iconbox">${icon('upload')}</span>
          <strong>Drop videos here or choose files</strong><span class="muted small">MP4, MOV or WebM · Up to 2 GB each</span>
          <input id="video-files" name="files" type="file" accept=".mp4,.mov,.webm" multiple required></label>
        ${input('Source','source','maxlength="600" placeholder="Original recording, creator or URL"')}
        ${input('Usage rights','rights','maxlength="600" required placeholder="For example, original work or licensed for analysis"')}
        <div class="fields three">
          ${input('Animation style','style','maxlength="100" placeholder="2D vector"')}
          ${input('Subject','subject','maxlength="100" placeholder="Algorithms"')}
          ${input('Teaching purpose','purpose','maxlength="100" placeholder="Worked example"')}
        </div>
        <div class="actions"><button class="button primary">${icon('upload')} Import reference videos</button></div>
        <div id="upload-results" class="rows" aria-live="polite"></div>
      </form></section>
      <div class="stack">
        <section class="panel"><h2>Knowledge ZIP</h2><form data-form="import">
          <label class="field">Training pack or Studio backup<input type="file" name="package" accept=".zip" required></label>
          <p class="muted small">Restore a full backup in a fresh workspace. Reference packs can be added to any workspace.</p>
          <div class="actions"><button class="button">${icon('upload')} Validate and import ZIP</button></div>
          <div id="archive-result" aria-live="polite"></div>
        </form></section>
        ${panel('Import history', imports.length ? imports.map((item) => archive(item)).join('') :
          empty('files','No ZIP imports','The Studio also checks its imports directory at startup.'))}
      </div>
    </div>`;
}

function archive(item) {
  const members = item.manifest.members || [];
  return `<details><summary>${escape(item.name)} · ${members.length} files</summary>
    <p class="footline mono">${escape(item.hash)}</p>${members.map((member) =>
      `<div class="row"><a class="link grow" href="/api/imports/${escape(item.id)}/asset/${member.name.split('/').map(encodeURIComponent).join('/')}">${escape(member.name)}</a>
       <small>${member.records === null ? `${Math.ceil(member.bytes/1024)} KiB` : `${member.records} records`}</small></div>`
    ).join('')}</details>`;
}

export async function library(key) {
  if (key) return reference(key);
  const refs = await api('/references');
  return heading('Reference library','Inspect source provenance, manage processing jobs, and categorize your videos.',
    link('#upload','Upload reference','plus','primary')) + `
    <div class="stack">
      ${refs.length ? `<div class="toolbar"><input aria-label="Filter references" id="reference-filter" class="search" type="search" placeholder="Filter by name, subject, style or purpose…"></div>
      <section class="panel tablewrap"><table><thead><tr><th>Reference</th><th>Duration</th><th>Scenes</th><th>Status</th><th>Actions</th></tr></thead><tbody>
        ${refs.map((ref) => `<tr data-filter="${escape([ref.name, ...Object.values(ref.tags)].join(' ').toLowerCase())}">
          <td><a href="#library/${escape(ref.id)}"><strong>${escape(ref.name)}</strong></a><div>${tags(Object.values(ref.tags))}</div></td>
          <td class="mono">${clock(ref.meta.duration)}</td><td>${ref.scenes}</td>
          <td data-ref-jobs="${escape(ref.id)}">${status(ref.status,ref.status === 'done' ? 'Indexed' : ref.status)}
            <div class="small muted">${escape(ref.stage)}${ref.status === 'running' ? ` · ${Math.round(ref.progress*100)}%` : ''}</div></td>
          <td><div class="actions">${link(`#library/${ref.id}`,'View','chevron','ghost')}${ref.scenes ? link(`#scenes?ref=${ref.id}`,'Scenes','frames','ghost') : ''}</div></td>
        </tr>`).join('')}
      </tbody></table></section>` : panel('Local references',empty('library','No reference videos','Upload a video to start scene and motion analysis.',link('#upload','Upload video','upload','primary')))}
    </div>`;
}

async function reference(key) {
  const [ref,jobs] = await Promise.all([api(`/references/${key}`),api('/jobs')]);
  const related = jobs.filter((job) => job.target === key).slice(0,5);
  const audio = ref.report?.audio;
  return heading(ref.name, 'Source metadata, local analysis and export artifacts.', link(`#scenes?ref=${key}`,'Explore scenes','frames','primary') +
    link('#library','All references','library','ghost')) + `
    <div class="split">
      <div class="stack">
        ${video(ref.file, `${ref.meta.width} × ${ref.meta.height} · ${ref.meta.fps} fps · ${clock(ref.meta.duration)}`)}
        ${panel('Processing', related.map((job) => jobRow(job)).join('') || '<p class="muted">No processing history.</p>')}
        ${panel('Analysis and downloads', audio ? `
          <div class="actions">${action('learn-reference','Extract cinematic techniques',key,'ghost','training')}</div>
          <div class="stack">
            ${checkList({'Audio events': audio.audio_classification, 'Stem separation': audio.stems_status,
                          'Transcription': audio.transcript_status, 'FCP XML': audio.fcp_xml})}
            <div class="actions">${Object.entries(ref.downloads).map(([name,file]) =>
              link(url(file), {json:'Timeline JSON',otio:'OTIO',xml:'FCP XML',subtitles:'Subtitles',audio:'Audio WAV'}[name] || name,'download')).join('')}</div>
            ${audio.events?.length ? jsonView('Measured audio spans',audio.events) : ''}
            ${audio.transcript ? jsonView('Timestamped transcript',audio.transcript) : ''}
          </div>` : '<p class="muted">Analysis artifacts will appear after processing.</p>')}
        ${ref.report?.video_profile ? panel('Video-level evidence',jsonView('Measured profile',ref.report.video_profile)) : ''}
      </div>
      <div class="stack">
        ${panel('Provenance',checkList({'Source':ref.source,'Usage rights':ref.rights,'Imported':date(ref.created)}) +
          `<div class="fact"><small>SHA-256</small><p class="mono small">${escape(ref.hash)}</p></div>`)}
        ${panel('Categories',`<form data-form="tags" data-key="${key}">
          ${input('Animation style','style','maxlength="100"',ref.tags.style)}
          ${input('Subject','subject','maxlength="100"',ref.tags.subject)}
          ${input('Teaching purpose','purpose','maxlength="100"',ref.tags.purpose)}
          <div class="actions"><button class="button">Save categories</button></div></form>`)}
        ${panel('AI-assisted analysis',`<p class="muted small">Gemini requires provider configuration and approval for each request.</p>
          <div class="actions">${action('gemini-quote','Request cost estimate',key,'ghost')}</div>
          ${ref.ai_report ? jsonView('Provider report',ref.ai_report) : ''}`)}
        ${panel('Delete reference',`<p class="muted small">Remove the original video, extracted scenes, and linked motion files.</p>
          <div class="actions">${action('delete-reference','Delete reference',key,'danger','trash')}</div>`)}
      </div>
    </div>`;
}

export async function scenes(key, params, motion = false) {
  if (key) return sceneDetail(key, motion);
  const ref = params.get('ref') || '';
  const q = params.get('q') || '';
  const offset = Math.max(0, Number(params.get('offset')) || 0);
  const page = motion ? 'motion' : 'scenes';
  const path = q ? '/retrieval?q=' + encodeURIComponent(q) : `/scenes?ref=${encodeURIComponent(ref)}&offset=${offset}`;
  const [refs, cards] = await Promise.all([api('/references'),api(path)]);
  const clusters = params.has('cluster') ? await api('/clusters') : null;
  const searchToolbar = motion ? '' : `<form data-form="search"><input class="search" name="q" aria-label="Search indexed scenes" placeholder="Search topics, tags or motion cues…" value="${escape(q)}" required>
    <button class="button">${icon('search')} Search</button></form>`;
  return heading(motion ? 'Motion analysis' : 'Scene explorer',
    motion ? 'Inspect sampled motion, feature trajectories and apparent affine movement.' :
      'Browse keyframes and retrieve related scenes from local text and motion features.') + `
    <div class="stack">
      <div class="toolbar">${searchToolbar}<select id="scene-ref" aria-label="Reference source">
        <option value="">All references</option>${refs.map((item) => `<option value="${escape(item.id)}" ${item.id === ref ? 'selected' : ''}>${escape(item.name)}</option>`).join('')}
      </select>${motion ? '' : link(`#scenes?${params.has('cluster') ? '' : 'cluster=1'}`,params.has('cluster') ? 'Hide clusters' : 'Group by visual features','blocks')}</div>
      ${clusters ? panel('Visual clusters',Object.entries(clusters).map(([cluster, ids]) =>
        `<details><summary>Group ${Number(cluster)+1} · ${ids.length} scenes</summary><div class="actions">${ids.map(
          (id) => link(`#scenes/${id}`,`Scene ${Number(id.split('-').at(-1))+1}`)).join('')}</div></details>`).join('') ||
          '<p class="muted">No analyzed scenes.</p>') : ''}
      ${cards.length ? `<div class="cards">${cards.map((item) => `
        <a class="scene-card" href="#${page}/${escape(item.id)}"><img loading="lazy" src="${url(item.image)}" alt="Scene ${item.idx+1} keyframe">
          <div><small class="mono muted">${clock(item.start)} – ${clock(item.end)}${item.score ? ` · ${decimal(item.score)} similarity` : ''}</small>
            <h3>${escape(item.name || refs.find((r) => r.id === item.ref)?.name || 'Reference')} · Scene ${item.idx+1}</h3>
            <div>${tags(item.tags || [])}</div></div></a>`).join('')}</div>` :
        panel('Scenes',empty('frames',q ? 'No matches' : 'No extracted scenes',q ? 'Try a reference subject, tag, or motion cue.' :
          'Import and process a reference video to populate the explorer.',link('#upload','Upload reference','upload')))}
      ${!q && (offset > 0 || cards.length === 36) ? `<div class="actions">
        ${offset ? link(`#${page}?ref=${ref}&offset=${Math.max(0,offset-36)}`,'Previous scenes') : ''}
        ${cards.length === 36 ? link(`#${page}?ref=${ref}&offset=${offset+36}`,'Next scenes','arrow') : ''}
      </div>` : ''}
    </div>`;
}

function motionChart(samples, start, end) {
  if (!samples.length) return `<p class="muted">The scene has fewer than two sampled frames.</p>`;
  const max = Math.max(.03, ...samples.map((item) => item.speed));
  const x = (time) => 35+((time-start)/(end-start))*565;
  const y = (speed) => 122-(speed/max)*95;
  const coordinates = samples.map((point) => `${x(point.time).toFixed(2)},${y(point.speed).toFixed(2)}`).join(' ');
  return `<svg class="chart" viewBox="0 0 630 154" aria-label="Optical flow speed over time" role="img">
    <path d="M35 24v98h565 M35 72h565" stroke="#485343" fill="none" stroke-dasharray="4 4"/>
    <polygon points="${x(samples[0].time)},122 ${coordinates} ${x(samples.at(-1).time)},122" fill="#d3fa8d" opacity=".12"/>
    <polyline points="${coordinates}" fill="none" stroke="#d3fa8d" stroke-width="2.3"/>
    <g font-size="11" fill="#9fac99" font-family="monospace">
      <text x="38" y="18">${decimal(max,3)} widths/s</text><text x="34" y="141">${clock(start)}</text>
      <text x="567" y="141">${clock(end)}</text>
    </g>
  </svg>`;
}

function tracksOverlay(tracks) {
  if (!tracks.length) return '';
  return `<svg class="chart" viewBox="0 0 480 270" aria-label="Tracked feature trajectories in normalized screen space" role="img">
    ${tracks.map((points, i) => `<polyline points="${points.map((p) => `${p[1]*480},${p[2]*270}`).join(' ')}" fill="none"
      stroke="${['#d3fa8d','#8ebd9b','#c2b3f7'][i%3]}" stroke-width="1.6" opacity=".72"/>`).join('')}
  </svg>`;
}

async function sceneDetail(key, isMotion) {
  const scene = await api(`/scenes/${key}`);
  const obs = scene.observations;
  const motion = obs.motion;
  return heading(`${isMotion ? 'Motion' : 'Scene'} ${scene.idx+1}`,
    `${scene.name} · ${clock(scene.start)} to ${clock(scene.end)}`,
    link(`#${isMotion ? 'scenes' : 'motion'}/${key}`,isMotion ? 'Scene details' : 'Motion details',isMotion ? 'frames' : 'motion') +
    link(`#library/${scene.ref}`,'Source video','library','ghost')) + `
    <div class="split">
      <div class="stack">
        ${isMotion ? video(scene.file,`Reference segment beginning at ${clock(scene.start)}`,`id="reference-player" data-start="${scene.start}"`) :
          photo(scene.image,'Scene midpoint keyframe')}
        ${panel('Adaptive frame samples',`<div class="filmstrip">
          ${motion.frames.map((frame) => `<button data-action="seek" data-key="${frame.time}" type="button">
            <img src="${url(frame.path)}" alt="Frame at ${clock(frame.time)}"><small class="mono">${decimal(frame.time,2)} s</small></button>`).join('')}
        </div>`)}
        ${panel('Motion speed',motionChart(motion.samples,scene.start,scene.end) +
          `<p class="small muted">Speed is normalized to frame widths per second. The chart shows the 90th-percentile pixel flow in each sample.</p>`)}
        ${isMotion && motion.tracks.length ? panel('Feature trajectories',tracksOverlay(motion.tracks) +
          '<p class="small muted">Each trace follows an image feature. The lines can include points on moving objects and the background.</p>') : ''}
      </div>
      <div class="stack">
        ${panel('Observations', obs.annotations.map((item) => `<div class="fact"><small>${escape(item.level)}</small>
          <strong>${escape(item.label)}</strong><p class="muted small">${escape(Array.isArray(item.value) ? item.value.join(', ') : item.value)}</p></div>`).join('') +
          (obs.tags.length ? `<div class="footline">${tags(obs.tags)}</div>` : ''))}
        ${panel('Color and composition',swatches(obs.palette.map((color) => color.hex)) +
          `<div class="footline">${obs.palette.map((item) => `${escape(item.hex)} · ${Math.round(item.share*100)}%`).join(' / ')}</div>` +
          jsonView('Composition measurements',obs.composition))}
        ${obs.techniques?.length ? panel('Technique evidence',obs.techniques.map(item=>jsonView(
          `${item.family.replaceAll('_',' ')} · support ${decimal(item.confidence,2)}`,item)).join('')) : ''}
        ${panel('Motion measurements',checkList({'Frame samples':motion.sample_count,'Feature trajectories':motion.tracks.length,
          'Horizontal direction':decimal(motion.direction[0],4),'Vertical direction':decimal(motion.direction[1],4),
          'Reliable affine estimates':motion.reliable_affine_samples}) +
          (motion.temporal ? jsonView('Temporal pattern estimates',motion.temporal) : '') +
          (motion.motion_evidence ? jsonView('Camera and local motion evidence',motion.motion_evidence) : '') +
          jsonView('Sample observations',motion.samples) + jsonView('Analysis limits',obs.unsupported))}
        ${obs.transcript.length ? panel('Narration overlap',obs.transcript.map((line) =>
          `<p><span class="mono muted">${clock(line.start)}</span> ${escape(line.text)}</p>`).join('') +
          (obs.speech_visual_timing?.length ? jsonView('Offset to closest luminance change',obs.speech_visual_timing) : '')) : ''}
      </div>
    </div>`;
}

export async function styles() {
  const profiles = await api('/styles');
  return heading('Style profiles','Save measured palettes and combine compatible color treatments for new animations.') + `
    <div class="stack">
      ${profiles.length ? `<div class="cards">${profiles.map((profile) => `<article class="tile">
        <div class="tilehead"><h3>${escape(profile.name)}</h3></div>${swatches(profile.data.palette || [])}
        <p class="footline">${escape(profile.data.status || 'Stored profile')}</p>
        ${profile.data.median_seconds ? checkList({'Median scene':`${profile.data.median_seconds}s`,'Cuts per minute':profile.data.cuts_per_minute}) : ''}
        ${profile.data.notes ? `<p class="muted small">${escape(profile.data.notes)}</p>` : ''}
        ${jsonView('Provenance',profile.data.origin)}</article>`).join('')}</div>` :
        panel('Local styles',empty('palette','No saved profiles','Analyze a reference or create a palette below.'))}
      ${panel('Create or combine a profile',`<form data-form="style">
        <div class="fields">${input('Profile name','name','required maxlength="100"')}
          ${input('Hex colors','palette','placeholder="#d3fa8d, #c2b3f7"')}</div>
        ${profiles.length ? select('Source profiles','sources',profiles.map((profile) => [profile.id,profile.name]),null,'multiple') : ''}
        ${input('Design notes','notes','maxlength="500" placeholder="When to apply this palette"')}
        <div class="actions"><button class="button primary">${icon('plus')} Save style profile</button></div>
      </form>`)}
    </div>`;
}
