import {NewsBrief} from "./NewsBrief";
import {Earnings, type Results} from "./Earnings";
import {useEffect,useRef,useState} from "react";
import {api,message} from "./request";
import {TrainingHistory} from "./TrainingHistory";
import {wav} from "./voice";

type View="美股"|"中国市场";
const views:View[]=["美股","中国市场"];
type Item={early?:{earnings:Results,caption:string},earnings?:Results,lead?:string,caveat?:string,reports?:{id:number,source:string,title:string,url:string,summary:string}[],model?:string,markets:string[],perspective:View,options:Partial<Record<View,{impact:string,importance:number|null}>>,id:number,title:string,source:string,published_at:string,summary:string,url:string,bucket:string,impact:string};
type Stats={today:number,total:number,remaining:number,ready:boolean,counts:Record<string,number>,reasons:number,voice:number,unknown_origin:number,need_negative:boolean,need_reason:boolean};
const labels=["有用","没用","应该排更前"];
const impacts=["正确","错误","无判断"];
const recentOnly = new URLSearchParams(location.search).get("hours")==="48";
const draftKey = "sidera.training.draft"+(recentOnly?".48":"");
type Draft = {id:number, view:View, label:string, rating:number, impact:string, note:string, voiceReason:boolean};
type Suggestion = Draft & {title:string, prediction:string};
const suggestions:Promise<Record<string,Suggestion>> = fetch("/train/suggestions.json",{cache:"no-store"})
  .then(r=>r.ok?r.json():{}).catch(()=>({}));
