import {brief} from "./brief"

const emphasis = /(缩短贷款期限|提高融资门槛|芯片抵押融资|融资难度上升|收紧融资条件|提前交付|高于预期|低于预期|超预期|[+-]?\d+(?:\.\d+)?(?:%|亿美元|万元|亿元|基点))/g

export function NewsBrief({title,summary,url}:{title:string,summary:string,url:string}) {
  const {heading,credit,lines,expand,full}=brief(title,summary)
  return <article className="news-brief">
    <h2><a href={url} target="_blank" rel="noreferrer">{heading}</a></h2>
    {credit && <small>{credit}</small>}
    {lines.length>0 && <ul>{lines.map((line,i)=><li key={i}>
      {line.split(emphasis).map((part,j)=>j%2?<mark key={j}>{part}</mark>:part)}
      {/[\u4e00-\u9fff%\d]$/.test(line)&&/[\u4e00-\u9fff]/.test(line)?"。":""}
    </li>)}</ul>}
    {expand&&<details><summary>展开原稿</summary><p>{full}</p></details>}
  </article>
}
