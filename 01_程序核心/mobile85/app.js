
const $=s=>document.querySelector(s),paths=[
'M3 11 12 3l9 8v10h-6v-7H9v7H3Z',
'M3 5h18v13H3z M9 21h6 M10 9l5 3-5 3z',
'M8 5h13M8 12h13M8 19h13M3 5h.2M3 12h.2M3 19h.2',
'M3 4h18v13H3z M12 17v4M8 21h8',
'M3 8q9-8 18 0M6 12q6-6 12 0M9 16q3-3 6 0M12 20h.1',
'M8 5v14M16 5v14','M5 5h14v14H5z','M8 4l11 8-11 8z','M9 5l7 7-7 7','M4 12h16M12 4l8 8-8 8']
const icon=(i,w=22)=>'<svg aria-hidden="true" width="'+w+'" height="'+w+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="'+(i==5?3:1.8)+'"><path d="'+paths[i]+'"/></svg>'
const logo='<svg width="32" height="32" viewBox="0 0 32 32"><path d="M16 1L29 29 16 22 3 29Z" fill="#73d7ff"/><path d="M16 1V22L3 29Z" fill="#5094ff"/><path d="M16 11l4 9-4-2-4 2z" fill="white"/></svg>'
const sky=()=>`<svg class="sky" viewBox="0 0 360 190" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><defs><radialGradient id="b" cx=".8" cy=".36" r=".72"><stop stop-color="#628ab7"/><stop offset=".55" stop-color="#254573"/><stop offset="1" stop-color="#172740"/></radialGradient><linearGradient id="fog"><stop stop-color="#13233a"/><stop offset=".55" stop-color="#14263d" stop-opacity=".65"/><stop offset="1" stop-color="#172944" stop-opacity="0"/></linearGradient></defs><rect width="360" height="190" fill="url(#b)"/>${Array.from({length:58},(_,i)=>'<circle cx="'+(i*137%360)+'" cy="'+((i*i*17+i*59)%99)+'" r="'+(.4+i%4*.21)+'" fill="#eefcff" opacity=".65"/>').join('')}<circle cx="284" cy="63" r="21" fill="#d8f5ff"/><path fill="#577ca5" d="M90 146L210 53 256 97 311 69 360 86V190H90"/><path fill="#b4d8f8" d="M170 84L210 53 256 97 213 72 219 88 202 71Z"/><path fill="#375781" d="M140 151L263 70 306 106 340 81 370 104V190H140"/><path fill="#93b7d9" d="M222 97L263 70 306 106 264 84 276 103 252 87Z"/>${[0,1,2].map(j=>'<path fill="'+['#224268','#172f50','#101f35'][j]+'" d="M0 160 '+Array.from({length:50},(_,i)=>{let x=i*8,y=133+j*17+10*Math.sin(i/5)-i*.56,h=10+i*i%17+j*6;return 'L'+(x-5)+' '+y+'l6 -'+h+' 6 '+h}).join(' ')+'V210H0Z"/>').join('')}<rect width="360" height="190" fill="url(#fog)"/></svg>`
const time=n=>[Math.floor(n/3600),Math.floor(n/60)%60,n%60].map(x=>String(x).padStart(2,'0')).join(':')
const btn=(act,txt,cls='')=>'<button data-a="'+act+'" class="'+cls+'">'+txt+'</button>'
const item=(a,b,c='')=>'<div class="item"><span>'+a+'<small>'+c+'</small></span><b>'+b+'</b></div>'
const stats=rows=>'<div class="stats">'+rows.map(([a,b,c])=>'<div><small>'+a+'</small><b class="'+c+'">'+b+'</b></div>').join('')+'</div>'
const seg=(a,labels,idx)=>'<div class="seg">'+labels.map((t,i)=>btn(a+i,t,idx==i?'on':'')).join('')+'</div>'

