// Exchange dates stay local. Timed economic releases use Beijing civil time.
function stockCode(raw){
 const s=raw.trim().toUpperCase()
 if(/^\d{4,5}(\.HK)?$/.test(s))return s.split('.')[0].padStart(5,'0')+'.HK'
 if(/^\d{6}$/.test(s))return s+(/^[48]|^92/.test(s)?'.BJ':/^[69]/.test(s)?'.SS':'.SZ')
 if(/^\d{6}\.(SH|SS|SZ|BJ)$/.test(s))return s.replace('.SH','.SS')
 if(/^[A-Z][A-Z0-9]{0,8}([.-][A-Z])?$/.test(s))return s.replace('.','-')
 return ''
}
function qtSymbol(s){
 const [n,x]=s.split('.')
 return x?({HK:'hk',SS:'sh',SZ:'sz',BJ:'bj'}[x]+n):'us'+n.replace('-','.')
}
function eastern(date,clock){
 const t=Date.parse(date+'T12:00Z')
 const offset=12-Number(new Intl.DateTimeFormat('en-US',{hour:'numeric',hourCycle:'h23',timeZone:'America/New_York'}).format(t))
 return Date.parse(date+'T'+clock+'Z')+offset*3600000
}
async function qtBatch(list){
 const r=await fetch('https://qt.gtimg.cn/q='+list.map(qtSymbol).join(','),{signal:AbortSignal.timeout(4200)})
 if(!r.ok)throw Error()
 const lines=new TextDecoder('gb18030').decode(await r.arrayBuffer()).split(';')
 const out={}
 for(const code of list){
  const name=qtSymbol(code)
  const line=lines.find(x=>x.trim().startsWith('v_'+name+'="'))
  if(!line)continue
  const f=line.split('"')[1].split('~'),d=f[30]?.replace(/\D/g,'')
  if(!f[1]||!d||d.length!==14||+f[3]<=0||!Number.isFinite(+f[3]))continue
  if(name.startsWith('us')?!(f[2]===name.slice(2)||f[2].startsWith(name.slice(2)+'.')):f[2]!==name.slice(2))continue
  const date=d.slice(0,4)+'-'+d.slice(4,6)+'-'+d.slice(6,8),clock=d.slice(8,10)+':'+d.slice(10,12)+':'+d.slice(12)
  const ts=name.startsWith('us')?eastern(date,clock):Date.parse(date+'T'+clock+'+08:00')
  if(!ts||ts>Date.now()+60000||Date.now()-ts>31*DAY)continue
  out[code]={code,name:f[1],price:+f[3],pct:+f[4]?rounded(100*(f[3]/f[4]-1)):null,ts,currency:code.endsWith('.HK')?'HKD':code.includes('.')?'CNY':'USD',source:'腾讯行情'}
 }
 return out
}
async function exactQuote(code){
 if(!code)return {error:'代码格式错误'}
 const symbol=code.replace(/^0(\d{4}\.HK)$/,'$1')
 let missing=false
 for(const host of ['query1','query2']){
  try{
   const path='https://'+host+'.finance.yahoo.com/v8/finance/chart/'+symbol+'?interval=1m&range=1d&includePrePost=true'
   const item=await read(path,12)
   const series=item.chart?.result?.[0],m=series?.meta
   if(!m||m.symbol!==symbol||!['ETF','EQUITY'].includes(m.instrumentType))return {code,error:'无效的股票或 ETF 代码'}
   let price=m.regularMarketPrice,ts=m.regularMarketTime*1000
   const closes=series.indicators?.quote?.[0]?.close||[]
   const i=closes.findLastIndex(x=>Number.isFinite(x)&&x>0)
   if(i>=0&&series.timestamp[i]*1000>ts){price=closes[i];ts=series.timestamp[i]*1000}
   if(!ts||ts>Date.now()+60000||Date.now()-ts>31*DAY||!(price>0))throw Error()
   const prev=m.chartPreviousClose
   return {code,price:Math.round(price*1000)/1000,pct:prev?rounded((price/prev-1)*100):null,ts,currency:m.currency,name:m.shortName||m.longName||symbol,source:'Yahoo Finance'}
  }catch(e){if(e.message.includes('404'))missing=true}
 }
 return {code,error:missing?'未找到该股票代码':'暂时无法验证，请稍后重试'}
}
async function stockBatch(list){
 const data=await qtBatch(list).catch(()=>({}))
 return Promise.all(list.map(async s=>{
  const q=data[s]
  if(q&&(s.includes('.')||Date.now()-q.ts<120000))return q
  const fresh=await exactQuote(s)
  return q&&(!fresh.price||q.ts>=fresh.ts)?q:fresh
 }))
}

