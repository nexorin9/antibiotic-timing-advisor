# Perioperative Antibiotic Timing Advisor

## Project Overview

**Antibiotic-Timing-Advisor** is a clinical decision support (CDS) tool for perioperative antibiotic timing. It correlates HIS surgical scheduling data with pharmacy dispensing records, automatically detects antibiotic timing deviations from the incision window (<30 min = too early, >60 min = too late), and generates tactful reminder cards for the attending surgeon.

## Core Features

- **Data Correlation**: Matches HIS surgical schedules with pharmacy dispensing records by patient ID + time window
- **Deviation Detection**: Rule-based engine using the 30–60 minute compliant window to identify too early / too late / not administered
- **Smart Notifications**: LLM-generated tactful reminder cards (template fallback available)
- **Visual Reports**: Rich CLI colored report + HTML visualization dashboard

## Tech Stack

- Python 3.11+
- Click (CLI framework)
- Rich (colored terminal output)
- SQLAlchemy + SQLite (data storage)
- OpenAI/Anthropic API (LLM reminder generation, optional)

## Quick Start

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Generate Mock Data

```bash
python scripts/generate_mock_data.py
```

### Run Full Pipeline

```bash
python -m antibiotic_advisor.cli run \
    --his-path data/mock_his_surgeries.csv \
    --pharmacy-path data/mock_pharmacy_records.csv
```

### View Reports

```bash
# Rich CLI colored report
python -m antibiotic_advisor.cli report

# HTML visualization dashboard
# Open output/dashboard.html
```

### Sample Output (Rich CLI Colored Report)

```
╔══════════════════════════════════════════════════════════════════════════════╗
║  Perioperative Antibiotic Timing Statistics Report              ║
╠══════════════════════════════════════════════════════════════════════════════╣
║  Total Surgeries: 100  │ Compliant: 70  │  Deviations: 30  │  Compliance: 70.0%║
╚══════════════════════════════════════════════════════════════════════════════╝

📊 Department Compliance Ranking
┏━━━━━━━━━━━━┳━━━━━━━┳━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━┓
┃ Department ┃ Cases ┃ Compliant ┃ Compliance ┃ Trend ┃
┡━━━━━━━━━━━━╇━━━━━━━╇━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━┩
│ Orthopedics     ┃ 30 │     26 │   86.7%  │ 📈       │
│ Cardiac Surgery ┃     25 │     19 │   76.0%  │ 📉 │
│ General Surgery ┃     28 │     17 │   60.7%  │ 📉       │
│ Urology         ┃     17 │ 8 │   47.1%  │ 📉       │
┗━━━━━━━━━━━━┻━━━━━━━┻━━━━━━━┻━━━━━━━━━━┻━━━━━━━━━━┛

⚠️ Severe Deviations (showing first 10)
┏━━━━━━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━━━━━━┓
┃ Surgery ID    ┃ Dept      ┃ Deviation ┃ Time Diff (min)┃ Surgeon   ┃
┡━━━━━━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━━━━━━┩
│ SURG-2024-001 │ Urology   │ Not Given  │     -      │ Dr. Zhang │
│ SURG-2024-015 │ Gen. Surg.│ Too Late   │     +95    │ Dr. Li    │
│ SURG-2024-022 │ Cardiac   │ Too Early  │     -15    │ Dr. Wang  │
┗━━━━━━━━━━━━━━━┻━━━━━━━━━━┻━━━━━━━━━━┻━━━━━━━━━━━━┻━━━━━━━━━━━━┛

📈 Compliance Trend
  100% ┤━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   80% ┤                  ████████
   70% ┤          ████████▫███████
   60% ┤  ████████████████
    0% ┼─────────────────────────────▶
       06-01   06-05   06-10   06-15
```

## Project Structure

