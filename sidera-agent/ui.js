"use strict";
const $ = id => document.getElementById(id);
const brief = "生成今天的美股盘前与全球宏观日报，关注自选股。";
let parent = null;
let busy = false;
function element(tag, text, cls) {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  if (cls) n.className = cls;
  return n;
}
function link(title,url) {
  const a=element("a",title);
  if (/^https?:\/\//i.test(url)) { a.href=url; a.target="_blank"; a.rel="noopener noreferrer"; }
  return a;
}
async function api(path,data) {
  const response=await fetch("/api/"+path,data === undefined ? {} : {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)
  });
  const out=await response.json();
  if (!response.ok) throw new Error(out.error || "访问失败");
  return out;
}
function action(label,fn,cls) {
  const b=element("button",label,cls);
  b.type="button";
  b.onclick=()=>Promise.resolve().then(fn).catch(e=>$("status").textContent=e.message);
  return b;
}
function displayTime(iso) {return iso.slice(0,16).replace("T"," ");}
function render(r) {
  parent=r.id;
  $("context").textContent="可继续追问本篇";
  const out=$("report");
  out.replaceChildren();out.className="sheet";
  out.append(element("h2",r.mode === "market" && r.question === brief ? "美股与全球宏观简报" : r.question),
    element("small","资料抓取于 "+displayTime(r.time)+" 北京时间"));
  if (r.prices.length) {
    const box=element("div",undefined,"scroll"), table=element("table");
    const row=table.insertRow();
    for (const col of ["标的","最近报价","相对前收","报价时间 · 北京"]) row.append(element("th",col));
    for (const p of r.prices) {
      const tr=table.insertRow();
      tr.insertCell().append(link(p.symbol,p.url));
      tr.insertCell().textContent=p.value+" "+p.currency;
      const pct=tr.insertCell();
      pct.textContent=p.change===null ? "—" : (p.change>0?"+":"")+p.change.toFixed(2)+"%";
      pct.className=p.change>=0?"pos":"neg";
      tr.insertCell().textContent=displayTime(p.time);
    }
    box.append(table);out.append(box,element("small","期货为合约报价，股票为最近常规交易时段报价。"));
  }
  for (const t of r.returns || []) out.append(element("p",t.symbol+" · "+t.start+" 至 "+t.end+"（"+t.sessions+" 个交易日），复权收益 "+t.return_pct+"%。","muted"));
  for (const t of r.tests) {
    out.append(element("h3",t.symbol+" · 20 日均线回测"),
      element("p",t.start+" 至 "+t.end+"。策略 "+t.strategy_pct+"%，同期持有 "+t.hold_pct+"%，策略最大回撤 "+t.max_drawdown_pct+"%。"),
      element("small","使用复权价。前一交易日收盘生成信号，次日收盘执行。现金收益为零，收益未扣费税。"));
  }
  const list=element("ol");
  for (const point of r.points) {
    const li=element("li",point.text+" ");
    for (const id of point.evidence) {
      const s=r.sources.find(x=>x.id===id); if(s) li.append(link(" ["+id+"]",s.url));
    }
    list.append(li);
  }
  out.append(list,element("h3","下一项观察"),element("p",r.observe));
  if(r.errors.length) out.append(element("p",r.errors.join(" · "),"muted"));
  const details=element("details"), sources=element("ol");
  for (const s of r.sources) {const li=element("li");li.append(link(s.title,s.url),element("div",s.detail,"muted"));sources.append(li);}
  details.append(element("summary","查看证据与来源（"+r.sources.length+"）"),sources);out.append(details);
}
function settings(s) {
  for(const kind of ["watch","thesis","play"]) {
    const box=$(kind);box.replaceChildren();
    for(const value of s[kind]) {
      const line=element("div",undefined,"note");
      line.append(kind==="watch" ? action(value,()=>ask("研究 "+value+" 最近的行情与新闻。",false),"link") : action(value,()=>ask(kind==="thesis"?"核查这个假设，有哪些支持和相反的证据？"+value:value,false),"link"),
        action("移除",async()=>settings(await api("notes",{kind,value,remove:true})),"remove"));
      box.append(line);
    }
  }
  $("history").replaceChildren();
  for(const item of s.history) {
    const b=action(item.question===brief?"美股与全球宏观简报":item.question,async()=>{if(!busy) render(await api("report/"+item.id));},"history");
    b.append(element("small",displayTime(item.time)));$("history").append(b);
  }
}
async function ask(question,follow=true) {
  if(busy || !question.trim()) return;
  busy=true;$("send").disabled=true;$("question").value=question;
  $("status").textContent="正在获取资料并在本机分析…";
  try {
    const r=await api("research",{question,parent:follow?parent:null});
    render(r);$("question").value="";$("status").textContent="";
    settings(await api("state"));
  } catch(e) {$("status").textContent=e.message;}
  finally {busy=false;$("send").disabled=false;}
}
$("ask").onsubmit=e=>{e.preventDefault();ask($("question").value);};
$("daily").onclick=()=>ask(brief,false);
$("compare").onclick=()=>ask("比较 SPY 和 QQQ 最近的行情与影响因素。",false);
$("backtest").onclick=()=>ask("回测 SPY 最近一年的 20 日均线策略。",false);
$("fresh").onclick=()=>{if(!busy){parent=null;$("context").textContent="独立研究";$("report").replaceChildren();$("question").value="";$("question").focus();}};
for(const form of document.querySelectorAll("[data-kind]")) form.onsubmit=async e=>{
  e.preventDefault();const input=form.querySelector("input");
  try {settings(await api("notes",{kind:form.dataset.kind,value:input.value}));input.value="";}
  catch(err){$("status").textContent=err.message;}
};
(async()=>{const s=await api("state");settings(s);if(s.history.length) render(await api("report/"+s.history[0].id));else $("context").textContent="独立研究";})().catch(e=>$("status").textContent=e.message);
