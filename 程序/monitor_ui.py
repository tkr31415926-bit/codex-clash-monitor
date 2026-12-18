"""Compact Windows desktop monitor. All drawing units are logical pixels."""
from PySide6.QtCore import Qt,QRectF,QPointF,QTimer,QObject,Signal,QSettings,QSize,QEasingCurve,QVariantAnimation
from PySide6.QtGui import (QColor,QPainter,QPen,QBrush,QLinearGradient,QRadialGradient,QFont,QFontMetrics,
    QPainterPath,QIcon,QPixmap,QGuiApplication,QAction,QCursor)
from PySide6.QtWidgets import QApplication,QWidget,QToolTip,QMenu,QSystemTrayIcon
from PySide6.QtSvg import QSvgRenderer
import time,os,threading,math,json,collections,re
import monitor_core as core

NO=Qt.PenStyle.NoPen
L=Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter
C=Qt.AlignmentFlag.AlignCenter
R=Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter
colors=['#08A876','#DB8A0C','#F47720','#F34C54','#8961EE','#2486EF']
darkcolors=['#39DCA3','#FFD36A','#FF9850','#FF646B','#BB9BFF','#66B4FF']
icons={
 'pin':'M8 3h8l-1 8 3 3v1H6v-1l3-3zM12 15v6',
 'small':'M4 5h16v14H4z M10 11h7v5h-7z',
 'more':'M4 12h.6 M11.7 12h.6 M19.4 12h.6',
 'pulse':'M2 12h5l3-8 4.5 16 3-8H22',
 'wifi':'M2 8Q12 0 22 8 M5.5 12Q12 6.5 18.5 12 M9 16Q12 13.4 15 16 M11.9 20h.2',
 'globe':'M12 2a10 10 0 1 0 .01 0 M2 12h20M12 2c-6 5-6 15 0 20M12 2c6 5 6 15 0 20',
 'bolt':'M14 2 5 14h6l-1 8 9-12h-6z',
 'clock':'M12 2a10 10 0 1 0 .01 0 M12 6v6l4 2',
 'warn':'M12 3 2 20h20zM12 9v4M12 16.5v.2',
 'server':'M4 4h16v6H4z M4 14h16v6H4z M7 7h.3M7 17h.3',
 'chev':'M9 5l7 7-7 7',
 'prev':'M15 5l-7 7 7 7',
 'refresh':'M20 10a8 8 0 1 0-1 7 M20 4v6h-6',
 'check':'M4 12.5l5 5L20 6.5',
 'error':'M12 5v9 M12 18.5v.3',
 'hour':'M5 3h14M5 21h14 M7 3v4q0 2 5 5 5-3 5-5V3M7 21v-4q0-2 5-5 5 3 5 5v4',
 'close':'M6 6l12 12M18 6L6 18',
 'expand':'M4 10V4h6M14 4h6v6M20 14v6h-6M10 20H4v-6',
 'shield':'M12 2 3 6v5q0 7 9 11 9-4 9-11V6z M8 12l3 3 5-6',
 'stream':'M3 8h7l3 8h8M3 16h4l1-2M16 8h5M18 5l3 3-3 3M18 13l3 3-3 3',
 'log':'M5 3h14v18H5zM9 8h6M9 12h6M9 16h3',
 'dots':'M5 12h.1M12 12h.1M19 12h.1'
}
def color(value,opacity=1):
    c=QColor(value);c.setAlphaF(opacity);return c
def svg(p,name,x,y,size,col,width=1.85,fill='none'):
    raw=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="{fill}" stroke="{col}" stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round" d="{icons[name]}"/></svg>'
    QSvgRenderer(raw.encode()).render(p,QRectF(x,y,size,size))
def font(size,bold=0,numeric=False):
    f=QFont()
    f.setFamilies((['Segoe UI Variable Display','Segoe UI'] if numeric else [])+['MiSans','Microsoft YaHei UI','Segoe UI Emoji'])
    f.setPixelSize(size);f.setWeight([QFont.Weight.Normal,QFont.Weight.Medium,QFont.Weight.DemiBold,QFont.Weight.Bold][bold])
    return f
def rounded(p,box,r,brush,stroke=None):
    p.setBrush(brush if isinstance(brush,(QBrush,QColor)) else QBrush(brush))
    p.setPen(QPen(stroke,1) if stroke is not None else NO);p.drawRoundedRect(box,r,r)