let key='',page=0,span=5,model=null,connection='等待连接',timer,expiry,posTimer,gen=0
const esc=x=>String(x??'—').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
const fmt=x=>x==null?'—':Math.round(x).toLocaleString('en-US')
const states={idle:'待机',preview:'预览中',paused:'已暂停',manual:'手动接管',running:'运行中',closed:'已关闭',stale:'快照过期'}
function plot(points){
 const p=points.filter(([x])=>x<=span*60)
 if(p.length<2)return '<p class="dim" style="margin:22px 0">正在积累经验样本</p>'
 let low=p[0][1],high=Math.max(...p.map(v=>v[1]))
 const gaps=p.flatMap(([x,y],i)=>i&&p[i-1][0]-x>20?['<rect x="'+(5+310*(1-p[i-1][0]/p[0][0]))+'" y="6" width="'+310*(p[i-1][0]-x)/p[0][0]+'" height="73" rx="4" fill="var(--gold)" opacity=".14"/>']:[]).join('')
 const dots=p.map(([x,y])=>'<circle cx="'+(5+310*(1-x/p[0][0]))+'" cy="'+(74-64*(y-low)/Math.max(high-low,1))+'" r="2.4" fill="var(--cyan)"/>').join('')
 const line=p.map(([x,y],i)=>(!i||p[i-1][0]-x>20?'M':'L')+(5+310*(1-x/p[0][0]))+' '+(74-64*(y-low)/Math.max(high-low,1))).join(' ')
 return `<svg class="chart" viewBox="0 0 320 85" role="img" aria-label="累计经验增长">${gaps}<path stroke="var(--line)" stroke-dasharray="4 4" d="M0 15H320M0 45H320M0 75H320"/><path d="${line}" stroke="var(--cyan)" fill="none" stroke-width="3" stroke-linejoin="round"/>${dots}<circle cx="315" cy="${high==low?74:10}" r="4" fill="var(--cyan)"/></svg><div class="row dim"><span>采样 ${time(Math.round(p[0][0]))}</span><span>${gaps?'色块为采样间断':'累计增长'}</span></div>`
}
function xp(x,r){
 if(!x)return '<article><h2>经验收益</h2><br><p class="dim">等待本次运行的有效经验读数</p></article>'
 let live=!x.delayed&&r.state=='running',v=live?(span==5?x.r5:x.r10):null
 return `<article><div class="row"><h2>经验收益</h2>${seg('span',['5 分','10 分'],span==5?0:1)}</div><div class="row"><div><span class="num">${v>=10000?(v/10000).toFixed(2)+'万':fmt(v)}</span> / 时</div><div style="text-align:right"><b class="cyan">${x.pct==null?'—':x.pct.toFixed(2)+'%'}</b><br><small>EXP ${fmt(x.exp)}</small></div></div>${plot(x.points)}
 ${stats([['本次累计','+'+fmt(x.total),'green'],['每分钟',v==null?'—':fmt(v/60),''],['预计升级',!live||x.eta==null?'—':time(Math.round(x.eta)),'gold']])}
 <div class="row now"><span>本次均值 / 时</span><b>${live?fmt(x.average):"—"}</b></div><small>样本 ${Math.max(0,Math.round(x.sampleAge))} 秒前 · 窗口 ${Math.min(x.windowSeconds,span*60)} 秒 · ${live?'按可用样本估算':'历史读数 · 暂停估算'}${x.uncertain?' · 含待确认 '+fmt(x.uncertain):''}${x.gaps?' · 漏段 '+x.gaps:''}</small></article>`
}
function vital(type,value,color){
 const pct=value?100*value[0]/value[1]:0
 return `<div><div class="row"><b class="${color}">${type}</b><b>${value?pct.toFixed(1)+'%':'—'}</b></div><div class="bar"><i class="${color}" style="background:currentColor;width:${pct}%"></i></div><small>${value?value[0]+' / '+value[1]+(value[2]?' · 缓存':''):'暂无读数'}</small></div>`
}
const limits=[20,20]
try{
 const saved=JSON.parse(localStorage.getItem('astra.v85.vitals'))
 if(Array.isArray(saved)&&saved.length===2&&saved.every(v=>Number.isInteger(v)&&v>=0&&v<=100))limits.splice(0,2,...saved)
}catch{}
const prefs=$('#limits'),viewer=$('#viewer'),photo=$('#photo')
let recent=null,scale=1,dx=0,dy=0,gesture=null
function scope(r){
 return JSON.stringify([r.boot,r.run,r.state==='preview',r.epoch,r.configuredId,r.observed])
}
function remember(r,age){
 if(!r?.observed||r.checking||r.mismatch||!Number.isFinite(age)||age<0||age>=350||r.platform==null)return
 recent={scope:scope(r),pid:r.platform,stamp:Date.now()-age}
}
function historyText(r){
 if(!recent||!r?.observed||r.checking||r.mismatch||recent.scope!==scope(r)){recent=null;return ''}
 const age=Date.now()-recent.stamp
 if(age<0||age>=30000){recent=null;return ''}
 return '最近确认 P'+recent.pid+' · '+new Date(recent.stamp).toTimeString().slice(0,8)+' · '+Math.floor(age/1000)+' 秒前'
}
function transform(){
 scale=Math.max(1,Math.min(4,scale))
 const w=photo.clientWidth,h=photo.clientHeight
 const fit=Math.min(w/(photo.naturalWidth||w||1),h/(photo.naturalHeight||h||1))
 function bound(v,m){return Math.sign(v)*Math.min(Math.abs(v),Math.max(0,m/2))}
 dx=bound(dx,photo.naturalWidth*fit*scale-w)
 dy=bound(dy,photo.naturalHeight*fit*scale-h)
 photo.style.transform='translate('+dx+'px,'+dy+'px) scale('+scale+')'
 $('#zoom').textContent=scale.toFixed(1)+'×'
}
function center(){scale=1;dx=dy=0;gesture=null;transform()}
let ceiling=1,slow=0,good=0,burst=0,hideTimer,lastTap=null,tap=null
let events=[],activeAlerts=new Set(),offline=false
let storeID='', bootID='', lastSession='', failures=0, lastOk=0, storageOK=true
function persist(){
 if(!storeID)return
 try{localStorage.setItem(storeID,JSON.stringify(events));storageOK=true}catch{storageOK=false}
}
function attach(r){
 const id='astra.events37.'+r.client
 if(storeID!==id){
  events=[];activeAlerts.clear();recent=null
  storeID=id
  try{
   const rows=JSON.parse(localStorage.getItem(id)||'[]')
   if(Array.isArray(rows))events=rows.filter(e=>typeof e?.text==='string'&&typeof e.at==='string'&&e.ts>Date.now()-7*86400000).slice(0,50)
   for(const name of Object.keys(localStorage).filter(k=>k.startsWith('astra.events37.')&&k!==id)){
    try{const old=JSON.parse(localStorage.getItem(name))
     if(!old?.[0]?.ts||old[0].ts<Date.now()-7*86400000)localStorage.removeItem(name)
    }catch{}
   }
  }catch{storageOK=false}
 }
 const session=JSON.stringify([r.boot,r.run,r.epoch,r.state==='preview'])
 if(lastSession&&lastSession!==session){
  recent=null;activeAlerts.clear();center();slow=good=0
  if(bootID!==r.boot)logEvent('服务重启 · 已切换数据源')
  else if(r.run)logEvent('进入新运行会话')
 }
 lastSession=session;bootID=r.boot;lastOk=Date.now();failures=0
}
function diagnostics(){
 const r=model
 const device=r?.client?.startsWith('device-')?r.client.slice(7):r?.client==='device'?'原有设备':r?'临时访问':'等待连接'
 const reason=offline?'请检查电脑服务和私网连接':r?.state==='stale'?'数据流过期 · 请检查电脑采集':r?.mismatch?'请在电脑核对地图配置':r?.delay>=450?'响应偏慢 · 建议省流':r?'服务响应正常':'正在连接'
 return '<article class="list"><div class="item"><h2>故障诊断</h2><b class="'+(offline?'gold':'cyan')+'">'+esc(connection)+'</b></div>'+
 item('设备编号',esc(device))+item('请求耗时',r?.delay==null?'—':r.delay+' ms')+item('最近响应',lastOk?new Date(lastOk).toTimeString().slice(0,8):'—')+
 item('连续失败',failures+' 次')+item('记录保存',storageOK?'此浏览器':'仅本页')+'<div class="item">'+esc(reason)+'</div></article>'
}
function logEvent(text,desktop){
 events.unshift({desktop,ts:Date.now(),at:new Date().toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour12:false,hour:'2-digit',minute:'2-digit',second:'2-digit'}),text})
 events.length=Math.min(50,events.length);persist()
}
const desktopSeen=new Set()
function desktopEvents(r){
 if(!r.run||!Array.isArray(r.logEvents))return
 const topics={position:'人物定位',connection:'连接',sample:'采样',storage:'存储',capture:'画面采集',map:'地图',other:'运行'}
 for(const record of r.logEvents.slice(-12)){
  if(!Array.isArray(record))continue
  const [stamp,code,level]=record
  if(typeof code!=="string"||!Number.isSafeInteger(stamp)||!Object.prototype.hasOwnProperty.call(topics,code)||!['错误','提醒','恢复'].includes(level))continue
  const id=JSON.stringify([r.client,r.boot,r.run,stamp,code,level])
  if(desktopSeen.has(id))continue
  desktopSeen.add(id)
  if(desktopSeen.size>128)desktopSeen.delete(desktopSeen.values().next().value)
  if(events.some(e=>e.desktop===id))continue
  logEvent('电脑 · '+topics[code]+' · '+level,id)
 }
}
function observe(r){
 desktopEvents(r)
 if(offline){logEvent('连接恢复');offline=false}
 const alerts=new Map()
 if(r.mismatch)alerts.set('map','地图不匹配 · '+r.observed+' / '+r.configured)
 if(r.state==='stale')alerts.set('stale','快照过期')
 if(r.run&&r.errors>0)alerts.set('sampling','状态采样异常')
 if(r.run&&r.render===false)alerts.set('render','预览线程未运行')
 if(r.run&&r.xp?.delayed&&r.state==='running')alerts.set('xp','经验样本延迟')
 for(const [i,k] of ['hp','mp'].entries()){
  const v=r[k]
  if(limits[i]&&v&&!v[2]&&100*v[0]<=limits[i]*v[1])alerts.set(k,k.toUpperCase()+' 偏低 · '+(100*v[0]/v[1]).toFixed(1)+'%')
 }
 for(const [k,text] of alerts)if(!activeAlerts.has(k))logEvent(text)
 activeAlerts=new Set(alerts.keys())
}
function eventList(){
 return '<article><div class="row"><h2>运行异常记录 · '+events.length+'</h2>'+btn('clearEvents','清空','cyan')+'</div><small>本机最近 50 条 · 重新连接时过滤 7 天前记录</small>'+events.map(e=>'<div class="row now"><small>'+esc(e.at)+'</small><span style="overflow-wrap:anywhere">'+esc(e.text)+'</span></div>').join('')+'</article>'
}
function adapt(ms,hasImage){
 if(ms>=450){slow++;good=0}
 else if(ms<220&&hasImage){slow=0;good++}
 else {slow=good=0}
 const prior=quality
 if(slow>=2&&quality>0)quality--
 if(good>=5&&quality<ceiling)quality++
 if(prior!==quality){
  logEvent((quality<prior?'弱网降档 · ':'网络恢复 · ')+tiers[quality])
  slow=good=0
 }
}
function reveal(){
 clearTimeout(hideTimer)
 viewer.classList.remove('quiet')
 if(viewer.open)hideTimer=setTimeout(()=>viewer.classList.add('quiet'),2500)
}
function zoomAt(x,y){
 if(scale>1){center();return}
 const box=viewer.getBoundingClientRect()
 scale=2
 dx=box.left+box.width/2-x
 dy=box.top+box.height/2-y
 transform()
}
viewer.addEventListener('pointerdown',reveal)
viewer.addEventListener('mousemove',reveal)
viewer.addEventListener('keydown',reveal)
photo.addEventListener('dblclick',e=>{e.preventDefault();zoomAt(e.clientX,e.clientY);reveal()})
function tapZoom(e){
 const a=e.changedTouches[0],now=performance.now()
 if(e.type==='touchstart'&&e.touches.length===1)tap={x:a.clientX,y:a.clientY,now}
 else if(e.type==='touchend'&&tap&&e.touches.length===0){
  if(now-tap.now<260&&Math.hypot(a.clientX-tap.x,a.clientY-tap.y)<14){
   if(lastTap&&now-lastTap.now<330&&Math.hypot(a.clientX-lastTap.x,a.clientY-lastTap.y)<35){
    zoomAt(a.clientX,a.clientY);lastTap=null
   }else lastTap={...tap,now}
  }
  tap=null
 }else if(e.touches.length!==1||e.type==='touchcancel'){tap=lastTap=null}
 reveal()
}
function touch(e){
 tapZoom(e)
 e.preventDefault()
 const [a,b]=e.touches
 if(!a){gesture=null;return}
 const box=viewer.getBoundingClientRect()
 const x=(a.clientX+(b||a).clientX-box.left*2-box.width)/2
 const y=(a.clientY+(b||a).clientY-box.top*2-box.height)/2
 const dist=b?Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY):0
 if(e.type==='touchmove'&&gesture&&gesture.n===e.touches.length){
  const ratio=dist&&gesture.dist?Math.max(1,Math.min(4,scale*dist/gesture.dist))/scale:1
  dx=x-(gesture.x-dx)*ratio;dy=y-(gesture.y-dy)*ratio;scale*=ratio
  transform()
 }
 gesture={x,y,dist,n:e.touches.length}
}
for(const kind of ['touchstart','touchmove','touchend','touchcancel'])photo.addEventListener(kind,touch,{passive:false})
photo.onload=transform
window.addEventListener('resize',()=>{if(viewer.open)center()})
function syncViewer(){
 if(!viewer.open)return
 const r=model
 if(!r?.jpeg||!viewing||document.hidden){
  photo.removeAttribute('src');photo.hidden=true;$('#waiting').hidden=false
 }else{
  photo.hidden=false;$('#waiting').hidden=true
  if(photo.getAttribute('src')!=='data:image/jpeg;base64,'+r.jpeg)photo.src='data:image/jpeg;base64,'+r.jpeg
 }
 $('#latency').textContent=r?.jpeg?(quality<ceiling?'自动 ':'')+tiers[quality]+' · '+r.delay+' ms':'等待画面'
}
viewer.onclose=()=>{clearTimeout(hideTimer);tap=lastTap=null;photo.removeAttribute('src');center();document.body.style.overflow=''}
function settings(){
 for(const [i,k] of ['hp','mp'].entries())$('#'+k+'Limit').value=limits[i]
 $('#error').textContent=''
 prefs.showModal()
}
prefs.addEventListener('input',()=>{$('#error').textContent=''})
function saveLimits(){
 const values=['hp','mp'].map(k=>$('#'+k+'Limit').valueAsNumber)
 if(!values.every(x=>Number.isInteger(x)&&x>=0&&x<=100)){
  $('#error').textContent='请输入 0 到 100 的整数';return
 }
 limits.splice(0,2,...values)
 try{localStorage.setItem('astra.v85.vitals',JSON.stringify(limits))}catch{alert('浏览器未允许保存，仅本页生效')}
 prefs.close();draw()
}
// Compare capture instants, not response order. Deadlines are local monotonic times.
function sameFeed(a,b){
 return a&&b&&a.boot===b.boot&&a.epoch===b.epoch&&(a.run??null)===(b.run??null)&&
  a.configuredId===b.configuredId&&a.observed&&a.observed===b.observed&&
  !a.checking&&!a.mismatch&&!b.checking&&!b.mismatch
}
let quality=1,positionTimer,positionBusy=false
const tiers=['省流','标准','高清']
function positionLoop(){
 clearTimeout(positionTimer)
 positionTimer=setTimeout(positionLoop,155)
 let m=model;const id=gen
 if(positionBusy||!key||document.hidden||page||!m?.observed||m.checking||m.mismatch)return
 positionBusy=true
 const start=performance.now(),ac=new AbortController(),timeout=setTimeout(()=>ac.abort(),650)
 tryPosition()
 async function tryPosition(){
  try{
   const resp=await fetch('/api/v1/position',{headers:key===true?{}:{Authorization:'Bearer '+key},cache:'no-store',redirect:'error',signal:ac.signal})
   if(!resp.ok)return
   const p=await resp.json()
   if(id!==gen||page||document.hidden)return
   if(m!==model){
    if(!sameFeed(m,model))return
    m=model
   }
   const same=p.boot===m.boot&&p.epoch===m.epoch&&(p.run??null)===(m.run??null)&&p.configuredId===m.configuredId&&p.observed===m.observed&&!p.checking&&!p.mismatch
   const deadline=same&&p.ms!=null?start+350-p.ms:0
   const ttl=deadline-performance.now()
   if(same&&m.positionUntil>performance.now()&&deadline<=m.positionUntil)return
   m.positionUntil=deadline
   function update(platform,location){
    if(m!==model)return
    m.platform=platform;m.location=location
    const label=platform!=null?'平台 P'+platform:location
    for(const [el,value] of [[$('#recent'),historyText(m)],[$('#position'),label]]){
     if(!el||el.textContent===value)continue
     if(el.firstChild?.nodeType===3&&el.childNodes.length===1)el.firstChild.nodeValue=value
     else el.textContent=value
    }
   }
   clearTimeout(posTimer)
   if(!same)recent=null
   if(ttl<=0)return update(null,same?'等待新帧':'地图核对中')
   remember(m===model?{...m,platform:p.platform}:null,350-ttl)
   update(p.platform,p.location)
   posTimer=setTimeout(()=>update(null,'等待新帧'),ttl)
  }catch{}finally{clearTimeout(timeout);positionBusy=false}
 }
}
positionLoop()
let viewing=false
function panels(r){
 const alerts=[]
 if(r.checking)alerts.push('地图变化待确认 · 暂不显示平台')
 if(r.run&&r.errors>0)alerts.push('状态采样累计异常 '+fmt(r.errors)+' 次')
 if(r.run&&r.render===false)alerts.push('预览线程未运行')
 if(r.run&&r.xp?.delayed&&r.state==='running')alerts.push('经验样本延迟，已暂停估算')
 if(r.frameMs>=1500)alerts.push('画面更新延迟')
 for(const k of ['hp','mp']){
  const value=r[k]
  if(value&&!value[2]&&limits[k==='hp'?0:1]>0&&value[0]*100<=value[1]*limits[k==='hp'?0:1])alerts.push(k.toUpperCase()+' 偏低 · '+(100*value[0]/value[1]).toFixed(1)+'%')
 }
 const alert=alerts.length?'<article class="alert" role="status"><b>运行提醒</b><p>'+alerts.map(esc).join('<br>')+'</p></article>':''
 const image=seg('tier',tiers,quality)+(quality<ceiling?'<small class="gold">弱网自动降档 · 稳定后恢复'+tiers[ceiling]+'</small>':'')+(r.jpeg?'<img alt="游戏画面" style="display:block;width:100%;border-radius:12px;margin:8px 0" src="data:image/jpeg;base64,'+r.jpeg+'"><small>采样帧龄 '+r.frameMs+' ms · 请求 '+r.delay+' ms · '+(r.delay>450?'延迟偏高':r.quality!==['eco','standard','hd'][quality]?'换档中':'只读')+'</small>':'<p class="dim">正在加载'+tiers[quality]+'画面… '+(r.frameMs==null?'等待电脑预览帧':r.frameMs>=350?'等待新帧':'等待画面编码')+'</p>')
 return alert+'<article style="padding-block:10px"><div class="row"><h2>实时画面</h2>'+btn('view',viewing?'收起画面':'查看画面','cyan')+'</div>'+(viewing?image+btn('full','全屏查看 · 双指缩放','cyan'):'<small>按需更新 · 默认关闭</small>')+'</article>'
}
const realNames={start:'启动挂机',pause:'暂停挂机',resume:'继续挂机',stop:'停止挂机'}
let sent5='',result5=''
function livePanel(r){
 const c=r?.control5
 if(!c||r.replay)return ''
 return '<article><div class="row"><h2>实际控制</h2><small>剩余 '+(c.seconds>=86400?Math.floor(c.seconds/86400)+' 天 '+Math.floor(c.seconds%86400/3600)+' 小时':time(Math.max(0,c.seconds)))+'</small></div><div class="row">'+c.actions.filter(a=>Object.hasOwn(realNames,a)).map(a=>btn('real-'+a,realNames[a],a==='stop'?'red':'cyan')).join('')+'</div><small role="status">'+esc(c.ticket===sent5?result5:c.notice)+'</small></article>'
}
async function act5(action){
 const c=model?.control5
 if(!c||model.replay||!c.actions.includes(action)||sent5===c.ticket||document.hidden||!navigator.onLine)return
 if(!confirm('实际执行「'+realNames[action]+'」？将操作电脑上的当前方案。'))return
 if(document.hidden||model?.control5?.ticket!==c.ticket)return
 sent5=c.ticket;result5='正在提交，请勿重复操作';draw()
 const ac=new AbortController(),limit=setTimeout(()=>ac.abort(),2400)
 try{
  const r=await fetch('/api/v1/control',{method:'POST',headers:{'Content-Type':'application/json','X-Astra-View':'1'},body:JSON.stringify({ticket:c.ticket,action}),redirect:'error',signal:ac.signal})
  if(sent5===c.ticket)result5=r.status===202?'已提交，等待电脑状态更新':'未受理，请刷新核对授权和运行状态'
 }catch{if(sent5===c.ticket)result5='结果未知，请核对电脑，勿重复操作'}
 finally{clearTimeout(limit);if(model?.control5?.ticket===c.ticket)draw()}
}
function home(r){
 if(!r||(!r.run&&r.state!='preview'))return '<article><h1>'+esc(connection)+'</h1><p class="dim">'+(r?.state=='idle'?'等待电脑端开始预览。':'等待有效数据，连接恢复后自动更新。')+'</p></article>'
 const preview=r.state=='preview',conf=r.configured||r.mapName||'未选择'
 const loc=r.mismatch?'请核对路线':r.platform!=null?'平台 P'+esc(r.platform):esc(r.location||'定位中')
 const hero=`<article class="hero">${sky()}<div class="info"><div class="row"><span class="pill">${preview?'画面预览':esc(r.mode)}</span><b class="clock">${preview?(r.control5?'已授权':'只读'):time(r.elapsed)}</b></div>
 <h1>${esc(r.observed||'地图未确认')}</h1>
 <p>当前定位 · <span id="position">${loc}</span></p><div id="recent">${esc(historyText(r))}</div>
 <footer class="row"><span>配置 · ${esc(conf)}</span><span>配置 ID · ${esc(r.configuredId||r.mapId||'')}</span></footer></div></article>
 ${r.mismatch?'<article class="alert"><b>⚠ 地图不匹配</b><p>当前 '+esc(r.observed)+'，配置 '+esc(conf)+'。请在电脑核对路线。</p></article>':''}
 ${livePanel(r)}${panels(r)}<article><div class="meters">${vital('HP',r.hp,'red')+vital('MP',r.mp,'cyan')}</div>
 ${preview?'<div class="row now"><b>当前经验</b><b class="cyan">'+esc(r.currentExp||'等待识别')+'</b></div>':''}</article>`
 if(preview)return hero+'<article><h2>预览中</h2><p class="dim">运行后显示经验收益与趋势。预览期间不累计经验。</p></article>'
 return hero+xp(r.xp,r)+`<article class="list"><div class="item"><h2>运行健康</h2><small>快照 #${r.seq}</small></div>
 ${item('画面到达帧龄',r.frameMs==null?'—':r.frameMs+' ms','采样时')+item('预览线程',r.render?'存活':'未运行')+item('近期绘制峰值',r.paint+' ms')+item('日志排队',r.queue+' 条')+item('状态采样异常',r.errors+' 次')}</article>`
}
// M4.3. Only simulation receipts are persisted. No desktop action channel.
function demoBar(){
 const bar=document.createElement('aside'), dialog=document.createElement('dialog')
 bar.id='demo41';bar.hidden=true
 dialog.id='confirm41'
 document.body.append(bar,dialog)
 const style=document.createElement('style')
 style.textContent=`
 #demo41{position:fixed;z-index:4;left:0;right:0;max-width:456px;margin:auto;padding:10px 14px 12px;background:var(--card);color:var(--fg);border:1px solid var(--line);border-radius:20px 20px 0 0;box-shadow:0 -8px 28px #0002}
 #demo41 div,#confirm41 div{display:flex;align-items:center;justify-content:space-between;gap:9px}
 #demo41 small{font-size:12px;line-height:20px}
 #demo41 b{font-size:14px}
 #demo41 button,#confirm41 button{display:flex;align-items:center;gap:6px;justify-content:center;flex:1;min-height:44px;border-radius:13px;font-size:16px;font-weight:600;background:#68ddcb;color:#062728;margin-top:8px}
 #demo41 .pause{color:#ffcd76;background:#422f1c}
 #demo41 .stop,#confirm41 .stop{color:#ff939c;background:#472331}
 #demo41 button:disabled{opacity:.45}
 #confirm41{padding:22px;width:min(88vw,360px);border-radius:22px;margin:auto}
 #confirm41 p{font-size:15px;margin:12px 0}
 #confirm41 button:first-child{background:var(--line);color:var(--fg)}
 body:has(#demo41:not([hidden])) main{padding-bottom:calc(224px + env(safe-area-inset-bottom))}
 @media(max-height:430px){#demo41{padding:4px 10px}#demo41 button{margin-top:2px}}
 `
 document.head.append(style)
 let id='', state='', blocked='', pending=null, last='', permit='', deadline=0, fresh=0
 let timer, serial=0, fault=false, logKey='', audit=[], consumed=new Set()
 let active=null, revision=0, context='', notice=''
 const randomId=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join('')
 const tab=randomId()
 const actions={start:['启动挂机','运行中',7],pause:['暂停挂机','已暂停',5],resume:['继续挂机','运行中',7],stop:['停止挂机','已停止',6]}
 const history=document.createElement('dialog')
 history.id='audit42'
 document.body.append(history)
 const closePending=()=>{pending=null;if(dialog.open)dialog.close()}
 function record(event,op=pending){
  if(!logKey||fault)return false
  const entry={at:Date.now(),event,action:op?.action||'',number:op?.number||0,state}
  try{
   audit=[entry,...audit].slice(0,50)
   sessionStorage.setItem(logKey,JSON.stringify(audit))
   return true
  }catch{fault=true;return false}
 }
 function end(reason){
  clearTimeout(timer)
  if(active){
   active.controller.abort()
   record('回执未确认，请核对电脑记录',active)
   active=null
  }
  if(permit)record(reason)
  if(notice.startsWith('回执 #'))notice=''
  permit='';deadline=0;closePending()
 }
 function clear(){
  end('断线或展示结束')
  if(history.open)history.close()
  bar.hidden=true;id=last='';bar.replaceChildren()
 }
 const allowed=()=>!fault&&permit&&performance.now()<deadline&&performance.now()<fresh&&!document.hidden
 function options(){
  return state==='运行中'?['pause','stop']:state==='已暂停'?['resume','stop']:['start']
 }
 const valid=k=>!active&&allowed()&&options().includes(k)&&!(blocked&&['start','resume'].includes(k))
 function paint(){
  const hint=fault?'审计不可用':blocked||(active?'等待回执':notice||(!allowed()?'待电脑许可':'不操作电脑'))
  const text=state+hint+Boolean(allowed())
  if(last===text&&!bar.hidden)return
  last=text
  bar.innerHTML='<div><b>模拟 · '+state+'</b><small>'+hint+'</small><button type="button" class="audit" style="flex:none;min-height:34px;margin:0;padding:0 10px;background:var(--line);color:var(--fg);font-size:13px">记录</button></div><div>'+options().map(k=>'<button class="'+k+'" '+(!valid(k)?'disabled':'')+'>'+icon(actions[k][2],17)+actions[k][0]+'</button>').join('')+'</div>'
  bar.hidden=false
  bar.style.bottom=document.querySelector('nav').offsetHeight+'px'
 }
 function openLog(){
  history.innerHTML='<h2>本页模拟记录</h2><p>最近 50 条 · 仅当前标签页</p><pre style="font:13px/1.8 system-ui;white-space:pre-wrap"></pre><button>关闭</button>'
  history.querySelector('pre').textContent=audit.map(x=>new Date(x.at).toLocaleTimeString()+' '+(x.number?'#'+x.number+' ':'')+(actions[x.action]?.[0]||'')+' '+x.event).join('\n')||'暂无记录'
  history.querySelector('button').onclick=()=>history.close()
  history.showModal()
 }
 bar.onclick=e=>{
  const k=e.target.closest('button')?.className
  if(k==='audit')return openLog()
  if(!valid(k)||pending)return
  const op={action:k,number:++serial,scope:id,permit,from:state}
  if(!record('待确认',op)){paint();return}
  pending=op
  dialog.innerHTML='<h2>模拟'+actions[k][0]+'？</h2><p>电脑仅保存模拟记录，不执行实际操作。</p><div><button autofocus>取消</button><button class="'+k+'">确认模拟</button></div>'
  dialog.querySelector('button').onclick=()=>{record('取消');closePending();paint()}
  dialog.querySelector('.'+k).onclick=async()=>{
   if(op!==pending)return
   closePending()
   if(op.scope===id&&op.permit===permit&&op.from===state&&valid(k)){
    if(!record('请求模拟回执',op)){paint();return}
    active=op
    op.controller=new AbortController()
    const payload={batch:permit,context,revision,event:k,tab,request:randomId()}
    const limit=setTimeout(()=>op.controller.abort(),1600)
    paint()
    try{
     const response=await fetch('/api/v1/demo-receipt',{method:'POST',credentials:'same-origin',
      headers:{'Content-Type':'application/json','X-Astra-View':'1'},body:JSON.stringify(payload),
      redirect:'error',signal:op.controller.signal})
     if(!response.ok)throw Error(String(response.status))
     const ack=await response.json()
     if(active!==op)return
     if(!allowed()||op.scope!==id||permit!==op.permit||ack.revision!==revision+1||
       ack.result!==({start:'running',resume:'running',pause:'paused',stop:'stopped'})[k]||
       !Number.isSafeInteger(ack.receipt)||ack.receipt<1)throw Error()
     revision=ack.revision
     notice='回执 #'+ack.receipt
     if(record(notice+' · 模拟 → '+actions[k][1],op))state=actions[k][1]
    }catch(error){
     if(active!==op)return
     active=null
     notice=({'409':'状态冲突，请重新授权','403':'许可失效','401':'查看已撤销','503':'请检查电脑存储'})[error.message]||'回执未确认，请核对'
     record(notice,op)
     end('停止模拟')
    }finally{
     clearTimeout(limit)
     if(active===op)active=null
    }
   }else record('失效',op)
   paint()
  }
  dialog.showModal()
 }
 dialog.oncancel=()=>{record('取消');closePending();paint()}
 addEventListener('resize',()=>{if(id)bar.style.bottom=document.querySelector('nav').offsetHeight+'px'})
 addEventListener('offline',clear)
 addEventListener('pagehide',clear)
 function expire(){
  if(!permit)return
  const left=Math.min(deadline,fresh)-performance.now()
  if(left>0){timer=setTimeout(expire,left+1);return}
  end('许可或快照超时');paint()
 }
 return r=>{
  if(!r?.demo41?.seconds||!['preview','idle','running','paused','manual'].includes(r.state)||document.hidden)return clear()
  const next=JSON.stringify([r.demo41.id,r.client,r.boot,r.run,r.epoch,r.state,r.observed,r.configuredId])
  const reason=r.state==='manual'?'电脑接管':r.mismatch?'地图不匹配':r.checking||!r.observed?'等待地图确认':''
  const sim=r.demo41.simulation
  const token=sim&&/^[0-9a-f]{64}$/.test(sim.context)&&sim.seconds>0&&sim.seconds<=60&&/^[0-9a-f]{16}$/.test(sim.id)?sim.id:''
  const now=performance.now()
  if(next!==id||reason!==blocked){
   end('电脑状态或地图变化');if(history.open)history.close();last='';id=next;blocked=reason
   state=({running:'运行中',paused:'已暂停',manual:'已暂停'})[r.state]||'待机'
   const key='astra.sim42.'+r.client
   if(key!==logKey){
    logKey=key;fault=false;audit=[]
    try{
     const rows=JSON.parse(sessionStorage.getItem(key)||'[]')
     if(!Array.isArray(rows)||rows.some(x=>!x||typeof x.event!=='string'||!Number.isFinite(x.at)))throw Error()
     audit=rows.slice(0,50);serial=Math.max(0,...audit.map(x=>Number(x.number)||0))
    }catch{fault=true}
   }
  }
  if(permit&&(permit!==token||context!==sim?.context||!allowed()))end('许可撤销或超时')
  const seenKey=logKey+'.last'
  if(token&&!permit&&!consumed.has(token)&&!fault){
   try{
    consumed.add(token)
    if(sessionStorage.getItem(seenKey)!==token){
     sessionStorage.setItem(seenKey,token)
     if(r.state!=='manual'&&navigator.onLine&&record('模拟许可生效')){
      permit=token;context=sim.context;revision=0;notice=''
      state=({running:'运行中',paused:'已暂停'})[r.state]||'待机'
     }
    }
   }catch{fault=true}
  }
  if(permit){
   const remaining=Math.max(0,sim.seconds*1000-(r.delay||0))
   deadline=Math.min(deadline||Infinity,now+remaining)
   fresh=now+Math.max(0,2000-(r.age||0)-(r.delay||0))
   clearTimeout(timer);expire()
  }
  paint()
 }
}
const preview41=demoBar()
// Reconcile only display markup. Login, dialogs and the viewer own their own state.
function refreshPanel(root,markup){
 const tpl=document.createElement('template')
 tpl.innerHTML=markup
 if(root.matches('nav'))tpl.content.querySelector('.on')?.setAttribute('aria-current','page')
 function update(parent,target){
  const desired=Array.from(target.childNodes)
  for(const [i,next] of desired.entries()){
   const old=parent.childNodes[i]
   if(!old){parent.append(next);continue}
   if(old.isEqualNode(next))continue
   if(old.nodeName!==next.nodeName||old.namespaceURI!==next.namespaceURI){
    old.replaceWith(next);continue
   }
   if(old.nodeType!==1){old.nodeValue=next.nodeValue;continue}
   for(const attr of old.getAttributeNames()){
    if(!next.hasAttribute(attr))old.removeAttribute(attr)
   }
   for(const attr of next.getAttributeNames()){
    const value=next.getAttribute(attr)
    if(old.getAttribute(attr)!==value)old.setAttribute(attr,value)
   }
   update(old,next)
  }
  while(parent.childNodes.length>desired.length)parent.lastChild.remove()
 }
 update(root,tpl.content)
}
function draw(){
 syncViewer()
 refreshPanel($('header'),'<div class="flex">'+logo+'<strong>Astra</strong><span class="badge">'+(model?.replay?'离线回放':model?.control5?'可控制':'只读')+'</span></div><span class="flex '+(model?.run?'green':'gold')+'">'+icon(4,17)+esc(connection)+'</span>')
 refreshPanel($('section'),page?'<h1>设备</h1><article class="list">'+item('当前连接',esc(location.hostname))+item('访问权限',model?.control5?'限时控制':'仅查看')+item('网页协议',location.protocol==='https:'?'HTTPS':'HTTP · 未启用 HTTPS')+item('状态',esc(connection))+item('来源代次',model?.epoch??'—')+item('快照年龄',model?.age==null?'—':model.age+' ms','响应时')+'</article>'+diagnostics()+eventList()+'<article class="list">'+btn('limits','提醒阈值 · HP '+limits[0]+'% / MP '+limits[1]+'%','item')+btn('theme','切换深浅外观'+icon(8),'item')+btn('large','调整文字大小'+icon(8),'item')+btn('exit','退出本机查看','item red')+'</article><small>'+(key===true?'扫码授权最长 30 天，退出即撤销。':'临时密钥只在当前页面内存中保留。')+'</small>':home(model))
 refreshPanel($('nav'),['概览','设备'].map((x,i)=>btn('page'+i,icon(i?3:0)+x,page==i?'on':'')).join(''))

 preview41(page?null:model)
}
let scanEpoch=0,feed=null,joining=false
function stopScan(){
 scanEpoch++
 feed?.getTracks().forEach(track=>track.stop())
 feed=null
 $('#lens45')?.remove()
}
function pairingPage(msg){
 const secure=location.protocol==='https:'
 $('section').innerHTML='<article class="hero">'+sky()+'<div class="info"><span class="pill">Astra Mobile</span><h1>连接工作站</h1><p>仅查看运行数据</p></div></article>'+
 (secure?`<article id="join45"><h2>输入六位配对码</h2>
 <p class="dim" style="margin:8px 0 16px">电脑打开「更多 → 手机配对与权限」，选择「生成六位配对码」。</p>
 <input id="pin45" aria-label="六位配对码" inputmode="numeric" maxlength="6" autocomplete="off" placeholder="000000" style="text-align:center;letter-spacing:.32em;font:600 26px monospace;letter-spacing:.32em">
 <button id="submit45" class="primary">申请只读配对</button>
 <button id="scan45" style="width:100%;margin-top:10px;border:1px solid var(--line);border-radius:14px;color:var(--cyan);min-height:48px;font-weight:600">网页扫一扫</button>
 <p class="gold" id="notice45" role="status" style="margin-top:8px"></p></article>
 <small>电脑确认后信任此浏览器 30 天。扫码画面仅在本机处理。</small>`:'')+
 '<article><label for="key">电脑端访问密钥</label><input id="key" type="password" autocomplete="off" spellcheck="false" maxlength="64" placeholder="已有临时密钥">'+btn('enter','连接','primary')+'<p class="gold" role="alert">'+esc(msg)+'</p></article>'
 if(!secure)return
 const input=$('#pin45')
 input.oninput=()=>input.value=input.value.replace(/[^0-9]/g,'').slice(0,6)
 input.onkeydown=e=>{if(e.key==='Enter')$('#submit45').click()}
 $('#submit45').onclick=()=>{
  if(!/^[0-9]{6}$/.test(input.value))return $('#notice45').textContent='请输入六位数字'
  const pin=input.value;input.value='';join45(pin)
 }
 $('#scan45').onclick=scan45
}
async function scan45(){
 stopScan()
 const epoch=scanEpoch,box=document.createElement('dialog')
 box.id='lens45'
 box.innerHTML='<h2>扫描电脑配对码</h2><video muted playsinline style="width:100%;max-height:45vh;object-fit:contain;margin:10px 0"></video><p role="status">请允许使用后置摄像头</p><button class="primary">取消扫码</button>'
 document.body.append(box)
 box.querySelector('button').onclick=stopScan
 box.oncancel=stopScan
 box.showModal()
 const video=box.querySelector('video'),tip=box.querySelector('p')
 try{
  if(!window.jsQR)await new Promise((resolve,reject)=>{
   const lib=document.createElement('script')
   lib.src='/jsQR.js';lib.onload=resolve;lib.onerror=reject;document.head.append(lib)
  })
  if(epoch!==scanEpoch)return
  const stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false})
  if(epoch!==scanEpoch){stream.getTracks().forEach(t=>t.stop());return}
  feed=stream;video.srcObject=stream;video.muted=true;await video.play()
  tip.textContent='请对准当前工作站上的二维码'
  const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d',{willReadFrequently:true})
  const until=performance.now()+60000
  while(epoch===scanEpoch&&performance.now()<until){
   const size=Math.min(video.videoWidth,video.videoHeight)
   if(size){
    const n=Math.min(640,size)
    canvas.width=canvas.height=n
    ctx.drawImage(video,(video.videoWidth-size)/2,(video.videoHeight-size)/2,size,size,0,0,n,n)
    const decoded=window.jsQR(ctx.getImageData(0,0,n,n).data,n,n,{inversionAttempts:'dontInvert'})
    if(decoded){
     const prefix=location.origin+'/#pair='
     const value=decoded.data.slice(prefix.length)
     if(decoded.data.startsWith(prefix)&&/^[A-Za-z0-9_-]{43}$/.test(value)){
      stopScan();return join45(value)
     }
     tip.textContent='请使用当前工作站生成的二维码'
    }
   }
   await new Promise(r=>setTimeout(r,180))
  }
  if(epoch===scanEpoch){stopScan();$('#notice45').textContent='扫码超时，可直接输入六位码'}
 }catch{
  if(epoch===scanEpoch){stopScan();$('#notice45').textContent='摄像头不可用，请允许相机权限或输入六位码'}
 }
}
document.addEventListener('visibilitychange',()=>{if(document.hidden)stopScan()})
window.addEventListener('pagehide',stopScan)
async function join45(code){
 if(joining)return
 joining=true
 const box=$('section')
 box.innerHTML='<article><h2>正在申请只读配对…</h2></article>'
 const until=performance.now()+120000
 let handle=''
 try{
  while(performance.now()<until){
   const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),5000)
   let r
   try{
    r=await fetch(handle?'/api/v1/pair-status':'/api/v1/pair',{method:'POST',headers:{'X-Astra-View':'1'},body:handle||code,redirect:'error',signal:ctrl.signal})
   }finally{clearTimeout(timer)}
   if(r.status===204){key=true;connection='同步中';draw();return poll(++gen)}
   if(r.status!==202)return reset(r.status===429?'数字尝试次数已用完，请在电脑重新生成':r.status===503?'工作站暂不可用，请检查电脑存储':handle?'配对已拒绝或过期，请重新申请':'配对码无效或已使用，请核对电脑')
   if(!handle){
    const pending=await r.json()
    if(!/^[A-F0-9]{6}$/.test(pending.label)||!/^[A-Za-z0-9_-]{43}$/.test(pending.handle))throw Error()
    handle=pending.handle;code=''
    box.innerHTML='<article class="hero">'+sky()+'<div class="info"><span class="pill">等待电脑确认</span><h1>核对 '+pending.label+'</h1><p>仅在两端编号相同时允许只读访问。</p></div></article><article><h2>请在电脑上确认</h2><p class="dim">确认后此浏览器将自动连接。若编号不同，请在电脑拒绝请求。</p></article>'
   }
   await new Promise(r=>setTimeout(r,1100))
  }
  reset('配对超时，请重新生成')
 }catch{reset('未确认配对结果，请刷新检查或重新生成')}
 finally{joining=false}
}

