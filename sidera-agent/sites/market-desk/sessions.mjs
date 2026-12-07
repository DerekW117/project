// A calendar label alone is never evidence of a trade. Only accept a timestamp
// inside the same trading window as the request, no more than 30 minutes old.
function sidSession(ms, periods) {
  for (const [key,label] of [['pre','盘前'],['regular','常规盘'],['post','盘后']]) {
    const p=periods?.[key];
    if (p && ms >= p.start*1000 && ms < p.end*1000) return label;
  }
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US',{
    timeZone:'America/New_York',weekday:'short',hour:'2-digit',hourCycle:'h23'
  }).formatToParts(ms).map(p=>[p.type,p.value]));
  const hour=Number(parts.hour);
  if ((hour>=20 && ['Sun','Mon','Tue','Wed','Thu'].includes(parts.weekday))
      || (hour<4 && ['Mon','Tue','Wed','Thu','Fri'].includes(parts.weekday))) return '夜盘';
  return '休市';
}

async function latestSessionLine(symbol, now=Date.now()) {
  if (!['SOXX','QQQ','SPY'].includes(symbol)) throw new Error('不支持的 ETF');
  const [chartResult,rhResult]=await Promise.allSettled([
    yahoo('v8/finance/chart/'+symbol,{interval:'1m',range:'1d',includePrePost:'true'},15),
    read('https://api.robinhood.com/marketdata/quotes/'+symbol+'/?include_all_sessions=true',10)
  ]);
  const chartData=chartResult.value?.chart?.result?.[0];
  const meta=chartData?.meta?.symbol===symbol ? chartData.meta : null;
  const periods=meta?.currentTradingPeriod;
  const rh=rhResult.value?.symbol===symbol ? rhResult.value : null;
  // When Yahoo is unavailable, use normal US hours as a tentative label only.
  // On a holiday or after an early close, venue regular vs extended trade fields
  // must still agree with the proposed window before anything is displayed.
  function label(ms) {
    const regular=sidSession(ms,periods);
    if(periods || regular!=='休市')return regular;
    const fmt=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',weekday:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
    const p=Object.fromEntries(fmt.formatToParts(ms).map(v=>[v.type,v.value]));
    if(['Sat','Sun'].includes(p.weekday))return '休市';
    const minute=60*Number(p.hour)+Number(p.minute);
    return minute>=240&&minute<570?'盘前':minute>=570&&minute<960?'常规盘':minute>=960&&minute<1200?'盘后':'休市';
  }
  const session=label(now);
  if(session==='休市') return symbol+'　当前休市，没有当前时段成交。';
  const candidates=[];
  function add(value,ts,source,kind) {
    if(!Number.isFinite(ts)||!(Number(value)>0)||ts>now||now-ts>30*60000||label(ts)!==session)return;
    candidates.push({v:Number(value),ts,source,kind});
  }
  if(rh) {
    if(session==='常规盘')add(rh.last_trade_price,Date.parse(rh.venue_last_trade_time),'Robinhood','成交');
    else add(rh.last_non_reg_trade_price,Date.parse(rh.venue_last_non_reg_trade_time),'Robinhood','成交');
  }
  if(meta){
    if(session==='常规盘')add(meta.regularMarketPrice,meta.regularMarketTime*1000,'Yahoo Finance','成交');
    // Overnight venues may not provide a timestamp for fulldayPrice; skip it.
    for(const [field,time] of [['overnightMarketPrice','overnightMarketTime'],['preMarketPrice','preMarketTime'],['postMarketPrice','postMarketTime']])
      add(meta[field],meta[time]*1000,'Yahoo Finance','报价');
    const stamps=chartData.timestamp||[], closes=chartData.indicators?.quote?.[0]?.close||[];
    for(let i=stamps.length-1;i>=0 && stamps[i]*1000>=now-30*60000;i--) {
      add(closes[i],stamps[i]*1000,'Yahoo Finance','分钟线'); 
    }
  }
  candidates.sort((a,b)=>b.ts-a.ts);
  if(!candidates.length)return symbol+'　'+session+'：暂无可核实的本时段近 30 分钟报价。';
  const row=candidates[0];
  return symbol+'　'+session+' '+row.v.toFixed(2)+' 美元（北京时间 '+beijing(row.ts).slice(0,19).replace('T',' ')+'）。';
}
