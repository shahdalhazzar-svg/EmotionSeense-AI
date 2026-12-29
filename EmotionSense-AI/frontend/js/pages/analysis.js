document.addEventListener('DOMContentLoaded', () => {
  const input=document.getElementById('analysisText'), count=document.getElementById('characterCount'), clear=document.getElementById('clearTextButton'), run=document.getElementById('analyzeButton'), empty=document.getElementById('resultEmpty'), output=document.getElementById('resultOutput'), badge=document.getElementById('resultStatus');
  if(!input||!count||!clear||!run||!empty||!output)return;
  const lang=()=>document.documentElement.lang==='ar'?'ar':'en';
  const tk=(key,fallback)=>window.translations?.[lang()]?.[key]||fallback;
  const t=(ar,en)=>lang()==='ar'?ar:en;
  let status=document.getElementById('analysisApiMessage'); if(!status){status=document.createElement('p');status.id='analysisApiMessage';status.setAttribute('role','status');run.insertAdjacentElement('afterend',status);}
  const update=()=>count.textContent=`${input.value.length} / 5000`;
  const reset=()=>{empty.hidden=false;output.hidden=true;status.textContent='';delete status.dataset.status;if(badge)badge.textContent=tk('waiting','Waiting');};
  input.addEventListener('input',()=>{update();});
  clear.addEventListener('click',e=>{e.preventDefault();input.value='';update();reset();input.focus();});
  run.addEventListener('click',async e=>{
    e.preventDefault();
    const text=input.value.trim();
    if(!text){status.textContent=t('أدخلي نصًا للتحليل.','Enter text to analyze.');status.dataset.status='validation';input.focus();return;}
    if(text.length>10000){status.textContent=t('النص أطول من الحد المسموح.','Text exceeds the maximum length.');status.dataset.status='validation';return;}
    reset();
    run.disabled=true;
    status.textContent=t('جارٍ تحليل النص...','Analyzing text...');
    try{
      const r=await window.EmotionSenseAPI.analyze(text);
      empty.hidden=true;output.hidden=false;
      if(badge)badge.textContent=tk('analysisCompleted','Completed');
      const emotion=document.getElementById('detectedEmotion'),confidence=document.getElementById('confidenceValue'),fill=document.getElementById('confidenceFill');
      if(emotion)emotion.textContent=r.emotion;
      if(confidence)confidence.textContent=`${(r.confidence*100).toFixed(1)}%`;
      if(fill)fill.style.width=`${Math.max(0,Math.min(100,r.confidence*100))}%`;
      let probs=document.getElementById('emotionProbabilities');
      if(!probs){probs=document.createElement('div');probs.id='emotionProbabilities';output.appendChild(probs);}
      probs.replaceChildren();
      Object.entries(r.probabilities).forEach(([label,value])=>{const row=document.createElement('div');row.className='probability-row';const name=document.createElement('span');name.textContent=label;const val=document.createElement('span');val.textContent=`${(value*100).toFixed(1)}%`;const bar=document.createElement('progress');bar.max=1;bar.value=value;row.append(name,val,bar);probs.appendChild(row);});
      status.textContent=t('تم التحليل وحفظ النتيجة.','Analysis complete. Result saved.');
    }catch(err){
      // Honest unavailable state: never render fabricated scores when weights are missing.
      reset();
      if(badge)badge.textContent=tk('unavailable','Not available yet');
      status.dataset.status=String(err.status||'error');
      status.textContent=err.status===503
        ? tk('modelUnavailable',t('النموذج المحلي غير جاهز. لم يتم إنشاء أي تنبؤات.','The local model is not ready. No predictions were generated.'))
        : err.message;
    }finally{run.disabled=false;}
  });
  update();reset();
});