def halo(p,x,y,r,tone,alpha):
    gr=QRadialGradient(x,y,r);gr.setColorAt(0,color(tone,alpha));gr.setColorAt(1,color(tone,0))
    p.setPen(NO);p.setBrush(gr);p.drawEllipse(QPointF(x,y),r,r)
def ball(p,x,y,r,level=0,glyph='pulse',dark=False):
    a,b,c=[('#ADFFE5','#1CD59C','#009282'),('#FFF3BC','#FFC23B','#E68602'),('#FFE3A0','#FF983A','#EA521C'),
           ('#FFC6CA','#FF6A73','#E6244B'),('#E8D7FF','#A887FF','#6942E3'),('#BBE6FF','#63B7FF','#1167EF')][level]
    halo(p,x,y+r*.28,r*1.38,c,.36)
    g=QRadialGradient(x-r*.35,y-r*.7,r*1.92)
    for t,h in [(0,a),(.5,b),(1,c)]:g.setColorAt(t,QColor(h))
    rounded(p,QRectF(x-r,y-r,2*r,2*r),r,g,color('#ffffff',.58))
    l=QLinearGradient(0,y-r,0,y+r*.1);l.setColorAt(0,color('#ffffff',.58));l.setColorAt(1,color('#ffffff',0))
    rounded(p,QRectF(x-.81*r,y-.91*r,r*1.62,r*1.02),r*.53,l)
    svg(p,glyph,x-r*.59,y-r*.59,r*1.18,'#ffffff',2.25)
def logo():
    pm=QPixmap(128,128);pm.fill(Qt.GlobalColor.transparent)
    p=QPainter(pm);p.setRenderHint(QPainter.RenderHint.Antialiasing);ball(p,64,64,58,5);p.end()
    return QIcon(pm)
def seconds(t):
    return f'{t//60:02d}:{t%60:02d}'
def status(groups,now,net,health,logerr,ready):
    a=[x for x in groups if now-x.last.ts<60 and x.kind!='capacity']
    red=next((x for x in a if x.level==3),None)
    cap=next((x for x in groups if x.remaining(now)>0),None)
    if logerr:return 2,'日志暂不可读','正在自动重试','warn'
    if not ready:return 5,'正在检查','正在读取本机日志和代理','pulse'
    if red:return 3,'持续请求超时',red.last.role+f'  ·  {red.count} 次超时'+('，已回退 HTTP' if red.fallback else ''),'error'
    if cap:return 4,'模型容量不足',f'预计 {seconds(cap.remaining(now))} 后重试  ·  可切换模型','hour'
    if any(x.kind=='capacity' and now-x.last.ts<30 and not x.ended and x.last.delay==0 for x in groups):
        return 4,'模型容量不足','可稍后重试或切换模型','hour'
    if net.get('error'):return 2,'Clash 暂不可读','请检查 Clash Verge 是否在运行','warn'
    if health.get('ms')==0:return 2,'站点探测失败','未能连接 ChatGPT · 将自动复测','wifi'
    if a:
        x=max(a,key=lambda g:g.level)
        return x.level,('连续请求超时' if x.level==2 else ('已回退 HTTP' if x.fallback else core.NAMES[x.kind])),x.last.role+'  ·  '+x.summary,'refresh'
    if not health.get('ms'):return 5,'等待网络检测' if not health else '日志监测中','近 60 秒未见请求异常','pulse'
    return 0,'连接正常','站点可达 · 近 60 秒未见请求异常','check'

class Bus(QObject):
    result=Signal(str,object)
