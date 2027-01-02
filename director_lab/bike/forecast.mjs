// Replay hourly forecasts with the Director Lab baseline workers and the ML worker.
import {predict} from '../web/engine.mjs'
import assert from 'node:assert/strict'
export const sum = a => a.reduce((s,n)=>s+n,0)
export const mean = a => sum(a)/a.length
export const gain = (old,now) => old===0 ? null : 100*(old-now)/old
export const ids = [143,146,148,207,217,221]
export const names = ['동요일 3주 평균','지난주 같은 시각','동요일 3주 중앙값','평일·주말 평균',
  'LightGBM 포아송','LightGBM 절대오차','LightGBM 제곱오차','혼합 50%','혼합 75%']
const date = d => new Date(Date.UTC(2026,0,1+d)).toISOString().slice(0,10)
const parse = s => s.trim().split(/\r?\n/).map(l=>l.split(','))
const specs = [{kind:'moving'},{kind:'last'},{kind:'median'}]
export function readData(raw, ml) {
  const lines=parse(raw)
  assert.deepEqual(lines.shift(),['hour',...ids.map(String)])
  assert.equal(lines.length,181*6)
  const x=lines.map(([ts,...a],i)=>{
    assert.equal(ts,date(Math.floor(i/6))+'T'+String(i%6+5).padStart(2,'0'))
    const v=a.map(Number)
    assert.ok(v.length===6 && a.every(s=>/^\d+$/.test(s)))
    return v
  })
  const boost=parse(ml).map(a=>a.map(Number))
  assert.equal(boost.length,91*5*6)
  assert.ok(boost.every(v=>v.length===3 && v.every(y=>Number.isFinite(y)&&y>=0)))
  return {x,boost}
}

export function rows({x,boost},from,to){
  const out=[]
  for(let d=from;d<to;d++)for(let h=1;h<=5;h++){
    const hist=ids.map((_,i)=>[21,14,7].map(lag=>x[(d-lag)*6+h][i]))
    const base=specs.map(s=>predict(s,hist))
    const similar=Array.from({length:28},(_,k)=>d-k-1).filter(j=>((j+3)%7<5)===((d+3)%7<5))
    ids.forEach((id,i)=>{
      const ml=boost[((d-90)*5+h-1)*6+i]
      const pred=[...base.map(b=>b[i]),mean(similar.map(j=>x[j*6+h][i])),...ml]
      for(const w of [.5,.75])pred.push(w*ml[0]+(1-w)*pred[3])
      out.push({day:date(d),hour:h+5,id,i,y:x[d*6+h][i],pred})
    })
  }
  return out
}
export function grade(data,model) {
  const e=a=>mean(a.map(r=>Math.abs(r.y-r.pred[model])))
  const by=ids.map((_,i)=>e(data.filter(r=>r.i===i)))
  return {name:names[model],mae:e(data),by,positive:e(data.filter(r=>r.y>0)),
    peak:e(data.filter(r=>r.hour===8)),bias:mean(data.map(r=>r.pred[model]-r.y)),
    wape:100*e(data)/mean(data.map(r=>r.y))}
}
export function select(input) {
  const valid=rows(input,90,120)
  const trials=names.map((_,i)=>grade(valid,i))
  const ref=trials[0]
  let chosen=0
  for(const [i,t] of trials.entries()){
    t.wins=t.by.filter((m,j)=>m<ref.by[j]).length
    t.worst=Math.max(...t.by.map((m,j)=>-gain(ref.by[j],m)))
    t.ok=gain(ref.mae,t.mae)>=2 && t.wins>=4 && t.worst<=15
    if(t.ok && t.mae<trials[chosen].mae)chosen=i
  }
  return {chosen,trials}
}

// Paired circular 7-day blocks retain within-day spatial dependence and weekly rhythms.
function interval(data,model) {
  const pairs = []
  for(let offset=0;offset<data.length;offset+=30){
    const block=data.slice(offset,offset+30)
    pairs.push([0,model].map(m=>sum(block.map(r=>Math.abs(r.y-r.pred[m])))))
  }
  let seed=9173
  const dist=Array.from({length:4000},()=>{
    let u=0,v=0
    for(let k=0;k<pairs.length;k+=7){
      seed=(Math.imul(1664525,seed)+1013904223)>>>0
      const pos=Math.floor(seed/4294967296*pairs.length)
      for(let j=0;j<7&&k+j<pairs.length;j++){
        const [a,b]=pairs[(pos+j)%pairs.length];u+=a;v+=b
      }
    }
    return gain(u,v)
  }).sort((a,b)=>a-b)
  return [dist[100],dist[3899]]
}
export function evaluate(input,choice) {
  const test=rows(input,120,181)
  const ref=grade(test,0), selected=grade(test,choice.chosen)
  const by=selected.by.map((a,i)=>gain(ref.by[i],a))
  const wins=by.filter(v=>v>0).length
  const delta=gain(ref.mae,selected.mae)
  const all=input.x.filter((_,i)=>i%6!==0).flat()
  const totals=ids.map((id,j)=>sum(input.x.filter((_,i)=>i%6!==0).map(a=>a[j])))
  const stats={...choice,ref,selected,wins,delta,by,totals,zero:all.filter(z=>!z).length,
    interval:interval(test,choice.chosen),weekday:grade(test,3),
    volume:sum(all),n:test.length,positiveN:test.filter(r=>r.y>0).length,
    holdout:sum(test.map(r=>r.y)),ok:delta>=2&&wins>=4&&Math.min(...by)>=-15}
  const table=['day,hour,station,actual,assumed_zero,baseline,selected,abs_error']
  for(const r of test) {
    const v=r.pred[choice.chosen]
    table.push([r.day,r.hour,r.id,r.y,Number(r.y===0),r.pred[0].toFixed(6),v.toFixed(6),Math.abs(v-r.y).toFixed(6)].join(','))
  }
  return {stats, csv:table.join('\n')+'\n'}
}
