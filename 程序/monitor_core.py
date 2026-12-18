"""Read-only local Codex telemetry. Never persist prompts, credentials or raw log messages."""
import datetime, time, sqlite3, re, json, os, subprocess, shutil, pathlib, tomllib
from collections import deque
from dataclasses import dataclass, replace
from urllib.parse import urlsplit
import psutil

HOME=pathlib.Path(__file__).resolve().parent
BASE=pathlib.Path(os.environ.get("CODEX_HOME") or (pathlib.Path.home()/'.codex'))
NAMES={'capacity':'模型容量不足','timeout':'请求超时','stream':'流中断','fallback':'回退 HTTP','quota':'额度受限','auth':'身份验证失败'}
def clock(ts):return datetime.datetime.fromtimestamp(ts).strftime('%H:%M:%S')
def newest(name):
    return max(BASE.glob(name+'_*.sqlite'),key=lambda x:int(x.stem.split('_')[-1]) if x.stem.split('_')[-1].isdigit() else -1,default=BASE/(name+'.sqlite'))
def connect(path):
    return sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.35)
@dataclass
class Record:
    ts:int
    tid:str
    turn:str
    kind:str
    model:str=''
    who:str='未知'
    provider:str=''
    n:int=0
    total:int=0
    delay:float=0
    @property
    def key(self):return self.tid,self.turn
    @property
    def role(self):
        return self.who+{'openai':' · 默认','openai_http':' · HTTP'}.get(self.provider,'')
    @property
    def text(self):
        return NAMES.get(self.kind,self.kind)+(f' {self.n}/{self.total}' if self.n and self.total else '')
def match(s,expr,default=''):
    m=re.search(expr,s)
    return m[1] if m else default
def parse(ts,tid,target,s):
    tid=tid or match(s,r'thread_id=([a-fA-F0-9-]+)')
    turn=match(s,r'turn_id=([a-fA-F0-9-]+)') or match(s,r'(?:turn.id|submission.id)="?([a-fA-F0-9-]+)')
    if target=='codex_core::tasks':
        return Record(ts,tid,match(s,r'sub_id="?([a-fA-F0-9-]+)',turn),'end')
    reason=match(s,r'(?:error_kind|reason)="([^"]+)"')
    if 'falling back to HTTP' in s:kind='fallback'
    elif reason in ('server_overloaded','server_is_overloaded','model_at_capacity') or 'selected model is at capacity' in s.lower():kind='capacity'
    elif reason in ('usage_limit_exceeded','quota_exceeded'):kind='quota'
    elif reason in ('unauthorized','authentication_error'):kind='auth'
    elif reason=='request_timeout':kind='timeout'
    elif reason in ('stream','stream_disconnected'):kind='stream'
    else:return None
    m=re.search(r'\bdelay=([0-9.]+)(ms|us|µs|ns|s|m)\b',s)
    delay=float(m[1])*{'s':1,'m':60,'ms':.001,'us':1e-6,'µs':1e-6,'ns':1e-9}[m[2]] if m else 0
    return Record(ts,tid,turn,kind,match(s,r'\bmodel=([a-zA-Z0-9._-]+)'),
                  n=int(match(s,r'\bretries=([0-9]+)','0')),total=int(match(s,r'max_retries=(\d+)','0')),delay=delay)
@dataclass
class Incident:
    first:Record
    last:Record
    count:int=1
    fallback:bool=False
    ended:bool=False
    @property
    def kind(self):return self.first.kind
    @property
    def ident(self):return self.first.key,self.first.ts,self.kind
    @property
    def level(self):
        if self.kind=='timeout':
            if self.count>=4 and self.last.ts-self.first.ts>=45:return 3
            if self.count>=2:return 2
        return 1
    def remaining(self,now):
        if self.kind!='capacity' or self.ended:return 0
        return max(0,int(self.last.ts+self.last.delay-now+.999))
    @property
    def summary(self):
        if self.kind=='capacity':
            return '容量不足'+(f' · 计划等待 {round(self.last.delay)} 秒' if self.last.delay else '')
        if self.kind in ('timeout','stream'):
            return NAMES[self.kind]+f' ×{self.count}'+(' → HTTP' if self.fallback else '')
        return NAMES[self.kind]
def summarize(rows):
    groups=[]; active={}; waiting={}
    for x in rows:
        if x.kind=='end':
            if x.key in waiting:waiting.pop(x.key).ended=True
            active.pop(x.key,None)
            continue
        for k in list(waiting):
            if (x.tid and k[0]==x.tid) or x.key==k:waiting.pop(k).ended=True
        g=active.get(x.key)
        if x.kind=='fallback' and g and g.kind in ('timeout','stream') and 0<=x.ts-g.last.ts<=90:
            g.fallback=True;g.last=x;active.pop(x.key,None);continue
        if g and g.kind==x.kind and x.n>1 and g.last.n+1==x.n and x.ts-g.last.ts<=max(90,g.last.delay+40):
            g.last=x;g.count+=1
        else:
            g=Incident(x,x);groups.append(g);active[x.key]=g
        if x.kind=='capacity':waiting[x.key]=g
    return sorted(groups,key=lambda g:g.last.ts,reverse=True)
