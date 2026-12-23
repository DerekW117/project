type Point = {name:string,text:string,ref:number}
export type Results = {
  metrics:{name:string,actual:string,expected:string|null,unit:string,ref:number}[]
  outlook:Point[]
  call:Point[]
}

export function Earnings({data, reports}:{data:Results,reports:{id:number,url:string}[]}) {
  const url = (id:number) => reports.find(r=>r.id===id)?.url
  function points(title:string, rows:Point[]) {
    return rows.length>0 && <div><h3>{title}</h3>
      {rows.map((r,i)=><div className="point" key={i}><strong>{r.name}</strong>
        <a href={url(r.ref)} target="_blank" rel="noreferrer">{r.text}</a></div>)}
    </div>
  }
  return <div className="earnings">
    <table aria-label="财报实际值与市场预期"><thead><tr><th>本季业绩</th><th>实际</th><th>预期</th><th>较预期</th></tr></thead>
    <tbody>{data.metrics.map((m,i)=>{
      const delta = Number(m.expected) ? (Number(m.actual)-Number(m.expected))/Math.abs(Number(m.expected))*100 : null
      return <tr key={i}><th scope="row"><a href={url(m.ref)} target="_blank" rel="noreferrer">{m.name}</a> <small>{m.unit}</small></th>
        <td className={Number(m.actual)<0?"minus":""}>{m.actual}</td><td>{m.expected??"—"}</td>
        <td className={delta===null?"":delta>0?"plus":delta<0?"minus":""}>{delta===null?"—":(delta>0?"+":"")+delta.toFixed(1)+"%"}</td></tr>
    })}</tbody></table>
    <div className="brief">{points("管理层指引",data.outlook)}{points("财报电话会",data.call)}</div>
  </div>
}
