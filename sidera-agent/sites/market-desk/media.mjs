async function mediaItems(name,since,now){
 let rows;
 if(name==='金十数据'){
  const js=await read('https://www.jin10.com/flash_newest.js',60,false);
  rows=JSON.parse(js.replace(/^\s*var newest\s*=\s*/,'').replace(/;\s*$/,'')).filter(n=>n.type===0 && !n.data.vip_title).map(n=>({
   ts:Date.parse(n.time.replace(' ','T')+'+08:00'),content:n.data.content,title:n.data.title,url:'https://flash.jin10.com/detail/'+n.id,source:name}));
 }else if(name==='财联社'){
  const html=await read('https://m.cls.cn/telegraph',60,false);
  const data=JSON.parse(html.match(/__NEXT_DATA__\s*=\s*(\{[^\n]+\})/)?.[1]||'null');
  rows=data.props.initialState.roll_data.map(n=>({ts:n.ctime*1000,title:n.title,content:n.brief,url:n.shareurl,source:name}));
 }else{
  const provider=name==='路透社'?'&provider=reuters':'';
  const page=await read('https://news-headlines.tradingview.com/headlines/?locale=en&client=web'+provider,90);
  rows=page.filter(n=>n.storyPath?.startsWith('/news/') && /^(reuters|benzinga|tradingview|panews)$/i.test(n.provider) && (!provider||n.provider==='reuters')).map(n=>({
   ts:n.published*1000,title:n.title,url:'https://www.tradingview.com'+n.storyPath,source:(n.provider==='reuters'?'路透社':n.source||n.provider||'TradingView').replace(/^(?!TradingView$)(.+)$/i,'$1 · TradingView')}));
 }
 return rows.filter(n=>n.ts>=since&&n.ts<=now&&publicLink(n.url)).flatMap(n=>{
  const summary=clean(n.content||''),title=clean(n.title||'')||summary.match(/^【([^】]+)】/)?.[1]||summary.split('。')[0];
  return title?[{time:beijing(n.ts),source:n.source,url:n.url,title:title.slice(0,200),summary:summary.slice(0,260)}]:[];
 });
}
function mediaJobs(since,now){
 return ['金十数据','财联社','路透社','TradingView'].map(name=>['news',name,()=>mediaItems(name,since,now)]);
}
function allowedStory(n){
 const title=n.title||'',source=n.source||'',url=n.url||'';
 if(/federalreserve\.gov|(?:newyork|atlanta|chicago|minneapolis|dallas|cleveland|richmond|boston|philadelphia|stlouis|kansascity|frbsf)(?:fed)?\.(?:org|gov)/i.test(url)||/^(?:Federal Reserve|美联储官网)/i.test(source))return false;
 if(/特朗普.{0,6}(?:公路|道路命名)|Trump.{0,12}(?:highway|road naming)|^(?:问[：:]|记者问)/i.test(title))return false;
 if(/[-–]\s*(?:FT|Bloomberg|CNBC|The Information)\s*$/i.test(title))return false;
 if(/\bWSJ\b|Wall Street Journal/i.test(title+' '+source))return false;
 if(['trump-fed-cut','jpm-three-hikes'].includes(focusEvent(title)))return true;
 if(!/美联储|联储|沃什|鲍威尔|\bFed\b|Federal Reserve|Warsh|Powell|FOMC/i.test(title))return true;
 return policyReport(n);
}
function policyReport(n){
 const t=n.title;
 const policy=/加息|降息|利率|通胀|缩表|扩表|货币政策|rates?|inflation|monetary|hikes?|cuts?|tighten|easing|basis points/i;
 const speaker=/(?:美联储|联储|FOMC).{0,12}(?:官员|委员|主席|理事)|沃什|鲍威尔|威廉姆斯|沃勒|古尔斯比|卡什卡利|Waller|Warsh|Powell|Williams|Goolsbee|Kashkari|Fed(?:eral Reserve)?(?:'s|’s| officials?| governors?| chair| president)/i;
 const statement=/讲话|演讲|发言|表示|认为|支持|反对|预计|呼吁|暗示|倾向|称|警告|强调|重申|[：:]|says?|signals?|tells?|warns?|urges?|supports?|backs?|speech|sees?|prefers?|expects?/i;
 const decision=/(?:美联储|FOMC)(?:宣布|决定|投票|一致同意)|(?:Fed|FOMC) (?:votes|holds|raises|cuts|decides|keeps)/i;
 if(/Grant Cardone|摩根大通[：:]|高盛[：:]|经济学家|analyst|strategist|bets?|traders?|押注|takes aim|criticizes/i.test(t))return false;
 return policy.test(t+' '+n.summary)&&(decision.test(t)||(speaker.test(t)&&statement.test(t)));
}
