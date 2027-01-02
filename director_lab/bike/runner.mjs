import fs from 'node:fs'
import {fileURLToPath} from 'node:url'
import {createHash} from 'node:crypto'
import {execFileSync} from 'node:child_process'
import assert from 'node:assert/strict'
import {readData,select,evaluate,ids} from './forecast.mjs'
import {readDays,fitPolicies,evaluatePolicies,methodNames} from './policy.mjs'
import {report} from './report.mjs'
import {dashboard} from './dashboard.mjs'

const project='seoul-bike'
const root=fileURLToPath(new URL('../',import.meta.url))
const read=path=>fs.readFileSync(root+path,'utf8').replace(/\r\n/g,'\n')
const data=name=>read('bike/data/'+name)
const sha=s=>createHash('sha256').update(s).digest('hex')
const json=x=>JSON.stringify(x,null,2)+'\n'
const f=n=>n.toFixed(3)

function prepare(mode){
  const sites=JSON.parse(data('sites.json')),current=JSON.parse(data('sites26.json'))
  const docks=sites.map(s=>s.docks)
  assert.deepEqual(sites.map(s=>s.id),ids)
  assert.deepEqual(current.map(s=>s[0]),ids)
  const events=[]
  function record(from,to,text){events.push({id:events.length+1,from,to,text})}
  record('디렉터','기획','다음 한 시간의 대여량과 재배치 효과를 분리해 평가한다. 판단 기준은 최종 구간을 열기 전 고정한다.')
  const days=readDays(data('events.csv'))
  const src=readData(data('demand.csv'),data('boost.csv'))
  record('데이터','디렉터','대여소 6곳의 2026년 상반기 대여량과 2018년 4월의 대여·반납 이벤트를 분리했다. 두 시기의 재고와 대여 건수를 연결하지 않는다.')
  if(mode==='run'){
    const candidate=execFileSync(process.env.PYTHON||'python',['bike/boost.py'],{cwd:root,timeout:120000,encoding:'utf8'})
    assert.equal(sha(candidate),sha(data('boost.csv')),'LightGBM checkpoint differs. Check dependencies before using a changed candidate.')
  }
  const forecast=select(src)
  const valid=forecast.trials
  const best=i=>valid.slice(0,i).reduce((a,b)=>a.mae<b.mae?a:b)
  record('개발','모델링','Director Lab 예측기에서 같은 요일의 3주 평균과 직전 주, 중앙값을 계산하고 요일 유형별 평균과 비교한다.')
  record('검증','튜닝','4월 비교군에서 가장 낮은 MAE는 '+f(best(4).mae)+'건이다. 같은 표본에서 세 가지 LightGBM 손실함수를 비교한다.')
  record('모델링','디렉터','LightGBM까지 비교한 최소 MAE는 '+f(best(7).mae)+'건이다. 포아송 예측과 평일·주말 평균의 혼합도 검증했다.')
  record('검증','디렉터','4월로 선택한 방식은 '+valid[forecast.chosen].name+'이다. 5~6월에는 이 사양을 고정한다.')
  const fit=fitPolicies(days.slice(0,21),docks)
  const {policies,...policy}=fit
  record('디렉터','모델링','4월 1~14일의 이동 기록을 반복 재생해 Q값을 학습한다. 15~21일의 결과로 출동 페널티와 비교 정책을 선택한다.')
  record('모델링','검증','Q-learning 보상 3종과 고정 시간표 '+fit.checks+'개를 검토했다. 검증에서 비교할 일반 정책은 '+methodNames[fit.control]+'이다.')
  record('검증','디렉터','비교 정책 손실 '+fit.validation[fit.control].loss+', 강화학습 손실 '+fit.validation[4].loss+'. 같은 출동 비용으로 최종 구간을 한 번 평가한다.')
  return {events,record,sites,current,days,docks,src,fit,forecast,policy}
}

export function generate(mode='verify'){
  const {events,record,sites,current,days,docks,src,fit,forecast,policy}=prepare(mode)
  const locked={forecast,policy}
  if(mode==='brief')return locked
  const fc=evaluate(src,forecast), rl=evaluatePolicies(days,docks,fit)
  record('검증','디렉터','5~6월 예측 MAE '+f(fc.stats.selected.mae)+'건. 개선된 대여소 '+fc.stats.wins+'곳. 재배치 최종 '+rl.stats.days+'일 중 강화학습 손실이 더 작은 날은 '+rl.stats.wins+'일이다.')
  record('디렉터','보고','출동 및 처리 건수, 대여소별 차이와 초깃값 민감도를 제시하고 실현된 수익이나 절감액으로 해석하지 않는다.')
  const result={project,engine:'Director Lab / bike v1',review:'deterministic workers',events,
    sites,current,forecast:fc.stats,policy:rl.stats,
    inputs:Object.fromEntries(['sources.json','sites.json','sites26.json','demand.csv','events.csv','boost.csv'].map(k=>[k,sha(data(k))]))}
  const resultDir='results/'+project+'/'
  const files={
    [resultDir+'experiment.json']:json(result),
    [resultDir+'predictions.csv']:fc.csv,
    [resultDir+'dispatch.csv']:rl.csv,
    [resultDir+'report.md']:report(result),
    'web/bike.html':dashboard(result)
  }
  files['bike/manifest.json']=json({project,selection:sha(json(locked)),files:Object.fromEntries(Object.entries(files).map(([k,v])=>[k,sha(v)]))})
  return files
}

export async function bike(mode){
  assert.ok(['brief','run','verify'].includes(mode),'bike brief | run | verify')
  const files=generate(mode)
  if(mode==='brief'){
    console.log(json(files));return
  }
  for(const [key,content] of Object.entries(files)){
    if(mode==='verify'||fs.existsSync(root+key)){
      assert.equal(sha(read(key)),sha(content),'Changed or stale output: '+key)
    }
  }
  if(mode==='run'){
    fs.mkdirSync(root+'results/'+project,{recursive:true})
    for(const [key,content] of Object.entries(files))if(!fs.existsSync(root+key)){
      fs.writeFileSync(root+key,content,{flag:'wx'})
    }
  }
  const r=JSON.parse(files['results/seoul-bike/experiment.json'])
  const p=r.policy
  console.log(mode,project,'MAE',f(r.forecast.ref.mae),'->',f(r.forecast.selected.mae),
    'misses',p.scores[0].misses,'->',p.scores[4].misses,'vs',p.scores[p.control].misses,
    'Q',p.strict?'pilot':'hold','digest',sha(files['bike/manifest.json']))
}
