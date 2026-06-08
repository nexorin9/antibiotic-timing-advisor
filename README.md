# 围手术期抗生素给药时机顾问

## 项目概述

**Antibiotic-Timing-Advisor** 是一款针对围手术期抗生素给药时机的临床决策支持（CDS）工具。它将HIS手术排班数据与药房发药记录进行关联，自动检测切皮前抗生素给药时机偏差（<30分钟=过早，>60分钟=过晚），并生成措辞得体的提醒卡片供主刀医生参考。

## 核心功能

- **数据关联**：将HIS手术排班与药房发药记录以患者ID+时间窗口匹配
- **偏差检测**：基于30-60分钟合规窗口的规则引擎，自动识别过早/过晚/未给药
- **智能提醒**：支持LLM生成措辞得体的提醒卡片（模板降级备选）
- **可视化报告**：Rich CLI彩色报告 + HTML可视化看板

## 技术栈

- Python 3.11+
- Click（CLI框架）
- Rich（终端彩色输出）
- SQLAlchemy + SQLite（数据存储）
- OpenAI/Anthropic API（LLM提醒生成，可选）

## 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
```

### 生成模拟数据

```bash
python scripts/generate_mock_data.py
```

### 运行全流程

```bash
python -m antibiotic_advisor.cli run \
    --his-path data/mock_his_surgeries.csv \
    --pharmacy-path data/mock_pharmacy_records.csv
```

### 查看报告

```bash
# Rich CLI 彩色报告
python -m antibiotic_advisor.cli report

# HTML 可视化看板
# 打开 output/dashboard.html
```

### 示例输出（Rich CLI 彩色报告）

```
╔══════════════════════════════════════════════════════════════════════════════╗
║ 围手术期抗生素给药时机统计报告                       ║
╠══════════════════════════════════════════════════════════════════════════════╣
║ 总手术数: 100  │ 合规: 70  │  偏差: 30  │  合规率: 70.0%║
╚══════════════════════════════════════════════════════════════════════════════╝

📊 科室合规率排行榜
┏━━━━━━━━━━━━┳━━━━━━━┳━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━┓
┃ 科室 ┃ 手术数 ┃ 合规数 ┃ 合规率   ┃ 趋势 ┃
┡━━━━━━━━━━━━╇━━━━━━━╇━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━┩
│ 骨科        ┃ 30 │     26 │   86.7%  │ 📈       │
│ 心外科      ┃     25 │     19 │   76.0%  │ 📉 │
│ 普外科      ┃     28 │     17 │   60.7%  │ 📉       │
│ 泌尿外科    ┃     17 │ 8 │   47.1%  │ 📉       │
┗━━━━━━━━━━━━┻━━━━━━━┻━━━━━━━┻━━━━━━━━━━┻━━━━━━━━━━┛

⚠️ 严重偏差明细（显示前10条）
┏━━━━━━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━━━━━━┓
┃ 手术ID        ┃ 科室      ┃ 偏差类型  ┃ 时间差(分钟)┃ 主刀医生   ┃
┡━━━━━━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━━━━━━┩
│ SURG-2024-001 │ 泌尿外科  │ 未给药    │     -      │ 张主任     │
│ SURG-2024-015 │ 普外科    │ 过晚      │     +95 │ 李主任     │
│ SURG-2024-022 │ 心外科    │ 过早      │     -15    │ 王主任    │
┗━━━━━━━━━━━━━━━┻━━━━━━━━━━┻━━━━━━━━━━┻━━━━━━━━━━━━┻━━━━━━━━━━━━┛

📈 合规率趋势
  100% ┤━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   80% ┤                  ████████
   70% ┤          ████████▫███████
   60% ┤  ████████████████
    0% ┼─────────────────────────────▶
       06-01   06-05   06-10   06-15
