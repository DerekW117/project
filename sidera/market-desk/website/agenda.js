import {iso,today,plus,weekday,week,codePattern,api,chunks,normalize} from '/desk.js'
// One page, three ranges. Times are Beijing; earnings and holidays are exchange-local dates.
const md=d=>Number(d.slice(5,7))+'月'+Number(d.slice(8))+'日'
const company={NVDA:'英伟达',MSFT:'微软',AAPL:'苹果',AMZN:'亚马逊',GOOG:'谷歌',GOOGL:'谷歌',META:'Meta',TSLA:'特斯拉',AMD:'AMD',AVGO:'博通',TSM:'台积电',ASML:'阿斯麦',MU:'美光',ORCL:'甲骨文',INTC:'英特尔',QCOM:'高通',NFLX:'奈飞',CRM:'赛富时',SMCI:'超微电脑',SNDK:'闪迪',AMAT:'应用材料',WDC:'西部数据',BABA:'阿里巴巴',BIDU:'百度',JD:'京东',PDD:'拼多多'}
// [title pattern, plain-language reason, key event]
const reasons=[
 [/非农/,'美国最重要的就业数据，直接影响降息预期，公布后美股常有明显波动。',true],
 [/CPI/,'美国通胀数据。高于预期通常压制降息预期和成长股，低于预期则相反。',true],
 [/PCE/,'美联储最看重的通胀指标，影响后续降息节奏。',true],
 [/利率决议/,'美联储公布利率决定，随后主席讲话，常是当月波动最大的时点之一。',true],
 [/会议纪要/,'上次议息会议的讨论细节，可看出官员对降息的分歧。',false],
 [/JOLTS/,'美国职位空缺数，反映招聘需求冷热，常在非农前公布。',false],
 [/PPI/,'生产端通胀，可提前反映部分 CPI 和 PCE 的走向。',false],
 [/GDP/,'美国经济增速。初值影响最大，修正值和终值影响较小。',false],
 [/贸易收支/,'美国进出口差额，会影响 GDP 估算，对股市影响通常较小。',false],
 [/休市|收盘|半日/,'当天不交易或提前收盘，注意调整下单和资金安排。',false],
 [/GTC/,'英伟达发布新一代芯片和路线图，影响整个 AI 算力产业链。',true],
 [/Computex/,'英伟达、AMD、英特尔和服务器厂商集中发布新品，影响 AI 硬件产业链。',true],
 [/两会/,'公布全年经济目标和产业政策方向，常影响 A 股主线。',true],
 [/OFC|光博会/,'光模块和光通信新品集中发布，影响光通信产业链。',false],
 [/SEMICON/,'芯片设备和材料厂商集中亮相，可观察订单和国产替代进展。',false],
 [/MWC/,'手机、通信和端侧 AI 新品集中发布。',false],
 [/Build/,'微软发布 AI 和云产品，影响 AI 应用预期。',false],
 [/上海车展/,'新车、智能驾驶和机器人集中发布，影响汽车产业链。',false],
 [/开发者先锋大会/,'国内 AI 应用和具身智能进展。',false],
 [/集中到期/,'股指、个股期权和股指期货同日到期，成交放大，尾盘波动可能加剧。',false],
 [/台积电月度营收/,'AI 芯片需求的月度风向标。',false],
 [/参议院要求英伟达/,'参议院就芯片出口管制继续调查。是否出席、说了什么，都可能影响英伟达和 AI 芯片股。',true],
 [/CES/,'全球最大消费电子展，芯片和硬件公司常在此发布新品。',false]]
const byKind={财报:'公司公布业绩和下一季指引，股价当天波动通常较大。',解禁:'限售股可以开始卖出，关注潜在抛压。',投资者大会:'管理层介绍战略和长期目标，可能更新指引。',股东大会:'对重要议案投票，关注分红、回购和人事。'}
const filters={全部:()=>true,自选股:x=>x.mine,'宏观与美联储':x=>['宏观','美联储'].includes(x.kind),财报:x=>x.kind==='财报',科技大会:x=>x.kind==='科技大会',中国政策:x=>x.kind==='中国政策',突发:x=>x.kind==='突发',休市:x=>x.kind==='交易日历'}
let range='week',month='',selection='',filter='全部',extra=[],model=''

