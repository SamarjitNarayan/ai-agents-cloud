# 🤖 Autonomous Equipment Loan AI Agent

[![Streamlit App](https://img.shields.io/badge/Streamlit-Live_App-FF4B4B?logo=streamlit&logoColor=white)](https://ai-agents-cloud-equipment-loan-agent.streamlit.app/)
[![GitHub Actions CI](https://github.com/SamarjitNarayan/ai-agents-cloud/actions/workflows/agent_ci.yml/badge.svg)](https://github.com/SamarjitNarayan/ai-agents-cloud/actions)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![LangChain](https://img.shields.io/badge/LangChain-Agent-1C3C3C?logo=langchain&logoColor=white)

An end-to-end **Autonomous Financial Planning AI Agent** powered by **Google Gemini (`gemini-3.5-flash-lite`)** and **LangChain**. It combines real-time currency conversion, deterministic EMI & prepayment math, an interactive **Streamlit** web dashboard, and 24/7 scheduled **GitHub Actions** automation with **Telegram** mobile alerts.

🌐 **Live Interactive Web App:** [https://ai-agents-cloud-equipment-loan-agent.streamlit.app/](https://ai-agents-cloud-equipment-loan-agent.streamlit.app/)

![Dashboard Preview](dashboard-preview-v2.png)

---

## ✨ Key Features

* **Multimodal Invoice & Quote OCR:** Upload digital PDFs (`pypdf` fast path), scanned image-only PDFs, or mobile invoice photos (`.png`, `.jpg`, `.jpeg`, `.webp`)—extracted automatically via native **Gemini Vision (`gemini-3.5-flash-lite`)**.
* **Deterministic Financial Math:** Enforces tool-based calculations for currency conversion, down payments, monthly EMI, total interest, and early prepayment savings—preventing LLM arithmetic hallucinations.
* **Live Exchange Rates:** Fetches real-time foreign exchange rates (`USD`, `EUR`, `GBP`, `JPY`, `SGD`, etc. to `INR`) via the [Frankfurter API](https://frankfurter.dev) (`api.frankfurter.dev` v2).
* **Interactive Analytics & Multi-Tenure Comparison (`app.py`):** Compare 12, 24, 36, 48, and 60-month loan terms side-by-side alongside interactive principal-vs.-interest area charts, remaining balance curves, and a full month-by-month amortization schedule.
* **Multi-Format Exports & Instant Mobile Delivery:** Download `.txt` and `.pdf` reports (`fpdf2`) or send the generated PDF directly to **Telegram** in one click (`📲 Send PDF to Telegram`).
* **24/7 Autonomous Cloud Runs (`cloud_agent.py`):** Scheduled GitHub Actions workflows run the agent daily without manual intervention, push text + PDF reports directly to **Telegram**, and self-maintain their 60-day schedule automatically.

---

## 🏗️ System Architecture

```text
+-------------------------------------------------------------------------+

|                        USER & TRIGGER INTERFACES                        |
|                                                                         |
|   [ Streamlit Web UI (app.py) ]     [ GitHub Actions Cron (Daily CI) ]  |
+-----------------+-----------------------------------+-------------------+

                  |                                   |
                  v                                   v
+-------------------------------------------------------------------------+

|               LANGCHAIN AGENT (gemini-3.5-flash-lite)                   |
|           Orchestrates tool selection & executive synthesis             |
+-------+---------------------+---------------------+---------------------+

        |                     |                     |
        v                     v                     v
+---------------+     +---------------+     +-----------------------------+

|  Live FX API  |     |  EMI & Math   |     |     Reporting & Alerts      |
| frankfurter   |     |  Python Tool  |     |  TXT/PDF + Telegram Bot API |
|   (.dev)      |     | (Amortization)|     |   (api.telegram.org)        |
+---------------+     +---------------+     +-----------------------------+
```

---

## 📂 Repository Structure

```text
ai-agents-cloud/
├── .github/
│   └── workflows/
│       └── agent_ci.yml      # Automated CI syntax checks & daily scheduled runs
├── app.py                    # Streamlit interactive frontend & PDF/TXT generator
├── cloud_agent.py            # Headless CLI & scheduled cloud agent + Telegram alerts
├── pyproject.toml            # Project metadata & dependencies (uv)
├── requirements.txt          # Cloud deployment dependencies (Streamlit & GitHub Actions)
├── uv.lock                   # Reproducible dependency lockfile
└── .gitignore                # Excludes .env, .venv/, and generated artifacts
```

---

## 🚀 Local Setup & Installation

### 1. Clone the Repository
```bash
git clone https://github.com
cd ai-agents-cloud
```

### 2. Create a Virtual Environment & Install Dependencies
Using `uv` (recommended):
```bash
uv venv
source .venv/bin/activate        # On Windows PowerShell: .venv\Scripts\Activate.ps1
uv pip install -r requirements.txt
```

Or using standard `pip`:
```bash
python -m venv .venv
source .venv/bin/activate        # On Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Create a `.env` file in the root directory (never commit this file to Git):
```env
GOOGLE_API_KEY="your_google_ai_studio_api_key"

# Optional: Required only for Telegram alerts in cloud_agent.py
TELEGRAM_BOT_TOKEN="your_telegram_bot_token"
TELEGRAM_CHAT_ID="your_telegram_chat_id"
```

### 4. Run the Application
**Launch the Interactive Streamlit Web App:**
```bash
streamlit run app.py
```

**Run the Autonomous CLI Agent:**
```bash
python cloud_agent.py
```

---

## ☁️ Cloud Deployment

* **Frontend Hosting (Streamlit Community Cloud):** Connected directly to `main` (`app.py`) with `GOOGLE_API_KEY` stored in Streamlit Secrets.
* **Scheduled Automation (GitHub Actions):** Configured via `.github/workflows/agent_ci.yml` to run syntax validation on every push and execute `cloud_agent.py` automatically on a daily cron schedule using GitHub Repository Secrets.