```

## 项目结构

```
antibiotic-timing-advisor/
├── data/                    # 数据目录
│   ├── mock_his_surgeries.csv
│   └── mock_pharmacy_records.csv
├── templates/                # HTML模板
├── src/
│   ├── adapters/            # 数据适配器（HIS、药房）
│   ├── reports/             # 报告生成器（Rich、HTML）
│   ├── models.py            # 数据模型
│   ├── correlation_engine.py # 数据关联引擎
│   ├── deviation_detector.py  # 偏差检测规则
│   ├── llm_notifier.py      # LLM提醒生成
│   └── pipeline.py          # 全流程管道
├── scripts/                 # 独立脚本
├── cli.py                   # CLI入口
└── requirements.txt
```

## 架构图

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           数据流程架构 │
└─────────────────────────────────────────────────────────────────────────────┘

  ┌──────────────┐     ┌──────────────┐     ┌──────────────┐     ┌──────────────┐
  │   HIS 系统   │     │   药房系统   │     │   关联引擎   │     │  偏差检测器  │
  │ │     │              │     │              │     │              │
  │ 手术排班数据 │────▶│  发药记录    │     │ 患者+时间    │────▶│ 30-60min │
  │ (CSV/Excel) │     │ (CSV/Excel)  │     │ 窗口匹配     │     │ 合规窗口     │
  └──────────────┘     └──────────────┘     └──────────────┘     └──────────────┘
         │                    │                   │                      │
         │                    │                   │                      │
         ▼                    ▼                   ▼                      ▼
  ┌──────────────┐     ┌──────────────┐     ┌──────────────┐     ┌──────────────┐
  │   数据适配器  │     │   数据适配器  │     │   关联记录    │     │  偏差记录      │
  │              │     │              │     │              │     │              │
  │  字段解析    │     │ 抗生素过滤  │     │  匹配结果 │     │  过早/过晚 │
  │  数据验证    │     │  数据验证    │     │  存储数据库 │     │  未给药       │
  └──────────────┘     └──────────────┘     └──────────────┘     └──────────────┘
                                                               │
                                                               ▼
                                                      ┌──────────────┐
                                                      │  LLM 提醒    │
                                                      │  生成模块 │
                                                      │              │
                                                      │ 措辞得体卡片 │
                                                      │ (模板降级)   │
                                                      └──────────────┘
                                                               │
                                                               ▼
                                              ┌──────────────────────────────┐
                                              │         报告输出 │
                                              │                              │
                                              │ ┌─────────┐ ┌─────────┐   │
                                              │  │ Rich CLI │  │ HTML    │   │
                                              │  │ 彩色报告 │  │ 可视化  │   │
                                              │  └─────────┘  └─────────┘   │
                                              └──────────────────────────────┘
```

### 模块说明

| 模块 | 文件 | 功能 |
|------|------|------|
| HIS适配器 | `src/adapters/his_adapter.py` |解析HIS手术排班CSV，提取手术信息 |
| 药房适配器 | `src/adapters/pharmacy_adapter.py` | 过滤预防性抗生素，解析发药记录 |
| 关联引擎 | `src/correlation_engine.py` | 患者ID+2小时窗口匹配手术与发药记录 |
| 偏差检测器 | `src/deviation_detector.py` | 基于30-60min窗口判断合规/过早/过晚/未给药 |
| LLM提醒 | `src/llm_notifier.py` | 生成措辞得体的提醒卡片（支持API/模板降级） |
| Rich报告 | `src/reports/rich_reporter.py` | CLI彩色输出：统计、科室排名、严重偏差明细 |
| HTML看板 | `src/reports/html_reporter.py` | 浏览器可视化：热图、折线图、明细表格 |
| 全流程管道 | `src/pipeline.py` | 一键运行全部流程，支持增量 |

## 偏差检测规则

| 偏差类型 | 定义 | 严重程度 |
|---------|------|---------|
| 合规 | 切皮前30-60分钟给药 | - |
| 过早 | 切皮前<30分钟给药 | 轻微 |
| 过晚 | 切皮前>60分钟给药 或 切皮后给药 | 严重（>30min）/ 轻微（≤30min） |
| 未给药 | 手术无对应抗生素记录 | 严重 |

## 配置说明

配置文件：`config.yaml`

