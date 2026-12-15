# football-game

**胜平负 V6** 是一个本地足球概率研究工具。它能读取赛前 CSV、记录主胜／平局／客胜概率、用完场赛果结算模拟票，并复现历史回测和资金压力测试。程序不下单，不接触钱包。

[使用手册（在线阅读）](使用手册.md) · [使用手册（PDF）](V6_使用手册.pdf) · [原始回测说明](说明与回测.md) · [压力测试说明](先读我.md)

## 选一个入口

| 你想做什么 | 怎么开始 |
| --- | --- |
| 看历史资金曲线 | 在 GitHub 选择 **Code → Download ZIP**。解压后用浏览器打开 `V6_倍投压力测试.html`，不用安装 Python。 |
| 先试跑两场比赛 | 按下方命令运行，打开 `示例锁单.json` 查看概率。 |
| 录入自己的数据 | 复制 [示例盘面.csv](示例盘面.csv)，或用 [中文导入示例.csv](中文导入示例.csv) 配合导入器。 |
| 核对历史结果 | 查看 [72 组压力测试汇总](结果/汇总.csv) 和 [原模型指标](metrics.json)。 |

## 在 Windows 上跑通示例

安装 Python 3.12 后，在含 `select_tickets.py` 的目录打开 PowerShell，依次运行以下命令。

```powershell
py -3.12 -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt
& $py -m unittest -v
& $py select_tickets.py 示例盘面.csv --as-of "2027-01-01 19:00" --out 示例锁单.json
& $py settle_tickets.py 示例锁单.json 示例赛果.csv
```

**如何确认成功**　15 项测试应全部通过。示例的 `screened` 是 2，第一场 DEMO1 的主胜概率约 43.44%。两场都没达到筛选条件，因此 `paper` 里没有票，`roi` 显示 `null`。再次演示请换一个新的输出文件名。重开 PowerShell 后记得重新设置 `$py`。

## 两种分析方式

- **赔率校准**　上面的演示用此方式。只需现有盘面和随包参数。
- **球队状态结合赔率**　先运行 `& $py 下载数据.py`。分析命令加上 `--history historical_odds_data.csv` 后，会读取球队历史。固定档案截至 2026-09-27，未知球队使用备用模型。日常记录使用真实时间，去掉示例中的 `--as-of` 和时间值。

## 怎样理解回测

严格筛选在两段共 7,644 场历史测试中没有产生合格的模拟票。资金压力测试使用强制出票对照，帮助观察连续未中、峰值回撤和资金不足。查看自定义金额请读新生成的 CSV，默认 HTML 固定使用 3,100 元。

```powershell
& $py risk.py --capital 3100 --out 复核
```

历史归档缺少完整的共同可售时点。赔率、可售资格和实际成交金额可能不同。详细假设和复现步骤见使用手册。

## 文件与数据

| 文件 | 用途 |
| --- | --- |
| `model.py`、`frozen_model.json` | V6 概率、筛选、结算及冻结参数 |
| `select_tickets.py`、`settle_tickets.py` | 分开保存赛前记录并进行赛后复核 |
| `import_jingcai.py` | 转换中文表头 |
| `下载数据.py`、`backtest.py` | 下载固定历史档案、校验 SHA-256 并复跑 |
| `build_risk.py`、`history_v6.csv` | 重建或读取已结算的历史模拟票 |
| `risk.py`、`report_risk.py` | 计算压力测试并生成默认报告 |

个人输入与输出可放在 `我的记录/`，该目录已配置为 Git 忽略项。仓库不含原始历史赔率大表。参考项目为 [QJHWC/football-prediction](https://github.com/QJHWC/football-prediction)，赔率档案来自 [qqyg000/lottery-football 固定版本](https://github.com/qqyg000/lottery-football/blob/0ed423b68eb6bc2fc9015e0f07cabccc033f8dc3/DATA_SOURCES.md)。本仓库保留 V6 模型、示例及压力测试，不含 V7 实验分支。
