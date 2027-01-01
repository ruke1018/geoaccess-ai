import {predict} from '../../web/engine.mjs'
import {readFileSync} from 'node:fs'
const d=JSON.parse(readFileSync(new URL('../../web/panel.json',import.meta.url),'utf8'))
const model={"kind":"smooth","alpha":0.15}
const s=d.panels.find(p=>p.key==="villa-0").series.map(g=>g.map(r=>r[0]))
for(let t=28;t<34;t++){
  const pred=predict(model,s.map(a=>a.slice(0,t-1)))
  console.log(JSON.stringify({month:d.months[t],groups:d.groups,pred}))
}
