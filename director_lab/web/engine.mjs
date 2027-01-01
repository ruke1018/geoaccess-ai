// Portable, deterministic analytical workers. No eval, shell or remote execution.
export const VERSION = '1.0'
const START = 14, TEST = 28, GAP = 2, END = TEST - GAP + 1
const sum = a => a.reduce((s,x) => s+x,0)
const avg = a => sum(a)/a.length
const mae = rows => avg(rows.map(r=>Math.abs(r.y-r.p)))
const mid = a => [...a].sort((a,b)=>a-b)[Math.floor(a.length/2)]
const sd = a => Math.sqrt(avg(a.map(v=>(v-avg(a))**2)))
export const fmt = n => Number(n).toLocaleString('ko-KR',{maximumFractionDigits:2})
export const pct = n => (n>0?'+':'')+n.toFixed(1)+'%'
export const date = s => s.slice(0,4)+'.'+s.slice(4)
const diff = (before,after) => before===0 ? null : (1-after/before)*100
export function inspect(d){
  if(d.months.length!==34 || d.groups.length!==4 || new Set(d.groups).size!==4 ||
      d.months.some((s,i)=>s!==String(202401+Math.floor(i/12)*100+i%12)) ||
      d.panels.length!==6 || new Set(d.panels.map(p=>p.key)).size!==6) throw Error('월·구·유형 키가 올바르지 않습니다.')
  let count=0
  for(const panel of d.panels){
    if(panel.series.length!==4) throw Error('구 누락')
    for(const row of panel.series){
      if(row.length!==34 || row.some(([n,x])=>!Number.isInteger(n)||n<0||
          (n===0?x!==null:!Number.isFinite(x)||x<=0))) throw Error('월별 자료 형식 오류')
      if(panel.key.endsWith('-0')) count+=sum(row.map(x=>x[0]))
    }
  }
  for(const type of ['apt','villa']){
    const [all,small,large]=[0,1,2].map(i=>d.panels.find(p=>p.key===type+'-'+i).series)
    all.forEach((row,g)=>row.forEach(([n],t)=>{
      if(n!==small[g][t][0]+large[g][t][0]) throw Error('면적별 건수 오류')
    }))
  }
  if(count!==d.kept || count>d.raw) throw Error('원자료 건수 불일치')
  return count
}
// Only the first thirteen months set feasibility and topic rank.
export function discover(d,done=[]){
  inspect(d)
  return d.panels.flatMap(panel=>[0,1].map(metric=>{
    const cells=panel.series.flatMap(g=>g.slice(0,START-GAP+1))
    const n=sum(cells.map(x=>x[0])), low=Math.min(...cells.map(x=>x[0]))
    const key=panel.key+'-'+metric, title=panel.type+' '+(metric?'중위 단가':'거래량')+' 예측'
    const population=metric?'시세 조사팀':'거래 모니터링팀'
    const decision=metric?'추가 가격 조사가 필요한 지역 선별':'지역별 조사 인력 배분'
    const weights=[Math.min(40,Math.round(n/280)),Math.min(25,Math.floor(low/2)),panel.band==='전체 면적'?20:10,metric?10:15]
    const blocked=low<(metric?10:1)
    return {key,title,metric,band:panel.band,type:panel.type,panel:panel.key,n,low,weights,
      score:sum(weights),unit:metric?'만원/㎡':'건',population,decision,
      status:blocked?'표본 부족':done.includes(key)?'완료':'대기'}
  })).sort((a,b)=>b.score-a.score||a.key.localeCompare(b.key))
}
const label = {
  last:'최근 가용값',moving:'3개월 평균',season:'전년 동월',median:'3개월 중앙값',
  ridge:'릿지 회귀',smooth:'지수 평활',blend:'혼합 예측',bias:'잔차 보정'
}
export function name(spec){
  const s=label[spec.kind]
  if(spec.kind==='ridge')return s+' λ='+spec.lambda
  if(spec.kind==='smooth')return s+' α='+spec.alpha
  if(spec.kind==='blend')return s+' '+spec.weight*100+'% · '+name(spec.inner)
  if(spec.kind==='bias')return s+' '+spec.rate*100+'% · '+name(spec.inner)
  return s
}
// The learner only receives truncated arrays. An origin is two months after the last input.
function features(h){
  const v=h.at(-1), a=avg(h.slice(-3)), b=avg(h.slice(-6))
  return [1,(v-a)/a,(a-b)/b,(h.at(-2)-h.at(-3))/a,sd(h.slice(-3))/a]
}
function fit(hist,lambda){
  const k=features(hist[0]).length
  const mat=Array.from({length:k},(_,i)=>Array.from({length:k+1},(_,j)=>i===j?lambda:0))
  for(const series of hist){
    for(let t=7;t<series.length;t++){
      const pre=series.slice(0,t-GAP+1), x=features(pre)
      const y=series[t]/avg(pre.slice(-3))-1
      for(let i=0;i<k;i++){
        for(let j=0;j<k;j++)mat[i][j]+=x[i]*x[j]
        mat[i][k]+=x[i]*y
      }
    }
  }
  for(let i=0;i<k;i++){
    const pivot=mat[i][i]
    for(let j=i;j<=k;j++)mat[i][j]/=pivot
    for(let r=0;r<k;r++)if(i!==r){
      const c=mat[r][i]
      for(let j=i;j<=k;j++)mat[r][j]-=c*mat[i][j]
    }
  }
  return mat.map(row=>row[k])
}
export function predict(spec,hist){
  const base=hist.map(h=>avg(h.slice(-3)))
  switch(spec.kind){
    case 'last':return hist.map(h=>h.at(-1))
    case 'moving':return base
    case 'season':return hist.map(h=>h.at(-11))
    case 'median':return hist.map(h=>mid(h.slice(-3)))
    case 'smooth':return hist.map(h=>h.reduce((p,x)=>p*(1-spec.alpha)+x*spec.alpha))
    case 'ridge':{
      const beta=fit(hist,spec.lambda)
      return hist.map((h,i)=>Math.max(0,base[i]*(1+sum(features(h).map((x,j)=>x*beta[j])))))
    }
    case 'blend':return predict(spec.inner,hist).map((p,g)=>p*spec.weight+base[g]*(1-spec.weight))
    case 'bias':{
      const delta=hist.map(()=>0)
      const n=Math.min(3,hist[0].length-11-GAP+1)
      if(n<=0)return predict(spec.inner,hist)
      for(let back=1;back<=n;back++){
        const prev=predict(spec.inner,hist.map(h=>h.slice(0,-back-GAP+1)))
        prev.forEach((p,g)=>delta[g]+=(hist[g].at(-back)-p)/n)
      }
      return predict(spec.inner,hist).map((p,g)=>Math.max(0,p+spec.rate*delta[g]))
    }
    default:throw Error('미등록 예측 방식')
  }
}
export function evaluate(spec,series,from=START,to=END){
  const rows=[]
  for(let t=from;t<to;t++){
    const hist=series.map(g=>g.slice(0,t-GAP+1))
    const pred=predict(spec,hist)
    pred.forEach((p,g)=>{
      if(!Number.isFinite(p)||p<0||!(series[g][t]>0))throw Error('예측 또는 관측 누락')
      rows.push({t,g,cut:t-GAP,y:series[g][t],p})
    })
  }
  return {rows,mae:mae(rows),bias:avg(rows.map(r=>r.y-r.p)),by:series.map((_,i)=>mae(rows.filter(r=>r.g===i)))}
}
const grade=(a,b)=>({mae:b.mae,bias:b.bias,by:b.by,gain:diff(a.mae,b.mae),
  wins:b.by.filter((x,i)=>x<a.by[i]-1e-9).length,
  worst:Math.max(...b.by.map((v,i)=>(v-a.by[i])/(a.by[i]||1)))})
