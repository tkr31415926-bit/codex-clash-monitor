// Read the current Clash selection and live process routes. Never write to Clash.
'use strict';
const http=require('http'), fs=require('fs'),path=require('path');
const prefix='\\\\.\\pipe\\', file=path.join(__dirname,'health.json');
let socketPath;
function api(route) {
  socketPath ||= prefix+fs.readdirSync(prefix).find(x=>/^verge-mihomo-production-[a-f0-9]+$/i.test(x));
  return new Promise((resolve,reject)=>{
    const r=http.request({socketPath,path:route,method:'GET',agent:false},s=>{
      let b='';s.on('data',c=>b+=c);s.on('end',()=>{
        if(s.statusCode>=300)return reject(Error(String(s.statusCode)));
        try{resolve(b?JSON.parse(b):{})}catch(e){reject(e)}
      });
    });
    r.setTimeout(6200,()=>r.destroy(Error('timeout')));r.on('error',reject);
    r.end();
  });
}
const key=n=>'/proxies/'+encodeURIComponent(n);
function routeInfo(cfg,connections,rules,proxies){
  const mode=String(cfg.mode).toLowerCase(),port=cfg['mixed-port']||cfg.port;
  const valid=c=>/(^|\.)(chatgpt|openai|oaistatic|oaiusercontent)\.com$/i.test(c.metadata.host);
  const candidates=connections.filter(c=>valid(c)&&/^(codex|chatgpt)\.exe$/i.test(c.metadata.process)&&c.chains.length);
  const rank=c=>(/^codex\.exe$/i.test(c.metadata.process)?4:0)+(/^chatgpt\.com$/i.test(c.metadata.host)?2:0);
  candidates.sort((a,b)=>rank(b)-rank(a)||b.start.localeCompare(a.start));
  const c=candidates[0];
  const rule=rules.find(r=>!r.disabled&&((r.type==='ProcessName'&&/^codex\.exe$/i.test(r.payload))||
      (/^Domain(Suffix)?$/.test(r.type)&&r.payload==='chatgpt.com')));
  const selector=mode==='global'?'GLOBAL':mode==='direct'?'DIRECT':rule?.proxy||c?.chains.at(-1);
  let n=selector;const seen=new Set();
  while(n&&proxies[n]?.now&&!seen.has(n)){seen.add(n);n=proxies[n].now}
  const observed=c?.chains[0]||'';
  const node=n||observed;
  const paths=[...new Set(candidates.filter(x=>/^chatgpt\.com$/i.test(x.metadata.host)).map(x=>x.chains[0]))];
  return {mode,node,observed,group:selector||'',port,source:c?.metadata.process||'',rule:c?.rule||'',
    mismatched:!!observed&&!!n&&n!==observed,different:paths.length>1,paths,chain:[...seen]};
}
async function read(){
  let [cfg,cs,rs,ps]=await Promise.all(['/configs','/connections','/rules','/proxies'].map(n=>api(n)));
  return {route:routeInfo(cfg,cs.connections,rs.rules,ps.proxies),p:ps.proxies};
}
function plain(p,n){
  return n&&Object.hasOwn(p,n)&&!p[n].all&&!p[n].now&&!/^(DIRECT|REJECT|REJECT-DROP|PASS|COMPATIBLE|GLOBAL)$/i.test(n)
    && !/^(Direct|Reject|RejectDrop|Pass|Compatible)$/i.test(p[n].type);
}
async function probe(n){
  try{
    const v=await api(key(n)+'/delay?timeout=4000&url=https%3A%2F%2Fchatgpt.com%2F');
    return v.delay>0?v.delay:0
  }catch(e){return e.message==='504'?0:null}
}
async function health(get=read,check=probe,storage=file){
  const {route:r,p}=await get(), n=r.node;
  r.ms=null;
  if(!plain(p,n))return r;
  const s=fs.existsSync(storage)?JSON.parse(fs.readFileSync(storage,'utf8')):{stats:{}};
  r.ms=await check(n);
  if(r.ms===null)return r;
  if(!Object.hasOwn(s.stats,n))Object.defineProperty(s.stats,n,{value:{ok:0,total:0},enumerable:true});
  const v=s.stats[n];v.total++;if(r.ms)v.ok++;
  r.stat=v;
  fs.writeFileSync(storage+'.tmp',JSON.stringify({stats:s.stats,ts:Date.now(),name:n,authorized:false}));
  fs.renameSync(storage+'.tmp',storage);
  return r;
}
module.exports={routeInfo,health,read};
if(require.main===module){
 (process.argv.includes('route')?read().then(v=>v.route):health())
 .then(x=>console.log(JSON.stringify(x))).catch(()=>{console.log(JSON.stringify({error:true}));process.exitCode=1});
}
