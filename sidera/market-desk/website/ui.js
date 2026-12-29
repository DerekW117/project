import {desk} from '/desk.js';
import {agenda} from '/agenda.js';
const $=x=>document.getElementById(x),el=(tag,str,cls)=>{let e=document.createElement(tag);if(str!=null)e.textContent=str;if(cls)e.className=cls;return e},button=(s,f,c)=>{let b=el('button',s,c);b.onclick=f;return b};
const link=(s,url)=>{let a=el('a',s);if(/^https?:\/\//.test(url)){a.href=url;a.target='_blank';a.rel='noopener noreferrer'}return a};
const local=k=>{try{return JSON.parse(localStorage.getItem('gs-'+k))||[]}catch{return []}},save=(k,v)=>localStorage.setItem('gs-'+k,JSON.stringify(v));
let view='feed',tab='全部',data,prior=[],activeReport,busy=false;
const names={calendar:'事件提醒',people:'名人发言',feed:'推荐',watch:'自选股',notes:'研究假设',templates:'研究模板',history:'研究记录'},topics={'全部':null,'宏观':/利率|通胀|联储|econom|rate|fed|inflation/i,'科技':/科技|芯片|英伟达|AI|chip|Nvidia|tech/i,'金融':/银行|监管|bank|SEC|Berkshire|金融/i,'期货行情':null};
function show(v){view=v;$('title').textContent=names[v];document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.view===v));draw()}
function newsRow(n){
 const row=el('li');row.append(link(n.title,n.url));
 if(n.impact){const {target,direction,stars}=n.impact;row.append(el('small',' — '+target+' 潜在'+direction+' '+ '★'.repeat(stars)+'☆'.repeat(5-stars),'impact'));}
 return row;
}
function addUpdateButton(box){
 const section=el('section');
 const trigger=button('盘前最新新闻？',async()=>{
  trigger.disabled=true;section.textContent='正在核对北京时间 09:00 以来的报道…';
  try{
   const res=await fetch('/api/research',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:'盘前最新新闻？'})});
   const result=await res.json();if(!res.ok)throw Error(result.error);
   section.replaceChildren(el('h3','盘前最新新闻'));
   if(result.beforeOpen){section.append(el('p','北京时间尚未到今天的 09:00。'));return;}
   section.append(el('small','北京时间 '+result.start.slice(0,10)+' 09:00 至 '+result.time.slice(11,19)));
   const items=result.news;
   if(items.length){const list=el('ol');for(const n of items){const row=newsRow(n);row.prepend(el('small',n.time.slice(11,16)+'　'));list.append(row);}section.append(list);}
   else section.append(el('p','已返回的来源中暂无新增重要新闻。'));
   if(result.errors.length)section.append(el('small','部分来源暂不可用，可稍后再查。'));
  }catch(e){section.textContent=e.message;}finally{trigger.disabled=false;}
 });
 box.append(trigger,section);
}
function renderAnswer(r){activeReport=r;prior=r.symbols||[];const box=$('answer');box.replaceChildren(el('small',r.time?.slice(0,16).replace('T',' ')+' 北京时间'),el('h2',r.question));for(const t of r.lines)box.append(el('p',t));if(r.daily){
  if(r.start)box.append(el('small','新闻时段（北京时间） '+r.start.slice(5,16).replace('T',' ')+' 至 '+r.time.slice(5,16).replace('T',' ')));
  const cut=r.topCount??Math.min(10,r.news.length);
  for(const [heading,items,start] of [['重点新闻 · Top '+cut,r.news.slice(0,cut),1],['更多新闻',r.news.slice(cut),cut+1]]){
    if(!items.length)continue;
    const list=el('ol');list.start=start;
    for(const n of items)list.append(newsRow(n));
    box.append(el('h3',heading),list);
  }
  addUpdateButton(box);
  if(!r.news.length)box.append(el('p','当前没有符合条件的新闻。'));
}else for(const n of r.news)box.append(link(n.title,n.url),el('br'));if(r.errors.length){const d=el('details');d.append(el('summary','部分数据源暂不可用'),el('p',r.errors.join(' · '),'excerpt'));box.append(d);}box.append(button('AI 深度解读（首次下载模型）',async e=>{let b=e.currentTarget;b.disabled=true;try{const {analyze}=await import('/ai.js');box.append(el('p',await analyze(r,msg=>b.textContent=msg)))}catch{box.append(el('p','此设备未能加载浏览器模型，请使用支持 WebGPU 的 Chrome 或 Edge 并检查网络。'))}finally{b.disabled=false;b.textContent='AI 深度解读'}}));box.scrollTop=0}
async function ask(q){if(busy||!q.trim())return;busy=true;$('q').value='';$('answer').textContent='正在核对行情与新闻…';document.querySelector('.chat').scrollIntoView({block:'nearest'});try{const res=await fetch('/api/research',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q,prior,watch:local('watch')})});let r=await res.json();if(!res.ok)throw Error(r.error);renderAnswer(r);save('history',[r,...local('history')].slice(0,30));if(view==='history')draw()}catch(e){$('answer').textContent=e.message}finally{busy=false}}
function welcome(){prior=[];$('answer').replaceChildren(el('span','◈','avatar'),el('h2','今天想研究什么？'));for(const q of ['生成今日美股简报','比较 SPY 与 QQQ 最近一个月','回测 SPY 的20日均线策略'])$('answer').append(button(q,()=>ask(q),'prompt'))}
function draw(){const f=$('feed'),t=$('tabs');f.replaceChildren();t.replaceChildren();t.hidden=view!=='feed';if(view==='watch'){desk(f,view,{el,button,link,local,save,ask,show});return}if(view==='calendar'){agenda(f,{el,button,link,local,save,ask,show});return}if(view==='people'){peopleView(f);return}if(view==='feed'){for(const k in topics)t.append(button(k,()=>{tab=k;draw()},tab===k?'active':''));if(!data){f.append(el('p','正在采集公开市场数据…','empty'));return}if(data.fallback)f.append(el('p','实时来源暂不可用，展示最近保存的快照。','empty'));if(tab==='期货行情'){for(const p of data.prices){let a=el('article');a.append(link(p.name,p.url),el('h2',p.value+' '+p.currency),el('span',(p.change??'—')+'%','tag'),el('small','　'+p.time.slice(0,16).replace('T',' ')+' 北京时间'));f.append(a)}return}let items=data.news.filter(n=>!topics[tab]||topics[tab].test(n.title+n.summary));if(!items.length)f.append(el('p','当前没有匹配的新闻。','empty'));for(const n of items){let a=el('article'),h=el('div',null,'source'),body=el('div',null,'story');h.append(el('i',n.source.slice(0,2)),el('span',n.source),el('time',n.time.slice(5,16).replace('T',' ')));body.append(el('span','市场动态','tag'),el('h2',n.title),el('p',n.summary||''),button('◈ 问 Sidera',()=>ask('解读：'+n.title)),link('查看原文',n.url));a.append(h,body);f.append(a)}return}
if(view!=='history'){let form=el('form',null,'form'),i=el('input');i.required=true;i.placeholder={watch:'股票代码，如 NVDA',notes:'写下待验证的研究假设',templates:'保存常用问题'}[view];form.append(i,el('button','添加'));form.onsubmit=e=>{e.preventDefault();let v=i.value.trim();if(view==='watch'){v=v.toUpperCase();if(!/^[A-Z][A-Z0-9.-]{0,12}$/.test(v))return i.setCustomValidity('请输入美股代码'),i.reportValidity()}if(v)save(view,[...new Set([...local(view),v])]);draw()};i.oninput=()=>i.setCustomValidity('');f.append(form)}
let arr=local(view);if(!arr.length)f.append(el('p','暂无记录','empty'));for(const [idx,v] of arr.entries()){let a=el('article');a.append(button(v.question||v,()=>view==='history'?renderAnswer(v):ask(v)),button('移除',()=>{save(view,arr.filter((_,i)=>i!==idx));draw()}));f.append(a)}}
async function refresh(){try{let res=await fetch('/api/feed');if(!res.ok)throw Error();data=await res.json();if(view==='feed')draw()}catch{$('feed').append(el('p','行情来源暂不可用，请点击刷新重试。','empty'))}}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>show(b.dataset.view));$('create').onclick=()=>{welcome();$('q').focus()};$('clear').onclick=welcome;$('refresh').onclick=()=>['calendar','watch'].includes(view)?draw():refresh();$('ask').onsubmit=e=>{e.preventDefault();ask($('q').value)};welcome();show('feed');refresh();

