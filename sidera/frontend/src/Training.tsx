import {useEffect,useRef,useState} from "react";
import {api,message} from "./request";
import {wav} from "./voice";

type Item={id:number,title:string,source:string,published_at:string,summary:string,url:string,bucket:string,impact:string};
type Stats={today:number,total:number,remaining:number,ready:boolean,counts:Record<string,number>,reasons:number,voice:number,unknown_origin:number,need_negative:boolean,need_reason:boolean};
const labels=["有用","没用","应该排更前"];
const impacts=["正确","错误","无判断"];
export function Training(){
 const [items,setItems]=useState<Item[]>([]),[stats,setStats]=useState<Stats>(),[busy,setBusy]=useState(false);
 const [label,setLabel]=useState(""),[rating,setRating]=useState(0),[impact,setImpact]=useState("无判断");
 const [note,setNote]=useState(""),[status,setStatus]=useState(""),[voice,setVoice]=useState("");
 const [voiceReason,setVoiceReason]=useState(false);
 const held=useRef(false),rec=useRef<MediaRecorder|null>(null),timer=useRef(0),saving=useRef(false);
 const item=items[0];
 async function refresh(){
   const [batch,count]=await Promise.all([api<Item[]>("train/queue"),api<Stats>("train/stats")]);
   setItems(batch);setStats(count);
 }
 useEffect(()=>{refresh().catch(e=>setStatus(message(e)));return ()=>stop()},[]);
 async function submit(){
   if(!item || !label || !rating || saving.current || voice)return;
   saving.current=true;setBusy(true);
   try{
     await api("train/label","POST",{news_item_id:item.id,label,rating,impact_correct:impact==="无判断"?null:impact==="正确",transcript:note,voice_reason:voiceReason&&!!note.trim()});
     setItems(items.slice(1));setLabel("");setRating(0);setImpact("无判断");setNote("");setVoiceReason(false);setStatus("");
     if(items.length===1)await refresh();else setStats(await api<Stats>("train/stats"));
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
     if(e.repeat||e.ctrlKey||e.metaKey||e.altKey||!item||busy||/TEXTAREA|INPUT/.test((e.target as HTMLElement).tagName))return;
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
 function choices(title:string,values:string[],keys:string[],selected:string,onSelect:(s:string)=>void){
   return <fieldset><legend>{title}</legend>{values.map((s,i)=><button key={s} aria-pressed={selected===s} onClick={()=>onSelect(s)}>{s} <kbd>{keys[i]}</kbd></button>)}</fieldset>
 }
 return <><header>◇ Sidera <a href="/settings/">设置</a></header><main><h1>训练工作台</h1>
 {stats?.ready&&<p className="ready" role="status">已可开始 P6b 排序模型训练</p>}
 <p>{stats&&`今日已标 ${stats.today} · 累计 ${stats.total} · 距 300 条还差 ${stats.remaining} 条`}　<a href="/api/train/export" download="sidera-labels.json">导出标注</a></p>
 {stats&&<section aria-label="标注均衡度"><h2>标注均衡度</h2>
 <p>{labels.map(s=>s+" "+stats.counts[s]+" 条").join("　·　")}</p>
 <p>带理由 {stats.reasons} 条，其中已确认语音 {stats.voice} 条{stats.unknown_origin>0&&`（另有 ${stats.unknown_origin} 条旧理由未记录输入方式）`}</p>
 {stats.need_negative&&<p className="notice">「没用」不足 25%，遇到无用新闻时请标为「没用」。</p>}
 {stats.need_reason&&<p className="notice">带理由的标注不足 15%，可以录音或写一句判断依据。</p>}</section>}
 {item?<section><small>{item.source} · {new Date(item.published_at).toLocaleString()} · {item.bucket}</small>
 <h2><a href={item.url} target="_blank" rel="noreferrer">{item.title}</a></h2>{item.summary!==item.title&&<p>{item.summary}</p>}
 <p>模型影响判断 · {item.impact||"暂无"}</p>
 {choices("选题判断",labels,["A","S","D"],label,setLabel)}
 {choices("重要性",["1","2","3","4","5"],["1","2","3","4","5"],String(rating),s=>setRating(Number(s)))}
 {choices("影响方向与星级",impacts,["Y","N","U"],impact,setImpact)}
 <label>理由<textarea value={note} maxLength={4000} onChange={e=>{setNote(e.target.value);if(!e.target.value.trim())setVoiceReason(false)}}/></label>
 <button onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId);void start()}} onPointerUp={stop} onPointerCancel={stop}>{voice||"按住录音 · V"}</button>
 <button className="primary" disabled={busy||!!voice||!rating||!label} onClick={submit}>保存并下一条 · Enter</button></section>
 :<section>暂无待标注新闻。 <button onClick={()=>refresh().catch(e=>setStatus(message(e)))}>刷新队列</button></section>}
 {status&&<p role="alert">{status}</p>}</main></>
}
