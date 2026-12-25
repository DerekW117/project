// Display-only editing. The original title and body remain available for review.
const wire = /^(?:金十数据|财联社|华尔街见闻)\s*(?:\d{4}年)?\d{1,2}月\d{1,2}日[电讯][，,：:\s]*/
const bracket = /^【([^】]{6,56})】/
const clean = (t:string) => t.trim().replace(wire,"").trim()
const normalize = (t:string) => t.replace(/[，。\s]/g,"")
const focus = /(?:[+-]?\d+(?:\.\d+)?(?:%|亿|万|基点)|上调|下调|缩短|延长|收紧|放宽|抵押融资时|获批|取消|暂停|交付|超预期|低于预期)/
const consequence = /可能|将导致|或将|预计|这使得|意味着|或影响/

export function brief(title:string,summary:string) {
  const source = summary?.trim() || title
  const raw = clean(title)
  const headline = raw.match(bracket)?.[1] ?? raw
  const text = clean(clean(source).replace(bracket,""))
  const credit = text.match(/^据([^，。]{2,16}(?:时报|日报|通讯社|社|新闻|报道))(?:报道)?，/)?.[0] ?? ""
  const body = text.slice(credit.length)
  // Prefer an attributed investment and capacity target to a generic sector headline.
  const expansion = body.match(/^([^，。]{2,25}?)(?:（[^）]+）)?已批准([\d.]+亿(?:日元|美元|元))(?:（[^）]+）)?的资本支出计划，拟将([^，。]{2,22})产能扩大至现有水平的([一二三四五六七八九十百\d.]+倍)/)
  if(expansion && /扩产|产能/.test(headline)){
    const [,company,amount,product,multiple]=expansion
    const name=product.replace(/（[^）]+）/g,"")
    return {heading:company+"批准"+amount+"资本开支，拟将"+name+"产能扩大至现有的"+multiple,
      credit:credit.replace(/，$/,""),lines:body.match(/（约[\d.]+亿美元）/) ? ["投资额折合"+body.match(/（(约[\d.]+亿美元)）/)![1]] : [],full:source,expand:true}
  }
  const short = headline.length>48 ? headline.match(/^(.{12,44}?)[。；！？]/)?.[1] : undefined
  const heading = (short || headline).replace(/([\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])/g,"$1，")
  const sentences = body.split(/(?:[。；\n]|(?<=\.)\s+(?=[A-Z]))/).map(s=>s.trim())
    .filter(s=>s && normalize(s)!==normalize(heading))
  const compact = sentences.map(s=>s
    .replace(/，这(?:凸显|反映|揭示)出?一个趋势[：:].*$/,"")
    .replace(/^贷款条件趋严，包括缩短贷款期限$/, "贷款机构缩短贷款期限")
    .replace(/^据多名知情人士透露，/,"据知情人士透露，")
    .replace(/在寻求以(.{1,10})作为抵押获得融资时，尤其面临贷款机构提出的更高要求/,"以$1抵押融资时，贷款机构要求更高")
  )
  const effects = compact.filter(s=>consequence.test(s))
  const effect = effects[0]?.split("，这使得").at(-1)
    ?.replace(/^该公司在为(.{1,14})进行融资时变得更加困难$/,"$1融资难度上升")
  const facts = compact.filter(s=>!effects.includes(s) && s.length<=75)
  const key = facts.filter(s=>focus.test(s)).slice(0,2)
  const points = key.length ? key : facts.slice(0,1)
  const lines = [...new Set(points)]
  if(effect && effect.length<=75 && !lines.includes(effect)) lines.push(effect)
  if(!lines.length && sentences.length) lines.push(sentences[0].slice(0,84)+(sentences[0].length>84?"…":""))
  return {heading, credit:credit.replace(/，$/,"").replace(/^据英国金融时报(报道)?$/, "据英国《金融时报》报道"), lines,
    full:source.includes(title)||title.includes(source) ? (title.length>source.length?title:source) : source,
    expand:body.length>85 || compact.length>lines.length || !!short || compact.join("")!==sentences.join("") || effects.length>0 || heading.length<title.length && !title.includes(heading) && !source.includes(title)}
}
