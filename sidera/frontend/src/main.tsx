import {api,message} from "./request";
import {Vault} from "./Vault";
import {Training} from "./Training";
import {useEffect,useState} from "react";
import {createRoot} from "react-dom/client";
import "./style.css";

type Model={id:string,name:string,model:string,available:boolean,last_four:string|null};
type Settings={models:Model[],tasks:Record<string,string>,daily_limit:number,spent:number,paused:boolean};
type Usage={day:string,models:{model:string,calls:number,cost:number,input:number,output:number}[]};
const taskNames:Record<string,string>={breaking:"突发提醒",news_score:"新闻打分",impact:"影响评级",digest:"日报正文",chat:"对话问答"};
function ModelRow({model,refresh}:{model:Model,refresh:()=>Promise<void>}){
  const [key,setKey]=useState(""),[busy,setBusy]=useState(false),[status,setStatus]=useState("");
  async function action(test:boolean){
    setBusy(true);setStatus("");
    try{
      if(!test){
        await api("settings/keys","PUT",{provider:model.id,key});setKey("");setStatus("密钥已保存");
      }else{
        const reply=await api<{text:string}>("settings/test/"+model.id,"POST");
        setStatus("测试通过 · "+reply.text);
      }
    }catch(e){setStatus(message(e))}
    finally{setBusy(false);await refresh()}
  }
  return <div className="model"><div><strong>{model.name}</strong><small>{model.model}</small></div>
    <div className="auth"><span className={model.available?"on":"off"}>{model.available?(model.last_four?"已配置 ···· "+model.last_four:"本机已就绪"):"不可用"}</span>
    {model.id!=="qwen"&&<div className="key"><input aria-label={model.name+" API Key"} type="password" autoComplete="new-password" placeholder={model.last_four?"输入新密钥":"输入 API Key"} value={key} onChange={e=>setKey(e.target.value)}/><button disabled={busy||!key.trim()} onClick={()=>action(false)}>保存密钥</button></div>}</div>
    <button className="test" disabled={busy||!model.available} onClick={()=>action(true)}>{busy?"处理中…":"测试连接"}</button>
    {status&&<small role="status" className="result">{status}</small>}</div>;
}

function App(){
  const [settings,setSettings]=useState<Settings|null>(null),[usage,setUsage]=useState<Usage|null>(null),[day,setDay]=useState("");
  const [tasks,setTasks]=useState<Record<string,string>>({}),[limit,setLimit]=useState("1"),[msg,setMsg]=useState(""),[busy,setBusy]=useState(false);
  async function refresh(initial=false){
    try{
      const data=await api<Settings>("settings");setSettings(data);
      if(initial){setTasks(data.tasks);setLimit(String(data.daily_limit))}
      const u=await api<Usage>("usage"+(day?"?day="+day:""));setUsage(u);
    }catch(e){setMsg(message(e))}
  }
  useEffect(()=>{void refresh(true)},[]);
  useEffect(()=>{let active=true;api<Usage>("usage"+(day?"?day="+day:"")).then(x=>{if(active)setUsage(x)}).catch(e=>setMsg(message(e)));return()=>{active=false}},[day]);
  async function save(){
    setBusy(true);
    try{await api("settings","PUT",{tasks,daily_limit:Number(limit)});setMsg("任务模型与预算已保存");await refresh()}catch(e){setMsg(message(e))}finally{setBusy(false)}
  }
  return <><header><span className="logo">◇</span> Sidera <span className="divider">/</span><span>投研工作台</span><a href="/train/">训练工作台</a></header><main>
    <h1>模型设置</h1>{settings?<><section><h2>模型连接</h2>{settings.models.map(m=><ModelRow key={m.id} model={m} refresh={refresh}/>)}</section>
    <section><h2>任务与预算</h2><form onSubmit={e=>{e.preventDefault();void save()}}><div className="grid">{Object.entries(tasks).map(([t,v])=><label key={t}>{taskNames[t]}<select value={v} onChange={e=>setTasks({...tasks,[t]:e.target.value})}>{settings.models.map(m=><option key={m.id} value={m.id} disabled={!m.available&&v!==m.id}>{m.name}{m.available?"":"（不可用）"}</option>)}</select></label>)}</div>
    <div className="budget"><label>每日云端预算（美元）<input required type="number" min="0" max="1000000" step="any" value={limit} onChange={e=>setLimit(e.target.value)}/></label><p>今日估算占用 <b>${settings.spent.toFixed(6)}</b><small>按北京时间重置，云端不可用时回退至本地 Qwen。</small></p></div>
    {settings.paused&&<p role="status" className="notice">今日预算已用尽，云端调用已暂停。</p>}<button className="primary" disabled={busy}>保存设置</button></form></section>
    <section><h2>突发事件</h2><AlertSwitch path="live" label="每 12 分钟筛查新闻（使用模型额度）"/><AlertSwitch path="switch" label="微信即时提醒"/><p>开启筛查后才能发送提醒，每天最多 5 条。</p></section><Vault/><section><div className="usageHead"><h2>模型用量</h2><input aria-label="用量日期" type="date" value={day||usage?.day||""} onChange={e=>setDay(e.target.value)}/></div>
    {usage?.models.length?<div className="scroll"><table><thead><tr>{["模型","调用","输入 tokens","输出 tokens","估算美元"].map(h=><th key={h}>{h}</th>)}</tr></thead>
    <tbody>{usage.models.map(m=><tr key={m.model}><td>{m.model}</td><td>{m.calls}</td><td>{m.input}</td><td>{m.output}</td><td>{m.cost.toFixed(6)}</td></tr>)}</tbody></table></div>:<p>所选日期暂无调用记录。</p>}</section></>:<p>正在读取设置…</p>}
    {msg&&<div className="toast" role="status">{msg}<button onClick={()=>setMsg("")}>关闭</button></div>}</main></>
}
function ServiceNotice(){
  const [paused,setPaused]=useState(false);
  useEffect(()=>{
    const update=()=>api<{paused:boolean}>("train/availability").then(x=>setPaused(x.paused)).catch(()=>{});
    void update();
    const timer=setInterval(update,30000);
    return ()=>clearInterval(timer);
  },[]);
  return paused?<div role="status" className="notice">DeepSeek 不可用，当前由本机千问打分</div>:null
}
createRoot(document.getElementById("root")!).render(<><ServiceNotice/>{location.pathname.startsWith("/train")?<Training/>:<App/>}</>);

function AlertSwitch({path,label}:{path:string,label:string}){
  const [enabled,setEnabled]=useState<boolean|null>(null)
  const [error,setError]=useState("")
  const [busy,setBusy]=useState(false)
  async function update(method="GET"){
    setBusy(true)
    try{
      const result=await api<{enabled:boolean}>("alerts/"+path,method,method==="PUT"?{enabled:!enabled}:undefined)
      setEnabled(result.enabled)
      setError("")
    }catch(e){setError(message(e))}finally{setBusy(false)}
  }
  useEffect(()=>{void update()},[])
  return <div><label><input type="checkbox" disabled={enabled===null||busy} checked={enabled===true} onChange={()=>void update("PUT")}/>{label}</label>
    {error&&<p role="alert">{error}</p>}</div>
}
