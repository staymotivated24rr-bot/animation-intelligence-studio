import {
  action, api, checkList, clock, date, decimal, empty, escape, heading, icon,
  input, jobRow, jsonView, link, opts, panel, select, status, tags, url, video,
} from './ui.js';

export const ratings = [
  ['clarity','Educational clarity',25], ['visual','Visual quality',20], ['smoothness','Animation smoothness',20],
  ['movement','Character and object movement',10], ['transitions','Transitions',10],
  ['narration','Narration synchronization',10], ['consistency','Visual consistency',5],
];

export async function training() {
  const [candidates, jobs, scenes, datasets] = await Promise.all([
    api('/candidates'),api('/jobs'),api('/scenes'),api('/datasets'),
  ]);
  const candidatesHTML = candidates.map((candidate) => {
    const result = candidate.result;
    const evidence = candidate.evidence;
    const job = jobs.find((item) => item.target === candidate.id);
    return `<article class="panel"><div class="tilehead"><div><h2>${escape(candidate.spec.schema===2 ? candidate.spec.description : 'Subject focus')}</h2><p class="muted small">${escape(candidate.family.replaceAll('_',' '))} · ${escape(evidence.assessment || 'Technique proposal')}${evidence.approved_version ? ` · v${evidence.approved_version}` : ''}</p></div>
      ${status(candidate.status,candidate.status === 'tested' ? 'Ready for review' : candidate.status)}</div>
      <div class="stack">
        <p>${escape(candidate.spec.description || 'Parameterized motion adjustment')}</p>
        ${result?.video ? `<div class="split even">${video(result.baseline,'Studio-authored baseline')}${video(result.video,'Candidate demonstration')}</div>` :
          job ? jobRow(job) : ''}
        ${result?.checks ? `<div>${checkList(result.checks)}${jsonView('Render measurements',result.render || result.candidate_render)}</div>` : ''}
        <div class="actions">
          ${evidence.scene ? link(`#scenes/${evidence.scene}`,'Inspect reference scene','frames') : ''}
          ${evidence.generation ? link(`#generator/${evidence.generation}`,'Open rated video','play') : ''}
          ${candidate.status === 'tested' ? action('approve','Approve and version',candidate.id,'primary','check') : ''}
          ${['tested','failed','proposed'].includes(candidate.status) ? action('reject','Reject',candidate.id,'ghost') : ''}
        </div>
        ${jsonView('Specification and provenance',{spec:candidate.spec,evidence})}
      </div></article>`;
  }).join('');
  return heading('Training centre','Review motion-derived candidates, verify their demonstrations, and promote checked components.',
    link('#history','Version history','history')) + `
    <div class="stack">
      ${panel('A. Reference learning',`<p>Uploaded footage is analysed locally. The generator automatically uses measured motion and composition when analysis is complete.</p><div class="actions">${link('#upload','Upload reference videos','upload')}${link('#library','Open reference library','library')}</div>`)}
      <h2>B. Animation capability learning</h2>
      ${candidatesHTML || panel('Technique candidates',empty('training','No candidates to review',
        'Process uploaded footage or extract cinematic techniques from an indexed reference.',link('#upload','Upload video','upload')))}
      ${panel('C. Neural fine-tuning and dataset preparation',`<form data-form="dataset">
        <p class="alert">Local video-model training is unverified on this 8 GB GPU. The Studio can prepare rights-approved datasets for an external trainer.</p>
        <p class="muted small">Export captioned clips for an external training workflow. Training and validation clips are grouped by original reference.</p>
        ${scenes.length ? select('Select up to 30 scenes','scenes',scenes.map((scene) =>
          [scene.id,`${scene.name} · Scene ${scene.idx+1} · ${clock(scene.start)}`]),null,'multiple required') : ''}
        ${scenes.length ? '<label class="small"><input type="checkbox" name="training_rights" required> I have permission to use all selected footage for model training</label>' : ''}
        ${scenes.length ? `<div class="actions"><button class="button">${icon('download')} Prepare dataset ZIP</button></div>` : ''}
      </form><div class="rows">${datasets.map((dataset) => `<div class="row"><div class="grow"><strong>Captioned dataset</strong>
        <small>${escape(date(dataset.created))}</small></div>${status(dataset.status)}
        ${dataset.status === 'done' ? link(url(`datasets/${dataset.target}/dataset.zip`),'Download','download') :
          `<small>${Math.round(dataset.progress*100)}%</small>`}</div>`).join('')}</div>`)}
    </div>`;
}

export async function primitives(character = false) {
  const [items, jobs] = await Promise.all([api('/primitives'),api('/jobs')]);
  const grid = items.filter((item) => !character || item.category === 'Character').map((item) => {
    const job = jobs.find((entry) => entry.target === item.id && entry.kind === 'demo');
    const preferMode = job?.payload?.mode;
    const preview = item.modes[preferMode] || item.preview;
    return `<article class="tile stack"><div class="tilehead"><div><h3>${escape(item.title)}</h3><span class="small muted">${escape(item.category)}</span></div>
      <span class="tag mono">v${escape(item.version.slice(0,8))}</span></div>
      ${preview ? video(preview,preferMode || 'Primitive demonstration') : ''}
      <p class="small muted">${escape(item.limits)}</p>
      <form data-form="primitive" data-key="${escape(item.id)}">
        ${item.parameters.mode ? select('Motion','mode',item.parameters.mode,preferMode) : ''}
        <div class="actions"><button class="button">${icon('play')} Render demo</button></div>
      </form>
      ${job && job.status !== 'done' ? jobRow(job) : ''}
      <div>${jsonView('Parameters and example',{parameters:item.parameters, example:item.example})}
      ${jsonView('Version, tests and provenance',{version:item.version,renderers:item.renderers,tests:item.tests,provenance:item.provenance})}</div>
    </article>`;
  }).join('');
  return heading(character ? 'Character & rig library' : 'Animation primitives',
    character ? 'Preview the original side-view rig, its limb articulation, and planted foot contact.' :
      'Inspect composable animation components, render demonstrations, and review parameters and provenance.') +
    `<div class="cards ${character ? 'two' : ''}">${grid}</div>`;
}

export async function generator(key) {
  if (key) return generation(key);
  const [runs, profiles, settings, refs] = await Promise.all([api('/generations'),api('/styles'),api('/settings'),api('/references')]);
  const readyManim = settings.renderers.find((renderer) => renderer.renderer === 'manim')?.available;
  return heading('Video generator','Create a lesson storyboard, inspect the eight-second preview, and export the finished animation.') + `
    <div class="split">
      <section class="panel"><h2>New animation</h2>
        <form data-form="generate">
          ${input('Topic','topic','maxlength="180" placeholder="Backtracking search"')}
          <label class="field">Lesson script<textarea name="script" maxlength="12000" placeholder="Optional. Supply your own teaching beats, one per paragraph."></textarea></label>
          <label class="field">Script file<input type="file" name="script_file" accept=".txt,.md,text/plain"></label>
          <label class="field">PDF source<input type="file" name="document" accept=".pdf"></label>
          <details><summary>Provide storyboard JSON</summary><label class="field">Scene array or exported storyboard<textarea name="storyboard" spellcheck="false"
             placeholder='[{"title":"Follow the path","narration":"Visit each node.","diagram":{"kind":"card","text":"Visit each node"}}]'></textarea></label></details>
          <div class="fields three">
            ${input('Duration in seconds','duration','type="number" min="8" max="180" required',24)}
            ${select('Learning level','level',['beginner','intermediate','advanced'],'beginner')}
            ${select('Teaching mode','mode',['first principles','worked example','revision'],'first principles')}
            ${select('Aspect ratio','aspect',[['16:9','16:9 · Landscape'],['9:16','9:16 · Portrait'],['1:1','1:1 · Square']],'16:9')}
            ${select('Output quality','quality',[[480,'480p'],[720,'720p'],[1080,'1080p']],720)}
            ${select('Frame rate','fps',[[24,'24 fps'],[30,'30 fps'],[60,'60 fps']],30)}
            ${select('Renderer','renderer',[['auto','Auto · Manim preferred'],['native','Local vector renderer'],
              ...(readyManim ? [['manim','Manim'],['mixed','Manim + local vector']] : [])],'auto')}
          </div>
          <div class="fields">
            ${input('Narration language','language','required pattern="[a-z]{2,3}(-[A-Za-z]{2,8}){0,2}"', 'en-US')}
            ${profiles.length ? select('Style profiles','styles',profiles.map((profile) => [profile.id,profile.name]),null,'multiple') : ''}
          </div>
          ${select('Reference conditioning','reference_mode',[['learned','Automatically use analysed videos'],['approved','Use approved techniques'],['selected','Use approved techniques from selected videos'],['none','No reference conditioning']],'learned')}
          ${refs.some(ref=>ref.status==='done') ? select('Reference videos','references',refs.filter(ref=>ref.status==='done').map(ref=>[ref.id,ref.name]),null,'multiple') : ''}
          <div class="fields three">
            ${input('Visual strength','visual_strength','type="number" min="0" max="1" step=".05"',.7)}
            ${input('Motion strength','motion_strength','type="number" min="0" max="1" step=".05"',.7)}
            ${input('Storytelling strength','story_strength','type="number" min="0" max="1" step=".05"',.7)}
          </div>
          <details><summary>Planning and narration</summary>
          <div class="fields">
            ${select('Storyboard planner','planner',[['local','Local semantic rules'],['local_model','Installed local Ollama model'],
              ['gemini','Gemini · approval required']],'local')}
            ${input('Composition seed','seed','type="number" min="0" max="2147483647"',0)}
            ${input('Narration speed','narration_speed','type="number" min=".65" max="1.3" step=".05"',1)}
            ${input('Correction attempts per scene','review_iterations','type="number" min="0" max="2" step="1"',1)}
            <label class="field">Use recorded narration<input type="file" name="recording" accept=".wav,.mp3,.m4a,.ogg"></label>
          </div>
          ${input('Optional uploaded-audio scene boundaries in seconds','boundaries','placeholder="0, 6.2, 13.0, 19.4"')}
          </details>
          <details><summary>Reference motion controls</summary>
          <div class="fields three">
            ${input('Character strength','character_strength','type="number" min="0" max="1" step=".05" placeholder="Use motion strength"')}
            ${input('Camera strength','camera_strength','type="number" min="0" max="1" step=".05" placeholder="Use motion strength"')}
            ${input('Transition strength','transition_strength','type="number" min="0" max="1" step=".05" placeholder="Use storytelling strength"')}
          </div></details>
          <label class="small"><input name="narration" type="checkbox" checked> Generate local narration when an installed voice is available</label>
          <div class="actions"><button class="button primary" name="production_action" value="render">${icon('play')} Generate video</button>
          <button class="button" name="production_action" value="draft">Create storyboard</button></div>
        </form>
      </section>
      ${panel('Render history', runs.length ? `<div class="rows">${runs.map((run) =>
        `<a class="row" href="#generator/${escape(run.id)}"><span class="iconbox">${icon('play')}</span>
          <span class="grow"><strong>${escape(run.title)}</strong><small>Knowledge v${run.version} · ${escape(date(run.created))}</small></span>
          ${status(run.video ? 'done' : 'queued',run.video ? 'Rendered' : run.preview ? 'Preview' : 'Storyboard')}${icon('chevron')}</a>`).join('')}</div>` :
        empty('play','No animations yet','Start with Backtracking search or one of your own lessons.'))}
    </div>`;
}

function scoreForm(run) {
  return `<form data-form="rate" data-key="${escape(run.id)}">
    <div class="fields">${ratings.map(([key,label,weight]) =>
      input(`${label} · ${weight}%`,key,'type="number" min="0" max="10" step=".5" required')).join('')}</div>
    ${input('Feedback timestamp','seconds','placeholder="Optional · 00:14 or 14.0 seconds"')}
    <label class="field">Notes<textarea name="note" maxlength="1800" placeholder="For example, the focus marker moves too abruptly at 3.5 seconds."></textarea></label>
    <div class="actions"><button class="button primary">Save review</button></div>
  </form>`;
}

async function generation(key) {
  const run = await api(`/generations/${key}`);
  if (run.pending) {
    return heading('Gemini storyboard','Track the approved script-planning request.') +
      panel('Planning job',run.jobs.map(job=>jobRow(job)).join('') + link('#generator','Back to generator','chevron','ghost'));
  }
  const plan = run.storyboard;
  const stage = run.video ? run.evaluation : run.preview_evaluation;
  const prefix = `renders/${key}/render/`;
  return heading(run.title,`${decimal(plan.duration,1)} seconds · ${plan.aspect} · ${plan.quality}p · ${plan.fps} fps · Knowledge v${run.version}`,
    link(run.benchmark ? '#benchmarks' : '#generator',run.benchmark ? 'Benchmark centre' : 'New animation','chevron','ghost')) + `
    <div class="split">
      <div class="stack">
        ${run.video ? video(run.video,'Full animation') : run.preview ? video(run.preview,'Eight-second preview') :
          panel('Preview',empty('play','Storyboard ready','Inspect individual scenes or render the sequence preview.',
            action('preview','Render sequence preview',key,'primary','play')))}
        ${!run.video && !run.jobs.some(job=>job.kind==='render' && ['queued','running'].includes(job.status)) ? `<div class="actions">${action('render','Render full animation',key,'primary','play')}</div>` : ''}
        ${run.video ? `<div class="actions">${link(url(run.video),'MP4','download','primary')}
          ${link(url(prefix+'subtitles.srt'),'Subtitles','download')}${link(url(prefix+'storyboard.json'),'Storyboard JSON','download')}
          ${link(url(prefix+'source.zip'),'Reusable source','download')}</div>` : ''}
        ${run.jobs.length ? panel('Render jobs',run.jobs.map((job) => jobRow(job)).join('')) : ''}
        ${stage ? panel('Render checks',`<div class="stack">${stage.fallback ? `<p class="alert info">${escape(stage.fallback)}</p>` : ''}
          ${checkList(stage.checks)}<p class="muted small">${escape(stage.narration)}</p>
          ${stage.low_motion_spans_seconds?.length ? `<p class="muted small">Low motion at ${stage.low_motion_spans_seconds.slice(0,5).map(([a,b])=>`${clock(a)}–${clock(b)}`).join(', ')}</p>` : ''}
          ${stage.semantic ? jsonView('Semantic evaluation',stage.semantic) : ''}
          ${(stage.scene_reviews || []).filter(review=>review.baseline.flags.length).map(review=>
            jsonView(`Scene ${review.baseline.scene} review · ${review.selected}`,review)).join('')}
          ${jsonView('Frame measurements', stage)}</div>`) : ''}
        ${run.video ? panel('Rate this animation',scoreForm(run)) : ''}
        ${run.ratings.length ? panel('Saved feedback',run.ratings.map((rating) => `
          <div class="row"><div class="grow"><strong>${decimal(rating.score,1)} / 10</strong><small>${escape(rating.note || 'Weighted rating')}</small></div>
          ${rating.seconds !== null ? `<span class="tag mono">${decimal(rating.seconds,2)}s</span>` : ''}</div>`).join('')) : ''}
      </div>
      <div class="stack">
        ${plan.source === 'Topic planning scaffold' ? `<p class="alert">Topic scaffold. Add lesson text for concept-specific teaching content.</p>` : ''}
        ${panel('Storyboard',`<p class="footline">${escape(plan.source)}${plan.learned_candidate ? ' · Approved motion candidate applied' : ''}</p>
          ${plan.conditioning?.mode === 'learned' && plan.conditioning.reference_ids.length ? `<div class="actions">${plan.conditioning.reference_ids.map((id,index)=>link(`#library/${escape(id)}`,`Reference ${index+1}`,'library','ghost')).join('')}</div>` : ''}
          <div class="rows">${plan.scenes.map((scene) => `<div class="row">
            <span class="tag mono">${clock(scene.start)}</span><div class="grow"><strong>${escape(scene.title)}</strong><small>${escape(scene.narration)}</small>
            <small class="mono">${escape(scene.graph ? 'Cinematic' : scene.diagram.kind)} · ${decimal(scene.duration,1)}s · ${escape(scene.transition)}</small>
            ${scene.techniques?.length ? `<small>${scene.techniques.map(item=>escape(item.control)).join(' · ')}</small>` : ''}
            <div class="actions">${action('scene-preview','Preview scene',key+':'+scene.ordinal,'ghost','play')}
              ${scene.graph ? action('scene-regenerate','Regenerate',key+':'+scene.ordinal,'ghost') : ''}</div>
            ${run.scene_previews?.[scene.ordinal] ? video(run.scene_previews[scene.ordinal], 'Scene preview') : ''}
            <details><summary>Edit scene</summary><form data-form="scene-edit" data-key="${escape(key)}:${scene.ordinal}">
              ${input('Scene title','title','required maxlength="100"',scene.title)}
              ${scene.graph ? `<label class="field">Scene graph JSON<textarea name="graph" spellcheck="false">${escape(JSON.stringify(scene.graph,null,2))}</textarea></label>` : ''}
              <button class="button">Save revision</button>
            </form></details>
            ${scene.techniques?.length ? jsonView('Applied technique evidence',scene.techniques) : ''}
            ${scene.planning_evidence ? jsonView('Narration evidence',scene.planning_evidence) : ''}
            </div></div>`).join('')}</div>
          ${jsonView('Motion, camera and timing data',plan.scenes)}`)}
        ${plan.retrieval.length ? panel('Reference matches',plan.retrieval.map((match) => `
          <a class="row" href="#scenes/${escape(match.id)}"><img class="thumb" src="${url(match.image)}" alt="">
            <div class="grow"><strong>Scene ${match.idx+1}</strong><small>${decimal(match.score)} similarity · ${clock(match.start)}</small></div>${icon('chevron')}</a>`).join('')) : ''}
      </div>
    </div>`;
}

export async function benchmarks(_key, params) {
  const [catalog, versions] = await Promise.all([api('/benchmarks'),api('/versions')]);
  const selected = params.get('concept') || 'backtracking';
  const detail = catalog.find((item) => item.id === selected) || catalog[0];
  const ready = detail.runs.filter((run) => run.video);
  const first = ready.find((run) => run.id === params.get('a')) || ready[1] || ready[0];
  const second = ready.find((run) => run.id === params.get('b')) || ready[0];
  return heading('Benchmark centre','Compare reproducible lesson renders across knowledge versions using the same scope, duration, and renderer.') + `
    <div class="stack">
      <div class="cards">${catalog.map((item) => `<article class="tile">
        <div class="tilehead"><h3>${escape(item.title)}</h3>${tags([item.subject])}</div>
        <p class="small muted">${item.duration}s · ${item.runs.filter((run) => run.video).length} completed runs</p>
        <div class="actions">${link(`#benchmarks?concept=${item.id}`,item.id === detail.id ? 'Selected' : 'Open benchmark','chevron',item.id === detail.id ? 'primary' : 'ghost')}</div>
      </article>`).join('')}</div>
      ${panel(detail.title,`<form data-form="benchmark" data-key="${detail.id}">
        <div class="fields">${select('Knowledge version','version',versions.map((item) => [item.id,`v${item.id} · ${item.note}`]),versions[0]?.id)}</div>
        <div class="actions"><button class="button primary">${icon('play')} Create benchmark preview</button></div>
      </form><div class="rows">${detail.runs.map((run) => `<a class="row" href="#generator/${escape(run.id)}">
        <span class="grow"><strong>Knowledge v${run.version}</strong><small>${escape(date(run.created))}</small></span>
        ${status(run.video ? 'done' : 'queued',run.video ? 'Rendered' : 'Preview workflow')}${icon('chevron')}</a>`).join('')}</div>`)}
      ${panel('Side-by-side comparison',ready.length >= 2 ? `<div class="stack">
        <form data-form="compare" data-key="${detail.id}">
          <div class="fields">${select('Left run','a',ready.map((run) => [run.id,`v${run.version} · ${run.id.slice(0,6)}`]),first.id)}
            ${select('Right run','b',ready.map((run) => [run.id,`v${run.version} · ${run.id.slice(0,6)}`]),second.id)}</div>
          <div class="actions"><button class="button">Compare selected runs</button>
            ${action('play-comparison','Play both','','ghost','play')}${action('pause-comparison','Pause both','','ghost')}</div>
        </form>
        <div class="split even">${[first,second].map((run) =>
          `<div>${video(run.video,`Knowledge v${run.version}`,'data-benchmark-video')}
          ${checkList({'Semantic checks':run.evaluation?.semantic?.status,'Decoded frames':run.evaluation?.frames_decoded,
            'Near-uniform frames':run.evaluation?.blank_frames,'Motion continuity p95':run.evaluation?.continuity_p95_luma_change})}
          ${jsonView('Evaluation',run.evaluation)}</div>`).join('')}</div>
      </div>` : empty('benchmark','Two renders are needed','Render the same benchmark against a previous version and the current version.'))}
    </div>`;
}

export async function history() {
  const [versions, jobs] = await Promise.all([api('/versions'),api('/jobs')]);
  return heading('Training history','Trace approved knowledge versions, roll back the active library, and inspect job history.') + `
    <div class="split">
      ${panel('Knowledge versions',versions.map((version,i) => `<div class="row">
        <span class="iconbox">${icon('history')}</span><div class="grow"><strong>v${version.id} · ${escape(version.note)}</strong>
        <small>${escape(date(version.created))}${version.parent ? ` · Parent v${version.parent}` : ''}</small></div>
        ${i === 0 ? status('done','Active') : action('restore-version','Restore',version.id,'ghost')}</div>`).join(''))}
      ${panel('Worker activity',jobs.length ? jobs.map((job) => jobRow(job)).join('') : '<p class="muted">No jobs yet.</p>')}
    </div>`;
}

export async function settings() {
  const data = await api('/settings');
  const hardware = data.hardware;
  const memory = hardware?.ram;
  return heading('Settings','Inspect local tools, verify renderers, and manage provider and backup configuration.') + `
    <div class="split">
      <div class="stack">
        ${panel('Economy Mode',`<p class="alert info">Active. Reference analysis and rendering stay on this machine by default.</p>
          ${checkList({'Gemini':data.gemini ? 'Configured · approval required' : 'Not configured',
            'Local Whisper':data.whisper ? 'Model directory configured' : 'Model directory unset',
            'Cartesia': 'Adapter unavailable', 'Model weight training':'External adapter interface only'})}`)}
        ${panel('Providers',`<p class="small muted">Set credentials before starting the Studio. Review and approve each Gemini request from the reference page or generator.</p>
          <div class="fact"><small>Gemini configuration</small><code>GEMINI_API_KEY</code>
          <a class="link small" target="_blank" rel="noopener" href="${escape(data.gemini_price)}">Gemini API pricing</a></div>
          <div class="fact"><small>Faster-whisper model directory</small><code>STUDIO_WHISPER_MODEL</code></div>
          <div class="fact"><small>Manim environment interpreter</small><code>STUDIO_MANIM_PYTHON</code></div>`)}
        ${panel('Local data',`<p class="muted small">Export the knowledge database and original media as a single ZIP when the processing queue is idle.</p>
          <div class="actions">${action('backup','Export complete backup','','primary','download')}${link('#upload','Import ZIP','upload')}</div>
          ${data.archive_scan.length ? jsonView('Startup import scan',data.archive_scan) : ''}`)}
      </div>
      <div class="stack">
        ${panel('Renderer verification',data.renderers.map((renderer) => `<div class="fact">
          <div class="tilehead"><strong>${renderer.renderer === 'manim' ? 'Manim · Preferred' : 'Local vector renderer'}</strong>
          ${status(renderer.available ? 'available' : 'failed',renderer.available ? 'Verified' : 'Unavailable')}</div>
          ${renderer.error ? `<p class="small muted">${escape(renderer.error)}</p>` : ''}
          <div class="actions">${action('verify', 'Run demonstration',renderer.renderer,'ghost','play')}
            ${renderer.demo ? link(url(renderer.demo),'View verification clip','play') : ''}</div>
        </div>`).join('') + `<p class="footline">Additional adapters pending: ${escape(data.optional_renderers.join(', '))}.</p>`)}
        ${panel('Hardware and processing',`<p>${escape(data.gpu.map((device) => `${device.name} · ${device.memory_mib} MiB VRAM · compute ${device.compute_capability}`).join(', ') || 'No NVIDIA device reported.')}</p>
          ${hardware ? checkList({'CUDA driver check':hardware.cuda_driver.initialized ? `Initialized · ${hardware.cuda_driver.version}` : hardware.cuda_driver.error,
          'System RAM':memory.total_mib ? `${decimal(memory.available_mib/1024,1)} GiB available / ${decimal(memory.total_mib/1024,1)} GiB` : 'Unavailable',
          'Free workspace disk':`${decimal(hardware.disk_free_mib/1024,1)} GiB`,
          'CPU threads per stage':hardware.cpu_threads_per_stage,
          'Reference analysis':`${hardware.scene_batch_size} windows per batch · up to ${hardware.motion_window_seconds}s each`}) : ''}
          <div class="fact"><small>Audited analysis adapter</small><a href="https://github.com/AndrewPopesku/video-reverse-engineering" class="link" target="_blank" rel="noopener">video-reverse-engineering</a>
          <p class="small mono">${escape(data.upstream.commit)}</p></div>`)}
      </div>
    </div>`;
}
