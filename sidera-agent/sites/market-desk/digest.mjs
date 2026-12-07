const PRIORITIES = [
 ['美联储',/美联储|联储|鲍威尔|沃什|FOMC|Federal Reserve|\bFed\b|Powell|Warsh/i,'美联储 OR 鲍威尔 OR 沃什'],
 ['特朗普发言',/特朗普|川普|Trump/i,'特朗普 表示 OR 称 OR 讲话 OR 发文'],
 ['全球宏观',/以色列|伊朗|霍尔木兹|中美|中欧|中日|中韩|关税|中国.{0,18}(贸易|出口|进口|制裁|外交|协议|谈判|峰会)|Israel|Iran|Hormuz|China.{0,18}(trade|export|tariff|sanction|summit)/i,'以色列 OR 伊朗 OR 霍尔木兹 OR 中美 OR 中欧 OR 中国外交'],
 ['AI 科技',/英伟达|辉达|亚马逊|臉書|谷歌|三星|海力士|闪迪|软银|NVIDIA|Amazon|\bMeta\b|Google|Alphabet|Samsung|Hynix|SanDisk|OpenAI|SoftBank/i,'英伟达 OR 亚马逊 OR Meta OR Google OR 三星 OR 海力士 OR 闪迪 OR OpenAI OR 软银']
];
const PEOPLE = [
 ['Michael Burry','michaeljburry','Michael Burry'],['Bill Ackman','BillAckman','Bill Ackman'],
 ['马斯克','elonmusk','Elon Musk'],['木头姐','CathieDWood','Cathie Wood'],['Serenity','aleabitoreddit','aleabitoreddit']
];
function searchFeed(q,english=false){
 return 'https://news.google.com/rss/search?'+new URLSearchParams({q,hl:english?'en-US':'zh-CN',gl:english?'US':'CN',ceid:english?'US:en':'CN:zh-Hans'});
}
function uniqueEvents(items){
 const seen=new Set(),fingerprints=[];
 return items.filter(n=>{
  const title=n.title.replace(/\s[-–|]\s[^–|]+$/,'').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
  const grams=new Set(Array.from({length:Math.max(1,title.length-2)},(_,i)=>title.slice(i,i+3)));
  if(seen.has(n.url)||fingerprints.some(g=>[...grams].filter(x=>g.has(x)).length/Math.max(1,Math.min(grams.size,g.size))>.70))return false;
  seen.add(n.url);fingerprints.push(grams);return true;
 });
}
async function lastClose(sym,now){
 const d=await chart(sym,'1d','1mo'),reg=d.meta.currentTradingPeriod.regular;
 const day=ts=>new Intl.DateTimeFormat('en-CA',{timeZone:'America/New_York'}).format(ts*1000);
 const bars=d.timestamp.map((ts,i)=>({ts,date:day(ts),v:d.indicators.quote[0].close[i]})).filter(b=>Number.isFinite(b.v)&&b.ts*1000<=now&&(b.date!==day(reg.start)||now>=reg.end*1000));
 const [prev,last]=bars.slice(-2);if(!prev||!last)throw Error('完整交易日不足');
 return {sym,date:last.date,v:last.v,pct:100*(last.v/prev.v-1),url:quoteUrl(sym)};
}
// Candidate discovery is broad; inclusion requires a concrete development.
const DISCOVERY = [
 ['存储与供应链','NAND OR DRAM OR HBM OR 海力士 OR 闪存合约价'],
 ['公司与人物','巴菲特 OR 伯克希尔 OR OpenAI OR SpaceX OR 软银'],
 ['科技与政策','英伟达 OR 出口管制 OR 政府入股 OR 亚马逊 OR 先进封装'],
 ...PRIORITIES.map(([name,,query])=>[name,query])
];
const FOCUS=/NAND|DRAM|HBM|闪存|存储|巴菲特|伯克希尔|SpaceX|星舰|太空探索|Buffett|Berkshire|Federal Reserve|美联储|联储|日本央行|央行|Trump|特朗普|Israel|Iran|Hormuz|伊朗|以色列|霍尔木兹|中美|关税|出口管制|芯片|半导体|英伟达|黄仁勋|亚马逊|Meta|Google|谷歌|三星|海力士|闪迪|软银|Nvidia|Amazon|Alphabet|Samsung|Hynix|SanDisk|OpenAI|SoftBank|国会/i;
const DEVELOPMENT=/否认|澄清|签署|签约|宣布|推出|发布|调高|下调|首次|环比|同比|晶圆厂|合同|合约价|减产|量产|投产|开工|停产|动工|出口|禁令|制裁|许可|并购|收购|持股|入股|去世|逝世|逝世|现金消耗|融资|听证|证词|合作|中标|落选|淘汰|封锁|遇袭|袭击|加息|降息|票决|财报|指引|订单|denies|contract|prices? (?:fall|drop|rise)|launch|unveil|dies|death|passes away|cash burn|fundrais|financ|export|sanction|testif|stake|partner|acqui|deal|order|award|disqualif|missile|attack|blockade|rate (?:cut|hike)|guidance|revenue/i;
const NOISE=/stocks to buy|should you buy|price target|stock forecast|stock market today|stocks wobble|shares muted|stocks? (?:rise|fall).*fed bets|in focus|评级|目标价|盘前必读|市场综述|未平仓合约显示|降息押注|交易员大举押注|financial literacy|FedNow/i;
const supplySector=/NAND|DRAM|HBM|闪存|存储芯片|光通信|光模块|光收发器|硅光|optical (?:network|transceiver|interconnect)|silicon photonics/i;
const sectorChange=/合约价|价格|涨价|降价|提价|营收|收入|订单|出货|contract price|prices?|revenue|orders?|shipments?/i;
function iranTopic(t){
 if(!/伊朗|霍尔木兹|波斯湾|Hormuz|Iran|Persian Gulf|Mideast/i.test(t))return '';
 if(/(?:特朗普|Trump|美国|白宫).*(?:协议|谈判|deal|talks)|停火|ceasefire/i.test(t))return 'policy';
 if(!/将很快|前提|条件|呼吁|若|可能|威胁|would|could|threatens/i.test(t)&&/触雷|遇袭|起火|中断|已封闭|已关闭|宣布封锁|恢复通航|油价.{0,8}(?:上涨|大涨|跳涨)|shipping halted|strait closes|oil (?:jumps|surges)|tanker.*(?:hit|struck)/i.test(t))return 'physical';
 return 'background';
}
function impact(t){
 const tag=(target,direction,stars)=>({target,direction,stars});
 const focus=focusEvent(t);
 if(focus.endsWith('-revenue-miss'))return tag('科技板块（AI产业链）','利空',5);
 if(focus==='nvidia-criminal-evidence')return tag('英伟达','利好',3);
 if(focus==='sandisk-datacenter'&&/增长|提升|升至|上涨|真正买家|grow|rise/i.test(t))return tag('NAND 供应商','利好',3);
 if(focus==='jpm-three-hikes')return tag('美股成长股估值','利空',3);
 if(focusEvent(t)==='crypto-migration')return tag('后量子加密与安全迁移服务商','利好',4);
 if(focusEvent(t)==='memory-outlook')return tag('内存供应商（海力士、三星）','利好',3);
 if(/内存资源.{0,5}(?:有限|不足)|memory.constrained/i.test(t))return tag('内存供应商（间接需求）','利好',1);
 if(/ADP|小非农|非农|失业率|CPI|PCE|PPI/i.test(t)){
  const pair=t.match(/(?:变动|增加|人数|年率|月率|失业率|终值)\s*([+-]?\d+(?:\.\d+)?)\s*(万人|%|％)?[，,、 ]+预期\s*([+-]?\d+(?:\.\d+)?)\s*(万人|%|％)?/);
  let surprise=/低于预期|不及预期|cooler than expected/i.test(t)?-1:/高于预期|超预期上涨|hotter than expected/i.test(t)?1:0;
  if(pair && pair[2]===pair[4])surprise=Math.sign(Number(pair[1])-Number(pair[3]));
  if(surprise)return tag('黄金',(t.includes('失业率')?surprise>0:surprise<0)?'利好':'利空',2);
  return null;
 }
 if(focusEvent(t)==='grok-openai'&&!/否认|取消|not |denies/i.test(t))return tag('OpenAI 分发渠道','利好',3);
 if(focusEvent(t)==='citi-rates')return tag('美股估值','利空',2);
 if(/否认|传言不实|未达成|denies|calls off|取消合作/i.test(t))return null;
 if(/Waymo/i.test(t)&&/AMD/i.test(t)&&/选择|协议|采用|deal|select/i.test(t))return tag('AMD','利好',4);
 if(/英伟达|Nvidia/i.test(t)){
  if(/政府入股英伟达|白宫入股英伟达|(?:US|government).*stake.*Nvidia/i.test(t))return tag('英伟达','利好',2);
  if(/合作|partner|collaborat/i.test(t)){
   for(const [company,match,stars] of [['Cerebras',/Cerebras/i,3],['SpaceX',/SpaceX/i,3],['Salesforce（CRM）',/Salesforce/i,2]]){
    if(match.test(t))return tag(company,'利好',stars);
   }
  }
 }
 if(/SpaceX/i.test(t)&&/落选|踢出|cut from|removed from/i.test(t))return tag('SpaceX','利空',3);
 if(supplySector.test(t)&&sectorChange.test(t)){
  const target=/NAND|闪存/i.test(t)?'NAND 厂商':/DRAM|HBM/i.test(t)?'存储厂商':'相关供应商';
  if(/下跌|降价|下滑|下降|prices? (?:drop|fall)/i.test(t))return tag(target,'利空',3);
  if(/季增|增长|上涨|涨价|上调|revenue rises|prices? (?:rise|jump)/i.test(t))return tag(target,'利好',3);
 }
 if(/美联储|FOMC|Federal Reserve|\bFed\b/i.test(t)){
  if(/紧急加息|emergency rate hike/i.test(t))return tag('美股','利空',5);
  if(/宣布加息|决定加息|raises rates/i.test(t))return tag('美股','利空',3);
 }
 if(/美国|U\.S\./i.test(t)&&/CPI|PCE/i.test(t)){
  if(/高于预期|超预期上涨|hotter than expected/i.test(t))return tag('美股','利空',3);
  if(/低于预期|cooler than expected/i.test(t))return tag('美股','利好',3);
 }
 if(iranTopic(t)==='physical'&&/触雷|遇袭|中断|已关闭|宣布封锁|shipping halted|tanker.*hit/i.test(t))return tag('原油运输','利空',2);
 const issuer=t.match(/^(英伟达|AMD|亚马逊|谷歌|海力士|SpaceX|Salesforce|Marvell|美光)/i)?.[1];
 if(issuer&&/上调.{0,6}(?:业绩|营收)指引|raises revenue guidance/i.test(t))return tag(issuer,'利好',3);
 if(issuer&&/下调.{0,6}(?:业绩|营收)指引|cuts revenue guidance/i.test(t))return tag(issuer,'利空',3);
 return null;
}
function executiveHearing(t){
 return /黄仁勋|Jensen Huang/i.test(t)&&/接受.{0,12}(?:问询|质询)|出席.{0,8}听证|testifies|testified|appears before congress/i.test(t)&&!/安检|神情|沉默|品格|律师|lawyer/i.test(t);
}
function focusEvent(t){
 if(/Anthropic|Amodei|阿莫代|阿莫迪/i.test(t)&&/暂停|停训|pause|moratorium/i.test(t)&&/人工智能|AI|模型|model/i.test(t)&&!/否认.{0,8}暂停/.test(t))return 'anthropic-development-pause';
 if(/Anthropic|Amodei|阿莫代|阿莫迪/i.test(t)&&/立法|监管护栏|安全防护措施|AI legislation|regulatory guardrails/i.test(t)&&/推动|参与|倡议|advanc|engage|advocate/i.test(t))return 'anthropic-legislative-advocacy';
 if(/英伟达|黄仁勋|Nvidia|Jensen Huang/i.test(t)&&/无证据|没有证据|暂无证据|no evidence/i.test(t)&&/犯[罪法]|刑事|criminal|crime/i.test(t))return 'nvidia-criminal-evidence';
 if(/铠侠|鎧俠|Kioxia/i.test(t)&&/赴美|在美上市|美国上市|回购|ADS|U.S. listing|buyback/i.test(t))return 'kioxia-us-capital-plan';
 const lab=t.match(/OpenAI|Anthropic/i)?.[0].toLowerCase();
 if(lab&&/收入|营收|revenue|sales/i.test(t)&&/目标|预期|targets?|goal/i.test(t)&&/低于|不及|低近|低[约了]?\d|落后|未达|少\d|失速|miss|trail|shortfall|below|behind|falls? short/i.test(t))return lab+'-revenue-miss';
 if(/SpaceX/i.test(t)&&/特斯拉|Tesla/i.test(t)&&/合并|merg/i.test(t))return 'tesla-spacex-merger';
 if(/特朗普|Trump/i.test(t)&&/美联储|Fed/i.test(t)&&/降低利率|(?:应|要求|敦促|呼吁).{0,12}降息|should (?:lower|cut)|urges?.{0,20}(?:cut|lower)/i.test(t))return 'trump-fed-cut';
 if(/摩根大通|J[. ]?P[. ]?\s?Morgan/i.test(t)&&/联储|Fed/i.test(t)&&/三次加息|加息三次|three.{0,20}hikes/i.test(t))return 'jpm-three-hikes';
 if(/闪迪|SanDisk/i.test(t)&&/NAND|闪存/i.test(t)&&/数据中心|data cent[er]+/i.test(t))return 'sandisk-datacenter';
 const model=t.match(/MiniMax|DeepSeek|Qwen|通义千问|智谱|GLM|Kimi|月之暗面|豆包/i);
 if(model&&/推出|发布|旗舰|launch|unveil|releases?/i.test(t)&&/模型|旗舰|model|MiniMax\s+M\d/i.test(t)){
  const version=t.match(/(?:M|V|R|Qwen|GLM|Kimi|豆包)[- ]?\d+(?:\.\d+)*/i);
  if(version)return 'cn-model-'+model[0].toLowerCase()+'-'+version[0].toLowerCase().replace(/[- ]/g,'');
 }
 if(/OpenAI|Anthropic/i.test(t)&&/加密警告|加密安全预警|encryption warning/i.test(t))return 'crypto-migration';
 if(/美国国家安全局|\bNSA\b|National Security Agency/i.test(t)&&/加密|后量子|密码学|cryptograph|encryption|post.quantum/i.test(t))return 'crypto-migration';
 if(/(?:ADP|小非农|私营(?:部门|企业)|private(?: sector)? (?:payrolls|employment))/i.test(t)&&/就业|非农|payroll|employment|jobs/i.test(t))return 'adp';
 if(/黄仁勋|Jensen Huang/i.test(t)){
  if(/GTC/i.test(t))return 'huang-gtc';
  if(/要求.{0,25}(?:听证|作证)|公开听证|public hearing|asked to testify/i.test(t))return 'public-hearing';
 }
 if(/AMD|超威|佩珀马斯特|Papermaster/i.test(t)&&/内存|memory/i.test(t)&&/紧张|短缺|shortage|tight/i.test(t))return 'memory-outlook';
 if(/OpenAI/i.test(t)&&(/Grok Build/i.test(t)||/SpaceX/i.test(t)&&/协议|合作|deal|partnership/i.test(t)))return 'grok-openai';
 if(/花旗|Citi/i.test(t)&&/联储|Fed/i.test(t)&&/加息|hike/i.test(t))return 'citi-rates';
 return '';
}
function peripheralPolicy(t){
 const foreignBank=/日本央行|日本银行|欧洲央行|英国央行|欧央行|Bank of (?:Japan|England)|European Central Bank|\b(?:BOJ|ECB|BOE)\b/i;
 const rateAction=/加息|降息|维持.{0,8}利率|利率.{0,8}(?:上调|下调|不变)|(?:raise|cut|hold|lower|keep|hike)s?.{0,18}(?:rates?|basis points)|rate (?:hike|cut|decision)|basis.point (?:increase|cut|hike)/i;
 const marketLink=/美联储|Federal Reserve|\bFed\b|美国科技股|美股|纳斯达克|Nasdaq|U\.?S\.? (?:stocks|equities)|芯片|半导体|semiconductors?|AI芯片|科技供应链/i;
 if(marketLink.test(t))return false;
 if(foreignBank.test(t)&&!rateAction.test(t))return true;
 const labor=/雇主|解雇|解聘|劳工法|劳动法|劳动合同|employers?|dismissal|employment (?:law|reform)|labou?r reform/i;
 if(/英国|英国企业|British|Britain|\bUK\b|United Kingdom/i.test(t)&&labor.test(t))return true;
 return /航运|海运|船运|shipping|maritime/i.test(t)&&/碳税|碳费|碳排放税|carbon (?:tax|levy)|emissions levy/i.test(t)&&/提议|提案|提议征收|拟议|警告|proposal|proposed|warns?|debate/i.test(t);
}
function scoreEvent(n){
 const t=n.title;
 const lead=t.split(/[，,；。;]/,1)[0];
 if(/(?:盘中|盘前|盘后|暗盘|夜盘|股价|收盘|收涨|收跌|涨幅|跌幅).{0,20}(?:涨|跌|升|扩大|收窄|创新高|创新低|[%％])|(?:涨逾|跌逾|涨超|跌超|大涨|大跌).{0,6}\d|\b(?:shares?|stock)\s+(?:(?:price|prices)\s+)?(?:fell|rose|falls?|rises?|jump\w*|drop\w*|surge\w*|slide\w*|climb\w*|gain\w*|down|up)\b/i.test(lead)&&!/芯片价格|内存价格|合约价|现货价/.test(lead))return 0;
 if(peripheralPolicy(t))return 0;
 if(/(?:盘前|premarket|pre-market).*(?:涨跌不一|科技股|概念股|普跌|普涨|stocks mixed|movers)/i.test(t))return 0;
 if(/PMI|采购经理|制造业指数|服务业指数|消费者物价|生产者价格|工业产出|零售销售|通胀率|失业率|GDP|CPI|PPI|inflation rate|retail sales/i.test(t)&&!/美国|美联储|\bUS\b|U\.S\.|American/i.test(t)&&!/利率|加息|降息|rate (?:cut|hike)/i.test(t))return 0;
 if(/ETF Outflows|Analyst Explains| - The Information$|iron ore|(?:印度|India|Egypt).*?(?:PMI|服务业)|Teter|美国参议院银行委员会发布黄仁勋的证词/i.test(t))return 0;
 if(/黄金|沪金|贵金属|金价|金铜|gold prices?|gold futures|私募荐股|盘前.*(?:多数|普遍)|(?:非农|就业人数).{0,12}(?:料|将公布)|^提醒|开幕倒计时/i.test(t))return 0;
 const focus=focusEvent(t);
 if(focus==='anthropic-development-pause')return 124;
 if(focus==='nvidia-criminal-evidence')return 123;
 if(focus==='kioxia-us-capital-plan')return 122;
 if(focus.endsWith('-revenue-miss'))return 126;
 if(focus==='trump-fed-cut')return 125;
 if(focus==='tesla-spacex-merger')return 124;
 if(focus==='jpm-three-hikes')return 123;
 if(focus==='sandisk-datacenter')return 117;
 if(focus.startsWith('cn-model-'))return 116;
 if(focus==='crypto-migration')return 119;
 if(focus==='adp')return /预告|即将|预测|发布前|收益率|反弹|ahead of|preview/i.test(t)?0:103;
 if(focus==='huang-gtc')return /参加|现身|演讲中|出席|speaks|appears/i.test(t)?107:0;
 if(focus==='public-hearing')return 112;
 if(focus==='memory-outlook')return 114;
 if(focus==='grok-openai')return 118;
 if(focus==='citi-rates')return 98;
 if(executiveHearing(t)&&allowedStory(n))return 108;
 if(!allowedStory(n)||NOISE.test(t)||/风口研报|^RCS\s*-|what .*really selling|sleeping.{0,12}on|soars? .*chip stocks rebound|^Key facts:|here.s which stock|world-beating|小鹏|\bXPeng\b|敏感信息|泄密|suspected spy|sharing secrets|党派|反对派|政党结盟|悼念|定价太多|Janus Henderson|盘前涨|会议预告|^提醒|首次通话|听证|Ro Khanna/i.test(t))return 0;
 if(/OpenAI|Anthropic/i.test(t)&&!/stocks? to watch|概念股|教程|how to use/i.test(t))return /资金消耗|现金消耗|cash burn|融资|新模型|launch|releases?|funding/i.test(t)?117:114;
 if(/迈威尔|Marvell|英伟达|Nvidia|AMD|海力士|Hynix|美光|Micron|Broadcom|博通|闪迪|SanDisk|Amazon|亚马逊|Meta|Google|谷歌/i.test(t)&&/财报|季度.{0,8}(?:营收|盈利)|quarterly (?:revenue|results)|reports?.{0,20}earnings/i.test(t))return 109;
 if(/GeoNeMo|Model Risk Bench|cuPlasma|Aerial Sense|超算测试平台|开源工具包|计算库|AI基础设施建设预计.*GDP/i.test(t))return 0;
 if(/日本央行|日本银行|Bank of Japan|\bBOJ\b|\bJOLTS\b|\bISM\b|PMI|PPI|生产者价格指数/i.test(t))return 38;
 if(/美国|U\.S\.|US /i.test(t)&&/CPI|PCE|非农|nonfarm|non-farm|consumer price|personal consumption expenditures/i.test(t)&&/\d/.test(t)&&!/将公布|前瞻|将发布/.test(t))return 122;
 if(/美联储|联储|FOMC|Warsh|Powell|沃什|\bFed\b/i.test(t)&&/加息|降息|利率|rates?|hikes?|cuts?/i.test(t))return 121;
 if(supplySector.test(t)&&sectorChange.test(t)){
  if(/是否|互动平台|董秘|投资者提问|最新回应|测试仪|[？?]/.test(t))return 0;
  if(/涨|跌|增|降|首次|下滑|上调|下调|签订|签署|锁定|量产|rise|fall|drop|surge|grow|signed|secured|record/i.test(t))return 101;
 }
 const iran=iranTopic(t);
 if(iran)return iran==='policy'?120:iran==='physical'?96:0;
 if(/英伟达|Nvidia/i.test(t)&&/5000\s*亿|500\s*billion/i.test(t)&&/生产|基础设施|manufactur|infrastructure/i.test(t))return 94;
 if(/英伟达|Nvidia/i.test(t)&&/SpaceX|Cerebras/i.test(t)&&/合作|partner|collaborat/i.test(t))return 93;
 if(/Waymo/i.test(t)&&/AMD/i.test(t))return 94;
 if(/关税|tariff|贸易协议|出口禁令/i.test(t)&&/实施|生效|提高|下调|取消|签署|impose|signs|raises|lifts/i.test(t))return 96;
 if(/NAND|DRAM|HBM|闪存/i.test(t)&&/合约价|contract price|前五大|top five/i.test(t))return 90;
 const leaders=/英伟达|黄仁勋|超威|苏姿丰|蘇姿丰|Nvidia|Huang|\bAMD\b|Lisa Su|海力士|Hynix|SpaceX|星链/i;
 if(leaders.test(t)&&/政府入股|government stake/i.test(t))return 87;
 if(/groups urge|groups seek|呼吁.{0,15}阻止/i.test(t))return 44;
 if(leaders.test(t)&&/竞标.{0,12}落选|被踢出|合同取消|lost bid|loses contract/i.test(t))return 88;
 if(leaders.test(t)&&/入股|竞标|落选|淘汰|踢出|晶圆厂|并购|订单|量产|财报|指引|合作|推出|出口|stake|earnings|guidance|launch|contract|bid|removed|award|deal|fab|partner/i.test(t))return 83;
 if(/巴菲特.*(?:去世|逝世)|quarterly results|财报|季度.*营收|(?:资金|现金)消耗|cash burn/i.test(t))return 77;
 if(leaders.test(t)&&DEVELOPMENT.test(t))return 71;
 if(/亚马逊|谷歌|Amazon|AWS|Google|Alphabet|Graviton/i.test(t))return /推出|发布|合作|模型|芯片|preview|launch|model|partnership|funding/i.test(t)?24:0;
 if(/A股|沪深|科创板|创业板|深交所|上交所|国产机器人|境内交付/i.test(t))return 0;
 if(!FOCUS.test(t)||!DEVELOPMENT.test(t))return 0;
 return 45;
}
function eventKey(n){
 const h=n.title;
 if(/Anthropic/i.test(h)&&/Nasdaq.?100|纳斯达克.?100/i.test(h)&&/纳入|入选|secures|join|added/i.test(h))return 'anthropic-nasdaq-inclusion';
 if(/黄仁勋|Jensen Huang/i.test(h)&&/听证|testif/i.test(h)&&!/要求|计划|will testify|asked to/i.test(h))return 'huang-congress-hearing';
 if(/特朗普|Trump/i.test(h)&&/签署|signs/i.test(h)&&/能源|energy/i.test(h)&&/法案|bill/i.test(h))return 'trump-energy-law';
 if(/后量子|post.quantum/i.test(n.title)&&/Anthropic|OpenAI/i.test(n.title))return 'post-quantum-statement';
 const specific=focusEvent(n.title);if(specific)return specific;
 const t=n.title+' '+(n.summary||'').slice(0,100);
 for(const [key,a,b] of [
 ['waymo',/AMD/i,/Waymo/i],
 ['salesforce',/Salesforce/i,/英伟达|Nvidia/i],
 ['domestic-ai',/英伟达|Nvidia/i,/5000\s*亿|500\s*billion/i],
 ['nand-revenue',/NAND/i,/25[.]2|前五大|top five/i],
 ['iran-deal',/伊朗|Iran/i,/无意|不寻求|no longer seek/i],
 ['buffett',/巴菲特|buffett/i,/去世|逝世|享年|dies|death|passes away/i],
 ['nand',/NAND|闪存/i,/合约价|contract price|23个月|23 months/i],
 ['ohio',/海力士|hynix/i,/俄亥俄|ohio/i],
 ['dome',/spacex|太空探索/i,/金穹|金顶|golden dome/i],
 ['rubin',/space[xX]|太空探索/i,/rubin|NVL72/i],
 ['equity',/英伟达|nvidia/i,/政府入股|government stake|白宫入股/i],
 ['testimony',/黄仁勋|Jensen Huang/i,/听证|问询|质询|testif|congress/i],
 ['cerebras',/Cerebras/i,/英伟达|Nvidia/i],
 ['graviton',/Graviton5|C9gn/i,/Nitro|AWS|亚马逊/i],
 ['marvell',/Marvell|迈威尔/i,/营收|业绩|quarter|earnings/i],
 ['spectrum',/SpaceX|星链/i,/spectrum deal|频谱交易/i],
 ['cash',/OpenAI/i,/现金消耗|cash burn|burn.*billion/i]
 ])if(a.test(t)&&b.test(t))return key;
 return '';
}
// Friday exceptions in the published NYSE 2026–2028 calendar.
const closedFridays=new Set(['2026-04-03','2026-06-19','2026-07-03','2026-12-25','2027-01-01','2027-03-26','2027-06-18','2027-12-24','2028-04-14']);
const earlyCloses=new Set(['2026-11-27','2026-12-24','2027-11-26','2028-11-24']);
function reportStart(now,intraday){
 const local=new Date(now+BEIJING_OFFSET);
 const date=Date.UTC(local.getUTCFullYear(),local.getUTCMonth(),local.getUTCDate());
 if(intraday)return date-BEIJING_OFFSET+9*3600000;
 if(local.getUTCDay()!==1)return now-DAY;
 let friday=date-3*DAY;
 const iso=ms=>new Date(ms).toISOString().slice(0,10);
 if(closedFridays.has(iso(friday)))friday-=DAY;
 const hour=earlyCloses.has(iso(friday))?13:16;
 const nyHour=Number(new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',hour:'2-digit',hourCycle:'h23'}).format(friday+16*3600000));
 return friday+(hour+16-nyHour)*3600000;
}
async function digest(q,intraday=false){
 const now=Date.now();
 const since=reportStart(now,intraday);
 if(intraday&&now<since)return {time:beijing(now),start:beijing(since),beforeOpen:true,news:[],errors:[]};
 const symbols=intraday?[]:['SOXX','QQQ','SPY'];
 const jobs=[...symbols.map(s=>['closes',s,()=>lastClose(s,now)]),
 ...symbols.map(s=>['sessions',s,()=>latestSessionLine(s,now)]),
 ...mediaJobs(since,now),
 ...FEEDS.map(f=>['news',f[0],()=>feedNews(f,since,now)]),
 ...['us-stock-channel','global-channel'].map(channel=>['news','华尔街见闻 '+channel,()=>chineseNews(since,now,channel,now-since>DAY?30:12)])];
 const r={news:[],closes:[],sessions:[],errors:[]};await execute(jobs,r);
 const candidates=[...reviewedEvents,...r.news].filter(n=>{
  const published=Date.parse(n.time);
  return published>=since && published<=now && selectedPublisher(n) && allowedStory(n) && scoreEvent(n)>0;
 }).sort((a,b)=>Date.parse(a.time)-Date.parse(b.time));
 const groups=[],byKey=new Map();
 for(const n of candidates){
  if(intraday&&(Date.parse(n.time)<since||Date.parse(n.time)>now))continue;
  const key=eventKey(n);
  const other=(key&&byKey.get(key))||groups.find(g=>(!key||!eventKey(g.first))&&uniqueEvents([g.first,n]).length===1);
  if(other){
   if(key)byKey.set(key,other);
   if(focusEvent(n.title)==='huang-gtc'&&/参加GTC|现身/.test(n.title))other.first={...n};
   if(focusEvent(n.title)==='adp'&&/美国.*ADP.*预期.*前值/i.test(n.title))other.first={...n};
   if(!/\p{Script=Han}/u.test(other.first.title)&&/\p{Script=Han}/u.test(n.title))other.first={...n};
   if(key==='tesla-spacex-merger'&&/圣诞节前宣布合并/.test(n.title))other.first={...n};
   if(key.endsWith('-revenue-miss')&&/年化营收比内部目标低/.test(n.title))other.first={...n};
   if(n.source.startsWith('财联社')&&n.url!==other.first.url)other.first.supplement={url:n.url,title:n.title};
   other.priority=Math.max(other.priority,scoreEvent(n));
  }else{
   const group={first:{...n},priority:scoreEvent(n)};
   groups.push(group);if(key)byKey.set(key,group);
  }
 }
 const usedTopics=new Set();
 const selected=groups.sort((a,b)=>b.priority-a.priority||Date.parse(b.first.time)-Date.parse(a.first.time)).filter(g=>{
  const topic=iranTopic(g.first.title);
  if(!topic)return true;
  if(topic==='background'||usedTopics.has(topic))return false;
  usedTopics.add(topic);return true;
 });
 if(!intraday)selected.splice(30);
 const news=selected.map(g=>({...g.first,impact:impact(g.first.title)}));
 const topCount=Math.min(10,selected.filter(g=>g.priority>=65).length);
 const lines=symbols.flatMap(sym=>{
  const c=r.closes.find(row=>row.sym===sym);
  return [c?c.date+' 美股收盘　'+sym+'　'+c.v.toFixed(2)+' 美元，较前收 '+(c.pct>=0?'+':'')+c.pct.toFixed(2)+'%。':sym+'　上一交易日收盘暂缺。',
   r.sessions.find(line=>line.startsWith(sym))||sym+'　当前时段报价暂缺。'];
 });
 return {question:q,symbols,start:beijing(since),time:beijing(now),lines,news,topCount,errors:r.errors,daily:true};
}
async function statements(index){
 const p=PEOPLE[index];if(!p)throw Error('人物无效');const now=Date.now(),since=now-30*DAY;
 const query='"'+p[2]+'" (says OR said OR warns OR writes OR interview OR posts) when:30d';
 let items;try{items=await feedNews([p[0],searchFeed(query,true)],since,now)}catch{const cached=peopleSnapshot[index];return {name:p[0],profile:"https://x.com/"+p[1],cached:true,items:(cached?.items||[]).filter(n=>Date.parse(n.time)>=since)}}
 return {name:p[0],profile:'https://x.com/'+p[1],items:uniqueEvents(items.filter(n=>n.title.toLowerCase().includes(p[2].split(' ').at(-1).toLowerCase())&&/says|said|warns|writes|interview|posts|calls|tells|argues|predicts|believes|explains|reveals|speaks/i.test(n.title))).slice(0,40)};
}
