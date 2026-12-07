# Sidera Agent

美股日报的选题、来源、去重、评级、部署与投递见 [交接手册](handoff.md)。线上服务位于 [sites/market-desk](sites/market-desk/)。

## 本地投研助手

双击 `启动投研助手.command` 打开工作台。入口为 <http://127.0.0.1:8764>。在这台 Mac 上，模型、运行程序和 Python 环境已就绪。程序只监听本机地址，自选股、研究假设、模板与研究记录保存到项目的 `.local/research.sqlite`。再次打开能接着追问。关闭启动终端会停止由它启动的服务。

### 在工作台做研究

- 输入「比较英伟达和 AMD 最近一个月的表现」，可查看各自的最新常规时段报价、近 21 个完整交易日的复权收益和具名新闻。可继续追问「它们最近一周呢？」。近一周、一月、一季和半年按 5、21、63、126 个交易日近似，表中给出实际日期。
- 点击「生成今日简报」，读取美股股指期货、原油期货、已保存的自选股和当天的新闻订阅。每份报告有北京时间、来源链接和采集缺口。新闻摘要依赖公开标题和订阅摘要，涉及数字、指控与政策时可点开原文复核。
- 保存自选股、待验证假设或自己的研究模板，点选任一条即可用新资料重新研究。假设属于用户观点，市场报价和新闻证据分开列示。
- 点击「回测 SPY 均线策略」可对美股或 ETF 运行固定的 20 日简单均线策略。使用近一年日线复权收盘价，前 20 个交易日预热。在上一日收盘价高于均线时于下一交易日收盘持有，否则持有现金。初始回测资金为 1，现金收益率为零，未计入手续费、滑点和税费。输出同区间买入持有收益与策略最大回撤。

### 本地运行与数据来源

本地 Qwen3-4B-Instruct-2507 先把问题转换成受约束的工具选择，Python 查询对应行情、新闻或历史日线，再由同一模型根据有编号的材料撰写中文结论。日报直接执行固定采集流程。本地模型没有命令执行和账户交易工具。在本地工作台提问时，问题、模板和笔记由本机模型处理。每日自动任务会把草稿与证据交给现有 Codex 对话核对并投递。访问 Yahoo Finance 时会传送所查询的标的代码。行情可能延迟，股票报价与期货合约报价各有独立时间戳。联网采集失败会列出缺口。历史记录可以离线查看。

按照 Alva 公开描述中的个股研究、投资假设、可复用 Playbook 与策略回测自行实现本地工作流。官方公开的 Skill 及 TypeScript CLI 使用 Alva Cloud，本项目独立运行。详细范围见 [Alva 官方开发说明](https://alva.ai/developers) 和 [官方 GitHub 仓库](https://github.com/alva-ai/skills)。

模型使用 [Qwen3 GGUF 量化版本](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF) 和 [llama.cpp b8400](https://github.com/ggml-org/llama.cpp/releases/tag/b8400)，权重约 2.50 GB。两者均在项目的 `.local/` 内，许可证随下载保存。迁移到另一台 Apple 芯片 Mac 时，安装 Python 3.12 后在项目内执行 `./setup-local.sh`，安装脚本校验模型与运行程序的 SHA-256。复制 `.local/research.sqlite` 可带走研究记录。

```sh
.venv/bin/python app.py serve --open
.venv/bin/python app.py ask "比较 SPY 和 QQQ 最近一周的表现"
.venv/bin/python app.py daily
```

后两条命令把研究记录保存至本地数据库，并把包含原始证据的 JSON 写到标准输出。

## 每日投递

日报由当前 Codex 对话的每日自动任务投递。采集器读取美联储、美国证监会、欧洲央行和三家财经媒体的 RSS。本地模型先生成草稿并保存，Codex 筛选事件、核对原文，并用中文说明市场影响。任务随电脑的洛杉矶时区每天 03:30 启动，折合北京时间冬季 19:30、夏季 18:30；实际启动可能有数分钟偏移。电脑须在运行时保持唤醒、联网并打开桌面应用。

### 单独运行新闻采集器

在项目目录执行 `.venv/bin/python collect.py`。输出为 JSON，包含北京时间截点、各来源的响应情况和当天候选。日期按北京时间换日。RSS 的更新时间有时比原文首次发布时间晚，撰写日报时须打开原文核实。某一订阅失效时其余来源继续工作；全部没有当天候选时退出码为 1，日报任务会转为联网核查。

迁移到新电脑时，使用 Python 3.12 执行以下命令，随后在 Codex 中更新自动任务的项目路径和运行时间。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python collect.py
```

### RSS 复用与维护

RSS 抓取和解析直接使用 [TrendRadar 6.12.0 的 parser.py](https://github.com/sansan0/TrendRadar/blob/02a448c20f7bb029b68781bbc66396110a6ec9b9/trendradar/crawler/rss/parser.py)。原文件和 GPL-3.0 许可证保存在 `vendor/trendradar/`。本项目新增的 `collect.py` 管理订阅地址、北京时间窗口、重复链接和来源状态。安装版本记录在 `requirements.txt`。

现有 Codex 承担定时与摘要，用量计入现有账户。RSS 采集无需新闻 API 密钥或单独托管。常见维护是更换出现持续错误或长期停更的订阅、更新 Python 依赖，以及在电脑时区或项目位置变动后调整任务。升级上游模块时，应验证跨北京时间零点的过滤和来源时间戳。

初版日报评估过的另一候选 [daily_stock_analysis](https://github.com/ZhuLinsen/daily_stock_analysis) 支持美股、大盘复盘和推送，部署涉及个股分析、行情源和模型配置。本项目复用了 TrendRadar 的采集模块。
