import {WASI,File,OpenFile,PreopenDirectory} from './wasi/index.js'
import * as ort from './ort.wasm.min.mjs'
ort.env.wasm.numThreads=1
ort.env.wasm.wasmPaths=new URL('./',import.meta.url).href
const enc=new TextEncoder(), dec=new TextDecoder()
let program, programBytes, runtime, policy, meta, tape=[], round=0, state, stopped=false
let referenceRows,initialOps
let randomState=71
function random(){randomState^=randomState<<13;randomState^=randomState>>>17;randomState^=randomState<<5;return (randomState>>>0)/4294967296}
async function replay(){
  const frames=new File([]),out=new File([]),err=new File([])
  const packet={initial:program.initial,requests:tape,through:round}
  const wasi=new WASI(['receiver','program','frames','--propose'],['EGGFUSE_REPLAY_FIELD_VALUES=1'],[
    new OpenFile(new File(enc.encode(JSON.stringify(packet)+'\n'))),new OpenFile(out),new OpenFile(err),
    new PreopenDirectory('.',new Map([['program',new File(programBytes)],['frames',frames]]))])
  const instance=await WebAssembly.instantiate(runtime,{wasi_snapshot_preview1:wasi.wasiImport})
  if(wasi.start(instance)!==0)throw Error(dec.decode(err.data))
  const receipt=JSON.parse(dec.decode(out.data)), rows=new Map()
  const accepted=new Set()
  let last=0
  for(const f of dec.decode(frames.data).trim().split('\n').filter(Boolean).map(JSON.parse)){
    last=f.run
    for(const request of f.accepted)accepted.add(request.token)
    const key=a=>a.token+':'+a.op
    for(const a of f.retired)rows.delete(key(a))
    for(const [a,p] of f.updates)rows.set(key(a),{a,p})
    for(const [a,v,fields] of f.observed_fields){const r=rows.get(key(a));if(v!==r.p.version)throw Error('版本不一致');r.fields=fields}
  }
  return {accepted,receipt,rows:[...rows.values()],last}
}
function features(rows){
  const n=meta.maxPorts
  if(rows.length>n)throw Error('超出演示端口预算 '+n)
  const table=new BigInt64Array(n),links=new BigInt64Array(n*5),ident=new Float32Array(n*160),numbers=new Float32Array(n*323)
  const ids=new Map(),codes=new Map()
  rows.forEach(({a,p,fields},i)=>{
    table[i]=BigInt(1+p.table)
    const fs=fields.map(f=>Object.entries(f)[0])
    const keys=[['port',a.token,a.op,p.version],['owner',a.token],...fs]
    keys.forEach((k,j)=>{
      const name=JSON.stringify(k)
      if(!ids.has(name)){ids.set(name,ids.size+1);codes.set(name,Math.floor(random()*4294967295)+1)}
      links[i*5+j]=BigInt(ids.get(name))
      for(let bit=0;bit<32;bit++)ident[i*160+j*32+bit]=2*((codes.get(name)>>>bit)&1)-1
    })
    const nums=[a.op,p.version,0,0,0]
    fs.forEach(([type,v],j)=>{if(type==='Int'){nums[2+j]=v;numbers[i*323+320+j]=1}})
    nums.forEach((v,j)=>{for(let b=0;b<64;b++)numbers[i*323+j*64+b]=Number((BigInt(v)>>BigInt(b))&1n)})
  })
  return {table:new ort.Tensor('int64',table,[1,n]),ident:new ort.Tensor('float32',ident,[1,n,160]),
    numbers:new ort.Tensor('float32',numbers,[1,n,323]),links:new ort.Tensor('int64',links,[1,n,5])}
}
async function draw(inputs,greedy){
  const prefix=[-1,0,0], ys=[]
  for(let j=0;j<3;j++){
    const x={...inputs,prev:new ort.Tensor('int64',BigInt64Array.from(prefix,BigInt),[1,3]),selected:new ort.Tensor('int64',BigInt64Array.of(BigInt(Math.max(0,(ys[0]??2)-2))),[1])}
    const {logits}=await policy.run(x)
    const width=logits.dims[2],vals=logits.data.subarray(j*width,(j+1)*width),hi=Math.max(...vals)
    if(!Number.isFinite(hi))throw Error('没有可采样的有限 logit')
    let id=vals.indexOf(hi)
    if(!greedy){const weights=Array.from(vals,v=>Math.exp(v-hi));let u=random()*weights.reduce((a,b)=>a+b,0);id=weights.findIndex(v=>(u-=v)<0)}
    ys.push(id)
    if(j===0 && id===0)return null
    if(j<2)prefix[j+1]=id
  }
  const r=ys[0]-2
  return {rule:meta.rules[r],parents:ys.slice(1).map(i=>{const {a,p}=state.rows[i-2-meta.rules.length];return {address:a,version:p.version}})}
}
function publicGraph(){
 const names=program.recipe.tables
 return {title:'公开视图 · '+state.rows.length+' 个端口',left:'公开端口',right:'e-class',rows:state.rows.map(({a,p,fields})=>{
  const id='('+[a.token,a.op,p.version].join(',')+')'
  return {id,label:names[p.table].name+' '+id,links:fields.map((f,j)=>[j===fields.length-1?'结果':'参数'+j,f.Eq!==undefined?'E'+f.Eq:String(f.Int)+' (Int)'])}
 })}
}
async function digest(rows){
 const bytes=await crypto.subtle.digest('SHA-256',enc.encode(JSON.stringify(rows)))
 return Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('')
}
self.onmessage=async e=>{
 try{
 if(e.data==='start'){
  programBytes=new Uint8Array(await (await fetch('./program.json')).arrayBuffer());program=JSON.parse(dec.decode(programBytes))
  meta=await (await fetch('./policy.json')).json()
  runtime=await WebAssembly.compile(await (await fetch('./runtime.wasm')).arrayBuffer())
  policy=await ort.InferenceSession.create('./policy.onnx',{executionProviders:['wasm']})
  state=await replay()
  const reference=await (await fetch('./reference-rows.json')).json()
  if(await digest(reference)!==meta.referenceDigest)throw Error('参考终图摘要不一致')
  referenceRows=new Set(reference.map(row=>JSON.stringify(row)))
  initialOps=state.receipt.credit.signed_external.reduce((a,b)=>a+b,0)
  postMessage({frame:publicGraph(),parameters:meta.parameters,manifest:{policy:meta,programDigest:await digest(program),initial:program.initial,seed:71,proposalsPerRun:12,maxRuns:8},round});return
 }
 if(stopped)return
 const inputs=features(state.rows),seen=new Set(),requests=[]
 for(let i=0;i<12;i++){
  const q=await draw(inputs,i===0)
  if(!q)continue
  const key=JSON.stringify(q)
  if(!seen.has(key)){seen.add(key);requests.push({...q,token:tape.length+requests.length+1,run:round+1})}
 }
 const before=state.receipt.counts
 if(requests.length){tape.push(...requests);round++;state=await replay()}
 const closed=state.last<=round
 const match=await digest(state.receipt.final)===meta.referenceDigest
 stopped=closed||!requests.length||round>=8
 const after=state.receipt.counts
 const reasons=Object.entries(after.rejected).filter(([k,v])=>v>(before.rejected[k]||0)).map(([k])=>k)
 if(after.duplicates>before.duplicates)reasons.push('duplicate')
 const verdicts=requests.map(q=>({token:q.token,outcome:state.accepted.has(q.token)?'accepted':reasons.length===1?reasons[0]:'unresolved'}))
 postMessage({frame:publicGraph(),requests,verdicts,round,paid:tape.length,initialOps,coverage:[...new Set(state.receipt.final.map(row=>JSON.stringify(row)))].filter(row=>referenceRows.has(row)).length/referenceRows.size,counts:state.receipt.counts,ops:state.receipt.credit.signed_external.reduce((a,b)=>a+b,0),stopped,match,reason:closed?'原生调度关闭':!requests.length?'模型 END':round>=8?'预算耗尽':'继续'})
 }catch(err){stopped=true;postMessage({error:String(err.message||err)})}
}
