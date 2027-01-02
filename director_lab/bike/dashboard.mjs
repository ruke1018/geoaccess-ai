import {readFileSync} from 'node:fs'
import {methodNames} from './policy.mjs'

export function dashboard({current,forecast,policy}){
  const html=readFileSync(new URL('./view.html',import.meta.url),'utf8').replace(/\r\n/g,'\n')
  return html.replace('/*DATA*/null',()=>JSON.stringify({current,forecast,policy,methodNames}).replaceAll('<','\\u003c'))
}
