export const iso=t=>new Date(t).toISOString().slice(0,10)
export const today=()=>iso(Date.now()+28800000)
export const plus=(day,n)=>iso(Date.parse(day)+86400000*n)
export const weekday=d=>(new Date(d).getUTCDay()+6)%7
export const week='一二三四五六日'
const stamp=t=>new Date(t+28800000).toISOString().slice(5,19).replace('T',' ')
export const codePattern=/^(?:[A-Z][A-Z0-9]{0,8}(?:[.-][A-Z])?|\d{4,5}(?:\.HK)?|\d{6}(?:\.(?:SS|SZ|BJ|SH))?)$/
let timer
export async function api(path,codes,more=false){
 const r=await fetch('/api/'+path+'?codes='+encodeURIComponent(codes.join(','))+(more?'&more=1':''),{signal:AbortSignal.timeout(20000)})
 if(!r.ok)throw Error()
 return r.json()
}
export function chunks(arr,n=8){
 const out=[]
 for(let i=0;i<arr.length;i+=n)out.push(arr.slice(i,i+n))
 return out.length?out:[[]]
}
export const normalize=s=>/^\d{4,5}$/.test(s)?s.padStart(5,'0')+'.HK':/^\d{6}$/.test(s)?s+(/^[48]|^92/.test(s)?'.BJ':/^[69]/.test(s)?'.SS':'.SZ'):s.replace('.SH','.SS').replace(/^([A-Z]+)\.([A-Z])$/,'$1-$2')
export async function desk(f,view,{el,button,link,local,save,ask,show}){
 clearTimeout(timer)
 const root=el('section',null,'desk')
 f.append(root)
 f.closest('main').scrollTop=0
 const list=[...new Set(local('watch').map(normalize))],valid=list.filter(s=>codePattern.test(s))
 const row=(...children)=>{const x=el('div',null,'drow');x.append(...children);return x}
 const muted=t=>el('div',t,'muted')
 const note=muted('')
 note.setAttribute('role','status')
  const form=el('form',null,'find'),input=el('input'),add=el('button','验证并添加','solid')
  input.placeholder='NVDA、600519 或 00700'
  input.setAttribute('aria-label','股票代码')
  input.maxLength=15
  input.required=true
  const results=el('div'),status=muted(''),last=new Map()
  const paint=()=>{
   results.replaceChildren()
   for(const s of list){
    const q=last.get(s)
    const a=el('div',null,'holding')
    const name=el('b',s,'ticker')
    const remove=button('移除',()=>{save('watch',list.filter(v=>v!==s));save('watch-names',local('watch-names').filter(y=>y.code!==s));show('watch')},'remove')
    a.append(row(name,el('span',q?.name||''),remove))
    if(q?.price){
     const price=el('strong',q.price.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:3})+' '+q.currency)
     const change=el('b',q.pct==null?'':(q.pct>0?'+':'')+q.pct+'%',q.pct>=0?'up':'down')
     a.append(row(price,change),muted(q.source+' · '+stamp(q.ts)+' 北京时间'+(Date.now()-q.ts>180000?' · 最近成交':'')+(q.stale?' · 更新失败':'')))
    }else a.append(muted(q?.error||(!valid.includes(s)?'旧代码格式无效':'正在核对行情…')))
    results.append(a)
   }
   if(!list.length)results.append(muted('暂无自选股。添加后，财报与公司活动会同步到日历。'))
  }
  async function tick(){
   if(!root.isConnected)return
   if(!document.hidden&&valid.length){
    for(const group of chunks(valid)){
     if(!root.isConnected)return
     const items=await api('stocks',group).catch(()=>[])
     for(const s of group){
      const q=items.find(x=>x.code===s)
      if(q?.price)last.set(s,q)
      else if(last.get(s)?.price)last.get(s).stale=true
      else last.set(s,q||{error:'行情暂不可用，请稍后重试'})
     }
     paint()
    }
    status.textContent='最近检查 '+stamp(Date.now()).slice(6)+' · 每 30 秒刷新，公开行情可能延迟'
   }
   if(root.isConnected)timer=setTimeout(tick,30000)
  }
  form.onsubmit=async e=>{
   e.preventDefault()
   const s=input.value.trim().toUpperCase()
   if(!codePattern.test(s)){note.textContent='代码格式错误，请输入美股、A 股或港股代码。';return}
   add.disabled=input.disabled=true
   note.textContent='正在核对代码和最新价格…'
   try{
    const [q]=await api('stocks',[s])
    if(!root.isConnected)return
    if(!q?.price){note.textContent=q?.error||'未验证，未添加';return}
    if(list.includes(q.code)){note.textContent=q.code+' 已在自选股中';return}
    list.unshift(q.code);valid.unshift(q.code);save('watch',list);save('watch-names',[...local('watch-names').filter(y=>y.code!==q.code),{code:q.code,name:q.name}]);last.set(q.code,q);paint()
    input.value='';note.textContent='已添加 '+q.code+' · '+q.name
    status.textContent='每 30 秒刷新 · 公开行情可能延迟'
   }catch{note.textContent='无法完成验证或保存，请稍后重试。'}
   finally{add.disabled=input.disabled=false}
  }
  form.append(input,add)
  root.append(form,note,status,results,button('查看未来事件',()=>show('calendar'),'calLink'))
  paint();tick()
}