// Every worker returns structured evidence. Follow-up tasks use replies, not text parsing.
const workers={
  '기획':({topic:q})=>({text:q.decision+'을 위해 '+q.title+'을 검증합니다. 3개월 평균보다 MAE가 2% 이상 낮고 4개 구 중 3곳 이상 개선되고 어느 구도 15% 넘게 악화되지 않으면 채택 후보입니다.',target:q.key}),
  '데이터':({panel,metric})=>{
    const pre=panel.series.map(s=>s.slice(0,START-GAP+1))
    const values=pre.flat().map(r=>r[metric])
    const cv=avg(pre.map(s=>sd(s.map(r=>r[metric]))/avg(s.map(r=>r[metric]))))
    return {text:'초기 13개월의 구별 월 관측 52개를 점검했습니다. 범위 '+fmt(Math.min(...values))+'~'+fmt(Math.max(...values))+', 평균 변동계수 '+fmt(cv)+'입니다.',cv}
  },
  '개발':({cv,metric})=>{
    const specs=[{kind:'last'},{kind:'moving'},{kind:'season'},{kind:'ridge',lambda:1}]
    if(cv>.2 || metric===1)specs.push({kind:'median'})
    return {specs,text:'시점별 입력을 두 달 전까지 잘랐습니다. '+specs.map(name).join(', ')+'을 비교합니다.'}
  },
  '모델링':({series,specs})=>{
    const trials=specs.map(spec=>({spec,...evaluate(spec,series)}))
    const best=trials.reduce((a,b)=>b.mae<a.mae?b:a)
    return {trials,text:'이번 묶음에서 검증 MAE가 가장 낮은 방식은 '+name(best.spec)+'입니다. MAE는 '+fmt(best.mae)+'입니다.'}
  },
  '검증':({ref,trial,groups})=>{
    const stats=grade(ref,trial)
    const i=trial.by.indexOf(Math.max(...trial.by))
    const ok=stats.gain>=2 && stats.wins>=3 && stats.worst<=.15
    return {...stats,ok,focus:i,text:groups[i]+'의 절대오차가 가장 큽니다. 기준 대비 '+stats.wins+'개 구 개선, 평균 잔차 '+fmt(stats.bias)+'. '+(ok?'검증 조건 통과.':'일부 채택 조건을 충족하지 못했습니다.')}
  },
  '튜닝':({round,review,best})=>{
    if(round===1){
      const grid=(review.bias>0?[.15,.35,.55]:[.05,.2,.4,.7])
      return {text:'잔차 방향에 맞춰 평활 계수 '+grid.join(' / ')+'와 릿지 규제 강도 3개를 비교합니다.',
        specs:[...grid.map(alpha=>({kind:'smooth',alpha})),...[.1,10,100].map(lambda=>({kind:'ridge',lambda}))]}
    }
    if(round===2 && best.kind!=='moving'){
      return {text:'지역별 편차를 줄이기 위해 기준 예측에 '+name(best)+' 예측을 세 비율로 혼합합니다.',
        specs:[.25,.5,.75].map(weight=>({kind:'blend',inner:best,weight}))}
    }
    if(round===3 && ['moving','bias'].includes(best.kind))return {text:'이전 보정 결과를 확인했습니다. 반응 속도가 다른 평활 계수로 마지막 비교를 수행합니다.',specs:[.1,.25,.5].map(alpha=>({kind:'smooth',alpha}))}
    return {text:'이미 관측한 직전 최대 3개 잔차만으로 편향을 보정합니다. 미래 잔차는 사용하지 않습니다.',
      specs:[.15,.35,.6].map(rate=>({kind:'bias',inner:best,rate}))}
  }
}
export function plan(d,q,onEvent=()=>{},peer=null){
  const panel=d.panels.find(p=>p.key===q.panel)
  const series=panel.series.map(g=>g.slice(0,END).map(r=>r[q.metric]))
  if(series.some(g=>g.some(y=>!(y>0))))throw Error('관측 공백으로 보류')
  const events=[]
  function send(from,to,text,phase,reply=null){
    const event={id:events.length+1,from,to,text,phase,reply}
    events.push(event);onEvent(event)
    return event.id
  }
  function ask(to,msg,ctx,phase){
    const id=send('디렉터',to,msg,phase)
    const resp=workers[to](ctx)
    send(to,'디렉터',resp.text,phase,id)
    return resp
  }
  ask('기획',q.title+'을 선정했습니다. 우선순위 '+q.score+'점입니다. 비교 기준과 의사결정을 명시하세요.',{topic:q},'기획')
  const check=send('디렉터','검증','첫 최종 예측 시점에 사용할 수 있는 검증 자료의 마지막 달을 확인하세요.','시점 감사')
  const cut=TEST-GAP
  if(END-1>cut)throw Error('모델 선택 시점이 첫 예측 시점보다 늦습니다.')
  const request=send('검증','디렉터',date(d.months[TEST])+' 예측에는 '+date(d.months[cut])+'까지의 실적만 사용 가능합니다. 직전 달은 검증에서 제외하세요.','시점 감사',check)
  send('디렉터','데이터',date(d.months[TEST-1])+'월은 완충 기간으로 두고 검증 표본을 '+((END-START)*d.groups.length)+'개로 고정합니다.','시점 감사',request)
  const eda=ask('데이터','초기 표본의 결측과 구별 변동 폭을 확인하세요.',{panel,metric:q.metric},'EDA')
  let {specs}=ask('개발','변동계수 '+fmt(eda.cv)+'에 맞는 비교군과 시차 피처를 구성하세요.',{...eda,metric:q.metric},'코드')
  if(peer){
    if(peer.topic!==q.key||!Array.isArray(peer.exchange)||peer.exchange.length>10||!Array.isArray(peer.models)||peer.models.length>5)throw Error('검토안 구조 오류')
    const roles=['디렉터','모델링','검증','기획','데이터','개발','튜닝']
    for(const [from,to,text] of peer.exchange){
      if(!roles.includes(from)||!roles.includes(to)||typeof text!=='string'||text.length>450||/[<>\r\n]/.test(text))throw Error('검토 문구 오류')
      send(from,to,text,'AI 검토 요약')
    }
    for(const item of peer.models){
      const {kind,alpha,lambda}=item
      if(kind==='smooth'&&Number.isFinite(alpha)&&alpha>0&&alpha<=1)specs.push({kind,alpha})
      else if(kind==='ridge'&&Number.isFinite(lambda)&&lambda>=.01&&lambda<=1000)specs.push({kind,lambda})
      else if(['median','season','moving','last'].includes(kind))specs.push({kind})
      else throw Error('지원하지 않는 제안')
    }
    specs=[...new Map(specs.map(x=>[name(x),x])).values()]
  }
  const trials=[],seen=new Set()
  let ref,best,review,incumbent
  for(let round=0;round<=3;round++){
    specs=specs.filter(s=>!seen.has(name(s)))
    if(!specs.length)break
    const {trials:batch}=ask('모델링',specs.length+'개 사양을 13개 월별 검증 시점에서 실행하세요.',{series,specs},round?'재실험':'학습')
    ref??=batch.find(t=>t.spec.kind==='moving')
    incumbent??=ref
    for(const trial of batch){
      seen.add(name(trial.spec))
      const score=grade(ref,trial)
      trials.push({round,spec:trial.spec,name:name(trial.spec),...score})
      if(!best||trial.mae<best.mae)best=trial
      if(score.gain>=2&&score.wins>=3&&score.worst<=.15&&trial.mae<incumbent.mae)incumbent=trial
    }
    review=ask('검증',name(best.spec)+'의 지역별 오차와 잔차 편향을 검토하세요.',{ref,trial:best,groups:d.groups},'검증')
    if(round===3 || (round>=2 && review.ok && review.wins===4 && Math.abs(review.bias)<review.mae*.1)) break
    const goal=review.worst>.15?'특정 구의 악화를 완화하세요.':Math.abs(review.bias)>.1*review.mae?'평균 잔차를 줄이세요.':'MAE를 낮출 대안을 비교하세요.'
    specs=ask('튜닝',d.groups[review.focus]+' 오차 '+fmt(review.by[review.focus])+'. '+goal,{round:round+1,review,best:best.spec},'수정 '+(round+1)).specs
  }
  send('디렉터','검증','선택 모델은 '+name(incumbent.spec)+'입니다. 검증 MAE '+fmt(incumbent.mae)+'. 최종 6개월은 평가에만 사용하세요.','모델 고정')
  return {events,trials,cv:eda.cv,chosen:incumbent.spec,valid:incumbent.mae,refValid:ref.mae}
}
export function run(d,key,done=[],onEvent=()=>{},peer=null){
  const queue=discover(d,done)
  const q=queue.find(p=>key?p.key===key:p.status==='대기')
  if(!q||q.status==='표본 부족')throw Error('실행 가능한 후보가 없습니다.')
  const p=plan(d,q,onEvent,peer)
  const s=d.panels.find(a=>a.key===q.panel).series.map(g=>g.map(x=>x[q.metric]))
  const count=sum(d.panels.find(a=>a.key===q.panel).series.flat().map(v=>v[0]))
  const score=(spec)=>evaluate(spec,s,TEST,d.months.length)
  const ref=score({kind:'moving'}), final=score(p.chosen),last=score({kind:'last'})
  const stats=grade(ref,final)
  const group=d.groups.map((g,i)=>({g,base:ref.by[i],selected:final.by[i],gain:diff(ref.by[i],final.by[i])}))
  const decision=p.chosen.kind==='moving'?'기준 유지':stats.gain>=2&&stats.wins>=3&&stats.worst<=.15?'후속 검증 권고':'도입 보류'
  const rows=(lower,upper)=>{
    const a=evaluate({kind:'moving'},s,lower,upper),b=evaluate(p.chosen,s,lower,upper)
    return b.rows.map((r,i)=>({...r,month:d.months[r.t],group:d.groups[r.g],base:a.rows[i].p,split:r.t<TEST?'validation':'test'}))
  }
  const data=rows(START,END).concat(final.rows.map((r,i)=>({...r,month:d.months[r.t],group:d.groups[r.g],base:ref.rows[i].p,split:'test'})))
  if(data.some(r=>r.cut>r.t-GAP)||data.length!==76 || data.filter(r=>r.split==='validation').at(-1).t>data.find(r=>r.split==='test').cut)throw Error('시점 검증 실패')
  const log=(from,to,text,phase,reply=null)=>{
    const e={id:p.events.length+1,from,to,text,phase,reply}
    p.events.push(e);onEvent(e)
  }
  log('검증','디렉터','마지막 6개월의 24개 구·월 평가를 마쳤습니다. 기준 MAE '+fmt(ref.mae)+', 선택 MAE '+fmt(final.mae)+'. '+stats.wins+'곳에서 감소했습니다.','최종 평가',p.events.length)
  log('디렉터','보고',decision+'. 지역별 편차와 한계를 3C4P와 What · How · Why로 보고하세요.','보고')
  const out={version:VERSION,rev:d.rev,topic:{...q,status:"완료"},count,...p,model:name(p.chosen),data,group,decision,
    final:{...stats,baseline:ref.mae,last:last.mae},months:d.months,groups:d.groups}
  out.report=report(out)
  log('보고','디렉터',out.report.what,'완료',p.events.length)
  return out
}
function report(r){
  const q=r.topic,f=r.final,u=q.unit
  const worst=[...r.group].sort((a,b)=>b.selected-a.selected)[0]
  const delta=f.baseline-f.mae
  const result=Math.abs(delta)<1e-8?'3개월 평균과 같습니다':'3개월 평균보다 '+fmt(Math.abs(delta))+u+'('+Math.abs(f.gain).toFixed(1)+'%) '+(delta>0?'작습니다':'큽니다')
  const what='서울 4개 구 '+q.type+'('+q.band+')의 '+(q.metric?'월별 ㎡당 중위 거래 단가를':'월 거래 건수를')+' 예측했습니다. 최종 MAE는 '+fmt(f.mae)+u+'입니다. '+(r.chosen.kind==='moving'?'3개월 평균을 유지했습니다.':'오차는 '+result+'.')
  const how='두 달 전까지의 값으로 시점을 한 달씩 옮겨 '+r.trials.length+'개 사양을 비교했습니다. 검증 52개 구·월에서 선택한 모델은 '+r.model+'입니다. 2026년 5~10월 24개 구·월에 적용했습니다.'
  const best=r.trials.reduce((a,b)=>a.mae<b.mae?a:b)
  const why='목표는 '+q.decision+'입니다. '+(r.chosen.kind==='moving'?best.spec.kind==='moving'?'검증에서 3개월 평균을 앞선 후보가 없었습니다. ':'검증 최저 오차 후보의 감소율은 '+pct(best.gain)+'였고 '+best.wins+'개 구에서 감소했습니다. 채택 기준에는 미달했습니다. ':'최종 평가에서 '+f.wins+'개 구의 오차가 줄었습니다. '+(f.wins<3?'최소 3개 구 개선 조건에 미달했습니다. ':f.worst>.15?'한 지역 이상에서 오차 증가가 15%를 넘었습니다. ':f.gain<2?'개선율이 2% 미만입니다. ':'' ))+worst.g+'에서 가장 큰 평균 절대오차('+fmt(worst.selected)+u+')가 나타났습니다. 결론은 ‘'+r.decision+'’입니다.'
  return {what,how,why,cards:[
    ['Customer','고객',q.population+'이 '+q.decision+'에 사용할 추정치가 필요합니다.'],
    ['Company','보유 역량','UrbanLens에서 정제한 실거래를 4개 구별 월 단위로 집계했습니다. '+fmt(r.count)+'건을 사용했습니다.'],
    ['Competitor','비교 기준','두 달 전 값 유지 MAE '+fmt(f.last)+u+', 가용 3개월 평균 MAE '+fmt(f.baseline)+u+'입니다.'],
    ['Product','산출물',r.model+'의 월별 예측표, 검증 기록 및 재현 코드를 남겼습니다.'],
    ['Place','적용 지점',worst.g+'의 지역별 편차를 우선 재검토합니다. 4개 구 바깥으로 일반화하지 않습니다.'],
    ['Price','효율','평균 절대오차는 '+result+'. 인건비와 매출 효과는 측정하지 않았습니다.'],
    ['Promotion','전달','구별 오차표와 재현 코드를 공유하고 다음 관측 기간에 같은 기준으로 재검증합니다.']
  ],limits:'정제 스냅샷을 사용한 과거 모의 실험입니다. 당시의 지연 신고·취소 이력은 복원되지 않습니다. 최종 기간은 6개월로 짧고 구별 관측이 연관될 수 있어 통계적 유의성이나 실제 비용 절감을 주장할 수 없습니다.'+(q.metric?' 거래 주택 구성의 변화가 단가에 영향을 줄 수 있습니다.':'')}
}
export function csv(r){
  return 'month,district,split,input_through,actual,baseline,prediction,absolute_error\n'+r.data.map(x=>
    [x.month,x.group,x.split,r.months[x.cut],x.y,x.base,x.p,Math.abs(x.y-x.p)].join(',')).join('\n')+'\n'
}
export function markdown(r){
  const a=r.report
  return ['# '+r.topic.title+' · '+r.topic.band,'**'+r.decision+'**','## What',a.what,'## How',a.how,'## Why',a.why,'## 3C4P',
    ...a.cards.map(([n,k,v])=>'**'+n+' · '+k+'**  '+v),'## 최종 평가 · MAE ('+r.topic.unit+')',
    ['| 지역 | 3개월 평균 | '+r.model+' | 오차 감소율 |','|---|---:|---:|---:|',...r.group.map(x=>'| '+x.g+' | '+fmt(x.base)+' | '+fmt(x.selected)+' | '+pct(x.gain)+' |')].join('\n'),
    '## 해석 범위',a.limits,'자료는 [UrbanLens 매매 정제본](https://github.com/ruke1018/urbanlens/blob/'+r.rev+'/data/processed/sales_clean_pilot.csv)을 사용했습니다. 서울 열린데이터광장 OA-21275 기반입니다.',
    '## 업무 기록',r.events.map(e=>e.id+'. **'+e.from+' → '+e.to+'** '+e.text).join('\n')].join('\n\n')+'\n'
}
