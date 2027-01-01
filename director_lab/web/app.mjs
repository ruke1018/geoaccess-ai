import {discover,run,markdown,csv,fmt,pct,date,VERSION} from './engine.mjs'
const $=s=>document.querySelector(s)
const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const paths={
  home:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  list:'M4 5h2v2H4z M10 6h11 M4 11h2v2H4z M10 12h11 M4 17h2v2H4z M10 18h11',
  talk:'M4 4h16v12H9l-5 4z M8 8h8 M8 12h5',flask:'M9 3h6M10 3v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M7 15h10',
  report:'M5 3h10l4 4v14H5zM14 3v5h5M9 12h6M9 16h6',data:'M3 6a9 3 0 1 0 18 0a9 3 0 1 0-18 0M3 6v12a9 3 0 0 0 18 0V6 M3 12a9 3 0 0 0 18 0',
  play:'M6 4l13 8-13 8z',down:'M12 3v12M7 10l5 5 5-5M4 16v5h16v-5',branch:'M6 8v8M18 8a9 9 0 0 1-9 10 M3 5a3 3 0 1 0 6 0a3 3 0 1 0-6 0M15 5a3 3 0 1 0 6 0a3 3 0 1 0-6 0M3 19a3 3 0 1 0 6 0a3 3 0 1 0-6 0',
  close:'M5 5l14 14M5 19 19 5',sync:'M3 11a9 9 0 0 1 15-6l3 3M21 3v5h-5M21 13a9 9 0 0 1-15 6l-3-3M3 21v-5h5',
  pulse:'M2 12h5l3-8 4 16 3-8h5',chart:'M3 4v16h18M7 15l5-6 4 3 5-7',shield:'M12 2l8 3v6c0 5-4 9-8 11-4-2-8-6-8-11V5zM8 11l3 3 5-5',
  tune:'M3 7h4M11 7h10M3 17h10M17 17h4M7 5h4v4H7zM13 15h4v4h-4z',
  director:'M12 2L2 8l10 6 10-6zM2 13l10 6 10-6M2 17l10 6 10-6',
  code:'M8 6l-6 6 6 6M16 6l6 6-6 6M14 3l-4 18',check:'M4 12l5 5L20 6'
}
const ic=(key,size=18)=>`<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[key]}"/></svg>`
const repo='https://github.com/ruke1018/geoaccess-ai',root=repo+'/tree/feature/agent-orchestrator-v1/director_lab'
const publicURL='https://raw.githubusercontent.com/ruke1018/geoaccess-ai/feature/agent-orchestrator-v1/director_lab/web/registry.json'
const anchor=(url,t)=>`<a target="_blank" rel="noopener noreferrer" href="${url}">${t}</a>`
const source='https://github.com/ruke1018/urbanlens/blob/'
const pages={home:'연구 개요',list:'프로젝트',talk:'에이전트 대화',flask:'모델 실험',report:'디렉터 보고서',data:'데이터와 검증'}
const roles={디렉터:['director',0],검증:['shield',2],데이터:['data',2],모델링:['chart',1],튜닝:['tune',3],개발:['code',1],기획:['list',0],보고:['report',2]}
const $modal=$('#modal')
let d,reg,r,active,page='home',filter='전체',area='all',connected=false,localKeys=[],noticeTimer
const storage='director-v1-runs'
const keys=()=>[...new Set([...reg.projects.map(p=>p.key),...localKeys])]
const topics=()=>discover(d,keys())
const saved=k=>reg.projects.some(p=>p.key===k)
const topicLabel=q=>q.title+' · '+q.band
const mainHeader=(text,sub,other='')=>`<div class="spread wrap"><div><h1>${text}</h1><p class="sub">${sub}</p></div>${other}</div>`
const badge=(t,c='')=>`<span class="tag ${c}">${t}</span>`
const decision=()=>badge(r.decision,r.decision==='도입 보류'?'warn':r.decision==='기준 유지'?'blue':'good')
const btn=(t,a,css='',icon='')=>`<button class="${css}" data-do="${a}">${icon?ic(icon,17):''}${t}</button>`
const table=(cols,rows)=>`<div class="tablebox"><table><thead><tr>${cols.map(x=>'<th>'+x+'</th>').join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`
const tr=(items,cls='')=>`<tr class="${cls}">${items.map(x=>'<td>'+x+'</td>').join('')}</tr>`
const delta=n=>`<b class="${n>0?'good':n<0?'bad':''}">${pct(n)}</b>`
const options=(arr,selected)=>arr.map(([k,v])=>`<option value="${k}" ${k===selected?'selected':''}>${v}</option>`).join('')
const toast=text=>{clearTimeout(noticeTimer);$('#toast').textContent=text;$('#toast').style.display='block';noticeTimer=setTimeout(()=>$('#toast').style.display='none',3500)}
const getJSON=async (path,opts)=>{const response=await fetch(path,opts);if(!response.ok)throw Error('자료를 가져올 수 없습니다.');return response.json()}
function logo(){
 return '<div class="brand"><svg viewBox="0 0 36 36"><rect width="36" height="36" rx="10" fill="#4268f7"/><path d="M7 25l7-13 5 8 5-11 5 16" fill="none" stroke="#fff" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/><circle cx="24" cy="9" r="3" fill="#6ff0c9"/></svg>Director Lab</div>'
}
function openRun(k){
 const item=reg.projects.find(x=>x.key===k)
 r=run(d,k,[],()=>{},item?.peer);active=k;area='all';filter='전체'
}
function navigate(p){
 page=p;filter='전체';render();window.scrollTo(0,0)
}
function render(){
 const q=r.topic,f=r.final,wait=topics().filter(x=>x.status==='대기')
 $('#side').innerHTML=logo()+'<div class="side-title">연구실</div>'+Object.entries(pages).map(([k,v])=>`<button data-do="go:${k}" class="navitem ${k===page?'active':''}" ${page===k?'aria-current="page"':''}>${ic(k,19)}${v}${k==='list'?'<em>'+keys().length+'</em>':''}</button>`).join('')+
 `<a class="navitem" style="text-decoration:none" href="./bike.html">${ic('pulse',19)}따릉이 재배치</a>`+
 `<div class="spacer"></div><div class="sidebottom"><a class="repo" href="${root}" target="_blank" rel="noopener noreferrer">${ic('branch',20)}<div>geoaccess-ai<small>ruke1018 · GitHub</small></div></a><div id="syncState" class="sidehint">${ic('check',15)}${connected?'원격 목록 확인됨':'저장된 버전 사용'}</div></div>`
 const hist=keys().reverse().map(k=>[k,topicLabel(topics().find(q=>q.key===k))])
 $('#top').innerHTML=`<div class="row"><span class="muted small">연구 과제</span><select aria-label="연구 과제" id="history">${options(hist,active)}</select></div><div class="actions">${btn('<span>내보내기</span>','export','export','down')}${btn(wait.length?'새 실험 실행':'다시 실행','start','primary','play')}</div>`
 const body={home:overview,list:projects,talk:dialogue,flask:experiments,report:reportPage,data:quality}[page]()
 $('#content').innerHTML=`<div class="stack">${body}<div class="foot"><span>서울 4개 구 · ${anchor(source+d.rev+'/data/processed/sales_clean_pilot.csv','UrbanLens 실거래 자료')} · 2024.01–2026.10</span>${anchor(saved(active)?root+'/results/'+active:root,saved(active)?'GitHub 산출물 보기':'GitHub 연구실 보기')}</div></div>`
 if(page==='home')graph()
}
function message(e){
 const [ico,c]=roles[e.from]
 return `<div class="message"><div class="avatar av${c}">${ic(ico,18)}</div><div><b>${e.from} <span class="muted">→</span> ${e.to}</b><small>${esc(e.phase)}</small><p>${esc(e.text)}</p></div></div>`
}
function metric(title,icon,number,unit,hint,tone=''){
 return `<section class="metric"><div class="spread muted">${title}${ic(icon,18)}</div><div class="num ${tone}">${number}<span>${unit}</span></div><small>${hint}</small></section>`
}
function ribbon(){
 return `<svg viewBox="0 0 430 160" preserveAspectRatio="none" aria-hidden="true">${Array.from({length:19},(_,i)=>`<path d="M-10 ${138+i*2} C140 ${95+i*4} 137 ${-69+i*8} 265 ${65+i*3}S390 ${5+i*4} 460 ${26+i*3}" stroke="${i<9?'#5888ee':'#51d4cf'}" stroke-width="1" opacity=".45" fill="none"/>`).join('')}</svg>`
}
function overview(){
 const f=r.final,u=r.topic.unit
 const same=r.chosen.kind==='moving'
 const headline=same?'기준 모델을 유지합니다':(f.gain>0?'오차 '+f.gain.toFixed(1)+'% 감소':f.gain<0?'오차 '+(-f.gain).toFixed(1)+'% 증가':'오차 변화 없음')+' · '+r.decision
 const insight=same?'검증에서 채택 조건을 모두 만족한 대안이 없어 최근 가용 3개월의 평균을 사용합니다.':
  f.wins<3?'4개 구 중 '+f.wins+'곳에서만 오차가 줄어 최소 3개 구 개선 조건을 충족하지 못했습니다.':f.worst>.15?'일부 지역의 오차 증가율이 15%를 넘어 일괄 적용을 보류합니다.':f.gain<2?'오차 감소율이 2%에 미달해 추가 관측이 필요합니다.':'지역별 오차와 전체 감소율이 기준을 충족했습니다. 다음 기간에 다시 검증합니다.'
 const msgs=r.events.filter(e=>e.phase==='AI 검토 요약').slice(-3)
 if(!msgs.length)msgs.push(...r.events.filter(e=>['검증','튜닝'].includes(e.from)||e.to==='튜닝').slice(-3))
 return mainHeader(r.topic.title,'서울 4개 구 · '+r.topic.band+' · 최종 평가 2026.05–10',badge(saved(active)?'GitHub 기록':'이 브라우저에서 실행',saved(active)?'blue':''))+
 `<section class="hero">${ribbon()}<div><div class="eyebrow">${ic('director',18)} 디렉터 판단</div><h2>${headline}</h2><p>${insight}</p></div><div>${btn('보고서 보기','go:report','','report')}</div></section>
 <div class="metrics">${metric('최종 MAE','pulse',fmt(f.mae),u,'구별 월평균 절대오차')+metric('기준 MAE','chart',fmt(f.baseline),u,'가용 3개월 이동평균')+metric('개선 지역','shield',f.wins,'/ 4개 구','채택 기준 3개 구 이상',f.wins>=3?'good':'')+metric('실험 사양','flask',r.trials.length,'개','재조정 '+Math.max(...r.trials.map(t=>t.round))+'회 · 분석 '+fmt(r.count)+'건')}</div>
 <div class="grid"><section class="chartbox"><div class="spread mini"><h2>실측과 예측 비교</h2><select id="district" aria-label="차트 지역">${options([['all','4개 구 평균'],...r.groups.map((g,i)=>[''+i,g])],area)}</select></div><div class="legend gap">${[['실측','#2f59ed'],['선택 모델','#00977e'],...[...same?[]:[['3개월 평균','#9aa7be']]]].map(([t,c],i)=>`<span class="key"><i style="--c:${c}" class="${i===2?'dash':''}"></i>${t}</span>`).join('')}</div><div class="chartarea" id="graph"></div><small>${r.model} · ${u} · 4월은 모델 선택에서 제외</small></section>
 <section><div class="spread"><h2>에이전트 대화</h2>${btn('전체 보기','go:talk','clear')}</div><div class="feed">${msgs.map(message).join('')}</div></section></div>${regions()}`
}
function regions(){
 return `<section><div class="spread wrap"><h2>지역별 최종 평가</h2>${btn('예측 CSV','save:csv','clear','down')}</div>${table(['자치구','기준 MAE','선택 MAE','오차 감소율','결과'],r.group.map(g=>tr([g.g,fmt(g.base),fmt(g.selected),delta(g.gain),badge(g.gain>0?'개선':g.gain<0?'악화':'동일',g.gain>0?'good':g.gain<0?'warn':'')])))}<p class="notes">단위는 ${r.topic.unit}입니다. MAE는 실제값과 예측값의 차이에 절댓값을 취해 평균한 값으로, 낮을수록 좋습니다.</p></section>`
}
function graph(){
 const box=$('#graph')
 if(!box)return
 const w=Math.max(315,box.clientWidth),h=w<440?226:258,l=49,b=33,t=30
 const raw=r.data.filter(x=>area==='all'||x.g===+area),vs=[]
 for(let m=14;m<34;m++){
   const a=raw.filter(x=>x.t===m)
   const obj={m}
   for(const k of ['p','y','base'])obj[k]=a.length?a.reduce((s,v)=>s+v[k],0)/a.length:null
   vs.push(obj)
 }
 const max=Math.max(...vs.flatMap(v=>[v.p,v.y,v.base]))
 const step=Math.max(1,Math.ceil(max/(4*(max>550?50:10)))*(max>550?50:10))
 const X=m=>l+(w-l-12)*(m-14)/19,Y=v=>t+(h-t-b)*(1-v/(4*step))
 const path=(key,a)=>a.map((v,i)=>(i?'L':'M')+X(v.m)+' '+Y(v[key])).join(' ')
 const split=[vs.slice(0,13),vs.slice(14)]
 const curve=(key,c,dash=false)=>split.map(a=>`<path d="${path(key,a)}" stroke="${c}" stroke-width="${dash?1.8:2.7}" stroke-linecap="round" stroke-linejoin="round" fill="none" ${dash?'stroke-dasharray="4 5"':''}/>`).join('')
 const band=X(27.5)
 box.innerHTML=`<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="2025년 3월부터 2026년 10월까지 검증과 최종 평가 선 그래프">
 <defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#416fff" stop-opacity=".19"/><stop offset="100%" stop-color="#416fff" stop-opacity=".015"/></linearGradient></defs>
 <rect x="${band}" y="${t}" width="${w-band-6}" height="${h-t-b}" fill="#f2f6ff"/>
 <text x="${l}" y="18">검증</text><text x="${band+6}" y="18">최종 평가</text>
 ${Array.from({length:5},(_,i)=>`<path d="M${l} ${Y(i*step)}H${w-8}" stroke="#e3e8f2" stroke-dasharray="3 3"/><text x="${l-9}" y="${Y(i*step)+4}" text-anchor="end">${fmt(i*step)}</text>`).join('')}
 ${(w<520?[14,21,28,33]:[14,17,20,23,26,29,33]).map(m=>`<text x="${X(m)}" y="${h-7}" text-anchor="${m===33?'end':'middle'}">${date(r.months[m]).slice(2)}</text>`).join('')}
 ${split.map(a=>`<path d="${path('y',a)} V${Y(0)} H${X(a[0].m)}Z" fill="url(#fill)"/>`).join('')}
 ${r.chosen.kind!=='moving'?curve('base','#93a2bb',true):''}${curve('p','#00977e')}${curve('y','#2f59ed')}
 ${vs.filter(v=>v.y!==null).map(v=>`<circle cx="${X(v.m)}" cy="${Y(v.y)}" r="3" fill="white" stroke="#2f59ed" stroke-width="1.8"/>`).join('')}
 <path id="cursor" stroke="#8293ad" stroke-dasharray="4 4"/></svg><div class="tooltip"></div>`
 const tip=box.querySelector('.tooltip')
 box.onpointermove=e=>{
  const bounds=box.querySelector('svg').getBoundingClientRect()
  const m=Math.max(14,Math.min(33,Math.round((e.clientX-bounds.left-l)/(w-l-12)*19)+14))
  const v=vs[m-14]
  $('#cursor').setAttribute('d','M'+X(m)+' '+t+'V'+Y(0))
  tip.innerHTML='<b>'+date(r.months[m])+'</b><br>'+(m===27?'완충 기간':('실측 '+fmt(v.y)+'<br>선택 '+fmt(v.p)+'<br>기준 '+fmt(v.base)))
  tip.style.display='block';tip.style.left=(X(m)>w*.6?X(m)-tip.offsetWidth-10:X(m)+9)+'px'
 }
 box.onpointerleave=()=>{tip.style.display='none';$('#cursor')?.setAttribute('d','')}
}
function projects(){
 const list=topics(),next=list.find(x=>x.status==='대기')
 return mainHeader('프로젝트','주택 유형, 면적, 예측 지표를 조합해 후보를 만들고 중복을 제외합니다.',btn('GitHub 동기화','sync','','sync'))+
 `<section><div class="spread"><h2>${next?'다음 과제 · '+topicLabel(next):'실행 가능한 과제를 모두 검토했습니다.'}</h2>${badge(keys().length+' / 12 완료','blue')}</div><div class="timing">${list.map(q=>'<i class="'+(q.status==='완료'?'done':q.status==='대기'?'':'block')+'"></i>').join('')}</div>
 <p class="sub">초기 13개월의 표본 수 40점, 가장 적은 구·월 표본 수 25점, 면적 범위 20점, 거래량 우선순위 15점으로 평가합니다. 점수는 프로젝트 순서를 정하는 내부 기준입니다.</p></section>
 <section><h2>과제별 진행 상태</h2>${table(['과제','초기 표본','선정 점수','저장 위치','상태','작업'],list.map(q=>tr([topicLabel(q),fmt(q.n)+'건',q.score+'점',saved(q.key)?'GitHub':localKeys.includes(q.key)?'브라우저':'—',badge(q.status,q.status==='완료'?'good':q.status==='대기'?'blue':'warn'),q.status==='표본 부족'?'보류':q.status==='완료'?btn('결과 보기','view:'+q.key):btn('실행','start:'+q.key)])))}<p class="notes">초기 구·월 표본이 거래량은 1건, 단가는 10건 미만이면 보류합니다. 이 브라우저의 실험은 GitHub에 자동 공개되지 않습니다.</p></section>`
}
function dialogue(){
 const a=r.events.filter(e=>filter==='전체'||(filter==='AI 검토'?e.phase==='AI 검토 요약':e.from===filter||e.to===filter))
 return mainHeader('에이전트 대화','지시와 회신을 발생 순서대로 기록했습니다. AI 검토는 실제 검토 요약이며 그 외 항목은 프로그램의 작업 기록입니다.',badge(r.events.length+'개 메시지','blue'))+
 `<section><div class="chips">${['전체','AI 검토',...Object.keys(roles)].map(k=>btn(k,'filter:'+k,k===filter?'on':'')).join('')}</div><div class="fullfeed">${a.map(message).join('')||'<p class="gap">이 실행에는 외부 AI 검토가 없습니다. 자동 검증 기록은 전체에서 확인할 수 있습니다.</p>'}</div></section>`
}
function experiments(){
 const sorted=[...r.trials].sort((a,b)=>a.mae-b.mae)
 return mainHeader('모델 실험','검증 2025.03–2026.03 · 52개 구·월 · 낮은 MAE 순',btn('실험 JSON','save:json','','down'))+
 `<section><div class="spread wrap"><h2>선택 모델 · ${r.model}</h2>${decision()}</div>
 <p class="sub">3개월 평균 대비 MAE 2% 이상 감소, 3개 구 이상 개선, 개별 구 악화 15% 이내 조건을 모두 충족한 후보 중 최저 오차를 선택합니다. 없으면 기준 모델을 유지합니다.</p>
 ${table(['방식','조정 회차','MAE','오차 감소율','개선 지역','평균 잔차'],sorted.map(t=>tr([t.name===r.model?badge('선택','blue')+' '+t.name:t.name,t.round||'초기',fmt(t.mae),delta(t.gain),t.wins+' / 4',fmt(t.bias)],t.name===r.model?'bestrow':'')))}<p class="notes">평균 잔차는 실측에서 예측을 뺀 차이의 평균입니다. 양수는 평균적으로 적게 예측했다는 뜻입니다. 단위는 ${r.topic.unit}입니다.</p></section>${regions()}`
}
function reportPage(){
 const a=r.report
 return mainHeader('디렉터 보고서',topicLabel(r.topic),'<div class="actions">'+btn('인쇄','print')+btn('보고서 저장','save:md','primary','down')+'</div>')+
 `<section><div class="spread"><h2>연구 결과</h2>${decision()}</div>${['What','How','Why'].map(k=>`<div class="explain"><b>${k}</b><p>${esc(a[k.toLowerCase()])}</p></div>`).join('')}</section><section><h2>3C4P 분석</h2>${a.cards.map(([en,ko,v])=>`<div class="explain"><b>${en}<small>${ko}</small></b><p>${esc(v)}</p></div>`).join('')}</section>${regions()}<section><h2>결과 해석의 한계</h2><p class="gap">${a.limits}</p></section>`
}
function quality(){
 const panel=d.panels.find(p=>p.key===r.topic.panel)
 return mainHeader('데이터와 검증','서울 열린데이터광장 OA-21275 기반 · UrbanLens 정제본',btn('집계 자료','save:panel','','down'))+
 `<section><h2>${fmt(d.raw)}건 중 ${fmt(d.kept)}건을 월별로 집계했습니다.</h2><p class="sub">기간 경계의 2023년 234건과 2026년 11~12월 1,314건을 제외했습니다. 현재 과제는 ${fmt(r.count)}건을 사용합니다. 개별 주소는 앱에 저장하지 않습니다.</p>
 ${table(['지역','34개월 거래 수','월 최소 거래 수','월 최대 거래 수','초기 변동계수'],panel.series.map((s,i)=>{const n=s.map(x=>x[0]),v=s.slice(0,13).map(x=>x[r.topic.metric]),m=v.reduce((a,b)=>a+b)/13;return tr([d.groups[i],fmt(n.reduce((a,b)=>a+b)),Math.min(...n),Math.max(...n),fmt(Math.sqrt(v.reduce((a,b)=>a+(b-m)**2,0)/13)/m)])}))}
 <p class="notes">${anchor(source+d.rev+'/data/processed/sales_clean_pilot.csv','정제 데이터 확인 · '+d.rev.slice(0,8))} · 최초 확보한 과거 스냅샷을 사용합니다.</p></section>
 <section><h2>미래 정보 차단</h2>${[['2024.01–25.01','주제 선정과 초기 EDA에 사용한 13개월입니다.'],['2025.02','첫 검증 예측 시점에는 사용할 수 없는 달입니다. 이후 시점의 과거 입력에 포함됩니다.'],['2025.03–26.03','한 달씩 예측 시점을 옮기며 각 월의 두 달 전까지만 학습 및 입력에 사용합니다.'],['2026.04','사양 선택에서 뺀 완충 구간입니다. 6월 예측부터 입력할 수 있습니다.'],['2026.05–10','고정한 사양으로 6개월을 평가합니다. 앞선 달의 실적은 두 달이 지난 후에만 입력으로 사용합니다.']].map(([k,t])=>`<div class="explain"><b>${k}</b><p>${t}</p></div>`).join('')}</section><section><h2>분석 범위</h2><p class="gap">${r.report.limits}</p></section>`
}
function modal(title,body){
 $modal.innerHTML=`<div class="spread"><h2>${title}</h2><button data-do="close" class="close" aria-label="닫기">${ic('close')}</button></div>${body}`
 if(!$modal.open)$modal.showModal()
}
function start(k){
 const list=topics().filter(q=>q.status!=='표본 부족')
 const next=list.find(q=>q.status==='대기')
 modal('실험 실행',`<p class="sub">디렉터가 가장 높은 점수의 미완료 과제를 우선합니다. 완료된 과제는 같은 조건으로 재현할 수 있습니다.</p><label class="gap" style="display:block" for="pick">연구 과제</label><select id="pick">${options(list.map(q=>[q.key,(q.key===next?.key?'추천 · ':q.status==='완료'?'재현 · ':'')+topicLabel(q)]),k||next?.key||active)}</select><div class="pale gap">기획과 탐색 분석 후 최대 3회 조정합니다. 직접 실행한 내역은 이 브라우저에만 저장됩니다. 정기 연구는 별도로 진행됩니다.</div><div class="spread gap">${btn('취소','close')}${btn('실험 시작','launch','primary','play')}</div>`)
}
function launch(){
 const key=$('#pick').value
 modal('실험 실행','<p class="gap">검증 구간을 분리하고 모델을 비교하고 있습니다.</p>')
 setTimeout(()=>{
  try{
   openRun(key)
   let msg=r.trials.length+'개 실험 사양 평가 완료'
   if(!keys().includes(key)){
    localKeys.push(key)
    try{localStorage.setItem(storage,JSON.stringify(localKeys))}catch{msg+=' · 세션에만 저장'}
   }
   $modal.close();navigate('home');toast(msg)
  }catch(e){modal('실험 보류','<p class="gap">'+esc(e.message)+'</p>')}
 },80)
}
function download(kind){
 const map={csv:['predictions.csv',csv(r),'text/csv'],md:['report.md',markdown(r),'text/markdown'],json:['experiment.json',JSON.stringify(r,null,2),'application/json'],panel:['panel.json',JSON.stringify(d),'application/json']}
 const [file,body,type]=map[kind],a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([kind==='csv'?'\uFEFF':'',body],{type:type+';charset=utf-8'}))
 a.download=r.topic.key+'-'+file;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500)
 $modal.close()
}
async function sync(explicit){
 try{
  const v=await getJSON(publicURL,{cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(6000)})
  if(v.version!==VERSION||!Array.isArray(v.projects)||v.projects.length>12||v.projects.length<reg.projects.length||!reg.projects.every((p,i)=>p.sha256===v.projects[i]?.sha256))throw Error()
  for(const p of v.projects){
    if(!discover(d).some(q=>q.key===p.key&&q.status==='대기'))throw Error()
    run(d,p.key,[],()=>{},p.peer)
  }
  const newer=v.projects.length>reg.projects.length
  reg=v;connected=true
  if(newer||explicit){
   if(newer)openRun(v.projects.at(-1).key)
   else openRun(active)
   render();toast(newer?'새 GitHub 실험을 반영했습니다.':'최신 목록입니다.')
  }else if($('#syncState'))$('#syncState').innerHTML=ic('check',15)+'원격 목록 확인됨'
 }catch{if(explicit)toast('원격 목록을 읽지 못해 저장된 버전을 사용합니다.')}
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-do]');if(!b)return
 const [a,k]=b.dataset.do.split(':')
 if(a==='go')navigate(k)
 if(a==='view'){openRun(k);navigate('home')}
 if(a==='close')$modal.close()
 if(a==='filter'){filter=k;render()}
 if(a==='start')start(k)
 if(a==='launch')launch()
 if(a==='save')download(k)
 if(a==='sync')sync(true)
 if(a==='print')window.print()
 if(a==='export')modal('산출물 내보내기','<p class="sub">'+topicLabel(r.topic)+'</p>'+btn('디렉터 보고서 · Markdown','save:md','actionlist','report')+btn('시점별 예측 · CSV','save:csv','actionlist','chart')+btn('전체 실험과 대화 · JSON','save:json','actionlist','code'))
})
document.addEventListener('change',e=>{
 if(e.target.id==='history'){openRun(e.target.value);render()}
 if(e.target.id==='district'){area=e.target.value;graph()}
})
window.addEventListener('resize',graph)
try{
 ;[d,reg]=await Promise.all(['panel.json','registry.json'].map(p=>getJSON('./'+p)))
 try{localKeys=JSON.parse(localStorage.getItem(storage)||'[]').filter(k=>discover(d).some(q=>q.key===k&&q.status==='대기'))}catch{}
 openRun(keys().at(-1));render();sync(false)
}catch(e){$('#content').textContent='연구 기록을 열 수 없습니다. '+e.message}
