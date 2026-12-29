// Only fixed publisher endpoints are fetched. Visitor input supplies ticker symbols.
const MARKET = ["ES=F", "NQ=F", "YM=F", "CL=F"];
const DAY = 86_400_000;
const BEIJING_OFFSET = 8 * 3_600_000;
const FRESH_MEMORY = new Map();
const FEEDS = [["PANews","https://www.panewslab.com/rss.xml?lang=zh&type=NORMAL%2CNEWS"],["华尔街见闻","https://dedicated.wallstreetcn.com/rss.xml"],["Benzinga", "https://www.benzinga.com/feed"]];
function selectedPublisher(n){
 try{return /(^|\.)(?:panewslab\.com|jin10\.com|cls\.cn|wallstreetcn\.com|benzinga\.com|reuters\.com|tradingview\.com)$/i.test(new URL(n.url).hostname);}
 catch{return false;}
}
function beijing(ms) {
  return new Date(ms + BEIJING_OFFSET).toISOString().slice(0, 19) + "+08:00";
}

function publicLink(value) {
  try {
    const u = new URL(value);
    return ["https:", "http:"].includes(u.protocol) && !u.username && !u.password ? u.href : "";
  } catch {
    return "";
  }
}

function rounded(value) {
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

async function read(url, ttl, json = true, timeout = 6500) {
  const entry = FRESH_MEMORY.get(url);
  if (entry && entry.until > Date.now()) return entry.value;
  const r = await fetch(url, {
    headers: {"User-Agent":"Mozilla/5.0 (compatible; MarketDesk/1.0; market research)", Accept:url.includes("alphavantage.co") ? "*/*" : json ? "application/json" : "application/rss+xml, application/xml, text/xml"},
    signal: AbortSignal.timeout(timeout),
    cf: {cacheEverything:true, cacheTtlByStatus:{"200-299":ttl, "400-599":0}}
  });
  if (!r.ok) {
    if (r.body) await r.body.cancel();
    throw new Error("来源 HTTP " + r.status);
  }
  const value = json ? await r.json() : await r.text();
  if (FRESH_MEMORY.size >= 100) FRESH_MEMORY.delete(FRESH_MEMORY.keys().next().value);
  FRESH_MEMORY.set(url,{until:Date.now()+ttl*1000,value});
  return value;
}

async function yahoo(path, params, ttl) {
  let last;
  const suffix = path + "?" + new URLSearchParams(params);
  for (const host of ["query1.finance.yahoo.com","query2.finance.yahoo.com"]) {
    try {
      return await read("https://" + host + "/" + suffix, ttl);
    } catch (e) {
      last = e;
    }
  }
  throw last;
}

function quoteUrl(symbol) {
  return "https://finance.yahoo.com/quote/" + encodeURIComponent(symbol) + "/";
}

async function chart(symbol, interval, range) {
  const feed = await yahoo("v8/finance/chart/" + encodeURIComponent(symbol), {interval,range}, interval === "1d" ? 180 : 45);
  const result = feed.chart?.result?.[0];
  if (!result?.meta || result.meta.symbol?.toUpperCase() !== symbol) throw new Error("未取得该标的行情");
  return result;
}

function unit(symbol, meta) {
  if (symbol === "^TNX") return "%";
  if (["ES=F","NQ=F","YM=F"].includes(symbol) || meta.instrumentType === "INDEX") return "点";
  if (["CL=F","BZ=F"].includes(symbol)) return "美元/桶";
  return meta.currency || "";
}

async function price(symbol, now) {
  const {meta} = await chart(symbol,"5m","1d");
  const value = meta.regularMarketPrice;
  const ts = meta.regularMarketTime * 1000;
  if (!Number.isFinite(value) || !ts || ts > now+60_000) throw new Error("缺少可核对的价量时间戳");
  const prev = meta.previousClose ?? meta.chartPreviousClose;
  return {symbol,name:meta.shortName || meta.longName || symbol, time:beijing(ts), value,
    currency:unit(symbol,meta),change:Number.isFinite(prev) && prev !== 0 ? rounded(100*(value/prev - 1)) : null,
    type:meta.instrumentType || "",url:quoteUrl(symbol)};
}

async function history(symbol, now, range) {
  const data = await chart(symbol,"1d",range);
  if (!["ETF","EQUITY"].includes(data.meta.instrumentType)) throw new Error("历史表现支持股票和 ETF");
  const regular = data.meta.currentTradingPeriod?.regular;
  if (!regular || !Number.isFinite(regular.start) || !Number.isFinite(regular.end)) throw new Error("缺少交易时段");
  const times = data.timestamp || [];
  const values = data.indicators?.adjclose?.[0]?.adjclose;
  if (!values || values.length !== times.length) throw new Error("复权日线不完整");
  const calendar = new Intl.DateTimeFormat("en-CA", {timeZone:data.meta.exchangeTimezoneName,
    year:"numeric",month:"2-digit",day:"2-digit"});
  const session = calendar.format(regular.start * 1000);
  const bars = [];
  for (let i=0; i<times.length; i++) {
    const ts = times[i] * 1000;
    const date = calendar.format(ts);
    if (ts > now || (date === session && now < regular.end * 1000)) continue;
    const value = values[i];
    if (!Number.isFinite(value) || value <= 0) throw new Error("复权价格缺失");
    bars.push({date,value});
  }
  return bars;
}

async function performance(symbol, now, sessions) {
  const bars = await history(symbol,now,sessions>=240 ? "2y" : "1y");
  if (bars.length <= sessions) throw new Error("完整交易日不足");
  const first = bars.at(-1-sessions), last = bars.at(-1);
  return {symbol,start:first.date,end:last.date,sessions,return_pct:rounded(100*(last.value/first.value-1)),url:quoteUrl(symbol)+"history/"};
}

async function backtest(symbol, now) {
  const bars = await history(symbol,now,"1y");
  if (bars.length < 22) throw new Error("均线预热后的交易日不足");
  let equity = 1, peak = 1, drawdown = 0;
  for (let i=20; i<bars.length-1; i++) {
    // The previous close creates the signal. Today's close is the entry/exit price.
    const mean = bars.slice(i-20,i).reduce((sum,b)=>sum+b.value,0) / 20;
    if (bars[i-1].value > mean) equity *= bars[i+1].value / bars[i].value;
    peak = Math.max(peak,equity);
    drawdown = Math.min(drawdown,equity / peak - 1);
  }
  return {symbol,start:bars[20].date,end:bars.at(-1).date,intervals:bars.length-21,
    strategy_pct:rounded(100*(equity-1)),hold_pct:rounded(100*(bars.at(-1).value/bars[20].value-1)),
    max_drawdown_pct:rounded(100*drawdown),url:quoteUrl(symbol)+"history/"};
}

function clean(text) {
  const entities = {amp:"&",lt:"<",gt:">",quot:'"',apos:"'",nbsp:" ",rsquo:"’",lsquo:"‘",ldquo:"“",rdquo:"”",reg:"®",ndash:"–",mdash:"—"};
  return String(text || "").replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g,"$1")
    .replace(/&(#x[\da-f]+|#\d+|[a-z]+);/gi,(whole,key)=>{
      if (key[0]!=="#") return entities[key.toLowerCase()] ?? whole;
      const num = key[1].toLowerCase()==="x" ? parseInt(key.slice(2),16) : Number(key.slice(1));
      return Number.isInteger(num) && num>=0 && num<=0x10ffff ? String.fromCodePoint(num) : "";
    }).replace(/<[^>]*>/g," ").replace(/\s+/g," ").trim();
}

