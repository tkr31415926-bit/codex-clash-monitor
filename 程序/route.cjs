const {read}=require('./health.cjs');
read().then(({route:r})=>console.log(JSON.stringify([r.mode,r.node,r.rule,r.port,r.observed])))
.catch(()=>{console.log(JSON.stringify({error:true}));process.exitCode=1});
