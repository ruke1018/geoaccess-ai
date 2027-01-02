// Node 20+. Commands are local, idempotent and never push or merge code.
import fs from 'node:fs'
import {fileURLToPath} from 'node:url'
import {createHash} from 'node:crypto'
import {run,discover,plan,csv,markdown,VERSION,name} from './web/engine.mjs'
process.chdir(fileURLToPath(new URL('.',import.meta.url)))
const read=file=>JSON.parse(fs.readFileSync(file,'utf8'))
const panel=read('web/panel.json')
const registry=read('web/registry.json')
const checksum=s=>createHash('sha256').update(s).digest('hex')
const json=v=>JSON.stringify(v,null,2)+'\n'
const list=discover(panel,registry.projects.map(p=>p.key))
const [cmd='status',key]=process.argv.slice(2)
const copy=(dest,v)=>{fs.writeFileSync(dest+'.tmp',v);fs.renameSync(dest+'.tmp',dest)}
const peerFor=q=>fs.existsSync('briefs/'+q.key+'.json')?read('briefs/'+q.key+'.json'):null
if (cmd==='bike'){
 const {bike}=await import('./bike/runner.mjs')
 await bike(key??'brief')
} else if (cmd==='status'){
 console.log('서울 따릉이 · 별도 과제   node director.mjs bike brief | run | verify')
 console.table(list.map(({key,title,band,score,status})=>({key,title,band,score,status})))
} else if(cmd==='brief'){
 const q=list.find(q=>q.status==='대기')
 if(!q)console.log('NO_NEW_TOPIC')
 else {
   const a=plan(panel,q)
   console.log(json({q,training_cut:'2025-01',validation_cut:'2026-03',objective:'MAE, >=2% gain, >=3 districts, worst regression <=15%',trials:a.trials,rounds:a.events.filter(e=>e.from==='검증')}))
 }
} else if(cmd==='next'||cmd==='verify'){
 const topics=cmd==='next'?[list.find(q=>q.status==='대기')].filter(Boolean):list.filter(q=>q.status==='완료')
 if(!topics.length)console.log('NO_NEW_TOPIC')
 for(const q of topics){
   if(cmd==='next' && key && key!==q.key)throw Error('Next topic changed. Refresh brief.')
   const peer=peerFor(q)
   const result=run(panel,q.key,[],()=>{},peer)
   const dir='results/'+q.key+'/'
   const model=JSON.stringify(result.chosen)
   const script=[
     "import {predict} from '../../web/engine.mjs'",
     "import {readFileSync} from 'node:fs'",
     "const d=JSON.parse(readFileSync(new URL('../../web/panel.json',import.meta.url),'utf8'))",
     "const model="+model,
     "const s=d.panels.find(p=>p.key==="+JSON.stringify(q.panel)+").series.map(g=>g.map(r=>r["+q.metric+"]))",
     "for(let t=28;t<34;t++){",
     "  const pred=predict(model,s.map(a=>a.slice(0,t-1)))",
     "  console.log(JSON.stringify({month:d.months[t],groups:d.groups,pred}))",
     "}",''
   ].join('\n')
   const files={'report.md':markdown(result),'predictions.csv':csv(result),'experiment.json':json(result),'predict.mjs':script}
   const hash=checksum(Object.values(files).join(''))
   if(cmd==='verify'){
     const stored=registry.projects.find(p=>p.key===q.key)
     if(stored.sha256!==hash||JSON.stringify(stored.peer)!==JSON.stringify(peer))throw Error(q.key+' signature mismatch')
     for(const [f,val] of Object.entries(files))if(fs.readFileSync(dir+f,'utf8')!==val)throw Error(f+' mismatch')
   }else{
     fs.mkdirSync(dir,{recursive:true})
     for(const [f,val] of Object.entries(files)){
       if(fs.existsSync(dir+f)&&fs.readFileSync(dir+f,'utf8')!==val)throw Error('Refuse to overwrite '+dir+f)
       copy(dir+f,val)
     }
     registry.projects.push({key:q.key,peer,sha256:hash})
     registry.version=VERSION
     copy('web/registry.json',json(registry))
   }
   console.log(cmd,q.key,name(result.chosen),result.final.mae,result.decision,hash)
 }
} else throw Error('Choose status, brief, next, verify, bike')
if (cmd==='verify'){
 const {bike}=await import('./bike/runner.mjs')
 await bike('verify')
}