function field(item, name) {
  return clean(item.match(new RegExp("<"+name+"(?:\\s[^>]*)?>([\\s\\S]*?)</"+name+">","i"))?.[1]);
}

async function feedNews([source,url], since, now) {
  const xml = await read(url,180,false);
  if (!/<(?:rss|rdf:RDF)\b/i.test(xml)) throw new Error("订阅格式不可用");
  const result = [];
  for (const item of xml.matchAll(/<item(?:\s[^>]*)?>([\s\S]*?)<\/item>/gi)) {
    const row = item[1];
    const ts = Date.parse(field(row,"pubDate") || field(row,"dc:date"));
    const link = publicLink(field(row,"link"));
    const title = field(row,"title");
    if (ts >= since && ts <= now && link && title) {
      result.push({time:beijing(ts),title,source:field(row,"source")||source,url:link,summary:field(row,"description").slice(0,300)});
    }
  }
  return result;
}

async function chineseNews(since,now,channel='us-stock-channel',pages=1){
 const items=[];let cursor;
 for(let i=0;i<pages;i++){
  const params=new URLSearchParams({channel,limit:'100'});
  if(cursor)params.set('cursor',String(cursor));
  let data;
  try{data=(await read('https://api-one-wscn.awtmt.com/apiv1/content/lives?'+params,120)).data;}
  catch(err){
   try{data=(await read('https://api-one-wscn.awtmt.com/apiv1/content/lives?'+params,120,true,12000)).data;}
   catch(fallbackError){if(items.length)break;throw fallbackError;}
  }
  if(!Array.isArray(data?.items))throw Error('快讯来源不可用');
  items.push(...data.items);
  const next=data.next_cursor;
  if(!next||next===cursor||!data.items.length||data.items.at(-1).display_time*1000<since)break;
  cursor=next;
 }
  return items.flatMap(n=>{
    const ts = n.display_time * 1000;
    const url = publicLink(n.uri);
    if (!url || !ts || ts < since || ts > now || n.is_priced) return [];
    const summary=clean(n.content_text || n.content);
    const title = clean(n.title) || summary.match(/^[^。！？]+[。！？]?/)?.[0] || "";
    if (!title) return [];
    return [{time:beijing(ts),source:"华尔街见闻",title:title.slice(0,140),url,summary:summary.slice(0,260)}];
  });
}

async function tickerNews(symbol, since, now) {
  const response = await yahoo("v1/finance/search",{q:symbol,quotesCount:"0",newsCount:"12"},180);
  const news = [];
  for (const n of response.news || []) {
    const ts = n.providerPublishTime * 1000, url = publicLink(n.link);
    const title = clean(n.title);
    const tokens = title.toUpperCase().match(/[A-Z0-9.\-]+/g) || [];
    if (url && title && ts >= since && ts <= now &&
        (n.relatedTickers?.includes(symbol) || tokens.includes(symbol))) {
      news.push({source:n.publisher || "Yahoo Finance",title,time:beijing(ts),url,summary:""});
    }
  }
  return news;
}

function selectNews(entries) {
  const primary = new Set(["Federal Reserve","SEC","ECB"]);
  const terms = /利率|通胀|原油|就业|业绩|美联储|关税|芯片|监管|央行|通货膨胀|inflation|employment|payroll|rates?|oil|yield|earnings|bank|chips?|semiconductor|trade|tariff|central bank|buffett|berkshire|nvidia/gi;
  const ranked = entries.map(n=>({n,score:
    (primary.has(n.source)?4:0) + (n.source === "华尔街见闻"?2:0) + Math.min(3,(n.title.match(terms)||[]).length)
  })).sort((a,b)=>b.score-a.score || b.n.time.localeCompare(a.n.time));
  const urls = new Set(), titles = new Set(), sources = new Map(), news = [];
  for (const {n} of ranked) {
    const canonical=new URL(n.url);
    for(const key of [...canonical.searchParams.keys()]) if(/^(utm_|at_|mod$)/.test(key)) canonical.searchParams.delete(key);
    canonical.hash="";
    const titleKey=n.title.toLowerCase().replace(/[\s\p{P}]/gu,"");
    const count=sources.get(n.source)||0;
    if (urls.has(canonical.href) || titles.has(titleKey) || count>=5) continue;
    sources.set(n.source,count+1); urls.add(canonical.href); titles.add(titleKey);news.push(n);
    if (news.length===14) break;
  }
  return news;
}

// A Worker isolate has limited simultaneous upstream connections.
async function execute(tasks, result) {
  let next=0;
  const slots=await Promise.all(Array.from({length:Math.min(tasks.length,5)},async()=>{
    const completed=[];
    while(next<tasks.length) {
      const index=next++;
      const [key,label,work]=tasks[index];
      try { completed.push({index,key,data:await work()}); }
      catch(e) { completed.push({index,key:"errors",data:label+"："+String(e.message||"暂时不可用").slice(0,100)}); }
    }
    return completed;
  }));
  for (const row of slots.flat().sort((a,b)=>a.index-b.index)) {
    if (row.key==="news") result.news.push(...row.data);
    else result[row.key].push(row.data);
  }
}

export async function pulse() {
  const now=Date.now();
  const result={time:beijing(now),prices:[],errors:[]};
  await execute(MARKET.map(s=>["prices",s+" 行情",()=>price(s,now)]),result);
  return result;
}

export async function dataFor({mode,symbols=[],sessions=5}) {
  if (!["market","stock","backtest"].includes(mode)) throw new Error("不支持的研究类型");
  if (!Number.isInteger(sessions) || sessions<1 || sessions>252) throw new Error("区间必须在 1 至 252 个交易日之间");
  if (!Array.isArray(symbols) || symbols.some(s=>typeof s!=="string" || !/^[A-Z0-9^][A-Z0-9.^=\-]{0,14}$/.test(s))) throw new Error("行情代码无效");
  const selected = [...new Set(mode==="market"?[...MARKET,...symbols]:symbols)].slice(0,mode==="market"?14:4);
  const now=Date.now();
  const since=mode==="market"?Math.floor((now+BEIJING_OFFSET)/DAY)*DAY-BEIJING_OFFSET:now-7*DAY;
  const result={time:beijing(now),prices:[],returns:[],tests:[],news:[],errors:[]};
  const jobs=[];
  for (const symbol of selected) {
    if (mode === "backtest") {
      jobs.push(["tests",symbol+" 回测",()=>backtest(symbol,now)]);
      continue;
    }
    jobs.push(["prices",symbol+" 行情",()=>price(symbol,now)]);
    if(mode==="stock") jobs.push(["returns",symbol+" 历史价格",()=>performance(symbol,now,sessions)]);
    if(!MARKET.includes(symbol)) jobs.push(["news",symbol+" 新闻",()=>tickerNews(symbol,since,now)]);
  }
  if (mode==="market") {
    jobs.push(["news","华尔街见闻",()=>chineseNews(since,now)]);
    jobs.push(...mediaJobs(since,now));
    for(const feed of FEEDS) jobs.push(["news",feed[0],()=>feedNews(feed,since,now)]);
  }
  await execute(jobs,result);
  result.news = selectNews(result.news.filter(n=>selectedPublisher(n)&&allowedStory(n)));
  return result;
}