let person=0,seq=0;
async function peopleView(f){
 const names=['Michael Burry','Bill Ackman','马斯克','木头姐','Serenity'],handles=['michaeljburry','BillAckman','elonmusk','CathieDWood','aleabitoreddit'];
 const id=++seq,chosen=person,bar=el('div',null,'tabs');for(const [i,n] of names.entries())bar.append(button(n,()=>{person=i;draw()},i===chosen?'active':''));f.append(bar);
 const head=el('article');head.append(el('h2',names[chosen]),link('查看本人公开账号 @'+handles[chosen],'https://x.com/'+handles[chosen]),el('p','最近 30 天 · 公开报道中的发言线索','excerpt'));f.append(head);
 try{const res=await fetch('/api/people?id='+chosen);if(!res.ok)throw Error();const r=await res.json();if(id!==seq||view!=='people')return;
 if(r.cached)f.append(el("p","实时检索暂不可用，以下为最近保存的报道。","empty"));for(const n of r.items){const a=el('article');a.append(el('small','媒体转述 · '+n.time.slice(0,10)),el('h2',n.title),link('阅读报道',n.url));f.append(a)}
 if(!r.items.length)f.append(el('p','近 30 天暂无匹配报道，可从本人账号查看原帖。','empty'))
 }catch{if(id===seq&&view==='people')f.append(el('p','媒体来源暂时不可用，可查看本人账号。','empty'))}
}