```
antibiotic-timing-advisor/
├── data/                    # Data directory
│   ├── mock_his_surgeries.csv
│   └── mock_pharmacy_records.csv
├── templates/                # HTML templates
├── src/
│   ├── adapters/            # Data adapters (HIS, Pharmacy)
│   ├── reports/             # Report generators (Rich, HTML)
│   ├── models.py            # Data models
│   ├── correlation_engine.py # Data correlation engine
│   ├── deviation_detector.py  # Deviation detection rules
│   ├── llm_notifier.py      # LLM notification generation
│   └── pipeline.py          # Full pipeline
├── scripts/                 # Standalone scripts
├── cli.py                   # CLI entry point
└── requirements.txt
```

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           Data Flow Architecture                          │
└─────────────────────────────────────────────────────────────────────────────┘

  ┌──────────────┐     ┌──────────────┐     ┌──────────────┐     ┌──────────────┐
  │   HIS System │     │  Pharmacy    │     │  Correlation │     │  Deviation   │
  │              │     │   System    │     │    Engine    │     │   Detector   │
  │              │     │              │     │              │     │              │
  │ Surgical     │────▶│ Dispensing   │     │ Patient +    │────▶│  30-60min    │
  │ Schedule     │     │ Records      │     │ Time Window  │     │ Compliant    │
  │ (CSV/Excel)  │     │ (CSV/Excel)  │     │  Matching    │     │   Window     │
  └──────────────┘     └──────────────┘     └──────────────┘     └──────────────┘
         │                    │                   │                      │
         │                    │                   │                      │
         ▼                    ▼                   ▼                      ▼
  ┌──────────────┐     ┌──────────────┐     ┌──────────────┐     ┌──────────────┐
  │  HIS        │     │  Pharmacy    │     │  Correlated  │     │  Deviation   │
  │  Adapter    │     │  Adapter     │     │   Records    │     │   Records    │
  │             │     │              │     │              │     │              │
  │ Field Parsing│    │Antibiotic   │     │  Match       │     │Too Early/    │
  │ Data        │     │ Filtering    │     │  Results     │     │Too Late/     │
  │ Validation  │     │ Data         │     │Stored in DB  │     │Not Given     │
  └──────────────┘     └──────────────┘     └──────────────┘     └──────────────┘
                                                               │
                                                               ▼
                                                      ┌──────────────┐
                                                      │    LLM       │
                                                      │ Notification │
                                                      │   Module     │
                                                      │              │
                                                      │Tactful Card  │
                                                      │(Template     │
                                                      │ Fallback)    │
                                                      └──────────────┘
                                                               │
                                                               ▼
                                              ┌──────────────────────────────┐
                                              │       Report Output          │
                                              │                              │
                                              │ ┌─────────┐ ┌─────────┐   │
                                              │ │ Rich CLI│ │ HTML    │   │
                                              │ │ Colored │ │Visual   │   │
                                              │ │ Report  │ │Dashboard│   │
                                              │ └─────────┘ └─────────┘   │
                                              └──────────────────────────────┘
```

### Module Description

| Module | File | Function |
|--------|------|----------|
| HIS Adapter | `src/adapters/his_adapter.py` | Parses HIS surgical schedule CSV, extracts surgery info |
| Pharmacy Adapter | `src/adapters/pharmacy_adapter.py` | Filters prophylactic antibiotics, parses dispensing records |
| Correlation Engine | `src/correlation_engine.py` | Matches surgeries and dispensing records by patient ID + 2-hour window |
| Deviation Detector | `src/deviation_detector.py` | Determines compliant/too early/too late/not given based on 30–60 min window |
| LLM Notifier | `src/llm_notifier.py` | Generates tactful reminder cards (API + template fallback) |
| Rich Reporter | `src/reports/rich_reporter.py` | CLI colored output: statistics, department ranking, severe deviation details |
| HTML Dashboard | `src/reports/html_reporter.py` | Browser visualization: heatmap, line chart, detail tables |
| Full Pipeline | `src/pipeline.py` | One-command full pipeline with incremental support |

## Deviation Detection Rules

| Deviation Type | Definition | Severity |
|---------|------|---------|
| Compliant | Antibiotic administered 30–60 min before incision | - |
| Too Early | Administered <30 min before incision | Minor |
| Too Late | Administered >60 min before incision or after incision | Severe (>30 min) / Minor (≤30 min) |
| Not Given | No antibiotic record for the surgery | Severe |

## Configuration

Config file: `config.yaml`

```yaml
data_sources:
  his_path: data/mock_his_surgeries.csv      # HIS surgical schedule data path
  pharmacy_path: data/mock_pharmacy_records.csv  # Pharmacy dispensing data path