function readDraft(): Draft | null {
  try {
    const draft = JSON.parse(sessionStorage.getItem(draftKey) || "null");
    return draft && Number.isInteger(draft.id) && views.includes(draft.view) ? draft : null;
  } catch { return null; }
}
export function Training(){
 const [historyOpen,setHistoryOpen]=useState(false);
 const [items,setItems]=useState<Item[]>([]),[counts,setCounts]=useState<Partial<Record<View,Stats>>>({}),[busy,setBusy]=useState(false);
 const [label,setLabel]=useState(""),[rating,setRating]=useState(0),[impact,setImpact]=useState("无判断");
 const [note,setNote]=useState(""),[status,setStatus]=useState(""),[voice,setVoice]=useState("");
 const [voiceReason,setVoiceReason]=useState(false);
 const held=useRef(false),rec=useRef<MediaRecorder|null>(null),timer=useRef(0),saving=useRef(false);
 const item=items[0];
 const [manual,setManual]=useState<View|null>(null);
 const view=manual||item?.perspective||"美股";
 const stats=counts[view];
 async function refreshStats(){
   const [us,cn]=await Promise.all(views.map(v=>api<Stats>("train/stats?perspective="+encodeURIComponent(v))));
   setCounts({"美股":us,"中国市场":cn});
 }
 async function refresh(){
   const draft = readDraft();
   const params = draft ? "&draft_id=" + draft.id + "&perspective=" + encodeURIComponent(draft.view) : "";
   const [pool,prepared]=await Promise.all([api<Item[]>("train/queue?mixed=true" + (recentOnly?"&limit=100":"") + params),suggestions,refreshStats()]);
   const now=Date.now();
   const batch=recentOnly?pool.filter(x=>{
     const age=now-Date.parse(x.published_at);
     return age>=0 && age<=48*3600000;
   }):pool;
   const current=batch[0];
   const candidate=prepared?.[current?.id];
   if (draft && batch[0]?.id === draft.id && batch[0].options[draft.view]) {
     setManual(draft.view);
     setLabel(draft.label);
     setRating(draft.rating);
     setImpact(draft.impact);
     setNote(draft.note);
     setVoiceReason(draft.voiceReason);
   } else if(current && candidate?.title===current.title && candidate.id===current.id &&
             current.options[candidate.view] && labels.includes(candidate.label) &&
             [1,2,3,4,5].includes(candidate.rating) && typeof candidate.note==="string"){
     setManual(candidate.view);
     setLabel(candidate.label);
     setRating(candidate.rating);
     setNote(candidate.note);
     const prediction=current.options[candidate.view]?.impact;
     setImpact(prediction && prediction===candidate.prediction && impacts.includes(candidate.impact)
       ? candidate.impact : "无判断");
   }
   setItems(batch);
 }
 async function changeBatch(manual:boolean){
   try{
     const r=await api<{message:string}>("train/curate?manual="+manual,"POST");
     if(manual){
       setStatus(r.message);
       if(r.message==="已更新训练选题")await refresh()
     }
   }catch(e){if(manual)setStatus(message(e))}
 }
 useEffect(()=>{void changeBatch(false);refresh().catch(e=>setStatus(message(e)));return ()=>stop()},[]);
 useEffect(() => {
   if (!item) return;
   try {
     if (manual || label || rating || note || impact !== "无判断") {
       sessionStorage.setItem(draftKey, JSON.stringify({id:item.id,view,label,rating,impact,note,voiceReason}));
     } else {
       sessionStorage.removeItem(draftKey);
     }
   } catch { setStatus("浏览器无法保留草稿，请在刷新前保存。"); }
 }, [item,manual,view,label,rating,impact,note,voiceReason]);
 async function submit(otherView=false){
   if(!item || !label || !rating || saving.current || voice)return;
   saving.current=true;setBusy(true);
   try{
     await api("train/label","POST",{provenance:"derek",news_item_id:item.id,perspective:view,label,rating,impact_correct:impact==="无判断"?null:impact==="正确",transcript:note,voice_reason:voiceReason&&!!note.trim()});
     try { sessionStorage.removeItem(draftKey); } catch { /* Storage may be disabled. */ }
     const other=views.find(v=>v!==view && item.options[v]);
     if(otherView && other){
       const options={...item.options};delete options[view];
       setItems([{...item,perspective:other,options},...items.slice(1)]);
     }else setItems([]);
     setManual(null);setLabel("");setRating(0);setImpact("无判断");setNote("");setVoiceReason(false);setStatus("");
     if(otherView && other) await refreshStats(); else await refresh();
   }catch(e){setStatus(message(e))}finally{saving.current=false;setBusy(false)}
 }
 function stop(){
   held.current=false;window.clearTimeout(timer.current);
   if(rec.current?.state==="recording")rec.current.stop();
 }
 async function start(){
   if(held.current||voice||busy)return;
   held.current=true;setVoice("等待麦克风…");
   try{
     const stream=await navigator.mediaDevices.getUserMedia({audio:true});
     const release=()=>stream.getTracks().forEach(t=>t.stop());
     if(!held.current){release();setVoice("");return}
     let recorder:MediaRecorder;
     try{recorder=new MediaRecorder(stream)}catch(e){release();throw e}
     rec.current=recorder;const chunks:BlobPart[]=[];
     recorder.ondataavailable=e=>chunks.push(e.data);
     recorder.onstop=async ()=>{
       release();setVoice("正在本机转写…");
       try{
         const response=await fetch("/api/train/voice",{method:"POST",headers:{"Content-Type":"audio/wav","X-Sidera-Request":"settings"},body:await wav(new Blob(chunks,{type:recorder.mimeType}))});
         const data=await response.json();if(!response.ok||!data.text)throw Error(data.detail||"没有识别到语音");
         setVoiceReason(true);setNote(n=>[n,data.text].filter(Boolean).join(" "));
       }catch(e){setStatus(message(e))}finally{setVoice("");rec.current=null}
     };
     recorder.start();setVoice("录音中，松开结束");timer.current=window.setTimeout(stop,89000);
   }catch(e){held.current=false;setVoice("");setStatus(message(e))}
 }
 useEffect(()=>{
   function down(e:KeyboardEvent){
     if(historyOpen||e.repeat||e.ctrlKey||e.metaKey||e.altKey||!item||busy||/TEXTAREA|INPUT/.test((e.target as HTMLElement).tagName))return;
     const key=e.key.toLowerCase();
     if(key==="v"){e.preventDefault();void start();return}
     if(voice)return;
     if("asd".includes(key)&&key.length===1)setLabel(labels["asd".indexOf(key)]);
     else if(/^[1-5]$/.test(key))setRating(Number(key));
     else if(["y","n","u"].includes(key))setImpact(impacts[["y","n","u"].indexOf(key)]);
     else if(key==="enter"){e.preventDefault();void submit()}
   }
   const up=(e:KeyboardEvent)=>{if(e.key.toLowerCase()==="v")stop()};
   window.addEventListener("keydown",down);window.addEventListener("keyup",up);window.addEventListener("blur",stop);
   return()=>{window.removeEventListener("keydown",down);window.removeEventListener("keyup",up);window.removeEventListener("blur",stop)}
 });
 const navigation = <header className="training-nav">◇ Sidera
   <a className="primary news-link" href="https://sidera-agent.chalky-bell-4891.chatgpt.site/" target="_blank" rel="noopener noreferrer" title="在新标签页打开新闻正式版">新闻正式版 <span aria-hidden="true">↗</span></a>
   <button disabled={busy || !!voice} onClick={() => {setHistoryOpen(!historyOpen); window.scrollTo(0,0);}}>
     {historyOpen ? "返回标注" : "训练历史"}
   </button>
   <a href="/settings/">设置</a>
 </header>;
 if (historyOpen) return <>{navigation}<main><h1>训练历史</h1><TrainingHistory/></main></>;
 function choices(title:string,values:string[],keys:string[],selected:string,onSelect:(s:string)=>void){
   return <fieldset><legend>{title}</legend>{values.map((s,i)=><button key={s} aria-pressed={selected===s} onClick={()=>onSelect(s)}>{s} <kbd>{keys[i]}</kbd></button>)}</fieldset>
 }
 return <>{navigation}<main><h1>训练工作台{recentOnly?" · 最近 48 小时":""}</h1><button onClick={()=>void changeBatch(true)}>换一批</button>
 {views.map(v=>{const count=counts[v];return count&&<div key={v}><strong>{v}</strong> · 今日已标 {count.today} · 累计 {count.total} · 距 300 条还差 {count.remaining} 条　<a href={"/api/train/export?perspective="+encodeURIComponent(v)} download={"标注-"+v+".json"}>导出{v}标注</a>{count.ready&&<p className="ready" role="status">{v} · 已可开始 P6b 排序模型训练</p>}</div>})}
 {stats&&<details open={!item?.reports}><summary>标注均衡度</summary><section aria-label="标注均衡度"><h2>{view}标注均衡度</h2>
 <p>{labels.map(s=>s+" "+stats.counts[s]+" 条").join("　·　")}</p>
 <p>带理由 {stats.reasons} 条，其中已确认语音 {stats.voice} 条{stats.unknown_origin>0&&`（另有 ${stats.unknown_origin} 条旧理由未记录输入方式）`}</p>
 {stats.need_negative&&<p className="notice">「没用」不足 25%，遇到无用新闻时请标为「没用」。</p>}
 {stats.need_reason&&<p className="notice">带理由的标注不足 15%，可以录音或写一句判断依据。</p>}</section></details>}
 {item?<section><small>{item.reports && <strong>综合 {item.reports.length} 条 · {item.model} · </strong>}{item.source} · {new Date(item.published_at).toLocaleString()} · {item.markets.join("、")}</small>
 {item.earnings?<details className="report-card" key={item.id} open>
 <summary>{item.title}</summary>
 <Earnings data={item.earnings} reports={item.reports??[]}/>
 {item.early&&<details className="early"><summary>查看早版 · 北京时间 08:00</summary><p>{item.early.caption}</p>
 <Earnings data={item.early.earnings} reports={item.reports??[]}/></details>}
 </details>:!item.reports&&!item.lead?<NewsBrief key={item.id} title={item.title} summary={item.summary} url={item.url}/>:<><h2><a href={item.url} target="_blank" rel="noreferrer">{item.title}</a></h2>
 {item.lead?<><p>{item.lead}</p><details><summary style={{cursor:"pointer"}}>查看月度与季度数据及预期</summary><p style={{whiteSpace:"pre-line",lineHeight:1.7}}>{item.summary}</p></details></>:item.summary!==item.title&&<p style={{whiteSpace:"pre-line",lineHeight:1.7}}>{item.summary}</p>}</>}
 {item.caveat&&<p className="notice">{item.caveat}</p>}
 {item.reports && <details><summary style={{cursor:"pointer"}}>核对原稿（{item.reports.length} 条）</summary>
   <ol>{item.reports.map(r=><li key={r.id}><a href={r.url} target="_blank" rel="noreferrer">{r.source} · {r.title}</a></li>)}</ol>
 </details>}
 <fieldset disabled={busy||!!voice}><legend>标注视角</legend>{views.map(v=><button key={v} disabled={!item.options[v]} aria-pressed={v===view} onClick={()=>{if(v!==view){setManual(v);setLabel("");setRating(0);setImpact("无判断");setNote("");setVoiceReason(false)}}}>{v}{!item.options[v]&&!item.reports&&"（已标）"}</button>)}</fieldset>
 <p>模型评分 · {item.options[view]?.importance??"待评分"}　影响判断 · {item.options[view]?.impact||"暂无"}</p>
 {choices("选题判断",labels,["A","S","D"],label,setLabel)}
 {choices("重要性",["1","2","3","4","5"],["1","2","3","4","5"],String(rating),s=>setRating(Number(s)))}
 {choices("影响方向与星级",impacts,["Y","N","U"],impact,setImpact)}
 <label>{item.reports?"综合反馈 · 可评价合并、遗漏、方向和新闻价值":"理由"}<textarea value={note} maxLength={4000} onChange={e=>{setNote(e.target.value);if(!e.target.value.trim())setVoiceReason(false)}}/></label>
 <button onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId);void start()}} onPointerUp={stop} onPointerCancel={stop}>{voice||"按住录音 · V"}</button>
 <button className="primary" disabled={busy||!!voice||!rating||!label} onClick={()=>submit()}>保存并下一条 · Enter</button>
 {Object.keys(item.options).length===2&&<button disabled={busy||!!voice||!rating||!label} onClick={()=>submit(true)}>保存并标另一视角</button>}</section>
 :<section>暂无待标注新闻。 <button onClick={()=>refresh().catch(e=>setStatus(message(e)))}>刷新队列</button></section>}
 {status&&<p role="alert">{status}</p>}</main></>
}