class Monitor(QWidget):
    M=20
    def __init__(self,preview=False):
        super().__init__()
        self.preview=preview
        self.setWindowTitle('Codex 超时监控')
        self.setWindowIcon(logo())
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint|Qt.WindowType.Window|Qt.WindowType.WindowMinimizeButtonHint)
        self.cfg=QSettings('LocalTools','CodexMonitorV3')
        self.pin=self.cfg.value('pin',True,bool);self.theme=self.cfg.value('theme','自动')
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,self.pin)
        self.tab=0;self.mini=False;self.page=0;self.hover='';self.buttons={};self.pressed=None;self.drag=None
        self.tabPos=0.
        self.slide=QVariantAnimation(self)
        self.slide.setDuration(200)
        self.slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.slide.valueChanged.connect(self.motion)
        self.reader=core.Reader();self.groups=[];self.notice=set();self.ready=False
        self.bus=Bus();self.bus.result.connect(self.completed);self.busy=set();self.when={}
        self.route={};self.health={};self.env={};self.doctor='待检测';self.err=False;self.write_error=False
        self.sample=collections.deque(maxlen=20);self.stamp=0;self.health_time=0;self.t=time.time()
        self.setMouseTracking(True)
        self.setAccessibleName('Codex 连接监控')
        self.tray=None
        if not preview and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray=QSystemTrayIcon(self.windowIcon(),self)
            self.tray.setToolTip('Codex 监控');self.tray.activated.connect(self.trayAction)
            menu=QMenu(self);menu.addAction('显示监控',self.reveal);menu.addAction('退出',self.close)
            self.tray.setContextMenu(menu);self.tray.show()
        self.resizePanel()
        area=QApplication.primaryScreen().availableGeometry()
        pos=self.cfg.value('pos')
        if not isinstance(pos,type(area.topLeft())) or not any(s.availableGeometry().contains(pos+self.rect().center()) for s in QApplication.screens()):
            self.move(area.right()-self.width()-6,area.top()+24)
        else:self.move(pos)
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick)
        if not preview:self.timer.start(1000);self.tick()
    def motion(self,val):
        self.tabPos=float(val);self.update()
    def resizePanel(self):
        self.W,self.H=(302,64) if self.mini else (374,504)
        self.setFixedSize(self.W+2*self.M,self.H+2*self.M)
    def trayAction(self,r):
        if r in (QSystemTrayIcon.ActivationReason.Trigger,QSystemTrayIcon.ActivationReason.DoubleClick):self.reveal()
    def reveal(self):
        self.showNormal();self.raise_();self.activateWindow()
    def closeEvent(self,e):
        if not self.preview:
            self.cfg.setValue('pos',self.pos());self.cfg.sync()
        if self.tray:self.tray.hide()
        e.accept()
    def run(self,k,fn):
        if self.preview or k in self.busy:return
        self.busy.add(k);self.when[k]=time.monotonic()
        def task():
            try:out=fn()
            except Exception:out=None
            try:self.bus.result.emit(k,out)
            except RuntimeError:pass
        threading.Thread(target=task,daemon=True).start()
    def tick(self):
        self.t=time.time()
        def due(k,s):return time.monotonic()-self.when.get(k,-1e9)>=s-.12
        if due('log',2):self.run('log',lambda:self.reader.read(time.time()))
        if due('env',30):self.run('env',core.environment)
        if due('route',3):self.run('route',core.check_route)
        if due('probe',30):
            cmd='watch'
            self.run('probe',lambda:core.check_route(cmd))
        if not self.isMinimized():self.update()
    def completed(self,k,out):
        self.busy.discard(k)
        if k=='log':
            self.err=out is None
            if out:
                self.groups,new=out;self.ready=True;self.stamp=time.time()
                self.page=max(0,min(self.page,(len(self.groups)-1)//5))
                for x in new:
                    try:core.log_event(x,{**self.route,'ms':self.health.get('ms')})
                    except OSError:self.write_error=True
                red={x.ident for x in self.groups if x.level==3 and self.stamp-x.last.ts<60}
                if new and red-self.notice:
                    self.showNormal()
                    if self.pin:self.raise_()
                    if self.tray:self.tray.showMessage('Codex 持续超时','同一请求至少 4 次超时，已持续 45 秒以上。',QSystemTrayIcon.MessageIcon.Warning,4500)
                self.notice=red
        if k=='env':self.env=out or {}
        if k=='doctor':self.doctor=out or '诊断暂不可用'
        if k in ('route','probe'):
            d=out or {'error':True}
            if k=='route' or not self.route or self.route.get('error'):
                if d.get('node')!=self.route.get('node') or d.get('mode')!=self.route.get('mode'):
                    self.sample.clear();self.health={}
                    if k=='route' and d.get('node') and 'probe' not in self.busy:self.when.pop('probe',None)
                self.route=d
            if k=='probe':
                if d.get('error'):self.health={'error':True}
                elif d.get('node')==self.route.get('node') and d.get('mode')==self.route.get('mode'):
                    self.health=d;self.health_time=time.time()
                    if d.get('ms') is not None:self.sample.append(d['ms'])
                else:self.when.pop('probe',None)
        self.t=time.time()
        if self.tray:self.tray.setToolTip('Codex · '+self.current()[1])
        self.update()
    def current(self):
        return status(self.groups,self.t,self.route,self.health,self.err,self.ready)
    def paletteSetup(self):
        self.dark=self.mini or self.theme=='深色' or (self.theme=='自动' and QApplication.styleHints().colorScheme()==Qt.ColorScheme.Dark)
        self.ink,self.sub,self.faint,self.blue,self.paper,self.div,self.tint=(
           ('#F6F8FC','#BEC6D4','#9FA9BB','#6DB6FF','#323945','#ffffff','#3C4656') if self.dark else
           ('#202735','#59667A','#6A778C','#147BE9','#ffffff','#416185','#E7EDF5'))
        self.acc=darkcolors if self.dark else colors
    def label(self,s,x,y,w,h,sz,col=None,weight=0,align=L,num=False):
        f=font(sz,weight,num);p=self.p
        p.setFont(f);p.setPen(QColor(col or self.ink))
        s=QFontMetrics(f).elidedText(str(s),Qt.TextElideMode.ElideRight,max(1,int(w)))
        p.drawText(QRectF(x,y,w,h),align,s)
    def panel(self,x,y,w,h,r=17):
        p=self.p;box=QRectF(x,y,w,h)
        rounded(p,box.translated(0,2),r,color('#1D3A6B',.04))
        rounded(p,box,r,color(self.paper,.80 if self.dark else .83),color('#ffffff',.08 if self.dark else .95))
    def hit(self,name,x,y,w,h,tip=''):
        self.buttons[name]=(QRectF(x,y,w,h),tip)
        return self.hover==name
    def line(self,x1,y,x2):
        self.p.setPen(QPen(color(self.div,.12),1));self.p.drawLine(QPointF(x1,y),QPointF(x2,y))
    def paintEvent(self,ev):
        p=QPainter(self);self.p=p
        try:
            self.buttons={};self.paletteSetup()
            p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.TextAntialiasing|QPainter.RenderHint.SmoothPixmapTransform)
            p.translate(self.M,self.M);w,h=self.W,self.H
            rect=QRectF(0,0,w,h);rad=30 if self.mini else 24
            for i in range(17,0,-1):
                rounded(p,QRectF(-i*.84,4-i*.78,w+i*1.68,h+1.56*i),rad+i*.76,color('#061329',.003+(17-i)*.0016))
            base=QLinearGradient(0,0,w,h)
            base.setColorAt(0,color('#171B25' if self.dark else '#F9FCFF',.985))
            base.setColorAt(1,color('#222533' if self.dark else '#EDF1FA',.98))
            if self.mini:base.setColorAt(0,color('#0B0D14',.99));base.setColorAt(1,color('#191C23',.99))
            rounded(p,rect,rad,base)
            clip=QPainterPath();clip.addRoundedRect(rect,rad,rad);p.setClipPath(clip)
            lev,title,desc,glyph=self.current()
            halo(p,16,24,180,self.acc[lev],.105 if not self.mini else .14)
            if self.mini:self.drawMini(lev,title,desc,glyph)
            else:
                halo(p,w,40,235,'#8A97FF',.17);halo(p,0,h,235,'#57BAFA',.10)
                self.header()
                if self.tab==0:self.overview(lev,title,desc,glyph)
                if self.tab==1:self.events()
                if self.tab==2:self.diagnostics()
                self.bottom()
            p.setClipping(False)
            p.setPen(QPen(color('#ffffff',.16 if self.dark else .92),1.1));p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect.adjusted(.6,.6,-.6,-.6),rad,rad)
        finally:p.end();self.p=None
    def header(self):
        p=self.p
        for i,(name,tone,tip) in enumerate([('close','#FF605C','关闭监控'),('min','#FFBD44','最小化'),('mini','#2BC840','迷你模式')]):
            x=23+i*20
            self.hit(name,x-9,10,18,27,tip)
            rounded(p,QRectF(x-6,18,12,12),6,QColor(tone),color('#000000',.08))
            if self.hover in ('close','min','mini'):
                if not i:svg(p,'close',x-5,19,10,'#752320',2.7)
                else:self.label('−' if i==1 else '+',x-6,17,12,13,11,'#543F17' if i==1 else '#0A5825',3,C)
        self.label('Codex 监控',86,10,202,27,14,self.ink,2,C)
        for x,k,ic,tip in [(303,'pin','pin','取消置顶' if self.pin else '保持置顶'),(334,'more','more','外观及窗口设置')]:
            if self.hit(k,x,10,28,28,tip):rounded(p,QRectF(x,10,28,28),10,color(self.div,.1))
            svg(p,ic,x+5,15,18,self.blue if k=='pin' and self.pin else self.sub,3.2 if k=='more' else 1.9,self.blue if k=='pin' and self.pin else 'none')
        rounded(p,QRectF(18,48,338,34),11,color(self.div,.092))
        track=21+111*self.tabPos
        rounded(p,QRectF(track,52,110,28),9,color('#121929',.095))
        rounded(p,QRectF(track,51,110,28),9,QColor('#566071' if self.dark else '#FFFFFF'))
        for i,t in enumerate(['概览','事件','诊断']):
            x=21+i*111;on=self.tab==i
            hov=self.hit('tab'+str(i),x,50,111,30)
            self.label(t,x,50,110,29,13,self.ink if on or hov else self.sub,2 if on else 1,C)
    def drawMini(self,lev,title,desc,glyph):
        p=self.p
        ball(p,34,32,21,lev,glyph)
        self.label(title,67,8,163,26,15,self.ink,2)
        compact=self.node().replace('-固定IP-',' ')
        suffix='多线路' if self.route.get('different') else ('连接不同' if self.route.get('mismatched') else (str(self.health['ms'])+' ms' if self.health.get('ms') else ''))
        hint=desc if lev==4 else 'Clash · '+compact+(' · '+suffix if suffix else '')
        self.label(hint,67,32,177,22,11,self.sub,1)
        hov=self.hit('mini',248,9,49,46,'退出迷你窗  ·  M')
        rounded(p,QRectF(246,17,47,30),15,color('#FFFFFF',.19 if hov else .11))
        self.label('展开',246,17,47,29,12,self.ink,2,C)
    @staticmethod
    def clean(s):
        return re.sub(r'[\U0001F1E6-\U0001F1FF\uFE0F🎛]','',s).strip()
    def node(self):
        return re.sub('[\U0001F1E6-\U0001F1FF]','',self.route.get('node') or '暂无节点').strip()
    def mode(self):
        m=self.route.get('mode');return {'rule':'规则','direct':'直连','global':'全局'}.get(m,m or '待检测')
    def overview(self,lev,title,desc,glyph):
        p=self.p
        halo(p,62,130,58,self.acc[lev],.11)
        rounded(p,QRectF(30,98,64,64),32,color(self.acc[lev],.09),color(self.acc[lev],.28))
        ball(p,62,130,26,lev,glyph)
        self.label(title,109,95,160,39,22 if len(title)>5 else 25,self.ink,3)
        hov=self.hit('miniHome',270,97,87,34,'切换到迷你窗  ·  M')
        rounded(p,QRectF(270,97,87,34),17,color(self.blue,.21 if hov else .115),color(self.blue,.15))
        svg(p,'small',281,105,18,self.blue,1.9)
        self.label('迷你窗',304,97,45,33,13,self.blue,2)
        self.label(desc,110,131,247,27,12,self.acc[4] if lev==4 else self.sub,1)
        self.hit('events',20,96,242,74,'查看最近 1 小时事件')
        self.panel(18,174,338,153)
        self.label('Clash 选择',34,182,78,27,12,self.sub,1)
        self.label(self.node(),112,182,175,27,13,self.ink,2)
        rounded(p,QRectF(289,185,51,22),11,color(self.blue,.11))
        self.label(self.mode(),289,184,51,23,12,self.blue,2,C)
        rt=self.route
        proc=rt.get('source','').lower()
        obs=self.clean(rt.get('observed') or '等待新连接')
        paths=rt.get('paths') or []
        if len(paths)>1:
            ordered=sorted(paths,key=lambda n:n!=rt.get('node'))
            obs=' / '.join(self.clean(n).replace('-固定IP-',' ') for n in ordered[:2])
            if len(paths)>2:obs+=f' 等 {len(paths)} 条'
        self.label('现有连接',34,211,78,25,12,self.sub,1)
        extra=' · 不同' if rt.get('mismatched') and len(paths)<2 else ''
        self.label(obs+extra,112,211,229,25,12,self.acc[2] if len(paths)>1 or extra else self.sub,1)
        info='Clash 选择  '+self.node()+'  /  '+self.clean(rt.get('group',''))+'\n已连接  '+('、'.join(self.clean(n) for n in rt.get('paths',[])) or obs)
        self.hit('route',23,178,330,64,info+'\n切换节点后，已建立的连接可能继续使用原线路。')
        self.line(34,245,340)
        self.label('所选节点延迟',34,254,126,19,12,self.sub,1)
        ms=self.health.get('ms')
        txt=str(ms) if ms else ('失败' if ms==0 else '—')
        self.label(txt,33,271,111,42,30 if ms else 21,self.ink if ms!=0 else self.acc[2],2,L,True)
        if ms:self.label('ms',40+QFontMetrics(font(30,2,True)).horizontalAdvance(txt),283,37,27,14,self.sub,1,L,True)
        self.chart()
        self.hit('probe',24,246,321,76,'点击复测 Clash 所选节点访问 ChatGPT 的延迟')
        self.label('最近 1 小时',22,343,161,26,14,self.ink,2)
        self.hit('all',242,342,116,28,'查看详情')
        self.label('全部事件',244,342,92,27,12,self.blue,1,R);svg(p,'chev',339,349,13,self.blue,2.3)
        self.panel(18,377,338,85)
        for i,(k,ic,col,t) in enumerate([('timeout','clock',2,'超时'),('stream','stream',5,'流中断'),('capacity','hour',4,'容量不足')]):
            x=18+113*i
            if i:self.p.setPen(QPen(color(self.div,.11),1));self.p.drawLine(x,396,x,443)
            self.label(str(sum(g.kind==k for g in self.groups)),x,384,112,36,23,self.ink,2,C,True)
            dx=x+56-(len(t)*12+20)/2
            svg(p,ic,dx,426,15,self.acc[col],2)
            self.label(t,dx+20,421,78,24,12,self.sub,1)
            self.hit('filter'+str(i),x,378,112,82,'查看'+t+'记录')
    def chart(self):
        p=self.p
        data=list(self.sample);x0=175;x1=337;top=259;bottom=302
        if len(data)<2:
            stat=self.health.get('stat')
            self.label('节点历史探测成功率' if stat else '等待首个样本',165,258,174,22,12,self.faint,0,R)
            if stat and stat['total']:self.label(f"{100*stat['ok']/stat['total']:.1f}%",161,278,178,33,20,self.blue,2,R,True)
            return
        hi=max(max(data)*1.05,1);lo=min(data)*.9
        points=[QPointF(x0+(x1-x0)*i/(len(data)-1),bottom-(v-lo)/(hi-lo)*(bottom-top)) for i,v in enumerate(data)]
        path=QPainterPath(points[0])
        for a,b in zip(points,points[1:]):
            mid=(a.x()+b.x())/2;path.cubicTo(mid,a.y(),mid,b.y(),b.x(),b.y())
        fill=QPainterPath(path);fill.lineTo(x1,312);fill.lineTo(x0,312);fill.closeSubpath()
        grad=QLinearGradient(0,top,0,312);grad.setColorAt(0,color(self.blue,.28));grad.setColorAt(1,color(self.blue,0))
        p.fillPath(fill,grad);p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(QColor(self.blue),2));p.drawPath(path)
        p.setPen(NO)
        for pt,val in zip(points,data):
            if not val or pt==points[-1]:
                col=self.blue if val else self.acc[3];p.setBrush(color(col,.16));p.drawEllipse(pt,6,6);p.setBrush(QColor(col));p.drawEllipse(pt,3,3)

    def filtered(self):
        k=getattr(self,'filterkind',None)
        return [g for g in self.groups if g.kind==k] if k else self.groups
    def events(self):
        p=self.p;rows=self.filtered()
        total=max(1,math.ceil(len(rows)/5))
        self.page=min(self.page,total-1)
        self.label('最近 1 小时',22,93,166,31,16,self.ink,2)
        k=getattr(self,'filterkind',None)
        self.label((core.NAMES[k]+' ×' if k else '全部')+'  ·  '+str(len(rows))+' 起',162,94,188,29,12,self.blue,1,R)
        self.hit('clear',162,90,191,31,'显示全部')
        self.panel(18,132,338,292)
        if not rows:
            ball(p,187,246,23,0,'check')
            self.label('没有相关记录',39,281,296,27,14,self.sub,1,C)
        for j,g in enumerate(rows[self.page*5:][:5]):
            y=133+j*58
            if j:self.line(36,y,336)
            col=self.acc[{'stream':5,'timeout':3 if g.level==3 else 2,'capacity':4,'quota':1,'auth':2}.get(g.kind,5)]
            icon={'stream':'stream','capacity':'hour','timeout':'clock'}.get(g.kind,'refresh')
            if self.hit('evt'+str(j),22,y,330,57,'点击查看重试详情'):
                rounded(p,QRectF(22,y+3,330,52),12,color(self.blue,.06))
            rounded(p,QRectF(32,y+14,30,30),10,color(col,.11))
            svg(p,icon,39,y+21,16,col,2.15)
            self.label(g.summary,72,y+6,186,24,13,self.ink,2)
            left=g.remaining(self.t)
            sub=g.first.role+('  ·  '+(seconds(left)+' 后重试' if left else g.first.model) if left or g.first.model else '')
            self.label(sub,72,y+28,218,22,11,self.sub,0)
            self.label(core.clock(g.last.ts),255,y+7,80,21,12,self.faint,1,R,True)
        for x,name,tip in [(20,'prev','上一页'),(317,'next','下一页')]:
            hov=self.hit(name,x,429,37,33,tip)
            if hov:rounded(p,QRectF(x,429,37,33),10,color(self.blue,.10))
            svg(p,'prev' if name=='prev' else 'chev',x+10,438,15,self.blue if (self.page if x==20 else total-self.page-1) else self.faint)
        self.label(f'{self.page+1}  /  {total}   ·   已合并重试',73,431,228,29,12,self.sub,1,C)
    def diagnostics(self):
        p=self.p;e=self.env;h=self.health;rt=self.route
        d=e.get('port');conflict=d and rt.get('port') and d!=rt['port']
        self.label('代理与传输',21,91,200,30,15,self.ink,2)
        hover=self.hit('probe',246,91,107,30,'刷新当前代理、站点延迟及配置，不触发换线')
        svg(p,'refresh',266,99,14,self.blue)
        self.label('检测中' if 'probe' in self.busy else '重新检测',279,94,70,24,12,self.blue,1,R)
        self.panel(18,127,338,198)
        state=rt.get('source') or '暂无进程连接'
        if rt.get('different'):state+=' · 多条线路'
        elif rt.get('mismatched'):state+=' · 与选择不符'
        for i,(left,right) in enumerate([('HTTPS 代理',e.get('addr','—')),('进程状态',e.get('timing','—')),('默认配置',e.get('provider','—')),('线路来源',state),('代理策略',self.clean(rt.get('group') or '—')),('节点控制','跟随 Clash · 只读')]):
            y=127+i*33
            if i:self.line(34,y,340)
            self.label(left,34,y,90,33,12,self.sub,1)
            if not i and conflict:right+=' · 端口不同'
            col=self.acc[2] if ('建议重启' in right or '不同' in right or '不符' in right or right=='未配置') else self.ink
            self.label(right,122,y,218,33,12,col,1,R)
            self.hit('info'+str(i),22,y,330,32,str(right)+'   '+[ '读取 Codex 的 .env','依据进程与文件时间判断，无法证明继承',e.get('ws',''),self.node(),rt.get('rule',''), '在 Clash 中选择地区和节点，监控不会自动切换'][i])
        self.panel(18,337,338,127)
        self.label('WebSocket 握手',34,346,164,25,14,self.ink,2)
        self.label(self.doctor,177,346,163,25,12,self.acc[0] if '101' in self.doctor else self.sub,1,R)
        self.label('用新进程测试内置配置，保留当前传输设置',34,374,313,21,12,self.sub)
        hov=self.hit('doctor',33,404,308,45,'运行 codex doctor 进行握手检测，不发送对话')
        rounded(p,QRectF(33,404,308,44),13,color(self.blue,.18 if hov else .11))
        self.label('诊断进行中…' if 'doctor' in self.busy else '运行连接诊断',33,405,308,41,14,self.blue,2,C)
    def bottom(self):
        label=('本地写入失败' if self.write_error else ('日志读取中' if not self.stamp else core.clock(self.stamp)+' 更新'))
        self.label(label,21,466,146,32,11,self.faint)
        self.label(('网络检测中…' if 'probe' in self.busy else '日志 2 秒  ·  网络 30 秒'),156,466,196,32,11,self.faint,0,R)
    def action(self,name):
        if name=='close':self.close();return
        if name=='min':self.showMinimized();return
        if name=='pin':
            self.pin=not self.pin;self.cfg.setValue('pin',self.pin)
            p=self.pos();self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,self.pin);self.show();self.move(p)
        if name in ('mini','miniHome'):
            right=self.x()+self.width()
            self.mini=not self.mini;self.resizePanel()
            g=(self.screen() or QApplication.primaryScreen()).availableGeometry()
            self.move(max(g.left()-10,min(right-self.width(),g.right()-self.width()+10)),max(g.top()-10,min(self.y(),g.bottom()-self.height()+10)))
        if name=='more':self.menu()
        if name.startswith('tab') or name in ('all','events','clear','route') or name.startswith('filter'):
            self.filterkind=None;self.page=0
            self.tab=int(name[-1]) if name.startswith('tab') else (2 if name=='route' else 1)
            self.slide.stop()
            if self.preview:self.tabPos=float(self.tab)
            else:
                self.slide.setStartValue(self.tabPos);self.slide.setEndValue(float(self.tab));self.slide.start()
            if name.startswith('filter'):self.filterkind=['timeout','stream','capacity'][int(name[-1])]
        if name=='prev':self.page=max(0,self.page-1)
        if name=='next':self.page=min(self.page+1,max(0,(len(self.filtered())-1)//5))
        if name=='probe':
            self.run('probe',lambda:core.check_route('manual'));self.run('env',core.environment)
        if name=='doctor' and 'doctor' not in self.busy:
            self.doctor='正在握手…';self.run('doctor',core.doctor)
        if name.startswith('evt'):
            idx=self.page*5+int(name[-1])
            if idx<len(self.filtered()):
                g=self.filtered()[idx];f=g.first
                note={'capacity':'服务端繁忙，可等待或换模型。不会自动切换 IP。','timeout':'如持续发生，请在诊断页检测连接。','stream':'响应流异常，不能单凭此记录判断断网。'}.get(g.kind,'请检查会话最新状态。')
                text=f.role+'    '+f.model+'\n'+core.clock(f.ts)+'  –  '+core.clock(g.last.ts)+'    '+g.summary+'\n'+note
                QToolTip.showText(QCursor.pos(),text,self,self.rect(),9000)
        self.update()
    def menu(self):
        menu=QMenu(self)
        menu.setStyleSheet('QMenu {padding:6px; border:1px solid '+self.tint+'; color:'+self.ink+';background:'+self.paper+';font-size:13px;} QMenu::item{padding:7px 16px 7px 25px;border-radius:6px;} QMenu::item:selected{background:#287DF7;color:white;}')
        items={}
        for k in ('自动','浅色','深色'):
            a=menu.addAction('跟随系统' if k=='自动' else k+'外观');a.setCheckable(True);a.setChecked(self.theme==k);items[a]=k
        menu.addSeparator()
        log=menu.addAction('打开日志文件夹');mini=menu.addAction('展开面板' if self.mini else '迷你模式')
        menu.addSeparator();quitact=menu.addAction('退出监控')
        picked=menu.exec(QCursor.pos())
        if picked in items:self.theme=items[picked];self.cfg.setValue('theme',self.theme)
        if picked==log:os.startfile(core.HOME)
        if picked==mini:self.action('mini')
        if picked==quitact:self.close()
        menu.deleteLater();self.hover='';self.update()
    def target(self,e):
        point=e.position()-QPointF(self.M,self.M)
        return next((k for k,(box,tip) in self.buttons.items() if box.contains(point)),'')
    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.RightButton:self.menu();return
        if e.button()!=Qt.MouseButton.LeftButton:return
        self.pressed=self.target(e)
        if not self.pressed:self.drag=e.globalPosition().toPoint()-self.pos()
    def mouseMoveEvent(self,e):
        if self.drag is not None:self.move(e.globalPosition().toPoint()-self.drag);return
        new=self.target(e)
        if new!=self.hover:
            self.hover=new;self.setToolTip(self.buttons.get(new,(None,''))[1])
            self.setCursor(Qt.CursorShape.PointingHandCursor if new else Qt.CursorShape.ArrowCursor);self.update()
    def leaveEvent(self,e):self.hover='';self.update()
    def mouseReleaseEvent(self,e):
        name=self.target(e);self.drag=None
        if name and self.pressed==name:self.action(name)
        self.pressed=None
    def mouseDoubleClickEvent(self,e):
        if not self.target(e) and (self.mini or e.position().y()<self.M+45):self.action('mini')
    def wheelEvent(self,e):
        if self.tab==1:self.action('prev' if e.angleDelta().y()>0 else 'next')
    def keyPressEvent(self,e):
        k=e.key()
        if k==Qt.Key.Key_Escape:
            if self.mini:self.action('mini')
            else:self.action('tab0')
        if k==Qt.Key.Key_M:self.action('mini')
        if k==Qt.Key.Key_P:self.action('pin')
        if k in (Qt.Key.Key_1,Qt.Key.Key_2,Qt.Key.Key_3):self.action('tab'+str(k-Qt.Key.Key_1))
        if k in (Qt.Key.Key_Left,Qt.Key.Key_Right):self.action('tab'+str((self.tab+(1 if k==Qt.Key.Key_Right else -1))%3))
