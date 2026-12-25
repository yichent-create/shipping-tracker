# 航运数据看板 shipping-tracker

自动抓取船公司与航运市场公开数据，生成一个纯静态网页，任何人用浏览器打开链接即可查看，不需要安装软件，也不依赖某一台电脑开机。

**正式访问地址：https://yichent-create.github.io/shipping-tracker/**

## 包含哪些数据

| 板块 | 来源 | 抓取频率 |
|---|---|---|
| 集装箱运价指数 SCFIS / CICFI / SEAFI / TWFI（页脚“更多数据”） | [上海航运交易所](https://www.sse.net.cn) | 约每 12 小时检查（官方每周发布） |
| 中国→各国海运 20GP / 40GP 月度基准价（中国各港统一、未分港口）、航程；空运每公斤价格（国家级，实测/推算分开标注） | [SINO Shipping Lane Tracker](https://www.sino-shipping.com/zh/lane-tracker/) 开放数据（CC BY 4.0，单一货代月度基准，非船公司报价） | 每天检查（官方每月发布） |
| Drewry 世界集装箱指数 WCI（综合 + 主要航线） | [Drewry](https://www.drewry.co.uk/supply-chain-advisors/world-container-index-assessed-by-drewry) | 约每 12 小时检查（官方每周四发布） |
| 港口挂靠船舶、航次、**靠泊码头**、预计/实际到离港时间（未来 7 天） | 船公司官方 DCSA 船期接口（需免费 API Key，可选） | 约每 12 小时 |
| 点到点航线船期（开航、抵达、航程、中转地） | 同上 | 约每 12 小时 |
| 目的港（各国常用基本港，UN/LOCODE） | 本站整理：`scraper/data/base_ports.json`（非 SINO 提供） | 随代码更新 |
| 空运目的地机场与三字代码（约 1,100 个国际大型机场） | [OurAirports](https://ourairports.com/data/)（公共领域） | 每月检查 |
| PVG 出发空运航司报价（条数、航司、时效；价格需该货代同意后公开） | [kplsha.com 运价表](http://www.kplsha.com/TicketInfo.aspx?QYG=PVG&MDG=&HKGS=)（第三方货代公开页面） | 约每 12 小时 |
| 商品编码 / 品名查税率（最惠国、暂定、协定、特惠、普通、出口） | 《中华人民共和国进出口税则（2026）》官方原件，离线转换为 `docs/data/hs/`（见下文） | 每年随新版税则更新 |
| 申报要素、监管条件 | 本站不显示，链接到[立刻查](https://www.likecha.com/tools/hscode.html)（不用登录，10 位编码直达 /tools/hscode/<10位>.html；其《法律声明》禁止未经书面同意转载，但官方免费提供查询框跳转，所以只做链接、不抓取），[云贸通](https://www.yunmaotong.net/IntelligentClassification)作备用（需登录）。2026-12-25 按 Tang 要求去掉了海关总署“通关参数”的两个链接。海关该页面数据加密加载，本站从不抓取 | — |
| 本公司海运报价（起运港→目的港、箱型、价格、船公司、有效期） | 仓库内报价表 `scraper/data/quotes/company.csv`（人工录入，见下文） | 改表后自动更新；过期/超 7 天标记每次运行刷新 |
| 通关、箱货跟踪 | 只提供链接：[单一窗口通关全流程查询](https://swapp.singlewindow.cn/qspserver/sw/qsp/query/view/export?ngBasePath=https://swapp.singlewindow.cn:443/qspserver/)（滑块验证）、[四港物流宝](https://tracking.4portun.com/)（robots 禁止自动查询） | — |
| 全球集装箱码头目录（约 1,200 个码头，含运营商、坐标、官网） | [SMDG 码头代码表](https://github.com/smdg-org/Terminal-Code-List) | 每天 |

网页上每个板块都显示**来源链接、数据期、数据更新时间**。某个来源抓取失败时，保留上一次成功的数据并标红"过期"，不会填入任何假数据。指数走势图从上线后逐周累积。

## 本公司报价表怎么填

文件：`scraper/data/quotes/company.csv`，在 GitHub 网页上点文件 → 铅笔图标编辑 → Commit 即可，几分钟后网站自动更新。也可以用 Excel 编辑后“另存为 CSV UTF-8”再上传。

只录**本公司自己的报价**。不要从运去哪等第三方平台抄录：运去哪用户协议规定平台内容和数据归其所有，未经书面许可不得复制、传播。仓库是公开的，表里的内容任何人都能看到。

第一行表头必须是：

```
起运港,目的港,箱型,价格,币种,船公司,有效期起,有效期止,录入日期,录入人,编号,已删除
```

| 列 | 要求 | 例子 |
|---|---|---|
| 起运港 / 目的港 | 5 位 UN/LOCODE | CNSHA、DEHAM |
| 箱型 | 20GP/40GP/40HQ/45HQ/20RF/40RF/40NOR/20OT/40OT/20FR/40FR/20TK | 40HQ |
| 价格 | 大于 0 的数字，可带千分位逗号（整格加英文引号） | 1850 |
| 币种 | 3 位字母 | USD |
| 船公司 | 可空 | |
| 有效期起 / 有效期止 / 录入日期 | YYYY-MM-DD | 2026-12-24 |
| 录入人 | 只填缩写，不超过 10 个字符，不要填全名或手机号 | ZS |
| 编号 | 网页录入自动生成；手工录入可空（网页用行号代替） | W7K2M9PQX |
| 已删除 | 空 = 显示；填“是” = 不显示（软删除，改回空即可恢复） | 是 |

船公司、录入人不能以 = + - @ 开头（防止用 Excel 打开时被当成公式）。

格式错的行不会显示，网页上会列出“第几行、什么原因”。有效期止早于今天的行显示为灰色“已过期”；录入日期超过 7 天的显示黄色“录入超过 7 天”。

## 网页录入报价（Cloudflare Worker）

网页上“＋ 录入报价”表单把报价发给一个 Cloudflare Worker（代码在 `worker/`）。Worker 校验后，在 `company.csv` 末尾追加一行。这次提交会触发抓取任务（`scrape.yml` 的 push 事件，路径是 `scraper/**`），几分钟后网页就会显示。

- 按 Tang 的决定（2026-12-24）不设口令：任何访客都能录入，网页上标注“未经验证”。
- 网页只能新增报价，不能删除或修改。删除请在 GitHub 上编辑 `company.csv`，把那一行的“已删除”填“是”。
- 防滥用措施：
  - 每个 IP 每小时最多 20 条，全站每天最多 100 条；
  - 请求体最大 2KB；
  - 表单里有蜜罐字段；
  - 字段按白名单校验；
  - 只允许本站来源（CORS）。
- 每条报价都是一次单独的 git 提交，被乱改的话可以随时恢复。提交信息里不记录 IP。

### 一次性设置（Tang 操作，约 15 分钟）

1. 注册 Cloudflare：打开 https://dash.cloudflare.com/sign-up ，用邮箱注册免费账号。
2. 创建 KV 存储（用来计数限流）：左侧菜单 **存储和数据库 → KV**（Storage & Databases → KV）→ **创建**，名称填 `quotes-limit`。创建后复制它的 **ID**，发给 Claude，填进 `worker/wrangler.toml`。ID 不是机密。
3. 复制账户 ID：Cloudflare 首页右侧有 **账户 ID**（Account ID）。
4. 创建 Cloudflare 部署令牌：右上角头像 → **我的个人资料 → API 令牌 → 创建令牌 → 创建自定义令牌**。
   - 权限选：帐户 → **Workers 脚本 → 编辑**（Account → Workers Scripts → Edit），只选这一项。
   - 有效期选 1 年。
   - 创建后复制令牌。
5. 把这两个值存进 GitHub：仓库 **Settings → Secrets and variables → Actions → New repository secret**，添加：
   - `CLOUDFLARE_API_TOKEN` = 第 4 步的令牌
   - `CLOUDFLARE_ACCOUNT_ID` = 第 3 步的账户 ID
6. 创建 GitHub 写入令牌：GitHub 右上角头像 → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**。
   - Expiration：90 天
   - Repository access：Only select repositories → 只选 `shipping-tracker`
   - Permissions → Repository permissions：只选 **Contents: Read and write**，其他都不选
   - 生成后复制令牌。
7. Claude 合并 KV ID 后，部署会自动完成。然后在 Cloudflare 左侧 **Workers 和 Pages → shipping-quotes → 设置 → 变量和机密**，添加：
   - 类型选 **机密**（Secret）
   - 名称 `GITHUB_TOKEN`
   - 值 = 第 6 步的令牌
8. `*.workers.dev` 在国内被屏蔽（boce 90/90 不可达），所以要在 Worker 的 Domains 页绑定自有域名。本站用的是 `https://quotes.shipping-tracker.com`（域名 shipping-tracker.com 在 Cloudflare Registrar 购买），网页里的 `QUOTE_API` 填这个地址。

令牌只由 Tang 自己填写，Claude 不经手，也不写进仓库或日志。

注意：网页录入的提交在 GitHub 上会显示成 Tang 本人账号提交的，因为用的是他的令牌，但实际是访客通过网页录入的。

### 续期提醒

- GitHub 写入令牌 90 天后过期。过期后网页会提示“写入报价表失败 401”。重新做第 6、7 步即可。
- Cloudflare 部署令牌 1 年后过期。过期后只影响修改 Worker 代码后的自动部署，不影响录入。重新做第 4、5 步即可。
- 域名 shipping-tracker.com 在 2027-12-24 到期（每年 $11.17）。Cloudflare Registrar 已开启自动续费，扣款用账户里的付款方式；如果付款方式失效，域名到期后录入表单就打不开了。WHOIS 注册人信息由 Cloudflare 默认隐去。

### 应急：发现乱填或刷单时

上线后前 1～2 周，每隔几天看一下 `scraper/data/quotes/company.csv`，检查有没有乱填的报价。发现滥用时，下面任选一步都能立刻让网页表单失效（已有报价不受影响）：

1. **停用 Worker**：Cloudflare → Workers & Pages → shipping-quotes → Settings → 最下方 Danger zone，停用或删除这个 Worker；或者在 Domains 页把 `quotes.shipping-tracker.com` 移除。
2. **撤销 GitHub 令牌**：GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens，找到 `shipping-quotes-worker`，点 Revoke。之后提交都会报“写入报价表失败 401”。

乱填的行用“已删除”列标成“是”（软删除），不要直接删掉，方便事后查看。

## 税率数据（税率查询）

- 原件：国务院关税税则委员会公告 2025 年第 12 号《中华人民共和国进出口税则（2026）》，2025-12-31 发布，2026-01-01 起实施。
  - 公告页：https://gss.mof.gov.cn/gzdt/zhengcefabu/202512/t20251231_3981044.htm（页面上的来源链接指向这里）
  - 原件 PDF（约 70MB，点击会直接下载）：https://gss.mof.gov.cn/gzdt/zhengcefabu/202512/P020251231607833453633.pdf
  - 文件大小 70,026,277 字节，共 1492 页
  - SHA-256：`76af4db0b3af966ef4f95f4ffc6b4b2e34f1a95ef47f68e7299670a18b337d57`
- 转换：`python scraper/tools/tariff_convert.py <原件.pdf> docs/data/hs`（需要 `pip install pdfplumber`，大约 6 分钟）。
  - 输出 `index.json`（编码 + 名称，用于品名搜索）和 `ch/<章号>.json`（每章的完整税率）。
  - 每个文件都带 `meta`，记录公告号、版本日期、SHA-256 和条目数。
- 原件的进口税目共 8972 个（序号 1–8972 连续），出口税率表共 102 行，转换结果的条目数与原件一致。
- 税率按原件原样保留：
  - “∆” 后面的数字拆为暂定税率；
  - 圈码脚注换成脚注原文，例如从量税、关税配额税率；
  - “ex” 开头的部分商品暂定税率单独列出。
- 税则里没有申报要素和监管条件，本站不显示，只给云贸通链接。海关总署“通关参数”页（https://online.customs.gov.cn/ociswebserver/pages/cus/#/tgcs/index）接口返回加密数据，不抓取；2026-12-25 起页面上也不再放它的链接。
- 通关查询：报关单号（18 位数字）链接到海关总署“[通关流转状态](https://online.customs.gov.cn/ociswebserver/pages/tglzzt/index.html)”（报关单号 + 图片验证码，不用登录），提单号仍用单一窗口。验证码由查询的人自己输入。
- 每年新版税则发布后，重新下载原件并运行转换，同时更新这里记录的公告号和 SHA-256。

## 运行方式

- `.github/workflows/scrape.yml`：GitHub Actions 每 4 小时尝试运行一次 `scraper/run.py`（各来源约每 12 小时更新，间隔见 `run.py` 的 `INTERVAL`），把结果写入 `docs/data/`，**数据有变化才提交**。
- `docs/`：网页本体（`index.html` + `app.js` + `style.css`），由 GitHub Pages 发布。图表库 ECharts 精简版（仅折线图和柱状图，约 190KB gzip）放在 `docs/vendor/`，用 `tools/echarts/build.sh` 重新生成，**页面没有任何外部 CDN、字体或 Google 资源**，国内打开不会卡在外部资源上。
- 每个数据源单独处理异常，一个失败不影响其他；请求有超时（40 秒）和重试（3 次）。

本地运行：

```bash
pip install -r scraper/requirements.txt
python -m pytest -q tests          # 解析器测试（使用 tests/fixtures 中保存的页面样本，不联网）
python scraper/run.py --force      # 抓取全部数据
python scraper/run.py sse:ccfi     # 只抓某一项
python -m http.server -d docs 8000 # 浏览 http://localhost:8000
```

## 开通船期与靠泊码头数据

1. 在 [developer.maersk.com](https://developer.maersk.com) 免费注册，创建应用并订阅 *Commercial Schedules (DCSA)* / *Point-to-Point Schedules*，得到 Consumer Key。
2. 在本仓库 **Settings → Secrets and variables → Actions → New repository secret** 中新增 `MAERSK_CONSUMER_KEY`，值填入 Key。
3. 在 **Actions → 抓取航运数据 → Run workflow** 手动运行一次（勾选 force）。

API Key **只存放在 GitHub Secrets**，不会出现在代码、日志或网页里。其他支持 DCSA 标准的船公司（赫伯罗特、MSC 等）可在 `scraper/config.yaml` 的 `carriers` 中按同样格式添加。要查询的港口、航线也在 `config.yaml` 中修改。

## 备用定时触发（cron-job.org）——已停用

> Tang 已将更新频率改为约 12 小时一次，GitHub 原生定时足够，**本方案已停用，无需配置**。以下内容仅作存档。

GitHub 自带的定时任务（`schedule`）在新仓库上可能延迟数小时甚至不触发，因此另设一路外部触发：cron-job.org 每小时第 17 分钟调用 `workflow_dispatch`。

1. **生成细粒度令牌**（由仓库所有者本人操作）：GitHub → Settings → Developer settings → Fine-grained tokens → Generate new token。
   - Expiration：90 天
   - Repository access：Only select repositories → 只选 `shipping-tracker`
   - Repository permissions：只开 **Actions: Read and write**（Metadata 只读为自动附带）
   - 不要使用经典令牌（classic PAT）。
2. **cron-job.org 任务**：
   - `POST https://api.github.com/repos/yichent-create/shipping-tracker/actions/workflows/scrape.yml/dispatches`
   - 请求头：`Authorization: Bearer <令牌>`、`Accept: application/vnd.github+json`、`X-GitHub-Api-Version: 2022-11-28`
   - 请求体：`{"ref":"main"}`；成功返回 `204`
   - 打开失败邮件通知。
3. **续期**：到期前 GitHub 会发邮件提醒；过期后 cron-job.org 会收到 `401` 并发失败邮件。在同一令牌页面点 Regenerate，把新令牌替换到 cron-job.org 的 `Authorization` 头即可。
4. **风险**：令牌保存在第三方。泄露后只能触发、取消、重跑本仓库的 Actions，不能改代码，也读不到 Secrets。发现异常时在 GitHub 上撤销令牌。令牌不得写入仓库、日志或聊天记录。
5. **与原生定时同时运行没有副作用**：
   - 两路触发共用 `scrape-main` 并发组（`cancel-in-progress: false`），按顺序依次执行。
   - 各数据源的抓取间隔记录在 `.state` 缓存中，后一次运行会跳过未到间隔的来源。
   - 数据没有变化时不提交。
   - 手动触发时 `force` 默认为 false。
   - 原生定时稳定运行后，可以停用 cron-job.org 任务。

## 国内访问

- 正式地址：GitHub Pages https://yichent-create.github.io/shipping-tracker/ 。2026-12-21 用 boce 测试国内 92 个节点，86 个能打开（约 93%），平均 1.4 秒；个别电信节点打不开，联通和东北偏慢。
- 备用镜像（可选，暂未开通）：
  - **Cloudflare Pages**：在 Cloudflare 免费账号中连接本仓库，构建目录填 `docs`，即可得到 `*.pages.dev` 镜像。注意 `pages.dev` 默认域名在国内同样时通时断，绑定自有域名后效果更好。Cloudflare 免费套餐在国内没有节点，对改善国内访问帮助有限，不推荐。
  - **阿里云 OSS（香港区域）+ 自有域名（推荐，可选，暂未开通）**：免备案。每次抓取后 `scraper/deploy_oss.py` 自动把 `docs/` 中有变化的文件同步过去。需要在 Secrets 中配置 `ALIYUN_OSS_AK_ID`、`ALIYUN_OSS_AK_SECRET`（仅对该存储空间有权限的 RAM 子账号）、`ALIYUN_OSS_BUCKET`、`ALIYUN_OSS_ENDPOINT`（如 `https://oss-cn-hongkong.aliyuncs.com`）。注意 OSS 默认域名会强制下载 HTML，必须绑定自有域名访问。**同步会删除存储空间里不在 `docs/` 中的文件，这个存储空间只能放镜像，OSS 访问日志也不要投递到这里。**内地区域 OSS + CDN 效果更好，但需要 ICP 备案。
- 旧方案 Gitee Pages 已于 2024 年停止服务，不再可用。

## 目录结构

```
scraper/            抓取程序
  run.py            主程序（各数据源独立执行、记录状态）
  config.yaml       指数、船公司、港口、航线配置
  sources/          各数据源解析器（sse / drewry / sino / dcsa / terminals；news 已停用）
tests/              解析器测试与页面样本
docs/               网页（GitHub Pages 发布目录）
  data/             抓取结果 JSON（由 Actions 自动更新）
```

## 使用说明

数据来自各机构公开页面，仅供参考，以官方发布为准。抓取频率已刻意控制（各来源约每 12 小时最多请求一次），请勿调高。
