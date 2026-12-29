const iso=t=>new Date(t).toISOString().slice(0,10)
const today=()=>iso(Date.now()+28800000)
const plus=(day,n)=>iso(Date.parse(day)+86400000*n)
const weekday=d=>(new Date(d).getUTCDay()+6)%7
const week='一二三四五六日'
const dayName=d=>d.slice(5).replace('-','月')+'日  周'+week[weekday(d)]
const stamp=t=>new Date(t+28800000).toISOString().slice(5,19).replace('T',' ')
const codePattern=/^(?:[A-Z][A-Z0-9]{0,8}(?:[.-][A-Z])?|\d{4,5}(?:\.HK)?|\d{6}(?:\.(?:SS|SZ|BJ|SH))?)$/
let timer,month='',selection='',extra=[],model='',filter=''
async function api(path,codes,more=false){
 const r=await fetch('/api/'+path+'?codes='+encodeURIComponent(codes.join(','))+(more?'&more=1':''),{signal:AbortSignal.timeout(20000)})
 if(!r.ok)throw Error()
 return r.json()
}
function chunks(arr,n=8){
 const out=[]
 for(let i=0;i<arr.length;i+=n)out.push(arr.slice(i,i+n))
 return out.length?out:[[]]
}
export async function desk(f,view,{el,button,link,local,save,ask,show}){
 clearTimeout(timer)
 const root=el('section',null,'desk')
 f.append(root)
 f.closest('main').scrollTop=0
 const normalize=s=>/^\d{4,5}$/.test(s)?s.padStart(5,'0')+'.HK':/^\d{6}$/.test(s)?s+(/^[48]|^92/.test(s)?'.BJ':/^[69]/.test(s)?'.SS':'.SZ'):s.replace('.SH','.SS').replace(/^([A-Z]+)\.([A-Z])$/,'$1-$2')
 const list=[...new Set(local('watch').map(normalize))],valid=list.filter(s=>codePattern.test(s))
 const row=(...children)=>{const x=el('div',null,'drow');x.append(...children);return x}
 const muted=t=>el('div',t,'muted')
 const note=muted('')
 note.setAttribute('role','status')
 if(view==='watch'){
  const form=el('form',null,'find'),input=el('input'),add=el('button','验证并添加','solid')
  input.placeholder='NVDA、600519 或 00700'
  input.setAttribute('aria-label','股票代码')
  input.maxLength=15
  input.required=true
  const results=el('div'),status=muted(''),last=new Map()
  const paint=()=>{
   results.replaceChildren()
   for(const s of list){
    const q=last.get(s)
    const a=el('div',null,'holding')
    const name=el('b',s,'ticker')
    const remove=button('移除',()=>{save('watch',list.filter(v=>v!==s));save('watch-names',local('watch-names').filter(y=>y.code!==s));show('watch')},'remove')
    a.append(row(name,el('span',q?.name||''),remove))
    if(q?.price){
     const price=el('strong',q.price.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:3})+' '+q.currency)
     const change=el('b',q.pct==null?'':(q.pct>0?'+':'')+q.pct+'%',q.pct>=0?'up':'down')
     a.append(row(price,change),muted(q.source+' · '+stamp(q.ts)+' 北京时间'+(Date.now()-q.ts>180000?' · 最近成交':'')+(q.stale?' · 更新失败':'')))
    }else a.append(muted(q?.error||(!valid.includes(s)?'旧代码格式无效':'正在核对行情…')))
    results.append(a)
   }
   if(!list.length)results.append(muted('暂无自选股。添加后，财报与公司活动会同步到日历。'))
  }
  async function tick(){
   if(!root.isConnected)return
   if(!document.hidden&&valid.length){
    for(const group of chunks(valid)){
     if(!root.isConnected)return
     const items=await api('stocks',group).catch(()=>[])
     for(const s of group){
      const q=items.find(x=>x.code===s)
      if(q?.price)last.set(s,q)
      else if(last.get(s)?.price)last.get(s).stale=true
      else last.set(s,q||{error:'行情暂不可用，请稍后重试'})
     }
     paint()
    }
    status.textContent='最近检查 '+stamp(Date.now()).slice(6)+' · 每 30 秒刷新，公开行情可能延迟'
   }
   if(root.isConnected)timer=setTimeout(tick,30000)
  }
  form.onsubmit=async e=>{
   e.preventDefault()
   const s=input.value.trim().toUpperCase()
   if(!codePattern.test(s)){note.textContent='代码格式错误，请输入美股、A 股或港股代码。';return}
   add.disabled=input.disabled=true
   note.textContent='正在核对代码和最新价格…'
   try{
    const [q]=await api('stocks',[s])
    if(!root.isConnected)return
    if(!q?.price){note.textContent=q?.error||'未验证，未添加';return}
    if(list.includes(q.code)){note.textContent=q.code+' 已在自选股中';return}
    list.unshift(q.code);valid.unshift(q.code);save('watch',list);save('watch-names',[...local('watch-names').filter(y=>y.code!==q.code),{code:q.code,name:q.name}]);last.set(q.code,q);paint()
    input.value='';note.textContent='已添加 '+q.code+' · '+q.name
    status.textContent='每 30 秒刷新 · 公开行情可能延迟'
   }catch{note.textContent='无法完成验证或保存，请稍后重试。'}
   finally{add.disabled=input.disabled=false}
  }
  form.append(input,add)
  root.append(form,note,status,results,button('查看未来事件',()=>show('calendar'),'calLink'))
  paint();tick();return
 }
 const next=view==='next',now=today(),monday=plus(now,7-weekday(now))
 if(!month)month=now.slice(0,7)
 const top=el('div'),grid=el('div'),body=el('div'),tools=el('div',null,'tools')
 if(next){filter=false}else if(selection&&!selection.startsWith(month))selection=''
 const report=muted('正在核对日程…'),hint=muted(model?'上次补查 · '+model:'')
 root.append(top,grid,tools,body,report,hint)
 let items=[],loading=true
 const apply=()=>{
  const start=next?monday:month+'-01',end=next?plus(monday,6):iso(Date.UTC(+month.slice(0,4),+month.slice(5),0))
  const entries=[...items,...extra,...local('calendar-custom')].filter(x=>x.date>=start&&x.date<=end)
  const set=new Set()
  const rows=entries.filter(x=>{
   if(x.manual&&x.symbol&&!list.includes(x.symbol))return false
   if(x.ai&&(/美联储.*纪要|摩尔线程.*大会|CES\s*2027/i.test(x.title)))return false
   if(x.ai){
    x.symbol=list.find(s=>x.title.toUpperCase().split(/[^A-Z0-9-]+/).includes(s.split('.')[0])||local('watch-names').some(y=>y.code===s&&y.name&&x.title.includes(y.name)))
    if(['投资者大会','解禁','财报','股东大会'].includes(x.kind)&&!x.symbol)return false
   }
   const k=x.date+(x.symbol||'')+(['财报','解禁'].includes(x.kind)&&x.symbol&&!x.manual?x.kind:x.title.replace(/\W/g,'').slice(0,80)+x.title.replace(/[^一-龥]/g,'').slice(-20))
   if(set.has(k))return false
   set.add(k);return true
  }).sort((a,b)=>a.date.localeCompare(b.date)||Number(list.includes(b.symbol))-Number(list.includes(a.symbol)))
  top.replaceChildren();grid.replaceChildren();body.replaceChildren()
  if(next){
   top.append(el('h2',monday.slice(5).replace('-','.')+' – '+end.slice(5).replace('-','.')),muted('下周一至周日 · 包含自选股及科技龙头财报'))
  }else{
   const shift=n=>{month=iso(Date.UTC(+month.slice(0,4),+month.slice(5)-1+n,1)).slice(0,7);selection='';apply()}
   const bar=row(el('h2',month.slice(0,4)+' 年 '+Number(month.slice(5))+' 月'),button('上月',()=>shift(-1)),button('本月',()=>{month=now.slice(0,7);selection='';apply()}),button('下月',()=>shift(1)))
   top.append(bar)
   grid.className='month'
   for(const w of week)grid.append(el('span',w))
   for(let i=0;i<weekday(start);i++)grid.append(el('span'))
   for(let date=start;date<=end;date=plus(date,1)){
    const matches=rows.filter(x=>x.date===date)
    const b=button(String(+date.slice(-2)),()=>{selection=selection===date?'':date;apply()},(date===now?'today ':'')+(date<now?'old ':'')+(selection===date?'chosen':''))
    b.setAttribute('aria-label',dayName(date)+'，'+matches.length+' 项')
    b.setAttribute('aria-pressed',String(selection===date))
    const dots=el('div',null,'dots')
    for(const kind of new Set(matches.map(x=>list.includes(x.symbol)?'自选':x.kind==='财报'?'财报':'重要')))dots.append(el('i',null,kind))
    b.append(dots);grid.append(b)
   }
  }
  const active=!next&&selection
  const selected=rows.filter(x=>(!active?next||month<now.slice(0,7)||x.date>=now:x.date===active)&&(!filter||list.includes(x.symbol)))
  const title=active?dayName(active):next?'下周安排':month<now.slice(0,7)?'当月事件':'即将发生'
  const titleBar=row(el('h3',title+' · '+selected.length),button(filter?'查看全部':'只看自选',()=>{filter=!filter;apply()}))
  if(active)titleBar.append(button('整月',()=>{selection='';apply()}))
  body.append(titleBar)
  if(!selected.length)body.append(muted(loading?'正在整理日程…':filter&&!list.length?'还没有添加自选股。':'暂无已核实的日程。'))
  let last=''
  for(const x of selected){
   if(last!==x.date&&!active)body.append(el('div',dayName(x.date),'dayLine'))
   last=x.date
   const box=el('div',null,'event'),watch=list.includes(x.symbol)
   box.append(el('span',watch?'自选 · '+x.kind:x.kind,'badge '+(watch?'mine':x.kind==='财报'?'earn':'')))
   const copy=el('div')
   copy.append(el('b',x.title),muted(x.info))
   if(x.url)copy.append(link('查看来源',x.url))
   if(x.manual)copy.append(button('移除提醒',()=>{save('calendar-custom',local('calendar-custom').filter(y=>y.id!==x.id));apply()}))
   box.append(copy);body.append(box)
  }
 }
 let completed=false
 function receive(obj){
   extra=obj.events.map(x=>({...x,ai:true,info:'新闻线索 · '+obj.model}))
   model=obj.model
   completed=true
   hint.textContent='补查完成 · '+model+' · 以公告为准'
   info.textContent=hint.textContent
   apply()
 }
 const localView=button('打开本机补查页',()=>{
   const popup=window.open('http://127.0.0.1:8765/calendar','_blank')
   if(!popup){info.textContent='请在本机浏览器打开 http://127.0.0.1:8765/calendar';return}
   function result(e){
     if(e.source!==popup||e.origin!=='http://127.0.0.1:8765'||e.data?.type!=='sidera-calendar')return
     window.removeEventListener('message',result)
     if(root.isConnected)receive(e.data.data)
   }
   window.addEventListener('message',result)
   setTimeout(()=>window.removeEventListener('message',result),300000)
 })
 const more=button('AI 补查',async()=>{
  completed=false
  more.disabled=true;hint.textContent='正在通过本机 Sidera 检索…';info.textContent='正在补查，若等待过久可打开本机补查页。'
  try{
   const r=await fetch('http://127.0.0.1:8765/api/calendar/local',{method:'POST',headers:{'X-Sidera-Calendar':'1'},signal:AbortSignal.timeout(90000)})
   if(!r.ok)throw Error()
   receive(await r.json())
  }catch{if(!completed)hint.textContent='无法直连，请点击「打开本机补查页」。'}
  finally{more.disabled=false;info.textContent=hint.textContent+' '+[...warnings].join('；')}
 })
 const manual=el('form',null,'manual'),when=el('input'),what=el('input'),type=el('select'),symbol=el('select')
 when.type='date';when.required=what.required=true;what.placeholder='事件名称';what.maxLength=90
 for(const t of ['投资者大会','财报','解禁','股东大会','其他'])type.add(new Option(t,t))
 symbol.add(new Option('不关联股票',''));for(const s of list)symbol.add(new Option(s,s))
 manual.append(when,type,symbol,what,el('button','保存提醒','solid'));manual.hidden=true
 manual.onsubmit=e=>{e.preventDefault();const date=when.value;if(!what.value.trim())return
  save('calendar-custom',[...local('calendar-custom'),{id:crypto.randomUUID(),date,kind:type.value,title:what.value.trim(),symbol:symbol.value,manual:true,info:'手动添加 · 仅此浏览器'}])
  month=date.slice(0,7);selection=date;filter=false;what.value='';manual.hidden=true;apply()}
 tools.append(row(more,localView,button(next?'查看月历':'下周事件',()=>{filter=false;show(next?'calendar':'next')}),...next?[]:[button('添加提醒',()=>{manual.hidden=!manual.hidden;when.value=selection||(month===now.slice(0,7)?now:month+'-01')})]),manual)
 if(!next){
  const legend=el('div',null,'legend')
  for(const t of ['重要事件','财报','自选'])legend.append(el('i',null,t),el('span',t))
  tools.prepend(legend)
 }
 const info=muted('');tools.append(info)
 const intro=muted('AI 补查从本机新闻库提取日期，优先 DeepSeek，额度不足转千问。公司活动及解禁可能不全。')
 root.append(intro)
 apply()
 const warnings=new Set()
 for(const [i,g] of chunks(valid).entries()){
  try{const a=await api('events',g,i>0);items.push(...a.items);a.warnings.forEach(w=>warnings.add(w))}
  catch{warnings.add('部分日程未加载，请刷新重试')}
 }
 loading=false;report.textContent='宏观时间按北京显示，财报与休市按交易所当地日。官方基础日程收录至 2027 年。'
 info.textContent=[...warnings].join('；')
 apply()
}