export function describe(x,list,names){
 const mine=list.includes(x.symbol)
 const rule=reasons.find(([re])=>re.test(x.title))
 const name=company[x.symbol]||names.find(y=>y.code===x.symbol)?.name
 const phase=/盘后/.test(x.info)?'美股盘后':/盘前/.test(x.info)?'美股盘前':''
 return {...x,mine,
  key:Boolean(x.kind==='突发'||!x.ai&&rule?.[2]||mine&&['财报','投资者大会','解禁'].includes(x.kind)),
  why:x.why||rule?.[1]||byKind[x.kind]||'',
  clock:x.info?.match(/(?<!\d)([01]\d|2[0-3]):[0-5]\d/)?.[0]||phase||(x.end?'全天':x.kind==='交易日历'?'全天':'时间待定'),
  title:x.kind==='财报'&&!x.manual&&x.title===x.symbol+' 财报'?(name&&name.toUpperCase()!==x.symbol?name+' ':'')+x.symbol+' 财报':x.title,
  tentative:/预计|参考|线索/.test(x.info||'')}
}
// The three exchanges closing for one holiday read as a single line.
export function mergeHolidays(rows){
 const out=[]
 for(const x of rows){
  const [market,name]=x.kind==='交易日历'?x.title.split(' · '):[]
  const same=name&&out.find(y=>y.date===x.date&&y.holiday===name)
  if(same){same.markets.push(market);same.title=name+' · '+same.markets.join('、')}
  else out.push(name?{...x,holiday:name,markets:[market],title:name+' · '+market}:x)
 }
 return out
}
export async function agenda(f,{el,button,link,local,save,show}){
 const root=el('section',null,'agenda')
 f.append(root)
 f.closest('main').scrollTop=0
 const list=[...new Set(local('watch').map(normalize))],valid=list.filter(s=>codePattern.test(s)),names=local('watch-names')
 const now=today(),monday=plus(now,-weekday(now))
 if(!month)month=now.slice(0,7)
 const box=(cls,...children)=>{const x=el('div',null,cls);x.append(...children);return x}
 const soon=box('soon'),bar=box('bar'),chips=box('chips'),form=el('form',null,'manual'),body=box('body'),later=el('details',null,'later'),foot=el('details',null,'foot-note')
 chips.setAttribute('role','group');chips.setAttribute('aria-label','筛选事件')
 root.append(soon,bar,chips,form,body,later,foot)
 let alerts=[],items=[],pending=[],loading=true,aiState='',aiFailed=false
 const warnings=new Set()

 async function refreshAlerts(action={},silent=false){
  try{
   const r=await fetch('http://127.0.0.1:8765/api/calendar/alerts',{method:'POST',headers:{'X-Sidera-Calendar':'1'},body:JSON.stringify(action),signal:AbortSignal.timeout(5000)})
   if(!r.ok)throw Error()
   const data=await r.json()
   alerts=data.map(x=>({...x,alert:true,symbol:x.stocks[0],info:[x.status,x.stocks.join('、'),x.source,x.time.slice(0,16).replace('T',' ')+' 北京时间'].filter(Boolean).join(' · ')}))
   if(root.isConnected)render()
  }catch{if(!silent){warnings.add('本机突发提醒未连接，请重试');drawFoot()}}
 }
 function all(){
  const seen=new Set(),rows=[]
  for(const raw of [...items,...alerts.filter(x=>!x.banner&&x.status!=='取消'),...extra,...local('calendar-custom')]){
   const x={...raw}
   if(x.manual&&x.symbol&&!list.includes(x.symbol))continue
   if(x.ai){
    if(/美联储.*纪要|摩尔线程.*大会|CES\s*2027/i.test(x.title))continue
    if(items.some(y=>y.tag&&x.title.toLowerCase().includes(y.tag.toLowerCase())&&x.date>=y.date&&x.date<=(y.end||y.date)))continue
    x.symbol=list.find(s=>x.title.toUpperCase().split(/[^A-Z0-9-]+/).includes(s.split('.')[0])||names.some(y=>y.code===s&&y.name&&x.title.includes(y.name)))
    if(['投资者大会','解禁','财报','股东大会'].includes(x.kind)&&!x.symbol)continue
   }
   if(x.kind==='财报'&&!x.manual&&/\.(SS|SZ|BJ)$/.test(x.symbol)&&!list.includes(x.symbol))continue
   const k=x.date+(x.symbol||'')+(['财报','解禁'].includes(x.kind)&&x.symbol&&!x.manual?x.kind:x.title.replace(/\W/g,'').slice(0,80)+x.title.replace(/[^一-龥]/g,'').slice(-20))
   if(seen.has(k))continue
   seen.add(k);rows.push(describe(x,list,names))
  }
  const order=x=>/^\d/.test(x.clock)?x.clock:x.clock==='美股盘前'?'20:00':x.clock==='美股盘后'?'29:00':x.clock==='全天'?'00:00':'30:00'
  return mergeHolidays(rows).sort((a,b)=>a.date.localeCompare(b.date)||order(a).localeCompare(order(b)))
 }
 // A multi-day event shows once: on its first day, or on the first visible day while it is running.
 const on=(rows,d,first)=>rows.filter(x=>x.date===d||d===first&&x.date<d&&d<=x.end)
 const away=d=>{const n=Math.round((Date.parse(d)-Date.parse(now))/86400000);return n<=0?'今天':n===1?'明天':n===2?'后天':n+' 天后'}

 function line(x){
  const row=el('details',null,'ev'+(x.key?' key':'')),head=el('summary')
  const name=el('span',x.title,'name')
  if(x.end)name.append(el('em','至 '+md(x.end)))
  head.append(el('span',x.clock,'clock'),name)
  const tags=box('tags')
  if(x.key)tags.append(el('i','重点','t-key'))
  if(x.impact)tags.append(el('i',x.impact,x.impact==='利好'?'t-up':x.impact==='利空'?'t-down':'t-kind'))
  if(x.mine)tags.append(el('i','自选','t-mine'))
  tags.append(el('i',x.kind==='交易日历'?'休市':x.kind,'t-kind'))
  head.append(tags);row.append(head)
  const more=box('more')
  if(x.why)more.append(el('p',x.why))
  const meta=[x.ai?'来自新闻线索，以公告为准':x.manual?'手动添加，仅保存在此浏览器':x.kind==='财报'?(x.tentative?'预计日期，以公司公告为准；':'')+'按交易所当地日期':x.info]
  if(meta[0])more.append(el('small',meta[0]))
  if(x.url)more.append(link('查看来源 ↗',x.url))
  if(x.alert){
   if(x.vote)more.append(el('small','已反馈 · '+x.vote))
   else for(const action of ['有用','没用'])more.append(button(action,()=>refreshAlerts({id:x.id,action})))
   more.append(button('关闭提醒',()=>refreshAlerts({id:x.id,action:'关闭'})))
  }
  if(x.manual)more.append(button('删除提醒',()=>{save('calendar-custom',local('calendar-custom').filter(y=>y.id!==x.id));render()}))
  row.append(more)
  return row
 }
 function dayBlock(rows,d,hideEmpty,first){
  const mine=on(rows,d,first)
  if(!mine.length&&hideEmpty)return null
  const label=box('day',el('b',String(Number(d.slice(8)))),el('span','周'+week[weekday(d)]),el('small',d===now?'今天':d===plus(now,1)?'明天':d.endsWith('-01')?Number(d.slice(5,7))+'月':''))
  const events=box('events',...mine.map(x=>line(x)))
  if(!mine.length)events.append(el('p',loading?'正在加载…':weekday(d)>4?'周末':'暂无安排','none'))
  return box('dayrow'+(d===now?' now':'')+(mine.length?'':' empty'),label,events)
 }
 function render(){
  const every=all(),rows=every.filter(filters[filter])
  // Next three key events, always visible whichever range is open.
  soon.replaceChildren()
  const hot=alerts.filter(x=>x.banner),groups=new Map()
  if(hot.length)soon.append(el('h2','突发'))
  for(const x of hot){
   const k=x.time.slice(0,10)+x.group
   if(!groups.has(k))groups.set(k,[])
   groups.get(k).push(describe(x,list,names))
  }
  for(const group of groups.values()){
   for(const x of group.slice(0,group.length>5?4:5))soon.append(line(x))
   if(group.length>5){
    const more=el('details')
    more.append(el('summary',group[0].group+' · 另有 '+(group.length-4)+' 条'),...group.slice(4).map(line))
    soon.append(more)
   }
  }
  const next=every.filter(x=>x.key&&x.date>=now).slice(0,3)
  if(next.length)soon.append(el('h2','接下来最重要'),box('cards',...next.map(x=>{
   const c=button('',()=>{month=x.date.slice(0,7);selection=x.date;range='month';filter='全部';render()},'card')
   c.append(el('strong',away(x.date)),el('span',x.title),el('small',md(x.date)+' 周'+week[weekday(x.date)]+' · '+x.clock))
   return c})))
  else soon.append(el('p',loading?'正在整理日程…':'近期没有重点事件。','none'))

  const go=(r,t)=>{const b=button(t,()=>{range=r;selection='';render()},range===r?'on':'');b.setAttribute('aria-pressed',String(range===r));return b}
  const add=button('＋ 添加提醒',()=>{form.hidden=!form.hidden;when.value=selection||now;if(!form.hidden)what.focus()},'add')
  bar.replaceChildren(box('seg',go('week','本周'),go('next','下周'),go('month','月历')),add)
  const span=range==='month'?null:range==='week'?[now,plus(monday,6)]:[plus(monday,7),plus(monday,13)]
  const from=span?span[0]:month+'-01',to=span?span[1]:iso(Date.UTC(+month.slice(0,4),+month.slice(5),0))
  const count=fn=>every.filter(x=>(x.end||x.date)>=from&&x.date<=to&&fn(x)).length
  chips.replaceChildren(...Object.keys(filters).map(k=>{const b=button(k+' '+count(filters[k]),()=>{filter=k;render()},filter===k?'on':'');b.setAttribute('aria-pressed',String(filter===k));return b}))

  body.replaceChildren()
  if(span){
   body.append(el('p',md(from)+(from===to?'':' – '+md(to))+(range==='week'?'（今天起）':'')+' · 北京时间','rangeline'))
   for(let d=from;d<=to;d=plus(d,1)){const b=dayBlock(rows,d,filter!=='全部',from);if(b)body.append(b)}
   if(filter!=='全部'&&!count(filters[filter]))body.append(el('p',filter==='自选股'&&!list.length?'还没有添加自选股。':'这段时间没有「'+filter+'」事件。','none'))
  }else drawMonth(rows,from,to)
  drawLater()
  drawFoot()
 }
 function drawMonth(rows,from,to){
  const shift=n=>{month=iso(Date.UTC(+month.slice(0,4),+month.slice(5)-1+n,1)).slice(0,7);selection='';render()}
  const nav=box('monthnav',button('‹',()=>shift(-1)),el('h3',month.slice(0,4)+' 年 '+Number(month.slice(5))+' 月'),button('›',()=>shift(1)))
  nav.firstChild.setAttribute('aria-label','上个月');nav.lastChild.setAttribute('aria-label','下个月')
  if(month!==now.slice(0,7))nav.append(button('回到本月',()=>{month=now.slice(0,7);selection='';render()},'back'))
  const grid=box('cal')
  for(const w of week)grid.append(el('span',w,'dow'))
  // The current month opens on this week, so past weeks do not push the future down.
  const first=month===now.slice(0,7)?(monday>from?monday:from):from
  for(let i=0;i<weekday(first);i++)grid.append(el('span'))
  for(let d=first;d<=to;d=plus(d,1)){
   const mine=on(rows,d,now)
   const c=button('',()=>{selection=selection===d?'':d;render()},'cell'+(d===now?' now':'')+(d<now?' past':'')+(selection===d?' on':''))
   c.setAttribute('aria-label',md(d)+' 周'+week[weekday(d)]+'，'+mine.length+' 项')
   c.setAttribute('aria-pressed',String(selection===d))
   c.append(el('b',String(Number(d.slice(8)))))
   const sorted=[...mine].sort((a,b)=>b.key-a.key||b.mine-a.mine)
   for(const x of sorted.slice(0,2))c.append(el('span',x.holiday||x.title.replace(/^美国 |^美联储 ?/,'').replace(/ 与个人收支| 职位空缺/,''),'mini'+(x.mine?' m':x.kind==='财报'?' e':'')+(x.key?' k':'')))
   if(mine.length>2)c.append(el('small','+'+(mine.length-2)))
   if(mine.length)c.append(el('i',String(mine.length),'cnt'+(mine.some(x=>x.key)?' k':'')))
   grid.append(c)
  }
  body.append(nav,grid)
  if(selection){const b=dayBlock(rows,selection,false,selection);body.append(b);return}
  const start=month===now.slice(0,7)?now:from
  let any=false
  for(let d=start;d<=to;d=plus(d,1)){const b=dayBlock(rows,d,true,start);if(b){any=true;body.append(b)}}
  if(!any)body.append(el('p',loading?'正在加载…':'本月没有符合条件的事件。','none'))
 }

 // Yearly events whose date is not announced yet. They leave once their month has passed.
 function drawLater(){
  const kinds={科技大会:1,中国政策:1},rows=pending.filter(([until,,kind])=>until>=now.slice(0,7)&&(filter==='全部'||filter===kind&&kinds[kind]))
  later.hidden=!rows.length
  later.replaceChildren(el('summary','日期还没公布 · '+rows.length+' 项'),...rows.map(([,when,kind,title,why,key])=>{
   const name=el('span',title,'name'),tags=box('tags')
   if(key)tags.append(el('i','重点','t-key'))
   tags.append(el('i',kind,'t-kind'))
   return box('pend',el('span',when,'clock'),name,tags,el('p',why))}))
 }
 // Manual reminders stay in this browser, as before.
 const when=el('input'),what=el('input'),type=el('select'),symbol=el('select')
 when.type='date';when.required=what.required=true;what.placeholder='事件名称';what.maxLength=90
 when.setAttribute('aria-label','日期');what.setAttribute('aria-label','事件名称');type.setAttribute('aria-label','类型');symbol.setAttribute('aria-label','关联股票')
 for(const t of ['投资者大会','财报','解禁','股东大会','其他'])type.add(new Option(t,t))
 symbol.add(new Option('不关联股票',''));for(const s of list)symbol.add(new Option(s,s))
 form.append(when,what,type,symbol,el('button','保存','solid'));form.hidden=true
 form.onsubmit=e=>{e.preventDefault();if(!what.value.trim())return
  save('calendar-custom',[...local('calendar-custom'),{id:crypto.randomUUID(),date:when.value,kind:type.value,title:what.value.trim(),symbol:symbol.value,manual:true,info:''}])
  month=when.value.slice(0,7);selection=when.value;range='month';filter='全部';what.value='';form.hidden=true;render()}

 // Data notes and the local AI top-up sit below the schedule, out of the way.
 function receive(obj){
  extra=obj.events.map(x=>({...x,ai:true,info:'新闻线索 · '+obj.model}));model=obj.model
  aiState='已从本机新闻补充 '+extra.length+' 条线索（'+model+'）。';aiFailed=false;render()
 }
 async function topUp(){
  aiState='正在从本机新闻里找日期…';aiFailed=false;drawFoot()
  let done=false
  try{
   const r=await fetch('http://127.0.0.1:8765/api/calendar/local',{method:'POST',headers:{'X-Sidera-Calendar':'1'},signal:AbortSignal.timeout(90000)})
   if(!r.ok)throw Error()
   receive(await r.json());done=true
  }catch{if(!done&&root.isConnected){aiState='浏览器连不上本机后端。请在运行 Sidera 的 Mac 上改用本机页面。';aiFailed=true;drawFoot()}}
 }
 function openLocal(){
  const popup=window.open('http://127.0.0.1:8765/calendar','_blank')
  if(!popup){aiState='请在本机浏览器打开 http://127.0.0.1:8765/calendar';drawFoot();return}
  const result=e=>{
   if(e.source!==popup||e.origin!=='http://127.0.0.1:8765'||e.data?.type!=='sidera-calendar')return
   window.removeEventListener('message',result)
   if(root.isConnected)receive(e.data.data)
  }
  window.addEventListener('message',result)
  setTimeout(()=>window.removeEventListener('message',result),300000)
 }
 function drawFoot(){
  const open=foot.open||aiFailed
  const busy=aiState.startsWith('正在')
  const run=button('从新闻补充事件',topUp);run.disabled=busy
  const acts=box('acts',run);if(aiFailed)acts.append(button('打开本机页面',openLocal,'solid'))
  const state=el('p',aiState||'让本机 Sidera 从已抓取的新闻里找未来日期，补充公司活动。需在运行后端的 Mac 上使用。');state.setAttribute('role','status')
  foot.replaceChildren(el('summary','数据说明与补充'+(warnings.size?' · '+warnings.size+' 项数据暂缺':'')),state,acts)
  if(warnings.size){const ul=el('ul');for(const w of warnings)ul.append(el('li',w));foot.append(ul)}
  foot.append(el('p','A 股财报只展示自选股。「重点」指非农、CPI、PCE、美联储利率决议、英伟达 GTC、Computex、全国两会等重大会议、重要突发事件，以及自选股的财报、投资者大会和解禁。标「预计」的日期可能调整。宏观数据为北京时间；财报和休市按交易所当地日期，美股盘后对应北京时间次日凌晨。'))
  foot.open=open
 }
 render()
 void refreshAlerts({},true)
 const timer=setInterval(()=>{if(!root.isConnected)clearInterval(timer);else if(!document.hidden)void refreshAlerts({},true)},60000)
 for(const [i,g] of chunks(valid).entries()){
  try{const a=await api('events',g,i>0);items.push(...a.items);pending.push(...a.pending||[]);a.warnings.forEach(w=>warnings.add(w))}
  catch{warnings.add('部分日程未加载，请点右上角刷新')}
  if(!root.isConnected)return
 }
 loading=false;render()
}
