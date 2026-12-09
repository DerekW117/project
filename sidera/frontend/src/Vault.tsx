import {useEffect,useState} from "react";
import {api,message} from "./request";
export function Vault(){
 const [path,setPath]=useState(""), [enabled,setEnabled]=useState(false), [status,setStatus]=useState("");
 useEffect(()=>{api<{path:string,enabled:boolean}>("settings/obsidian").then(p=>{
   setPath(p.path);setEnabled(p.enabled)
 }).catch(e=>setStatus(message(e)))},[]);
 return <section><h2>Obsidian</h2><form onSubmit={async e=>{
   e.preventDefault();try{await api("settings/obsidian","PUT",{path,enabled});setStatus("已保存")}catch(e){setStatus(message(e))}
 }}><label>仓库路径 <input value={path} onChange={e=>setPath(e.target.value)} placeholder="仓库的绝对路径"/></label>
 <p><label><input type="checkbox" checked={enabled} onChange={e=>setEnabled(e.target.checked)}/> 将每周训练建议写入 Sidera/训练/</label></p>
 <button>保存 Obsidian 设置</button> <span role="status">{status}</span></form></section>
}