const leaders='NVDA MSFT AAPL AMZN GOOG META TSLA AMD AVGO TSM ASML MU ORCL INTC ARM QCOM NFLX CRM PLTR APLD PENG SMCI SNDK AMAT WDC IBM BABA BIDU JD PDD'.split(' ')
const avPage='https://www.alphavantage.co/documentation/#earnings-calendar'
async function earningsFeed(){
 const csv=await read('https://www.alphavantage.co/query?function=EARNINGS_CALENDAR&horizon=3month&apikey=demo',3600,false)
 const result={}
 for(const line of csv.split(/\r?\n/)){
  const f=line.split(','),date=f.at(-5)
  if(/^\d{4}-\d\d-\d\d$/.test(date)&&stockCode(f[0])===f[0])result[f[0]]=[date,f.at(-1)]
 }
 if(Object.keys(result).length<20)throw Error()
 return result
}
async function companyDate(code){
 const symbol=code.replace(/^0(\d{4}\.HK)$/,'$1')
 const url=quoteUrl(symbol)
 const r=await fetch(url,{signal:AbortSignal.timeout(5500),cf:{cacheTtl:3600}})
 if(!r.ok)throw Error()
 const t=(await r.text()).replaceAll('\\"','"')
 const d=t.match(/"earningsDate":\[\{"raw":\d+,"fmt":"(\d{4}-\d{2}-\d{2})"/)?.[1]
 if(!d)throw Error()
 return {kind:'财报',title:code+' 财报',symbol:code,date:d,url,info:'预计 · 交易所当地日'}
}
async function cnDates(codes,unlock){
 const field=unlock?'FREE_DATE':'APPOINT_PUBLISH_DATE'
 const query=new URLSearchParams({reportName:unlock?'RPT_LIFT_STAGE':'RPT_PUBLIC_BS_APPOIN',columns:'ALL',pageSize:'200',sortColumns:field,sortTypes:'1',filter:'(SECURITY_CODE in ('+codes.map(c=>'"'+c.slice(0,6)+'"').join(',')+'))('+field+">='"+beijing(Date.now()).slice(0,10)+"')"})
 const r=await read('https://datacenter-web.eastmoney.com/api/data/v1/get?'+query,3600)
 if(r.code===9201)return [];if(!r.success)throw Error()
 return (r.result?.data||[]).filter(x=>codes.includes(stockCode(String(x.SECURITY_CODE)))).map(x=>({symbol:stockCode(String(x.SECURITY_CODE)),date:x[field].slice(0,10),kind:unlock?'解禁':'财报',title:x.SECURITY_NAME_ABBR+' · '+(unlock?x.FREE_SHARES_TYPE+'解禁':x.REPORT_TYPE_NAME),info:'预计 · A 股',url:unlock?'https://data.eastmoney.com/dxf/detail/'+x.SECURITY_CODE+'.html':'https://data.eastmoney.com/bbsj/'+x.SECURITY_CODE+'.html'}))
}
async function calendarFor(list,include){
 const items=[],warnings=[]
 const add=(date,kind,title,info,url,symbol,end,tag)=>items.push({date,kind,title,info,url,symbol,end,tag})
 if(include){
  for(const [date,end,kind,title,info,url,tag] of dates.events)add(date,kind,title,info,url,undefined,end||undefined,tag)
  for(const [date,clock,k] of dates.bls){
   const bj=beijing(eastern(date,clock))
   add(bj.slice(0,10),'宏观',{Job:'美国 JOLTS 职位空缺',Employment:'美国非农就业报告',Consumer:'美国 CPI',Producer:'美国 PPI'}[k],bj.slice(11,16)+' 北京时间 · BLS','https://www.bls.gov/schedule/2027/home.htm')
  }
  for(const [raw,k] of dates.bea){
   const date=raw.replace(/(....)(..)(..)/,'$1-$2-$3')
   add(date,'宏观',k.startsWith('Personal')?'美国 PCE 与个人收支':k.startsWith('GDP')?'美国 GDP · '+(k.includes('Advance')?'初值':k.includes('Second')?'修正':'终值'):'美国贸易收支',beijing(eastern(date,'08:30')).slice(11,16)+' 北京时间 · BEA','https://www.bea.gov/news/schedule')
  }
  for(const [m,d] of [[1,27],[3,17],[4,28],[6,9],[7,28],[9,15],[10,27],[11,17]]){
   const day=new Date(Date.UTC(2027,m-1,d)).toISOString().slice(0,10)
   const t=eastern(day,'14:00')
   for(const [dt,label] of [[t,'美联储利率决议'],[eastern(new Date(t+21*DAY).toISOString().slice(0,10),'14:00'),'美联储会议纪要']]){
    const b=beijing(dt)
    add(b.slice(0,10),'美联储',label,'预计 '+b.slice(11,16)+' 北京时间','https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm')
   }
  }
  add('2026-12-31','美联储','美联储 12 月会议纪要','03:00 北京时间','https://www.federalreserve.gov/newsevents/2026-december.htm')
  add('2026-12-29','科技大会','摩尔线程 MUSA 开发者大会','12 月 29–30 日 · 北京','https://flash.jin10.com/detail/20261228072855085800',undefined,'2026-12-30')
  add('2027-01-06','科技大会','CES 2027 消费电子展','1 月 6–9 日 · 拉斯维加斯','https://www.ces.tech/About-CES/About-CES',undefined,'2027-01-09')
  for(const [market,days,url] of dates.sessions)for(const [day,desc] of Object.entries(days))
    add(day,'交易日历',market+' · '+desc,'交易所当地日',url)
 }
 const cn=list.filter(x=>/\.(SS|SZ|BJ)$/.test(x))
 const all=[...new Set([...(include?leaders:[]),...list.filter(x=>!cn.includes(x))])]
 const jobs=cn.length?[true,false].map(u=>cnDates(cn,u).then(rows=>items.push(...rows)).catch(()=>warnings.push(u?'A股解禁源暂不可用':'A股预约披露源暂不可用'))):[]
 const feed=await earningsFeed().catch(()=>{warnings.push('美股财报源未响应，使用 12/28 参考日程');return {}})
 for(const code of all){
  if(code==='GOOG'&&list.includes('GOOGL')&&!list.includes('GOOG'))continue
  const cached=dates.earn[code]
  if(!feed[code]&&list.includes(code)){
   jobs.push(companyDate(code).then(x=>{
    if(x.date<beijing(Date.now()).slice(0,10))throw Error()
    items.push(x)
   }).catch(()=>{
    if(cached&&cached[0]>=beijing(Date.now()).slice(0,10))add(cached[0],'财报',code+' 财报','预计 · 交易所当地日 · 12/28 参考',quoteUrl(code),code)
    else warnings.push(code+' 暂无可核实财报日')
   }))
   continue
  }
  const row=feed[code]||cached
  if(row){
   const [date,phase]=row
   add(date,'财报',code+' 财报','预计 · '+({'post-market':'美东盘后','pre-market':'美东盘前'}[phase]||'交易所当地日')+(!feed[code]?' · 12/28 参考':''),feed[code]?avPage:quoteUrl(code),code)
  }
 }
 await Promise.all(jobs)
 return {items,warnings,pending:include?dates.pending:[]}
}