class Reader:
    def __init__(self):
        self.cursor=None;self.path=None;self.rows=deque(maxlen=6000)
    def read(self,now,path=None):
        path=path or newest('logs')
        db=connect(path)
        try:
            db.execute('BEGIN')
            top=db.execute('select max(id) from logs').fetchone()[0] or 0
            reset=self.cursor is None or self.path!=path or top<self.cursor
            arg= int(now-3600) if reset else self.cursor
            sql="""select ts,thread_id,target,substr(feedback_log_body,1,760)||' '||substr(feedback_log_body,-500)
            from logs where """+('ts>=?' if reset else 'id>?')+""" and
            ((target in ('codex_core::responses_retry','codex_core::client') and level in ('WARN','ERROR'))
            or (target='codex_core::tasks' and feedback_log_body like '%aborting running task%'))
            order by id desc limit 6000"""
            batch=db.execute(sql,(arg,)).fetchall()
        finally:db.close()
        records=[x for row in reversed(batch) if (x:=parse(*row))]
        if records:
            try:
                db=connect(newest('state'))
                try:
                    who={k:db.execute('select source,model_provider from threads where id=?',(k,)).fetchone() for k in {x.tid for x in records if x.tid}}
                finally:db.close()
                for x in records:
                    info=who.get(x.tid)
                    if info:
                        x.who='子代理' if 'subagent' in str(info[0]) else '主会话';x.provider=info[1]
            except (sqlite3.Error,OSError):pass
        if reset:self.rows.clear()
        self.cursor=top;self.path=path
        self.rows.extend(records)
        while self.rows and self.rows[0].ts<now-3600:self.rows.popleft()
        return summarize(self.rows),([] if reset else [x for x in records if x.kind!='end'])
def log_event(x,route):
    obj=dict(时间=str(datetime.datetime.fromtimestamp(x.ts)),会话=x.role,事件=x.text,模型=x.model,
             计划等待秒数=round(x.delay,2),模式=route.get('mode'),Clash选择=route.get('node'),观测节点=route.get('observed'),现有线路=route.get('paths',[]),来源=route.get('source'),探测毫秒=route.get('ms'))
    with (HOME/'连接记录.jsonl').open('a',encoding='utf8') as f:f.write(json.dumps(obj,ensure_ascii=False)+'\n')
def processes():
    found=[]
    for pr in psutil.process_iter(['name','exe','create_time']):
        if (pr.info.get('name') or '').lower()=='codex.exe' and pr.info.get('exe'):
            found.append((pr.info['create_time'] or 0,pr.info['exe']))
    return sorted(found)
def environment():
    # Never display tokens or read credentials. A file timestamp is not proof of process inheritance.
    env=BASE/'.env'; cfg=BASE/'config.toml'
    info={'addr':'未配置','provider':'未知','ws':'未知','timing':'未发现 Codex 进程','port':None}
    try:
        t=tomllib.loads(cfg.read_text(encoding='utf-8-sig'));pr=t.get('model_provider','openai')
        info['provider']=pr
        val=t.get('model_providers',{}).get(pr,{}).get('supports_websockets')
        info['ws']='禁用 · HTTP 流式' if val is False else ('启用' if val else '默认策略')
    except (ValueError,OSError):pass
    try:
        content=env.read_text(encoding='utf-8-sig')
        u=urlsplit(match(content,r'(?im)^\s*HTTPS_PROXY\s*=\s*([^\s#]+)').strip("'\""))
        if u.hostname in ('127.0.0.1','localhost','::1') and u.port:
            info['addr']=f'{u.hostname}:{u.port}';info['port']=u.port
        elif u.hostname:info['addr']='已配置其他代理'
        ps=processes()
        if ps:info['timing']='有旧进程，建议重启' if ps[0][0]<env.stat().st_mtime else '均在配置更新后启动'
    except (OSError,ValueError,psutil.Error):pass
    return info
def doctor():
    ps=processes()
    if not ps:return '请先打开 Codex 再检测'
    exe=ps[-1][1]
    env=os.environ.copy()
    for key in ('HTTPS_PROXY','HTTP_PROXY','ALL_PROXY','NO_PROXY'):env.pop(key,None)
    try:
        r=subprocess.run([exe,'doctor','-c','model_provider="openai"','--summary','--no-color','--ascii'],
              env=env,capture_output=True,timeout=37,creationflags=subprocess.CREATE_NO_WINDOW)
        s=(r.stdout+r.stderr).decode('utf-8','replace')
        if '101 Switching Protocols' in s:return 'HTTP 101 · 握手成功'
        if 'websocket    Responses WebSocket timed out' in s or 'WebSocket timed out' in s:return '握手超时 · 检查代理入口'
        if 'no Codex credentials' in s:return '登录失效或未登录'
        if 'WebSocket failed' in s:return '握手失败 · 检查线路'
        return '未获得握手结果'
    except subprocess.TimeoutExpired:return '诊断超时'
    except OSError:return '无法运行诊断'
def check_route(cmd='route'):
    try:
        args=[shutil.which('node.exe') or 'node',str(HOME/'health.cjs'),cmd]
        r=subprocess.run(args,capture_output=True,timeout=6 if cmd=='route' else 26,creationflags=subprocess.CREATE_NO_WINDOW)
        return json.loads(r.stdout.decode('utf8'))
    except (OSError,ValueError,subprocess.SubprocessError):return {'error':True}