function reset(msg=''){
 stopScan()
 preview41(null)
 if(storeID){try{localStorage.removeItem(storeID)}catch{}}
 storeID=bootID=lastSession='';lastOk=failures=0
 events=[];activeAlerts.clear();offline=false;recent=null;viewer.close();prefs.close()
 gen++;clearTimeout(timer);clearTimeout(expiry);clearTimeout(posTimer);key='';viewing=false;model=null;page=0
 $('header').innerHTML='<div class="flex">'+logo+'<strong>Astra</strong></div><span class="badge">V8.5 · 只读</span>'
 $('nav').innerHTML=''
 pairingPage(msg)
}
async function poll(id){
 if(id!=gen||!key||document.hidden)return
 const view=viewing&&page===0
 let refreshBy=Infinity,start=performance.now(),ac=new AbortController(),limit=setTimeout(()=>ac.abort(),1700)
 try{
  const r=await fetch(view?['/api/v1/view/eco','/api/v1/view','/api/v1/view/hd'][quality]:'/api/v1/status',{headers:key===true?{}:{Authorization:'Bearer '+key},cache:'no-store',redirect:'error',signal:ac.signal})
  if(id!=gen)return
  if(r.status==401)return reset(key===true?'':'密钥无效或已到期')
  if(!r.ok)throw Error()
  let x=await r.json(),delay=performance.now()-start
  if(id!=gen)return
  clearTimeout(expiry);clearTimeout(posTimer)
  if(!x.boot||!x.client)return reset('请重启电脑端 Astra Mobile 加载新版服务')
  if(x.v!==1||!(x.state in states))throw Error()
  let left=2000-(x.age||0)-delay
  if(left<=0||model?.boot===x.boot&&model?.run&&model.run===x.run&&x.seq<model.seq)x={state:'stale',replay:x.replay,boot:x.boot,client:x.client}
  function expire(ms,fn){
   if(ms<=0)fn()
   else setTimeout(()=>{if(model===x){fn();draw()}},ms)
  }
  for(const name of ['hp','mp','currentExp','hud']){
   // Refresh before the HUD disappears, without extending its lifetime.
   const remaining=x[name+'TTL']-delay
   if(remaining>0)refreshBy=Math.min(refreshBy,Math.max(180,remaining-260-delay))
   if(x[name+'TTL']!=null)expire(x[name+'TTL']-delay,()=>{
    if(name==='hud'){clearTimeout(posTimer);x.observed=null;x.mismatch=false;x.checking=false;x.platform=null;x.location='等待新帧'}
    else x[name]=null
   })
  }
  x.delay=Math.round(delay)
  if(x.xp){
   const e=x.xp
   e.sampleAge+=(x.age+delay)/1000
   expire(5000-e.sampleAge*1000,()=>{e.delayed=true})
  }
  if(x.jpeg)expire(1500-x.frameMs-delay,()=>{x.jpeg=null})
  if(!x.observed){x.platform=null;x.location='等待地图识别'}
  x.positionUntil=x.frameMs==null?0:start+350-x.frameMs
  if(sameFeed(x,model)&&model.positionUntil>performance.now()&&model.positionUntil>x.positionUntil){
   x.positionUntil=model.positionUntil
   x.platform=model.platform;x.location=model.location
  }
  if(x.observed&&x.positionUntil&&!x.mismatch&&!x.checking){
   const ttl=x.positionUntil-performance.now()
   const clear=()=>{if(model===x||ttl<=0){x.platform=null;x.location='等待新帧';if(model===x)draw()}}
   if(ttl<=0)clear()
   else posTimer=setTimeout(clear,ttl)
  }
  attach(x)
  remember(x,x.positionUntil?350+performance.now()-x.positionUntil:NaN)
  if(view&&viewing&&!page){
   if(x.jpeg)burst=0
   adapt(delay,!!x.jpeg)
  }
  observe(x)
  model=x;connection=states[x.state];draw()
  expiry=setTimeout(()=>{if(model===x){model=null;connection='快照过期';draw()}},Math.max(1,left))
 }catch(e){if(id===gen){failures++;recent=null;if(!offline)logEvent('连接中断');offline=true;if(view&&viewing)adapt(1700,false);model=null;connection='断线重连中';draw()}}
 finally{clearTimeout(limit);if(id===gen&&key)timer=setTimeout(()=>poll(id),model?Math.min(refreshBy,(view&&viewing&&!page?(burst>0&&model.delay<220?(burst--,120):[1000,520,335][quality]):850)):1400)}
}
function syncVisibility(){if(!key)return
 gen++;clearTimeout(timer);model=null;connection='同步中';draw();if(!document.hidden)poll(gen)
}
document.addEventListener('visibilitychange',syncVisibility)
window.addEventListener('online',syncVisibility)
window.addEventListener('offline',()=>{
 if(!key)return
 gen++;clearTimeout(timer);clearTimeout(expiry);clearTimeout(posTimer)
 model=null;connection='断线重连中';draw()
 timer=setTimeout(()=>{if(key&&!document.hidden)poll(gen)},1400)
})
window.addEventListener('pageshow',e=>{if(e.persisted)syncVisibility()})
document.addEventListener('keydown',e=>{if(e.key=='Enter'&&e.target.id=='key')$('[data-a=enter]').click()})
document.addEventListener('click',e=>{
 let a=e.target.closest('button')?.dataset.a;if(!a)return
 if(a.startsWith('real-'))return act5(a.slice(5))
 if(a==='full'){viewer.showModal();reveal();document.body.style.overflow='hidden';center();syncViewer();return}
 if(a==='leave')return viewer.close()
 if(a==='clearEvents'){events=[];persist();draw();return}
 if(a==='limits')return settings()
 if(a==='cancelLimits')return prefs.close()
 if(a==='saveLimits')return saveLimits()
 if(a==='center')return center()
 if(a==='plus'||a==='minus'){scale+=a==='plus'?.5:-.5;return transform()}
 if(a=='enter'){key=$('#key').value.trim();if(!key)return reset('请输入密钥');connection='同步中';draw();return poll(++gen)}
 if(a=='exit'){
  if(key!==true)return reset()
  fetch('/api/v1/logout',{method:'POST',headers:{'X-Astra-View':'1'},redirect:'error'})
   .then(r=>{if(!r.ok)throw Error();reset('手机授权已撤销')})
   .catch(()=>alert('未确认撤销，请在电脑端撤销手机授权。'))
  return
 }
 if(a.startsWith('tier')){quality=ceiling=Number(a.at(-1));slow=good=0;burst=4;return syncVisibility()}
 if(a=='view'){viewing=!viewing;burst=viewing?5:0;slow=good=0;return syncVisibility()}
 if(a=='theme')document.body.classList.toggle('light')
 if(a=='large')document.body.classList.toggle('large')
 if(a.startsWith('span'))span=a=='span0'?5:10
 if(a.startsWith('page')){viewing=false;page=+a.at(-1);window.scrollTo(0,0)}
 draw()
})
async function connectDevice(){
 const code=location.hash.match(/^#pair=([A-Za-z0-9_-]{43})$/)?.[1]
 if(location.hash)history.replaceState(null,'','/')
 if(location.protocol!=='https:')return reset()
 if(code){
  if(!confirm('允许此浏览器只读查看 Astra 30 天？仅确认自己电脑上刚生成的二维码。'))return reset()
  return join45(code)
 }
 key=true
 connection='同步中'
 draw()
 poll(++gen)
}
connectDevice()
