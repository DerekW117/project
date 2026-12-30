import {useEffect, useState} from "react";
import {api, message} from "./request";

const origins={derek:"本人标注",codex_confirmed:"已确认代标",codex_draft:"代标草稿",unknown:"来源不明"};
type Entry = {
  provenance:keyof typeof origins;
  id: number;
  title: string;
  source: string;
  summary: string;
  url: string;
  created_at: string;
  perspective: string;
  label: string;
  rating: number | null;
  impact_correct: boolean | null;
  transcript: string | null;
};

export function TrainingHistory() {
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<{items: Entry[], more: boolean}>();
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setPage(undefined);
    setError("");
    const timer = window.setTimeout(async () => {
      try {
        const result = await api<{items: Entry[], more: boolean}>(
          "train/history?offset=" + offset + "&query=" + encodeURIComponent(query)
        );
        if (active) setPage(result);
      } catch (e) {
        if (active) setError(message(e));
      }
    }, 180);
    return () => { active = false; window.clearTimeout(timer); };
  }, [query, offset]);

  async function confirmRow(row:Entry){
    try{
      await api("train/history/"+row.id+"/confirm","POST")
      setPage(old=>old && {...old,items:old.items.map(x=>x.id===row.id?{...x,provenance:"codex_confirmed" as const}:x)})
    }catch(e){setError(message(e))}
  }

  return <section className="history" aria-label="训练历史">
    <input type="search" aria-label="搜索新闻标题" placeholder="搜索新闻标题" maxLength={200}
      value={query} onChange={e => {setQuery(e.target.value); setOffset(0);}}/>
    {error && <p role="alert">{error}</p>}
    {!error && !page && <p>正在读取标注…</p>}
    {page && !page.items.length && <p>{query ? "没有匹配的新闻" : "暂无标注"}</p>}
    {page?.items.map(row => <details key={row.id}>
      <summary>
        <strong>{row.title}</strong>
        <small>{origins[row.provenance]} · {row.perspective} · {row.label} · {row.rating ? row.rating + " 分" : "未评分"} · {new Date(row.created_at).toLocaleString()}</small>
      </summary>
      {row.summary && row.summary !== row.title && <p>{row.summary}</p>}
      <a href={row.url} target="_blank" rel="noreferrer">{row.source} · 查看原文</a>
      <p>影响方向与星级判断 · {row.impact_correct == null ? "无判断" : row.impact_correct ? "正确" : "错误"}</p>
      <p className="reason"><b>标注理由</b><br/>{row.transcript || "未填写"}</p>
      {row.provenance==="codex_draft" && <button onClick={()=>void confirmRow(row)}>我确认这条代标</button>}
    </details>)}
    {page && (offset > 0 || page.more) && <nav>
      <button disabled={!offset} onClick={() => setOffset(offset - 20)}>上一页</button>
      <span>第 {offset / 20 + 1} 页</span>
      <button disabled={!page.more} onClick={() => setOffset(offset + 20)}>下一页</button>
    </nav>}
  </section>;
}
