(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const t = (key) => window.translations?.[document.documentElement.lang==='ar'?'ar':'en']?.[key] || key;
  const date = value => value ? new Date(value).toLocaleString() : '—';
  const pct = value => `${(Number(value || 0) * 100).toFixed(1)}%`;
  const status = (message, type='') => { const el=$('pageStatus'); if(!el)return; el.hidden=!message; el.className=`page-status ${type}`.trim(); el.textContent=message||''; };
  // Shared loading state: disable the active control, mark it aria-busy, and show a neutral status.
  const withBusy = async (button, message, action, clearOnDone=false) => {
    if(button){button.disabled=true;button.setAttribute?.('aria-busy','true');}
    if(message)status(message,'loading');
    try{const result=await action();if(clearOnDone && $('pageStatus')?.textContent===message)status('');return result;}
    finally{if(button){button.disabled=false;button.removeAttribute?.('aria-busy');}}
  };
  const submitButton = event => event?.currentTarget?.querySelector?.('button[type=submit]') || null;
  const invalidDateRange = (start, end) => !!(start && end && start > end);
  const emotionLabel = emotion => { const key=String(emotion||'').toLowerCase(); const translated=t(key); return translated===key?emotion:translated; };
  const rows = (id, html, empty='No records found.') => { const el=$(id); if(el)el.innerHTML=html || `<tr><td class="table-empty" colspan="12">${empty}</td></tr>`; };
  const cacheUser = (user) => { try{sessionStorage.setItem('emotionSenseUser',JSON.stringify(user))}catch(_){} };
  // Keep the backend aligned with local topbar/toggle choices so a later navigation
  // or login on another device inherits the same theme and language.
  const queuePrefsSave = (prefs) => { EmotionSenseAPI.saveSettings(prefs).catch(()=>{}); };
  document.addEventListener(window.EmotionSensePrefs?.CHANGE_EVENT || 'emotionSense:prefs', e => {
    if (e.detail?.source !== 'local') return;
    try { if (!sessionStorage.getItem('emotionSenseAccessToken')) return; } catch (_) { return; }
    queuePrefsSave({ language: e.detail.language, theme: e.detail.theme });
  });
  let avatarObjectUrl=null, avatarRequestId=0;
  const applyAvatar = (user) => {
    const initial=((user.name||'U').trim().charAt(0).toUpperCase())||'U';
    const seq=++avatarRequestId;
    const showInitial=()=>{
      if(seq!==avatarRequestId)return;
      document.querySelectorAll('[data-avatar]').forEach(el=>{el.classList.remove('has-photo');el.textContent=initial;});
    };
    const render=(src)=>{
      if(avatarObjectUrl && avatarObjectUrl!==src){URL.revokeObjectURL(avatarObjectUrl);avatarObjectUrl=null;}
      document.querySelectorAll('[data-avatar]').forEach(el=>{
        el.classList.toggle('has-photo',!!src);
        el.textContent='';
        if(!src){el.textContent=initial;return;}
        const img=document.createElement('img');
        img.className='avatar-image';img.alt=(user.name||'Profile')+' avatar';
        img.addEventListener('error',showInitial,{once:true});
        img.src=src;
        el.appendChild(img);
      });
    };
    render(null);
    const raw=user.avatar_url||(user.has_avatar?'/api/v1/profile/avatar':null);
    if(!raw)return;
    if(raw.startsWith('data:')){render(raw);return;}
    const path=/^https?:\/\//i.test(raw)?raw.replace(/^https?:\/\/[^/]+/i,''):(raw.startsWith('/')?raw:`/${raw.replace(/^\.?\//,'')}`);
    const bust=url=>`${url}${url.includes('?')?'&':'?'}v=${Date.now()}`;
    if(!path.startsWith('/api/v1/')){render(bust(path));return;}
    // The avatar API requires a Bearer token, so a plain <img src> receives 401.
    // Fetch it with auth (request() prepends /api/v1) and render a cache-busted object URL.
    EmotionSenseAPI.request(bust(path.slice(7))).then(blob=>{
      if(seq!==avatarRequestId || typeof URL.createObjectURL!=='function')return;
      avatarObjectUrl=URL.createObjectURL(blob);
      render(avatarObjectUrl);
    }).catch(()=>{});
  };
  const loadUser = async () => {
    const user=await EmotionSenseAPI.me();
    // Authoritative role from /auth/me drives both navigation visibility and page access.
    if(!window.EmotionSenseAPI.applyRole(user.role)){location.replace('dashboard.html');return null;}
    cacheUser(user);
    const prefsStore = window.EmotionSensePrefs;
    const local = prefsStore?.stored();
    // Apply the scoped local choice (matching the pre-paint head bootstrap) before
    // any async call; never let stale server defaults overwrite it on navigation.
    prefsStore?.apply(prefsStore.read(), { persist: false, silent: true, source: 'init' });
    try {
      const serverPrefs = await EmotionSenseAPI.settings();
      if (local?.theme && local?.language) {
        if (serverPrefs.language !== local.language || serverPrefs.theme !== local.theme) {
          EmotionSenseAPI.saveSettings(local).catch(()=>{});
        }
      } else {
        prefsStore?.syncFromServer(serverPrefs);
      }
    } catch(_){}
    document.querySelectorAll('[data-user-name]').forEach(x=>x.textContent=user.name);
    document.querySelectorAll('[data-user-email]').forEach(x=>x.textContent=user.email);
    document.querySelectorAll('[data-user-role]').forEach(x=>x.textContent=user.role==='admin'?'Administrator':'Analyst');
    applyAvatar(user);
    return user;
  };
  const initHistory = async () => {
    let page=1, pages=1;
    const fetchRows=async()=>{
      const q=new URLSearchParams({page,limit:20});
      if($('historyEmotion')?.value)q.set('emotion',$('historyEmotion').value);if($('historySort')?.value)q.set('sort',$('historySort').value);
      if($('historySearch')?.value.trim())q.set('q',$('historySearch').value.trim());
      const result=await EmotionSenseAPI.request(`/history?${q}`); pages=Math.max(1,result.pages||1);
      rows('historyRows',(result.items||[]).map(x=>`<tr><td class="history-text" title="${esc(x.text)}">${esc(x.text.length>110?x.text.slice(0,110)+'…':x.text)}</td><td><span class="emotion-chip ${esc(x.emotion.toLowerCase())}">${esc(x.emotion)}</span></td><td>${pct(x.confidence)}</td><td>${esc(x.language||'—')}</td><td>${date(x.created_at)}</td><td><details class="history-details"><summary>View</summary><p>${esc(x.text)}</p><div>${Object.entries(x.probabilities||{}).map(([emotion,value])=>`<span>${esc(emotion)}: ${pct(value)}</span>`).join(' · ')}</div></details></td></tr>`).join(''));
      if($('historyCount'))$('historyCount').textContent=`${result.total} records · Page ${page} of ${pages}`;
      if($('historyPrev'))$('historyPrev').disabled=page<=1;if($('historyNext'))$('historyNext').disabled=page>=pages;
      if(!(result.items||[]).length)status(document.documentElement.lang==='ar'?t('noAnalyses'):'No analyses match these filters.','empty');
    };
    const load=control=>withBusy(control,'Loading history…',fetchRows,true).catch(e=>status(e.message,'error'));
    $('historyRefresh')?.addEventListener('click',()=>{page=1;load($('historyRefresh'))});
    $('historyEmotion')?.addEventListener('change',()=>{page=1;load($('historyEmotion'))});$('historySort')?.addEventListener('change',()=>{page=1;load($('historySort'))});
    let debounce; $('historySearch')?.addEventListener('input',()=>{clearTimeout(debounce);debounce=setTimeout(()=>{page=1;load(null)},300)});
    $('historyPrev')?.addEventListener('click',()=>{if(page>1){page--;load($('historyPrev'))}});
    $('historyNext')?.addEventListener('click',()=>{if(page<pages){page++;load($('historyNext'))}});
    await fetchRows();
  };
  const initUsers = async()=>{
    let all=[];
    const editSection=$('editUserSection'); const editForm=$('editUserForm');
    const openEdit=(u)=>{if(!editSection||!editForm)return;editForm.user_id.value=u.id;editForm.name.value=u.name||'';editForm.username.value=u.username||'';editForm.phone_number.value=u.phone_number||'';editForm.role.value=u.role||'analyst';editForm.is_active.value=String(!!u.is_active);editSection.hidden=false;editSection.scrollIntoView({behavior:'smooth',block:'nearest'});};
    const closeEdit=()=>{if(editSection)editSection.hidden=true;editForm?.reset();};
    const render=()=>{const q=($('userSearch')?.value||'').toLowerCase().trim();const role=$('userRoleFilter')?.value||'';const state=$('userStatusFilter')?.value||'';
      const list=all.filter(u=>(!role||u.role===role)&&(!state||(state==='active'?u.is_active:!u.is_active))&&(`${u.name} ${u.email} ${u.username||''}`.toLowerCase().includes(q)));
      rows('usersRows',list.map(u=>`<tr><td><strong>${esc(u.name)}</strong>${u.phone_number?`<div class="table-subtle">${esc(u.phone_number)}</div>`:''}</td><td>${esc(u.email)}</td><td>${esc(u.username||'—')}</td><td><span class="status-pill">${u.role==='admin'?'Administrator':'Analyst'}</span></td><td><span class="status-pill ${u.is_active?'status-success':'status-muted'}">${u.is_active?'Active':'Disabled'}</span></td><td><div class="table-actions"><button class="button button-secondary" data-edit-user="${u.id}">Edit</button><button class="button ${u.is_active?'button-danger':'button-secondary'}" data-toggle-user="${u.id}" data-active="${u.is_active}">${u.is_active?'Deactivate':'Activate'}</button><button class="button button-danger" data-delete-user="${u.id}">Delete</button></div></td></tr>`).join(''),'No users found.');
    };
    const fetch=async()=>{all=await EmotionSenseAPI.request('/admin/users');render()};
    $('usersRefresh')?.addEventListener('click',()=>withBusy($('usersRefresh'),'Loading users…',fetch,true).catch(e=>status(e.message,'error')));$('userSearch')?.addEventListener('input',render);$('userRoleFilter')?.addEventListener('change',render);$('userStatusFilter')?.addEventListener('change',render);
    $('cancelEditUser')?.addEventListener('click',closeEdit);
    $('usersRows')?.addEventListener('click',async e=>{const edit=e.target.closest('[data-edit-user]');if(edit){const u=all.find(x=>String(x.id)===edit.dataset.editUser);if(u)openEdit(u);return;}
      const del=e.target.closest('[data-delete-user]');if(del){if(!confirm('Permanently delete this account and its saved analyses?'))return;try{await withBusy(del,'Deleting user…',()=>EmotionSenseAPI.request(`/admin/users/${del.dataset.deleteUser}`,{method:'DELETE'}));status('User account deleted.','success');await fetch()}catch(err){status(err.message,'error')}return}
      const b=e.target.closest('[data-toggle-user]');if(!b)return;try{await withBusy(b,'Updating account…',()=>EmotionSenseAPI.request(`/admin/users/${b.dataset.toggleUser}`,{method:'PATCH',body:JSON.stringify({is_active:b.dataset.active!=='true'})}));status('Account status updated.','success');await fetch()}catch(err){status(err.message,'error')}});
    editForm?.addEventListener('submit',async e=>{e.preventDefault();const payload={name:editForm.name.value.trim(),username:editForm.username.value.trim()||null,phone_number:editForm.phone_number.value.trim()||null,role:editForm.role.value,is_active:editForm.is_active.value==='true'};try{await withBusy(submitButton(e),'Saving user…',()=>EmotionSenseAPI.request(`/admin/users/${editForm.user_id.value}`,{method:'PATCH',body:JSON.stringify(payload)}));closeEdit();status('User updated.','success');await fetch()}catch(err){status(err.message,'error')}});
    $('createUserForm')?.addEventListener('submit',async e=>{e.preventDefault();const form=e.currentTarget;const payload=Object.fromEntries(new FormData(form).entries());if(!payload.username)delete payload.username;if(!payload.phone_number)delete payload.phone_number;try{await withBusy(submitButton(e),'Creating user…',()=>EmotionSenseAPI.request('/admin/users',{method:'POST',body:JSON.stringify(payload)}));form.reset();status('User account created.','success');await fetch()}catch(err){status(err.message,'error')}});
    await fetch();
  };
  const initDatasets=async()=>{
    const diag=(d)=>{const info=d?.diagnostics||{};const counts=Object.entries(info.label_counts||{});
      return `<div class="diagnostic-counts">${counts.length?counts.map(([k,v])=>`<span class="status-pill">${esc(k)}: ${Number(v).toLocaleString()}</span>`).join(''):'<span class="table-subtle">No class counts</span>'}</div>`+
        `<div class="table-subtle">${[
          ['Missing',info.missing_labels],['Unknown',info.unknown_labels],
          ['Small classes',Object.keys(info.too_small_classes||{})],['Conflicts',info.conflicting_texts],
          ['Split issues',Object.keys(info.training_split_issues||{})]
        ].filter(([,v])=>Array.isArray(v)?v.length:Number(v)>0).map(([k,v])=>`${k}: ${esc(Array.isArray(v)?v.join(', '):v)}`).join(' · ')||'No diagnostics issues'}</div>`;
    };
    const showDiagnostics=(result)=>{const el=$('datasetDiagnostics');if(!el)return;el.hidden=false;el.innerHTML=`<strong>${result.status==='valid'?'Dataset validated: all six canonical labels are present.':'Dataset uploaded but needs review.'}</strong><div class="diagnostic-counts">${Object.entries(result.label_counts||{}).map(([k,v])=>`<span class="status-pill">${esc(k)}: ${Number(v).toLocaleString()}</span>`).join('')}</div><div class="table-subtle">${[['Missing labels',result.missing_labels],['Unknown labels',result.unknown_labels],['Small classes',Object.keys(result.too_small_classes||{})],['Conflicting texts',result.conflicting_texts?[`${result.conflicting_texts} rows`]:[]],['Training split issues',Object.keys(result.training_split_issues||{})]].filter(([,v])=>Array.isArray(v)&&v.length).map(([k,v])=>`${k}: ${esc(v.join(', '))}`).join(' · ')||'No issues detected.'}</div>`;};
    const fetch=async()=>{const data=await EmotionSenseAPI.request('/admin/datasets');rows('datasetsRows',data.map(d=>`<tr><td><strong>${esc(d.name)}</strong><div class="table-subtle">${esc(d.path)}</div></td><td>${Number(d.rows||0).toLocaleString()}</td><td>${esc(d.language||'Not specified')}</td><td><span class="status-pill ${d.status==='valid'?'status-success':'status-muted'}">${esc(d.status||'uploaded')}</span></td><td>${diag(d)}</td><td>${esc(d.source||'—')}${d.license?`<div class="table-subtle">${esc(d.license)}</div>`:''}</td><td>${date(d.created_at)}</td><td><button class="button button-danger" data-delete-dataset="${d.id}">Delete</button></td></tr>`).join(''),'No datasets uploaded.')};
    $('datasetsRefresh')?.addEventListener('click',()=>withBusy($('datasetsRefresh'),'Loading datasets…',fetch,true).catch(e=>status(e.message,'error')));
    $('datasetsRows')?.addEventListener('click',async e=>{const b=e.target.closest('[data-delete-dataset]');if(!b)return;if(!confirm('Delete this dataset file and its registry entry?'))return;try{await withBusy(b,'Deleting dataset…',()=>EmotionSenseAPI.request(`/admin/datasets/${b.dataset.deleteDataset}`,{method:'DELETE'}));status('Dataset deleted.','success');await fetch()}catch(err){status(err.message,'error')}});
    $('datasetForm')?.addEventListener('submit',async e=>{e.preventDefault();const form=e.currentTarget;const button=form.querySelector('button[type=submit]');const file=form.file?.files?.[0];
      if(!file){status('Choose a CSV dataset first.','error');return;}
      if(!/\.csv$/i.test(file.name)||file.type&&!['text/csv','application/vnd.ms-excel','application/csv','application/octet-stream',''].includes(file.type)){status('Only UTF-8 CSV files are supported.','error');return;}
      if(file.size>50*1024*1024){status('Dataset exceeds the 50 MB limit.','error');return;}
      button.disabled=true;button.setAttribute?.('aria-busy','true');button.textContent='Uploading…';status('Uploading and validating dataset…','loading');
      try{const result=await EmotionSenseAPI.request('/admin/datasets',{method:'POST',body:new FormData(form)});form.reset();showDiagnostics(result);status(result.status==='valid'?'Dataset validated: all six canonical labels are present.':`Dataset uploaded but needs review. Missing: ${(result.missing_labels||[]).join(', ')||'none'}; unknown: ${(result.unknown_labels||[]).join(', ')||'none'}.`,result.status==='valid'?'success':'error');await fetch()}
      catch(err){status(err.message,'error')}finally{button.disabled=false;button.removeAttribute?.('aria-busy');button.textContent='Upload dataset'}});
    await fetch();
  };
  const initModels=async()=>{
    const metricsText=(metrics)=>{const m=metrics?.metrics||metrics;if(metrics?.error)return `Error: ${metrics.error}`;
      if(m&&(m.macro_f1!=null||m.accuracy!=null))return `Macro F1 ${Number(m.macro_f1||0).toFixed(3)} · Accuracy ${Number(m.accuracy||0).toFixed(3)}`;
      return 'No evaluation metrics';};
    const loadTraining=async()=>{
      const [datasets,jobs]=await Promise.all([EmotionSenseAPI.request('/admin/datasets'),EmotionSenseAPI.request('/admin/training')]);
      const select=$('trainingDataset');if(select){const previous=select.value;select.innerHTML='<option value="">Select a validated dataset</option>'+datasets.map(d=>`<option value="${d.id}" ${d.status!=='valid'?'disabled':''}>${esc(d.name)} · ${d.rows} rows · ${esc(d.status)}</option>`).join('');if(previous)select.value=previous;}
      rows('trainingRows',jobs.map(j=>`<tr><td>#${j.id}</td><td><span class="status-pill ${j.status==='completed'?'status-success':j.status==='failed'?'status-muted':''}">${esc(j.status)}</span></td><td>${esc(j.config?.dataset||j.dataset_id||'—')}</td><td>${esc(metricsText(j.metrics))}</td><td>${date(j.started_at)}</td><td><button class="button button-secondary" data-training-log="${j.id}">View log</button></td></tr>`).join(''),'No training jobs yet.');
    };
    const fetch=async()=>{const data=await EmotionSenseAPI.request('/admin/models');
      const state=$('modelState');if(state){state.classList.toggle('ready',!!data.model_loaded);state.querySelector('strong').textContent=data.model_loaded?'Model loaded':(data.checkpoint_available?'Checkpoint available · not loaded':'Checkpoint unavailable');}
      if($('modelActiveVersion'))$('modelActiveVersion').textContent=data.active_version||'None';
      if($('modelSummary'))$('modelSummary').textContent=data.model_loaded?`Loaded runtime: ${data.runtime_model_version}`:(data.checkpoint_available?'A fine-tuned six-class checkpoint exists locally. It will load on the first prediction.':`No fine-tuned six-class checkpoint is present. Expected base: ${data.checkpoint}.`);
      rows('modelsRows',(data.versions||[]).map(m=>`<tr><td><strong>${esc(m.version)}</strong></td><td>${esc(m.checkpoint)}</td><td>${m.active?'Yes':'No'}</td><td>${esc(metricsText(m.metrics))}</td><td>${m.active?'<span class="status-pill status-success">Active</span>':`<button class="button button-secondary" data-activate-model="${m.id}">Activate</button>`}</td></tr>`).join(''),'No registered model versions.');
    };
    $('modelsRefresh')?.addEventListener('click',()=>withBusy($('modelsRefresh'),'Loading model center…',()=>Promise.all([fetch(),loadTraining()]),true).catch(e=>status(e.message,'error')));
    $('closeTrainingLog')?.addEventListener('click',()=>{const p=$('trainingLogPanel');if(p)p.hidden=true;});
    $('trainingRows')?.addEventListener('click',async e=>{const b=e.target.closest('[data-training-log]');if(!b)return;
      try{const res=await withBusy(b,'Loading training log…',()=>EmotionSenseAPI.request(`/admin/training/${b.dataset.trainingLog}/log`),true);const text=typeof res==='string'?res:await res.text();const panel=$('trainingLogPanel');const out=$('trainingLogOutput');if(panel&&out){out.textContent=text||'Log is empty.';panel.hidden=false;panel.scrollIntoView({behavior:'smooth',block:'nearest'});}}
      catch(err){status(err.message,'error')}});
    $('modelsRows')?.addEventListener('click',async e=>{const b=e.target.closest('[data-activate-model]');if(!b)return;if(!confirm('Activate this local six-class checkpoint?'))return;try{await withBusy(b,'Activating model…',()=>EmotionSenseAPI.request(`/admin/models/${b.dataset.activateModel}/activate`,{method:'POST'}));status('Model activation requested.','success');await fetch()}catch(err){status(err.message,'error')}});
    $('registerModelForm')?.addEventListener('submit',async e=>{e.preventDefault();const form=e.currentTarget;try{await withBusy(submitButton(e),'Registering checkpoint…',()=>EmotionSenseAPI.request('/admin/models',{method:'POST',body:JSON.stringify(Object.fromEntries(new FormData(form).entries()))}));form.reset();status('Checkpoint registered.','success');await fetch()}catch(err){status(err.message,'error')}});
    $('trainingForm')?.addEventListener('submit',async e=>{e.preventDefault();const datasetId=Number($('trainingDataset')?.value||0);const epochs=Number($('trainingEpochs')?.value||0);const batchSize=Number($('trainingBatchSize')?.value||0);
      if(!datasetId){status('Select a validated dataset before starting training.','error');return;}
      if(!(epochs>0&&batchSize>0)){status('Epochs and batch size must be positive numbers.','error');return;}
      try{const result=await withBusy(submitButton(e),'Queueing training job…',()=>EmotionSenseAPI.request('/admin/training',{method:'POST',body:JSON.stringify({dataset_id:datasetId,epochs,batch_size:batchSize})}));status(`Training job #${result.id} queued. The page will show its status as it runs.`,'success');await loadTraining()}catch(err){status(err.message,'error')}});
    await Promise.all([fetch(),loadTraining()]);
    const refreshId=setInterval(()=>{if(document.visibilityState==='visible')loadTraining().catch(()=>{})},10000);
    window.addEventListener('pagehide',()=>clearInterval(refreshId),{once:true});
  };
  const initActivity=async()=>{
    const fetch=async()=>{const q=new URLSearchParams({limit:$('activityLimit')?.value||'100'});
      if($('activityAction')?.value)q.set('action',$('activityAction').value);
      if($('activityUser')?.value)q.set('user_id',$('activityUser').value);
      if($('activitySearch')?.value.trim())q.set('q',$('activitySearch').value.trim());
      const data=await EmotionSenseAPI.request(`/admin/activity?${q}`);
      rows('activityRows',data.map(x=>`<tr><td>${date(x.created_at)}</td><td>${esc(x.user_id??'—')}</td><td><span class="status-pill">${esc(x.action)}</span></td><td>${esc(x.detail||'—')}</td></tr>`).join(''),'No activity events found.')};
    const filters=async()=>{const [actions,users]=await Promise.all([EmotionSenseAPI.request('/admin/activity/actions'),EmotionSenseAPI.request('/admin/users')]);
      const actionSel=$('activityAction');if(actionSel){const prev=actionSel.value;actionSel.innerHTML=`<option value="">${esc(t('allActions'))}</option>`+actions.map(a=>`<option value="${esc(a)}">${esc(a)}</option>`).join('');actionSel.value=prev;}
      const userSel=$('activityUser');if(userSel){const prev=userSel.value;userSel.innerHTML=`<option value="">${esc(t('allUsers'))}</option>`+users.map(u=>`<option value="${u.id}">#${u.id} · ${esc(u.name)} (${esc(u.email)})</option>`).join('');userSel.value=prev;}};
    let debounce;$('activitySearch')?.addEventListener('input',()=>{clearTimeout(debounce);debounce=setTimeout(()=>withBusy(null,'Loading activity…',fetch,true).catch(e=>status(e.message,'error')),300)});
    $('activityRefresh')?.addEventListener('click',()=>withBusy($('activityRefresh'),'Loading activity…',()=>Promise.all([fetch(),filters()]),true).catch(e=>status(e.message,'error')));
    ['activityAction','activityUser','activityLimit'].forEach(id=>$(id)?.addEventListener('change',()=>withBusy($(id),'Loading activity…',fetch,true).catch(e=>status(e.message,'error'))));
    await Promise.all([fetch(),filters()]);
  };
  const initProfile=async user=>{
    const fill=u=>{
      if($('profileName'))$('profileName').value=u.name||'';
      if($('profileUsername'))$('profileUsername').value=u.username||'';
      if($('profilePhone'))$('profilePhone').value=u.phone_number||'';
      if($('profileEmail'))$('profileEmail').value=u.email||'';
      document.querySelectorAll('[data-user-name]').forEach(x=>x.textContent=u.name);
      document.querySelectorAll('[data-user-email]').forEach(x=>x.textContent=u.email);
      document.querySelectorAll('[data-user-role]').forEach(x=>x.textContent=u.role==='admin'?'Administrator':'Analyst');
      applyAvatar(u);cacheUser(u);
    };
    const applyUpdated=(u,message='Profile updated successfully.')=>{fill(u);status(message,'success')};
    fill(user);
    $('profileForm')?.addEventListener('submit',async e=>{
      e.preventDefault();
      const payload={name:$('profileName').value.trim(),username:$('profileUsername').value.trim()||null,phone_number:$('profilePhone').value.trim()||null};
      if(payload.name.length<2){status('Full name must be at least 2 characters.','error');return;}
      if(payload.username && !/^[A-Za-z0-9._-]{3,30}$/.test(payload.username)){status('Username must be 3-30 characters using letters, numbers, dots, underscores or hyphens.','error');return;}
      if(payload.phone_number && !/^\+?[0-9\s\-()]{7,20}$/.test(payload.phone_number)){status('Phone number must be 7-20 characters using digits, spaces, +, - or parentheses.','error');return;}
      try{const u=await withBusy(submitButton(e),'Saving profile…',()=>EmotionSenseAPI.updateProfile(payload));applyUpdated(u)}
      catch(err){status(err.message,'error')}
    });
    $('avatarForm')?.addEventListener('submit',async e=>{
      e.preventDefault();
      const file=$('avatarInput')?.files?.[0];
      if(!file){status('Please choose a PNG, JPEG, or WebP image first.','error');return;}
      if(!['image/png','image/jpeg','image/webp'].includes(file.type)){status('Only PNG, JPEG, and WebP images are supported.','error');return;}
      if(file.size>2*1024*1024){status('Profile picture must be smaller than 2 MB.','error');return;}
      try{const u=await withBusy(submitButton(e),'Uploading profile picture…',()=>EmotionSenseAPI.uploadAvatar(file));if($('avatarInput'))$('avatarInput').value='';applyUpdated(u,'Profile picture updated.')}
      catch(err){status(err.message,'error')}
    });
    $('avatarDelete')?.addEventListener('click',async e=>{
      try{const u=await withBusy(e.currentTarget,'Removing profile picture…',()=>EmotionSenseAPI.deleteAvatar());applyUpdated(u,'Profile picture removed.')}
      catch(err){status(err.message,'error')}
    });
    $('passwordForm')?.addEventListener('submit',async e=>{
      e.preventDefault();
      const current=$('currentPassword').value,next=$('newPassword').value,confirm=$('confirmPassword').value;
      if(!current){status('Please enter your current password.','error');return;}
      if(next.length<8){status('New password must be at least 8 characters.','error');return;}
      if(next!==confirm){status('The new passwords do not match.','error');return;}
      if(next===current){status('New password must differ from your current password.','error');return;}
      try{const result=await withBusy(submitButton(e),'Updating password…',()=>EmotionSenseAPI.request('/profile/password',{method:'POST',body:JSON.stringify({current_password:current,new_password:next,confirm_password:confirm})}));
        e.currentTarget.reset();status(result.message||'Password updated.','success');}
      catch(err){status(err.status===400?'Could not update password: '+err.message:'Could not update password. Please try again.','error')}
    });
  };
  const initReports=async()=>{
    const range=()=>[$('reportStart')?.value||'', $('reportEnd')?.value||''];
    const refresh=async()=>{
      const [start,end]=range();
      if(invalidDateRange(start,end)){status('Start date must not be after end date.','error');return;}
      const d=await EmotionSenseAPI.reportSummary(start,end);
      if($('reportTotal'))$('reportTotal').textContent=d.total;
      if($('reportConfidence'))$('reportConfidence').textContent=d.total?pct(d.average_confidence):'—';
      const top=Object.entries(d.emotion_distribution||{}).sort((a,b)=>b[1]-a[1])[0];
      if($('reportTopEmotion'))$('reportTopEmotion').textContent=top?.[1]?emotionLabel(top[0]):'—';
      if(!d.total)status(document.documentElement.lang==='ar'?t('noAnalyses'):'No analyses found for this date range.','empty');
    };
    const onDateChange=()=>withBusy(null,'Loading report…',refresh,true).catch(e=>status(e.message,'error'));
    $('reportStart')?.addEventListener('change',onDateChange);
    $('reportEnd')?.addEventListener('change',onDateChange);
    await refresh();
  };
  const initSettings=async()=>{
    const prefs=window.EmotionSensePrefs;
    const s=await EmotionSenseAPI.settings();
    const local=prefs?.stored();
    const effective=(local?.theme&&local?.language)?local:s;
    const syncSelects=p=>{if($('prefLanguage'))$('prefLanguage').value=p.language;if($('prefTheme'))$('prefTheme').value=p.theme;};
    syncSelects(effective);prefs?.syncFromServer(effective);
    if ((local?.theme&&local?.language) && (s.language!==local.language||s.theme!==local.theme)) EmotionSenseAPI.saveSettings(local).catch(()=>{});
    document.addEventListener(prefs?.CHANGE_EVENT||'emotionSense:prefs',e=>syncSelects(e.detail||prefs.get()));
    $('prefLanguage')?.addEventListener('change',()=>prefs?.apply({language:$('prefLanguage').value}));
    $('prefTheme')?.addEventListener('change',()=>prefs?.apply({theme:$('prefTheme').value}));
    $('settingsForm')?.addEventListener('submit',async e=>{e.preventDefault();try{const saved=await withBusy(submitButton(e),'Saving preferences…',()=>EmotionSenseAPI.saveSettings({language:$('prefLanguage').value,theme:$('prefTheme').value}));prefs?.syncFromServer(saved);syncSelects(saved);status('Preferences saved to your account.','success')}catch(err){status(err.message,'error')}});
  };

  const initDashboard=async()=>{
    const emotionLabel=emotion=>{const key=String(emotion||'').toLowerCase();const translated=t(key);return translated===key?emotion:translated;};
    const render=async()=>{
      const data=await EmotionSenseAPI.dashboard();
      const cards=document.querySelectorAll('.stats-grid .stat-card');
      if(cards[0]?.querySelector('h3'))cards[0].querySelector('h3').textContent=data.total_analyses;
      if(cards[1]?.querySelector('h3'))cards[1].querySelector('h3').textContent=data.total_posts;
      const top=Object.entries(data.emotion_distribution||{}).sort((a,b)=>b[1]-a[1])[0];
      if(cards[2]?.querySelector('h3'))cards[2].querySelector('h3').textContent=top?.[1]?emotionLabel(top[0]):'—';
      if(cards[3]?.querySelector('h3'))cards[3].querySelector('h3').textContent=data.total_analyses?pct(data.average_confidence):'—';
      const chart=document.querySelector('.empty-chart');
      if(chart){if(data.total_analyses){chart.innerHTML='<div class="dashboard-bars"></div>';const bars=chart.querySelector('.dashboard-bars');const entries=Object.entries(data.emotion_distribution||{});const max=Math.max(1,...entries.map(x=>x[1]));bars.innerHTML=entries.map(([emotion,count])=>`<div class="dashboard-bar-row"><span>${esc(emotionLabel(emotion))}</span><div><i style="width:${count/max*100}%"></i></div><strong>${count}</strong></div>`).join('')}else{chart.hidden=false}}
      const body=document.querySelector('.recent-table tbody');if(body){body.innerHTML=data.recent_analyses?.length?data.recent_analyses.map(x=>`<tr><td title="${esc(x.text)}">${esc(x.text)}</td><td><span class="emotion-chip ${esc(x.emotion.toLowerCase())}">${esc(emotionLabel(x.emotion))}</span></td><td>${pct(x.confidence)}</td><td>${date(x.created_at)}</td><td><span class="status-pill">Saved</span></td></tr>`).join(''):`<tr><td colspan="5"><div class="empty-table"><strong>${esc(t('noAnalyses'))}</strong><small>${esc(t('chartEmpty'))}</small></div></td></tr>`}
      if(document.body.dataset.role==='admin'&&$('adminOverview')){
        const admin=await EmotionSenseAPI.request('/admin/overview');
        if($('adminUsersCount'))$('adminUsersCount').textContent=`${admin.users_total} (${admin.users_active} active)`;
        if($('adminDatasetsCount'))$('adminDatasetsCount').textContent=`${admin.datasets_total} (${admin.datasets_valid} valid)`;
        if($('adminTrainingCount'))$('adminTrainingCount').textContent=admin.training_total;
        if($('adminActivityCount'))$('adminActivityCount').textContent=admin.activity_total;
        if($('adminRecentEvents'))$('adminRecentEvents').innerHTML=(admin.recent_activity||[]).map(x=>`<li><span class="status-pill">${esc(x.action)}</span> <span>User #${esc(x.user_id??'—')} · ${esc(x.detail||'')}</span> <small>${date(x.created_at)}</small></li>`).join('')||'<li>No activity recorded yet.</li>';
      }
    };
    document.addEventListener(window.EmotionSensePrefs?.CHANGE_EVENT||'emotionSense:prefs',()=>render().catch(()=>{}));
    await render();
  };
  const initAnalytics=async()=>{
    const filter=$('periodFilter');const run=async()=>{const days=filter?.value==='all'?3650:Number(filter?.value||30);const d=await EmotionSenseAPI.analytics(days);if($('analyticsTotal'))$('analyticsTotal').textContent=d.total;if($('analyticsTexts'))$('analyticsTexts').textContent=d.total;if($('analyticsConfidence'))$('analyticsConfidence').textContent=d.total?pct(d.average_confidence):'—';if($('dominantEmotion'))$('dominantEmotion').textContent=d.most_frequent_emotion||'—';
      const list=$('emotionDistributionList');if(list){const max=Math.max(1,...Object.values(d.emotion_distribution||{}));list.innerHTML=Object.entries(d.emotion_distribution||{}).map(([emotion,count])=>`<div class="emotion-row"><span class="emotion-name"><i class="emotion-dot ${emotion.toLowerCase()}"></i>${esc(t(emotion.toLowerCase())===emotion.toLowerCase()?emotion:t(emotion.toLowerCase()))}</span><div class="analytics-progress"><i style="width:${count/max*100}%"></i></div><strong>${count} · ${d.total?pct(count/d.total):'0.0%'}</strong></div>`).join('')}
      const placeholder=$('distributionPlaceholder');if(placeholder)placeholder.hidden=!!d.total;
      const activity=document.querySelector('.activity-placeholder');if(activity){if(d.total){const entries=Object.entries(d.daily_trend||{});const max=Math.max(1,...entries.map(x=>x[1]));activity.innerHTML=`<div class="trend-chart">${entries.map(([day,count])=>`<div class="trend-column" title="${esc(day)}: ${count}"><i style="height:${count/max*100}%"></i><small>${esc(day.slice(5))}</small></div>`).join('')}</div><p class="chart-footnote">${esc(t('dailySavedAnalyses'))} · ${d.total}</p>`}else{activity.innerHTML=`<h4>${esc(t('noActivityInPeriod'))}</h4><p>${esc(t('newAnalysesWillAppear'))}</p>`}}
      const langLabel=lang=>({ar:'languageArabic',en:'languageEnglish',mixed:'languageMixed'}[lang]&&t({ar:'languageArabic',en:'languageEnglish',mixed:'languageMixed'}[lang]))||t('languageOther');
      const language=document.querySelector('.language-empty');if(language){const langs=Object.entries(d.language_distribution||{});language.innerHTML=langs.length?langs.map(([lang,count])=>`<div class="language-stat"><span>${esc(langLabel(lang))}</span><strong>${count} · ${d.total?pct(count/d.total):'0.0%'}</strong></div>`).join(''):`<h4>${esc(t('noLanguageData'))}</h4><p>${esc(t('languageDataWillAppear'))}</p>`}
      const insights=document.querySelector('.insights-empty');if(insights){insights.innerHTML=d.total?`<div class="insight-metric"><span>${esc(t('mostFrequentExpression'))}</span><strong>${esc(d.most_frequent_emotion||'—')}</strong></div><div class="insight-metric"><span>${esc(t('averageConfidence'))}</span><strong>${pct(d.average_confidence)}</strong></div><p>${esc(t('insightsFootnote'))}</p>`:`<h4>${esc(t('insightsNotAvailable'))}</h4><p>${esc(t('insightsNeedData'))}</p>`}
    };filter?.addEventListener('change',()=>withBusy(filter,'Loading analytics…',run,true).catch(e=>status(e.message,'error')));
    document.addEventListener(window.EmotionSensePrefs?.CHANGE_EVENT||'emotionSense:prefs',()=>run().catch(()=>{}));
    await run();
  };

  document.addEventListener('DOMContentLoaded',async()=>{
    document.querySelectorAll('[data-logout]').forEach(b=>b.addEventListener('click',EmotionSenseAPI.logout));
    document.querySelectorAll('[data-export]').forEach(b=>b.addEventListener('click',async()=>{
      const start=$('reportStart')?.value||'',end=$('reportEnd')?.value||'';
      if(invalidDateRange(start,end)){status('Start date must not be after end date.','error');return;}
      try{const blob=await withBusy(b,`Preparing ${b.dataset.export.toUpperCase()} report…`,()=>EmotionSenseAPI.exportReport(b.dataset.export,start,end));
        const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=`emotionsense-report.${b.dataset.export}`;document.body.appendChild(a);a.click();a.remove();URL.revokeObjectURL(url);
        status(`${b.dataset.export.toUpperCase()} report downloaded.`,'success');if(document.body.dataset.page==='reports')initReports().catch(()=>{})}
      catch(e){status(e.message,'error')}
    }));
    if(!document.body.dataset.page)return;
    try{const user=await loadUser();if(!user)return;const page=document.body.dataset.page;
      const requiredRole={users:'admin',datasets:'admin',models:'admin',activity:'admin'}[page];
      if(requiredRole && user.role!==requiredRole){location.replace('dashboard.html');return;}
      if(page==='dashboard')await initDashboard();if(page==='analytics')await initAnalytics();if(page==='history')await initHistory();if(page==='users')await initUsers();if(page==='datasets')await initDatasets();if(page==='models')await initModels();if(page==='activity')await initActivity();if(page==='profile')await initProfile(user);if(page==='reports')await initReports();if(page==='settings')await initSettings();
    }catch(e){if(e.status===401){sessionStorage.removeItem('emotionSenseAccessToken');sessionStorage.removeItem('emotionSenseUser');location.replace(location.pathname.includes('/pages/')?'../index.html':'/index.html');return;}status(e.message,'error')}
  });
})();
