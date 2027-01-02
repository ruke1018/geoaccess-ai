import {test} from 'node:test'
import './bike/verification.test.mjs'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import {execFileSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {run,plan,predict,discover,inspect,csv,markdown} from './web/engine.mjs'
const load=f=>JSON.parse(fs.readFileSync(new URL(f,import.meta.url),'utf8'))
const d=load('web/panel.json')
const topics=discover(d)
const record=run(d)
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-6,a+' != '+b)
test('source rows, coverage and topic rank',()=>{
  assert.equal(inspect(d),49641)
  assert.equal(record.count,32562)
  assert.equal(topics[0].key,'apt-0-0')
  assert.equal(topics.length,12)
  assert.equal(topics.filter(q=>q.status==='표본 부족').length,2)
  assert.throws(()=>run(d,'villa-2-1'))
  assert.equal(run(d,null,[topics[0].key]).topic.key,'apt-0-1')
  assert.throws(()=>run(d,null,topics.map(q=>q.key)))
})
test('reject incorrect partitions, missing months, invalid data and unknown specs',()=>{
  for (const mutate of [x=>x.months.reverse(),x=>x.panels[0].series[1].pop(),x=>x.panels[1].series[1][0][0]++,x=>x.panels[2].series[1][5][1]=NaN]){
    const x=structuredClone(d);mutate(x);assert.throws(()=>inspect(x))
  }
  assert.throws(()=>predict({kind:'unknown'},[]))
})
test('each eligible validation job runs with finite metrics, including short seasonal history',()=>{
  for(const q of topics.filter(x=>x.status==='대기')){
    const a=plan(d,q)
    assert.ok(a.trials.every(x=>Number.isFinite(x.mae)&&x.round<=3))
    assert.ok(a.trials.some(x=>x.round>0))
    assert.equal(a.trials.length,new Set(a.trials.map(t=>t.name)).size)
  }
})
test('time embargo and out-of-time isolation',()=>{
  const alt=structuredClone(d)
  for(const p of alt.panels)for(const g of p.series)for(let i=27;i<34;i++) {
    g[i][0]*=3
    if(g[i][1])g[i][1]*=3
  }
  alt.kept=alt.panels.filter(p=>p.key.endsWith('-0')).flatMap(p=>p.series.flat()).reduce((s,r)=>s+r[0],0)
  alt.raw=alt.kept+2000
  assert.deepEqual(discover(d),discover(alt))
  for(const q of topics.filter(x=>x.status==='대기')){
    assert.deepEqual(plan(d,q),plan(alt,q))
  }
  const v=record.data.filter(r=>r.split==='validation'),h=record.data.filter(r=>r.split==='test')
  assert.equal(v.length,52);assert.equal(h.length,24)
  assert.equal(v.at(-1).t,h[0].cut)
  assert.equal(h[0].month,'202605')
  assert.equal(h[0].p,run(alt).data.find(r=>r.split==='test').p)
  assert.ok(record.data.every(r=>r.t-r.cut===2))
})
test('independent reference MAE, decision and baseline comparisons',()=>{
  near(record.refValid,154.1730769230769)
  near(record.final.mae,98.91666666666667)
  near(record.final.last,100.375)
  near(run(d,'apt-0-1').refValid,100.4708333333)
  assert.equal(record.decision,'기준 유지')
  assert.ok(record.trials.some(t=>t.gain>0&&t.gain<2))
})
test('feedback and escalation use evidence, round cap, no unsafe directives',()=>{
  const calls=[]
  const peer={topic:topics[0].key,exchange:[],models:[{kind:'smooth',alpha:.257}]}
  const a=run(d,null,[],e=>calls.push(e),peer)
  assert.deepEqual(calls,a.events)
  assert.ok(a.trials.some(t=>t.spec.alpha===.257))
  assert.ok(a.events.some(e=>e.from==='튜닝'&&e.reply))
  assert.ok(a.events.every((e,i)=>e.id===i+1 && (!e.reply||e.reply<e.id)))
  for(const m of [{kind:'exec'},{kind:'smooth',alpha:-1},{kind:'ridge',lambda:0}])
    assert.throws(()=>run(d,null,[],()=>{},{...peer,models:[m]}))
  assert.throws(()=>run(d,null,[],()=>{},{...peer,topic:'other'}))
})
test('machine and human reports agree',()=>{
  assert.equal(csv(record).trim().split('\n').length,77)
  assert.equal(record.report.cards.length,7)
  for(const h of ['What','How','Why','3C4P'])assert.ok(markdown(record).includes('## '+h))
})
test('generated project code exactly replays each published forecast',()=>{
  for(const item of load('web/registry.json').projects){
    const path='results/'+item.key+'/'
    const out=execFileSync(process.execPath,[fileURLToPath(new URL(path+'predict.mjs',import.meta.url))],{encoding:'utf8'}).trim().split('\n').map(JSON.parse)
    assert.equal(out.length,6)
    const result=load(path+'experiment.json')
    assert.deepEqual(out.flatMap(m=>m.pred),result.data.filter(r=>r.split==='test').map(r=>r.p))
  }
})