database:
  path: antibiotic_timing_advisor.db         # SQLite database file path

llm:
  api_key: ${OPENAI_API_KEY}                # OpenAI API key (can use environment variable)
  model: gpt-4o-mini                          # LLM model name

thresholds:
  early_minutes: 30                           # Earliest compliant administration time before incision (minutes)
  late_minutes: 60                            # Latest compliant administration time before incision (minutes)

notification:
  channel: console                           # Notification channel: console/file/dingtalk
  dingtalk_webhook: ""                        # DingTalk webhook URL (required when using DingTalk channel)

analytics:
  compliance_threshold: 0.8                  # Department compliance rate warning threshold (80%)
  poor_dept_alert: true                      # Whether to alert departments with low compliance

logging:
  level: INFO                                # Log level: DEBUG/INFO/WARNING/ERROR
  file: logs/antibiotic_advisor.log         # Log file path
  max_bytes: 10485760                        # Max bytes per log file (10MB)
  backup_count: 5                            # Number of log files to retain
```

### Configuration Priority

1. **Environment Variables** (highest priority): `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `DATA_DIR`, etc.
2. **Command-line Arguments**: `--his-path`, `--db-path`, etc.
3. **`config.yaml`**: User configuration file
4. **Default Values** (lowest priority): Default values defined in code

### Environment Variables

| Variable | Description |
|---------|-------------|
| `OPENAI_API_KEY` | OpenAI API key (enables LLM notifications when set) |
| `ANTHROPIC_API_KEY` | Anthropic API key (enables LLM notifications when set) |
| `DATA_DIR` | Data directory path |
| `DB_PATH` | Database file path |
| `DINGTALK_WEBHOOK_URL` | DingTalk webhook URL |

## CLI Usage

```bash
# Run full pipeline
antibiotic-advisor run --his-path <path> --pharmacy-path <path>

# Generate report only
antibiotic-advisor report

# Configuration management
antibiotic-advisor config list
antibiotic-advisor config set data_sources.his_path /path/to/data.csv

# Load data separately
antibiotic-advisor load-his --path <path>
antibiotic-advisor load-pharmacy --path <path>
```

## Department Compliance Analysis

The system calculates antibiotic administration compliance rates by department, identifies departments below threshold, and generates improvement suggestions. Reports support:

- Department compliance rate ranking
- Deviation trend time series chart
- Attending surgeon compliance rate ranking
- Surgery type × department cross heatmap

## FAQ

**Q: Error `ModuleNotFoundError: No module named 'antibiotic_advisor'`**
A: Use `-m` mode to run, or execute `pip install -e .` to install the project first.

**Q: How to connect to real HIS system data?**
A: Export HIS data to CSV format (fields: patient_id, surgery_id, scheduled_time, incision_time, surgeon, dept, surgery_type), then specify the path via `--his-path`.

**Q: What if LLM API call fails?**
A: The system has a built-in template fallback mechanism. When `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` is not configured, it automatically uses rule templates to generate reminder text, requiring no manual intervention.

**Q: How to adjust the compliant time window?**
A: Modify `thresholds.early_minutes` and `thresholds.late_minutes` in `config.yaml`, or use the command `config set thresholds.early_minutes 45`.

**Q: How is the "incision time" determined for deviation detection?**
A: Priority is given to the `incision_time` field in HIS; if that field is empty, it is estimated as `scheduled_time + 45 minutes`, and the result is marked as "estimated".

**Q: Which antibiotic drugs are supported?**
A: Currently built-in filtering includes: Cefazolin, Cefuroxime, Cefoxitin, Cefmetazole, Cefotaxime, Ceftriaxone. Other antibiotics can be added in `ANTIBIOTIC_KEYWORDS` in `src/adapters/pharmacy_adapter.py`.

**Q: How to export department compliance rate data?**
A: Use `python -m antibiotic_advisor.cli export --type dept-stats --output stats.csv` to export CSV.

**Q: HTML dashboard charts not loading?**
A: Ensure the browser allows loading local Chart.js CDN resources, or deploy `templates/dashboard.html` to a web server.

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
