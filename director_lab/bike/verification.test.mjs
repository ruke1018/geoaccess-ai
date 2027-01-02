import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {Script} from 'node:vm'
import {readData,select,rows,ids} from './forecast.mjs'
import {readDays,replay} from './policy.mjs'
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8')
const load=()=>readData(read('data/demand.csv'),read('data/boost.csv'))
const experiment=JSON.parse(read('../results/seoul-bike/experiment.json'))
test('bike: unique complete hours, valid station keys and candidate counts',()=>{
  const input=load()
  assert.equal(input.x.length,1086)
  assert.equal(input.boost.length,2730)
  assert.deepEqual(experiment.sites.map(s=>s.id),ids)
  assert.throws(()=>readData(read('data/demand.csv').replace('01T06','01T05'),read('data/boost.csv')))
  assert.throws(()=>readData(read('data/demand.csv'),read('data/boost.csv').split('\n').slice(1).join('\n')))
})
test('bike: May and June cannot alter April selection, even by changing cached model output',()=>{
  const a=load(), b=load()
  for(const row of b.x.slice(120*6))row.fill(12000)
  for(const row of b.boost.slice(30*30))row.fill(15000)
  assert.deepEqual(select(a),select(b))
  assert.equal(select(a).chosen,5)
  assert.deepEqual(rows(a,120,121)[0].pred,rows({...b,boost:a.boost},120,121)[0].pred)
})
test('bike: independently recompute holdout MAE, improvement and positive-only sample',()=>{
  const all=read('../results/seoul-bike/predictions.csv').trim().split(/\r?\n/).slice(1).map(l=>l.split(','))
  assert.equal(all.length,1830)
  assert.equal(new Set(all.map(r=>r.slice(0,3).join('/'))).size,1830)
  assert.ok(all.every(r=>r[0]>='2026-05-01'&&r[0]<='2026-06-30'))
  const errors=k=>all.reduce((v,row)=>v+Math.abs(+row[3]-row[k]),0)/all.length
  const f=experiment.forecast
  assert.ok(Math.abs(errors(5)-f.ref.mae)<1e-6)
  assert.ok(Math.abs(errors(6)-f.selected.mae)<1e-6)
  assert.equal(all.filter(r=>Number(r[3])>0).length,1454)
  assert.equal(f.wins,6)
})
test('bike: a failed trip cannot create a phantom return and moves have a lead time',()=>{
  const day=readDays('header\n1,15,0,80,1\n1,150,1,-1,-1\n1,700,1,-1,-1')[0]
  const zeros=[0,0,0,0,0,0]
  assert.equal(replay(day,zeros,()=>0).misses,3)
  const actual=replay(day,[4,0,0,0,0,0],(_,t)=>t===0?1:0,1,0,true)
  assert.equal(actual.moved,3)
  // A trip from station 0 succeeds at 15s, then its bike serves the 150s request.
  assert.equal(actual.misses,0)
  const other=readDays('header\n1,150,1,-1,-1\n1,700,1,-1,-1')[0]
  assert.equal(replay(other,[4,0,0,0,0,0],()=>1,1,0,true).misses,1)
})
test('bike: no recorded demand on April 23, same replay requests and bounded truck capacity',()=>{
  const days=readDays(read('data/events.csv'))
  assert.equal(days[22].requests,0)
  assert.equal(days.slice(21).reduce((s,d)=>s+d.requests,0),486)
  for(const line of read('../results/seoul-bike/dispatch.csv').trim().split(/\r?\n/).slice(1)){
    const [date,,n,lost,calls,moved,cost]=line.split(',')
    assert.equal(+n,days[+date.slice(-2)-1].requests)
    assert.ok(+calls<=2 && +moved<=3*Number(calls))
    assert.equal(+cost,+lost+.5*calls)
  }
  assert.equal(experiment.policy.strict,false)
  assert.equal(experiment.policy.control,2)
})
test('bike: portable HTML contains the same experiment and a valid script',()=>{
  const page=read('../web/bike.html')
  assert.ok(!page.includes('/*DATA*/null'))
  const script=page.split('<script>')[1].split('</script>')[0]
  new Script(script)
  assert.ok(script.includes(JSON.stringify(experiment.policy.scores)))
})