```yaml
data_sources:
  his_path: data/mock_his_surgeries.csv      # HIS手术排班数据路径
  pharmacy_path: data/mock_pharmacy_records.csv  # 药房发药数据路径

database:
  path: antibiotic_timing_advisor.db         # SQLite数据库文件路径

llm:
  api_key: ${OPENAI_API_KEY}                # OpenAI API密钥（可使用环境变量）
  model: gpt-4o-mini                          # LLM模型名称

thresholds:
  early_minutes: 30                           # 切皮前合规给药最早时间（分钟）
  late_minutes: 60 # 切皮前合规给药最晚时间（分钟）

notification:
  channel: console # 提醒发送渠道：console/file/dingtalk
  dingtalk_webhook: "" # 钉钉Webhook地址（使用钉钉渠道时必填）

analytics:
  compliance_threshold: 0.8 # 科室合规率预警阈值（80%）
  poor_dept_alert: true                      # 是否对低合规率科室发出预警

logging:
  level: INFO # 日志级别：DEBUG/INFO/WARNING/ERROR
  file: logs/antibiotic_advisor.log          # 日志文件路径
  max_bytes: 10485760                         # 单个日志文件最大字节数（10MB）
  backup_count: 5 # 保留的日志文件数量
```

### 配置优先级

1. **环境变量**（最高优先级）：`OPENAI_API_KEY`、`ANTHROPIC_API_KEY`、`DATA_DIR` 等
2. **命令行参数**：`--his-path`、`--db-path` 等
3. **`config.yaml`**：用户配置文件
4. **默认值**（最低优先级）：代码中定义的默认值

### 环境变量

| 变量名 | 说明 |
|--------|------|
| `OPENAI_API_KEY` | OpenAI API密钥（设置后启用LLM提醒） |
| `ANTHROPIC_API_KEY` | Anthropic API密钥（设置后启用LLM提醒） |
| `DATA_DIR` | 数据目录路径 |
| `DB_PATH` | 数据库文件路径 |
| `DINGTALK_WEBHOOK_URL` | 钉钉Webhook地址 |

## 命令行用法

```bash
# 运行全流程
antibiotic-advisor run --his-path <path> --pharmacy-path <path>

# 仅生成报告
antibiotic-advisor report

# 配置管理
antibiotic-advisor config list
antibiotic-advisor config set data_sources.his_path /path/to/data.csv

# 单独加载数据
antibiotic-advisor load-his --path <path>
antibiotic-advisor load-pharmacy --path <path>
```

## 科室合规率分析

系统按科室统计抗生素给药合规率，识别低于阈值的科室并生成整改建议。报告支持：

- 科室合规率排行榜
- 偏差趋势时序图
- 主刀医生合规率排行
- 手术类型×科室交叉热图

## 常见问题 FAQ

**Q: 运行时报错 `ModuleNotFoundError: No module named 'antibiotic_advisor'`**
A: 请使用 `-m` 模式运行，或先执行 `pip install -e .` 安装项目。

**Q: 如何接入真实的 HIS 系统数据？**
A: 需要将 HIS 数据导出为 CSV格式（字段：patient_id, surgery_id, scheduled_time, incision_time, surgeon, dept, surgery_type），然后通过 `--his-path` 指定路径。

**Q: LLM API 调用失败怎么办？**
A: 系统内置模板降级机制，当未配置 `OPENAI_API_KEY` 或 `ANTHROPIC_API_KEY` 时，自动使用规则模板生成提醒文本，无需人工干预。

**Q: 如何调整合规时间窗口？**
A: 修改 `config.yaml` 中的 `thresholds.early_minutes` 和 `thresholds.late_minutes`，或通过 `config set thresholds.early_minutes 45` 命令行修改。

**Q: 偏差检测的"切皮时间"如何确定？**
A: 优先使用 HIS 中的 `incision_time` 字段；若该字段为空，则用 `scheduled_time + 45分钟` 估算，并在结果中标记为"估算"。

**Q: 支持哪些抗生素药品？**
A: 目前内置过滤：头孢唑林、头孢呋辛、头孢西丁、头孢美唑、头孢噻肟、头孢曲松。其他抗生素可在 `src/adapters/pharmacy_adapter.py` 的 `ANTIBIOTIC_KEYWORDS` 中添加。

**Q: 如何导出科室合规率数据？**
A: 使用 `python -m antibiotic_advisor.cli export --type dept-stats --output stats.csv` 命令导出 CSV。

**Q: HTML看板无法打开图表？**
A: 确保浏览器允许加载本地 Chart.js CDN资源，或将 `templates/dashboard.html` 部署到 Web 服务器。

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8qaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |