let cached;
async function feed(){
 if(cached && Date.now()-cached.at<120000)return cached.body;
 const live=await dataFor({mode:'market'});
 const body=live.news.length?live:{...snapshot,news:snapshot.news.filter(n=>selectedPublisher(n)&&allowedStory(n)),fallback:true,errors:live.errors};
 cached={at:Date.now(),body};return body;
}
const json=(body,status=200)=>Response.json(body,{status,headers:{'Cache-Control':'no-store'}});
export default {async fetch(req){
 const path=new URL(req.url).pathname;
 if(req.method==='GET' && Object.hasOwn(assets,path)){const [type,body]=assets[path];return new Response(body,{headers:{'Content-Type':type+'; charset=utf-8','X-Content-Type-Options':'nosniff'}})}
 try{
 if(['/api/stocks','/api/events'].includes(path)&&req.method==='GET'){
  const params=new URL(req.url).searchParams
  const raw=(params.get('codes')||'').split(',').filter(Boolean)
  if(raw.length>10||raw.some(c=>!stockCode(c)))return json({error:'请检查股票代码'},400)
  const codes=[...new Set(raw.map(stockCode))]
  return json(path==='/api/stocks'?await stockBatch(codes):await calendarFor(codes,params.get('more')!=='1'))
 }
 if(path==='/api/people' && req.method==='GET')return json(await statements(Number(new URL(req.url).searchParams.get('id'))));
 if(path==='/api/feed' && req.method==='GET')return json(await feed());
 if(path!=='/api/research'||req.method!=='POST')return json({error:'未找到资源'},404);
 if(Number(req.headers.get('content-length'))>16384)return json({error:'请求过长'},413);
 const body=await req.json(),q=body.question;if(typeof q!=='string'||!q.trim()||q.length>800)return json({error:'请输入研究问题'},400);
 if(q==='盘前最新新闻？')return json(await digest(q,true));
 if(/简报|日报|晨报|早报|昨晚.*新闻|复盘.*(?:昨|隔夜|新闻)|(?:昨晚|隔夜).*复盘/.test(q)&&!q.startsWith('解读：'))return json(await digest(q));
 const names={'英伟达':'NVDA','英特尔':'INTC','微软':'MSFT','苹果':'AAPL','谷歌':'GOOGL','亚马逊':'AMZN','特斯拉':'TSLA','台积电':'TSM','伯克希尔':'BRK-B'};
 const clean=v=>Array.isArray(v)?v.filter(s=>typeof s==='string'&&/^[A-Z][A-Z0-9.-]{0,12}$/.test(s)).slice(0,4):[];
 let syms=[...new Set([...Object.entries(names).filter(([n])=>q.includes(n)).map(x=>x[1]),...(q.match(/\b[A-Z]{1,5}(?:[.-][A-Z])?\b/g)||[]).filter(s=>!['AI','CEO','SEC','ETF','SMA','RSI'].includes(s))])].slice(0,4);
 if(!syms.length && /它|他们|上面|刚才/.test(q))syms=clean(body.prior);
 if(!syms.length && /自选/.test(q))syms=clean(body.watch);
 const mode=q.startsWith('解读：')?'market':/回测/.test(q)?'backtest':syms.length?'stock':'market';
 if(mode==='backtest'&&(!syms.length||/RSI|MACD|(?<![0-9])(?:5|10|30|50|60|200)日/.test(q)))return json({error:'回测支持指定美股或 ETF 的一年期 20 日均线策略。'},400);
 const sessions=/季度|三个月/.test(q)?63:/半年/.test(q)?126:/月/.test(q)?21:5;
 const r=mode==='market'?await feed():await dataFor({mode,symbols:syms,sessions});
 let news=r.news,lines=[];if(q.startsWith('解读：')){news=news.filter(n=>n.title===q.slice(3));lines.push(news[0]?.summary||'暂无更多可核实的摘要。')}
 else{for(const p of r.prices)lines.push(p.symbol+'　'+p.value+' '+p.currency+'　较前收 '+(p.change??'—')+'%　'+p.time.slice(5,16).replace('T',' ')+' 北京时间');for(const t of r.returns)lines.push(t.symbol+'　'+t.start+' 至 '+t.end+' 复权收益 '+t.return_pct+'%');for(const t of r.tests)lines.push(t.symbol+'　'+t.start+' 至 '+t.end+'：20日均线累计收益 '+t.strategy_pct+'%，同期持有 '+t.hold_pct+'%，最大回撤 '+t.max_drawdown_pct+'%。按次日收盘执行，未计费用。')}
 return json({question:q,symbols:syms,time:r.time,lines,news:news.slice(0,5),errors:r.fallback?['行情为最近保存的快照。']:r.errors});
 }catch{return json({error:'数据暂时无法取得，请稍后重试。'},503)}
}};
