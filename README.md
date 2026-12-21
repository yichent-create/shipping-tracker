# 航运数据看板 shipping-tracker

自动抓取船公司与航运市场公开数据，生成一个纯静态网页，任何人用浏览器打开链接即可查看，不需要安装软件，也不依赖某一台电脑开机。

**正式访问地址：https://yichent-create.github.io/shipping-tracker/**

## 包含哪些数据

| 板块 | 来源 | 抓取频率 |
|---|---|---|
| 集装箱运价指数 CCFI / SCFI / SCFIS / CICFI / SEAFI / TWFI | [上海航运交易所](https://www.sse.net.cn) | 每 3 小时检查（官方每周发布） |
| 散货与油运 CBFI / CDFI / CTFI / FDI | 上海航运交易所 | 每 3 小时检查 |
| 班轮准班率 GCSPI | 上海航运交易所 | 每 3 小时检查（官方每月发布） |
| Drewry 世界集装箱指数 WCI（综合 + 主要航线） | [Drewry](https://www.drewry.co.uk/supply-chain-advisors/world-container-index-assessed-by-drewry) | 每 3 小时检查（官方每周四发布） |
| 港口挂靠船舶、航次、**靠泊码头**、预计/实际到离港时间（未来 7 天） | 船公司官方 DCSA 船期接口（需免费 API Key） | 每 3 小时 |
| 点到点航线船期（开航、抵达、航程、中转） | 同上 | 每 3 小时 |
| 全球集装箱码头目录（约 1,200 个码头，含运营商、坐标、官网） | [SMDG 码头代码表](https://github.com/smdg-org/Terminal-Code-List) | 每天 |
| 行业动态（集运、船公司、港口、散货油气） | [国际船舶网](https://www.eworldship.com/shipping) 航运频道（国内可直接打开） | 每小时 |

网页上每个板块都显示**来源链接、数据期、数据更新时间**。某个来源抓取失败时，保留上一次成功的数据并标红"过期"，不会填入任何假数据。指数走势图从上线后逐周累积。

## 运行方式

- `.github/workflows/scrape.yml`：GitHub Actions 每小时运行一次 `scraper/run.py`，把结果写入 `docs/data/`，**数据有变化才提交**。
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

API Key **只存放在 GitHub Secrets**，不会出现在代码、日志或网页里。其他支持 DCSA 标准的船公司（赫伯罗特、MSC 等）可在 `scraper/config.yaml` 的 `carriers` 中按同样格式添加。要查询的港口、航线、新闻来源也在 `config.yaml` 中修改。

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
  config.yaml       指数、船公司、港口、航线、新闻来源配置
  sources/          各数据源解析器（sse / drewry / dcsa / terminals / news）
tests/              解析器测试与页面样本
docs/               网页（GitHub Pages 发布目录）
  data/             抓取结果 JSON（由 Actions 自动更新）
```

## 使用说明

数据来自各机构公开页面，仅供参考，以官方发布为准。抓取频率已刻意控制（周更指数每 3 小时最多请求一次），请勿调高。
