import test from 'node:test'
import assert from 'node:assert/strict'
import site from './dist/server/index.js'
const request=path=>site.fetch(new Request('https://test.invalid/api/'+path))
const get=async path=>(await request(path)).json()
test('reject non-symbol input before requesting quotes',async()=>{
 assert.equal((await request('stocks?codes=NVDA%26bad')).status,400)
})
test('exact symbols only and Beijing timestamps with DST',async t=>{
 const now=Date.now(),ts=Math.floor(now/1000)-1
 t.mock.method(globalThis,'fetch',async url=>{
  if(url.includes('gtimg'))return new Response('',{status:503})
  if(url.includes('alphavantage'))return new Response('',{status:503})
  if(url.includes('eastmoney'))return Response.json({success:true,result:{data:[{SECURITY_CODE:'600519',SECURITY_NAME_ABBR:'贵州茅台',FREE_DATE:'2027-04-22',APPOINT_PUBLISH_DATE:'2027-04-21',FREE_SHARES_TYPE:'限售股',REPORT_TYPE_NAME:'年报'}]}})
  return Response.json({chart:{result:[{meta:{instrumentType:'EQUITY',symbol:'NVDA',regularMarketTime:ts,regularMarketPrice:100,chartPreviousClose:80}}]}})
 })
 const [ok,bad]=await get('stocks?codes=nvda,ZZZXXXX')
 assert.equal(ok.code,'NVDA');assert.equal(ok.pct,25);assert.ok(bad.error&&!bad.price)
 const {items,pending}=await get('events?codes=600519')
 assert.equal(items.filter(x=>x.date==='2027-01-01'&&x.kind==='交易日历').length,3)
 assert.ok(items.some(x=>x.kind==='解禁'&&x.symbol==='600519.SS'))
 assert.ok(items.some(x=>x.kind==='财报'&&x.symbol==='MSFT'))
 assert.ok(items.some(x=>x.date==='2027-01-08'&&x.info.startsWith('21:30')))
 assert.ok(items.some(x=>x.date.startsWith('2027-07')&&x.info.startsWith('20:30')))
 assert.equal(items.filter(x=>x.title.includes('非农')).length,12,'one payroll report a month')
 assert.ok(items.some(x=>x.title.startsWith('CES')&&x.end==='2027-01-09'))
 assert.ok(items.some(x=>x.date==='2027-01-28'&&x.title.includes('PCE')))
 assert.ok(items.some(x=>x.tag==='GTC'&&x.date==='2027-03-15'&&x.end==='2027-03-18'))
 assert.ok(items.some(x=>x.kind==='中国政策'&&x.title.includes('人大')&&x.info.startsWith('预计')))
 assert.ok(items.every(x=>/^\d{4}-\d\d-\d\d$/.test(x.date)&&(!x.end||x.end>=x.date)))
 assert.ok(pending.some(x=>x[3]==='党的二十一大'))
 assert.ok(items.some(x=>x.date==='2027-01-28'&&x.title.includes('利率')))
})

test('A-share earnings require an exact watchlist match even if the source returns extra rows',async t=>{
 const stocks=['600519','300750','920001','688981']
 t.mock.method(globalThis,'fetch',async url=>{
  if(!url.includes('eastmoney'))return new Response('',{status:503})
  return Response.json({success:true,result:{data:stocks.map(SECURITY_CODE=>({
   SECURITY_CODE,SECURITY_NAME_ABBR:SECURITY_CODE,APPOINT_PUBLISH_DATE:'2027-04-20',
   REPORT_TYPE_NAME:'年报',FREE_DATE:'2027-04-21',FREE_SHARES_TYPE:'限售股'
  }))}})
 })
 const cn=async codes=>(await get('events?codes='+codes)).items
  .filter(x=>x.kind==='财报'&&/\.(SS|SZ|BJ)$/.test(x.symbol)).map(x=>x.symbol)
 assert.deepEqual(await cn(''),[])
 assert.deepEqual(await cn('600519,300750,920001'),['600519.SS','300750.SZ','920001.BJ'])
 assert.deepEqual(await cn('300750'),['300750.SZ'])
})
