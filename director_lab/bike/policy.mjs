// Historical request replay, not a reconstruction of actual operations or latent demand.
import assert from 'node:assert/strict'
import {ids,sum} from './forecast.mjs'

const maxCalls = 2, cost = 0.5, delay=600, cap=3
export const methodNames=['무이동','재고 균등화','수요예측 규칙','고정 시간표','Q-learning','6대 추가·무이동']
const routes=[null]
for(let i=0;i<6;i++)for(let j=0;j<6;j++)
  if(i!==j && Math.floor(i/3)===Math.floor(j/3))routes.push([i,j])

export function readDays(text){
  const days=Array.from({length:30},(_,k)=>({
    day:k+1,weekend:k%7===0||k%7===6, hours:Array.from({length:5},()=>[]),requests:0, count:0
  }))
  for(const row of text.trim().split(/\r?\n/).slice(1)){
    assert.ok(/^\d+(,-?\d+){4}$/.test(row))
    const [n,a,i,b,j]=row.split(',').map(Number), day=days[n-1]
    assert.ok(day && (i>=0||j>=0))
    assert.ok(a<0||b<0||a<=b)
    const id=day.count++
    for(const [s,station,delta] of [[a,i,-1],[b,j,1]]){
      if(s===-1 && station===-1)continue
      assert.ok(s>=0&&s<18000&&station>=0&&station<6)
      day.hours[Math.floor(s/3600)].push({s:s%3600,station,delta,id})
      if(delta===-1)day.requests++
    }
  }
  for(const day of days)for(const events of day.hours)events.sort((a,b)=>a.s-b.s||a.delta-b.delta||a.id-b.id)
  return days
}
function available(x,a) {
  return a===0 ? 0 : Math.min(cap,Math.max(x.stock[routes[a][0]]-1,0))
}
const zero=()=>Array(6).fill(0)
function reset(day,docks,ratio,extra) {
  const stock=docks.map(d=>Math.round(d*ratio)+extra)
  return {stock,calls:0,moved:0,misses:0,skipped:new Uint8Array(day.count),by:zero(),
    log:[],initial:sum(stock),net:0}
}
// Transfer debited now, usable after 10 min. Only a fulfilled internal trip can create a return.
function step(day,x,t,a,trace=false) {
  const before=x.misses, qty=available(x,a)
  const [from,to]=routes[a]??[-1,-1]
  if(qty){
    assert.ok(x.calls<maxCalls)
    x.calls++;x.moved+=qty;x.stock[from]-=qty
    if(trace)x.log.push({hour:t+6,from:ids[from],to:ids[to],qty})
  }
  let moving=qty
  for(const e of day.hours[t]){
    if(moving && e.s>=delay){x.stock[to]+=moving;moving=0}
    if(e.delta===1){
      if(!x.skipped[e.id]){x.stock[e.station]++;x.net++}
    }else if(x.stock[e.station]>0){
      x.stock[e.station]--;x.net--
    }else{
      x.misses++;x.by[e.station]++;x.skipped[e.id]=1
    }
  }
  if(moving)x.stock[to]+=moving
  if(trace)assert.ok(sum(x.stock)===x.initial+x.net && Math.min(...x.stock)>=0)
  return x.misses-before
}
export function replay(day,docks,policy,ratio=.5,extra=0,trace=false) {
  const x=reset(day,docks,ratio,extra)
  for(let t=0;t<5;t++){
    const a=x.calls===maxCalls?0:policy(x,t,day.weekend)
    step(day,x,t,a,trace)
  }
  return {day:day.day,requests:day.requests,misses:x.misses,calls:x.calls,moved:x.moved,
    loss:x.misses+cost*x.calls,by:x.by,log:x.log}
}
function profile(train){
  // Expected peak within-hour inventory draw, learned without validation days.
  return [false,true].map(w=>{
    const days=train.filter(d=>d.weekend===w)
    return Array.from({length:5},(_,t)=>{
      const peak=zero()
      for(const day of days){
        const net=zero(), m=zero()
        for(const e of day.hours[t]){net[e.station]-=e.delta;m[e.station]=Math.max(m[e.station],net[e.station])}
        m.forEach((n,i)=>peak[i]+=n/days.length)
      }
      return peak
    })
  })
}
function greedy(docks,prior){
  return (x,t,w)=>{
    const loss=(i,n)=>prior ? Math.max(0,prior[Number(w)][t][i]-n) : (n-docks[i]/2)**2/docks[i]
    let best=0,score=prior?cost:0
    for(let a=1;a<routes.length;a++){
      const [i,j]=routes[a],n=available(x,a),u=x.stock[i],v=x.stock[j]
      const delta=loss(i,u)+loss(j,v)-loss(i,u-n)-loss(j,v+n)
      if(delta>score){score=delta;best=a}
    }
    return best
  }
}
function fixed(train,docks){
  const seq=Array(5).fill(0)
  let best=seq.slice(),score=Infinity,checks=0
  function visit(t,left){
    if(t===5){
      const loss=sum(train.map(d=>replay(d,docks,(_,h)=>seq[h]).loss))
      if(loss<score){best=seq.slice();score=loss}
      checks++;return
    }
    for(let a=0;a<(left?routes.length:1);a++){
      seq[t]=a;visit(t+1,left-Number(a!==0))
    }
  }
  visit(0,maxCalls)
  return {policy:(_,t,w)=>w?0:best[t],schedule:best.map(a=>routes[a]?.map(i=>ids[i])??null),checks}
}
function learn(days,docks,fee,seed){
  const rng=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296)
  const q=new Map(), visits=new Map(), episodes=12000
  const state=(x,t,w)=>{
    let mask=0
    for(let j=0;j<6;j++)if(x.stock[j]<=3)mask|=1<<j
    return ((t*2+Number(w))*3+x.calls)*64+mask
  }
  const valid=(x,a)=>a===0 || (x.calls<maxCalls && available(x,a)>0)
  function pick(x,values){
    let best=0
    if(values)for(let i=1;i<routes.length;i++)if(valid(x,i)&&values[i]>values[best]+1e-10)best=i
    return best
  }
  for(let k=0;k<episodes;k++){
    const day=days[Math.floor(rng()*days.length)],w=day.weekend,x=reset(day,docks,.5,0)
    for(let t=0;t<5;t++){
      const s=state(x,t,w)
      if(!q.has(s)){q.set(s,new Float64Array(routes.length));visits.set(s,new Uint32Array(routes.length))}
      const v=q.get(s)
      let a=pick(x,v)
      if(rng()<.50-.44*k/episodes && x.calls<maxCalls){
        do{a=Math.floor(rng()*routes.length)}while(!valid(x,a))
      }
      const reward=-step(day,x,t,a)-fee*Number(a!==0)
      const u=t===4?undefined:q.get(state(x,t+1,w))
      const target=reward+(u?u[pick(x,u)]:0)
      const n=++visits.get(s)[a]
      v[a]+=(target-v[a])/Math.pow(n,.65)
    }
  }
  return {policy:(x,t,w)=>pick(x,q.get(state(x,t,w))),states:q.size,episodes}
}
export function total(rows){
  const add=k=>sum(rows.map(r=>r[k]))
  return {requests:add('requests'),misses:add('misses'),calls:add('calls'),moved:add('moved'),loss:add('loss'),
    by:ids.map((_,i)=>sum(rows.map(r=>r.by[i])))}
}
export function fitPolicies(days,docks){
  assert.ok(days.length===21 && days.at(-1).day===21 && days.every(d=>d.requests>0))
  const train=days.slice(0,14),valid=days.slice(14)
  const calendar=fixed(train.filter(d=>!d.weekend),docks)
  const candidates=[.25,.5,1].map(fee=>{
    const fit=learn(train,docks,fee,777)
    return {...fit,fee,validation:total(valid.map(d=>replay(d,docks,fit.policy)))}
  })
  const chosen=candidates.reduce((a,b)=>a.validation.loss<=b.validation.loss?a:b)
  const policies=[()=>0,greedy(docks),greedy(docks,profile(train)),calendar.policy,chosen.policy,()=>0]
  const validation=policies.map((p,i)=>total(valid.map(d=>replay(d,docks,p,.5,Number(i===5)))))
  let control=0
  for(let k=1;k<=3;k++)if(validation[k].loss<validation[control].loss)control=k
  return {policies,control,validation,fee:chosen.fee,schedule:calendar.schedule,checks:calendar.checks,
    trials:candidates.map(({fee,validation,episodes,states})=>({fee,validation,episodes,states}))}
}
export function evaluatePolicies(days,docks,fit){
  const {policies,...summary}=fit
  const hold=days.slice(21),valid=hold.filter(d=>d.requests>0)
  const run=(ratio,trace=false)=>policies.map((p,i)=>valid.map(d=>replay(d,docks,p,ratio,Number(i===5),trace)))
  const records=run(.5,true)
  const scores=records.map(total)
  const sensitivity=[.3,.5,.7].map(ratio=>({ratio,scores:run(ratio).map(total)}))
  const c=summary.control
  const diff=records[c].map((r,i)=>r.loss-records[4][i].loss)
  const wins=diff.filter(v=>v>0).length
  const strict=scores[4].loss<scores[c].loss && wins>valid.length/2 &&
    sensitivity.every(s=>s.scores[4].loss<=s.scores[c].loss)
  const csv=['day,policy,requests,unserved,calls,moved,loss,actions']
  for(const [i,rs] of records.entries())for(const r of rs){
    const actions=r.log.map(a=>a.hour+'h '+a.from+'>'+a.to+' x'+a.qty).join(' / ')
    csv.push(['2018-04-'+r.day,methodNames[i],r.requests,r.misses,r.calls,r.moved,r.loss,actions].join(','))
  }
  const stats={...summary,days:valid.length,omitted:hold.filter(d=>!d.requests).map(d=>d.day),
    scores,wins,ties:diff.filter(v=>v===0).length,sensitivity,strict,
    daily:valid.map((d,k)=>[d.day,...records.map(rs=>rs[k].misses)])}
  return {stats,csv:csv.join('\n')+'\n'}
}
