import os
import re
import uuid
import base64
import urllib.request
import json
import pandas as pd
import streamlit as st
from fpdf import FPDF
from pypdf import PdfReader
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from langchain.agents import create_agent

load_dotenv()

st.set_page_config(page_title="Equipment Loan AI Agent", page_icon="🤖", layout="wide")
st.title("🤖 Autonomous Equipment Loan AI Agent")
st.caption("Interactive Financial Planning Agent | Multimodal Invoice OCR + Live FX + Multi-Tenure & Telegram Export")

# Currency-specific labels, min/max bounds, step increments, and typical financing rates
CURRENCY_CONFIG = {
    "USD": {"label": "USD - US Dollars", "min": 500.0, "max": 5_000_000.0, "default": 20_000.0, "steps": (500.0, 2_500.0, 10_000.0), "rate": 9.2},
    "EUR": {"label": "EUR - Euro", "min": 500.0, "max": 5_000_000.0, "default": 20_000.0, "steps": (500.0, 2_500.0, 10_000.0), "rate": 9.2},
    "GBP": {"label": "GBP - British Pound", "min": 500.0, "max": 5_000_000.0, "default": 20_000.0, "steps": (500.0, 2_500.0, 10_000.0), "rate": 9.2},
    "SGD": {"label": "SGD - Singapore Dollar", "min": 500.0, "max": 5_000_000.0, "default": 25_000.0, "steps": (500.0, 2_500.0, 10_000.0), "rate": 9.2},
    "JPY": {"label": "JPY - Japanese Yen", "min": 50_000.0, "max": 500_000_000.0, "default": 3_000_000.0, "steps": (50_000.0, 250_000.0, 1_000_000.0), "rate": 1.5},
    "CNY": {"label": "CNY - Chinese Yuan", "min": 5_000.0, "max": 50_000_000.0, "default": 150_000.0, "steps": (5_000.0, 25_000.0, 100_000.0), "rate": 3.5},
    "RUB": {"label": "RUB - Russian Ruble", "min": 50_000.0, "max": 500_000_000.0, "default": 1_800_000.0, "steps": (50_000.0, 250_000.0, 1_000_000.0), "rate": 14.0},
    "AED": {"label": "AED - UAE Dirham", "min": 2_000.0, "max": 20_000_000.0, "default": 75_000.0, "steps": (2_000.0, 10_000.0, 50_000.0), "rate": 5.5},
    "SAR": {"label": "SAR - Saudi Riyal", "min": 2_000.0, "max": 20_000_000.0, "default": 75_000.0, "steps": (2_000.0, 10_000.0, 50_000.0), "rate": 5.5},
    "KRW": {"label": "KRW - South Korean Won", "min": 500_000.0, "max": 5_000_000_000.0, "default": 30_000_000.0, "steps": (500_000.0, 2_500_000.0, 10_000_000.0), "rate": 4.5},
}

USD_PEGGED_RATES = {
    "aed": 3.6725,
    "sar": 3.7500,
}

# --- 1. Thread-Safe AI Tools ---
@tool
def convert_currency_to_inr(amount: float, source_currency: str) -> str:
    """Fetch live exchange rate for a source currency (USD, EUR, GBP, JPY, SGD, CNY, RUB, AED, SAR, KRW) and convert amount into exact INR."""
    curr = source_currency.strip().lower()
    if curr == "inr":
        return f"Exchange Rate: 1 INR = 1.00 INR | Converted Amount: ₹{amount:,.2f} INR"

    if curr in USD_PEGGED_RATES:
        peg = USD_PEGGED_RATES[curr]
        url = "https://api." + "frankfurter.dev/v2/rate/usd/inr"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read().decode())
            usd_inr = float(data["rate"])
            rate = usd_inr / peg
            inr_amount = amount * rate
            return (
                f"Exchange Rate: 1 {curr.upper()} = {rate:.4f} INR (via USD peg {peg}) | "
                f"Converted Amount: ₹{inr_amount:,.2f} INR"
            )

    url = "https://api." + f"frankfurter.dev/v2/rate/{curr}/inr"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as response:
        data = json.loads(response.read().decode())
        rate = float(data["rate"])
        inr_amount = amount * rate
        return f"Exchange Rate: 1 {curr.upper()} = {rate} INR | Converted Amount: ₹{inr_amount:,.2f} INR"

@tool
def calculate_loan_plan(principal: float, annual_rate: float, months: int, extra_monthly_payment: float = 0.0) -> str:
    """Calculate standard monthly EMI, total interest, and interest saved if paying extra each month."""
    r = (annual_rate / 12) / 100
    emi = (principal / months) if r == 0 else (principal * r * ((1 + r) ** months) / (((1 + r) ** months) - 1))
    total_payable = emi * months
    total_interest = total_payable - principal

    if extra_monthly_payment <= 0:
        return (
            f"Monthly EMI: ₹{emi:,.2f} | "
            f"Total Payable: ₹{total_payable:,.2f} | "
            f"Total Interest: ₹{total_interest:,.2f} | "
            f"[Params: rate={annual_rate}, months={months}, extra=0]"
        )

    balance = principal
    actual_months = 0
    actual_interest = 0.0
    while balance > 0.01 and actual_months < months * 2:
        interest_for_month = balance * r
        principal_paid = (emi + extra_monthly_payment) - interest_for_month
        if principal_paid >= balance:
            actual_interest += interest_for_month
            actual_months += 1
            balance = 0
            break
        balance -= principal_paid
        actual_interest += interest_for_month
        actual_months += 1

    interest_saved = max(0.0, total_interest - actual_interest)
    months_saved = max(0, months - actual_months)
    return (
        f"Base Monthly EMI: ₹{emi:,.2f} | "
        f"With ₹{extra_monthly_payment:,.0f}/mo Extra: Paid off in {actual_months} months "
        f"(saves {months_saved} months & ₹{interest_saved:,.2f} in interest) | "
        f"[Params: rate={annual_rate}, months={months}, extra={extra_monthly_payment}]"
    )

@tool
def save_report_to_file(filename: str, content: str) -> str:
    """Save a clean plain-text report to a file in the current project folder."""
    safe_name = os.path.basename(filename)
    with open(safe_name, "w", encoding="utf-8") as f:
        f.write(content)
    return f"Report saved to {safe_name}"

# --- 2. Multimodal OCR, Simulation, Words, PDF & Telegram Helpers ---
CURRENCY_UNITS = {
    "USD": ("US Dollar", "US Dollars", "Cent", "Cents", False),
    "EUR": ("Euro", "Euros", "Cent", "Cents", False),
    "GBP": ("British Pound", "British Pounds", "Penny", "Pence", False),
    "SGD": ("Singapore Dollar", "Singapore Dollars", "Cent", "Cents", False),
    "JPY": ("Japanese Yen", "Japanese Yen", None, None, False),
    "CNY": ("Chinese Yuan", "Chinese Yuan", "Fen", "Fen", False),
    "RUB": ("Russian Ruble", "Russian Rubles", "Kopeck", "Kopecks", False),
    "AED": ("UAE Dirham", "UAE Dirhams", "Fil", "Fils", False),
    "SAR": ("Saudi Riyal", "Saudi Riyals", "Halala", "Halalas", False),
    "KRW": ("South Korean Won", "South Korean Won", None, None, False),
    "INR": ("Indian Rupee", "Indian Rupees", "Paisa", "Paise", True),
}

def _chunk_to_words(n: int) -> str:
    ones = ("", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
            "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
            "Seventeen", "Eighteen", "Nineteen")
    tens = ("", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety")
    words = []
    if n >= 100:
        words.append(f"{ones[n // 100]} Hundred")
        n %= 100
    if n >= 20:
        words.append(tens[n // 10])
        n %= 10
    if n > 0:
        words.append(ones[n])
    return " ".join(words)

def _int_to_words(num: int, indian_system: bool = False) -> str:
    if num == 0:
        return "Zero"
    parts = []
    scales = (
        ((10_000_000, "Crore"), (100_000, "Lakh"), (1_000, "Thousand"), (1, ""))
        if indian_system
        else ((1_000_000_000, "Billion"), (1_000_000, "Million"), (1_000, "Thousand"), (1, ""))
    )
    for divisor, label in scales:
        chunk = num // divisor
        if chunk > 0:
            parts.append(f"{_chunk_to_words(chunk)} {label}".strip())
            num %= divisor
    return " ".join(parts)

def amount_to_words(amount: float, currency_code: str) -> str:
    """Converts any amount—including paise, cents, pence, fils, etc.—into clean English words."""
    singular, plural, sub_singular, sub_plural, is_indian = CURRENCY_UNITS.get(
        currency_code.upper(), (currency_code, currency_code, "Cent", "Cents", False)
    )
    if sub_singular is None:
        whole = int(round(amount))
        return f"{_int_to_words(whole, is_indian)} {singular if whole == 1 else plural}"

    total_subunits = int(round(amount * 100))
    whole, fraction = total_subunits // 100, total_subunits % 100
    whole_label = singular if whole == 1 else plural
    if fraction == 0:
        return f"{_int_to_words(whole, is_indian)} {whole_label}"
    sub_label = sub_singular if fraction == 1 else sub_plural
    if whole == 0:
        return f"{_int_to_words(fraction, is_indian)} {sub_label}"
    return f"{_int_to_words(whole, is_indian)} {whole_label} and {_int_to_words(fraction, is_indian)} {sub_label}"

def extract_invoice_content(uploaded_file) -> tuple:
    """Extracts text via pypdf for digital PDFs, or falls back to Gemini Vision OCR for scanned PDFs/images."""
    file_bytes = uploaded_file.getvalue()
    mime_type = uploaded_file.type or "application/pdf"

    if mime_type == "application/pdf":
        uploaded_file.seek(0)
        reader = PdfReader(uploaded_file)
        pages = []
        for i, page in enumerate(reader.pages, start=1):
            txt = page.extract_text() or ""
            if txt.strip():
                pages.append(f"--- Page {i} ---\n{txt.strip()}")
        extracted = "\n\n".join(pages).strip()
        if len(extracted) >= 30:
            return extracted[:12000], "Digital PDF Text"

    b64_data = base64.b64encode(file_bytes).decode("utf-8")
    vision_llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", temperature=0)
    ocr_prompt = (
        "Transcribe all key details from this vendor quote or invoice document accurately. "
        "Explicitly list: Vendor Name, Buyer Name, Quote/Invoice Number, Date, "
        "Currency (3-letter ISO code like USD, EUR, GBP, JPY, SGD, CNY, RUB, AED, SAR, KRW, INR), "
        "all Equipment Line Items with quantities and prices, and the Final Total Quoted Amount."
    )
    msg = HumanMessage(
        content=(
            {"type": "text", "text": ocr_prompt},
            {"type": "media", "mime_type": mime_type, "data": b64_data},
        )
    )
    response = vision_llm.invoke([msg])
    ocr_text = response.text if hasattr(response, "text") else str(response.content)
    return ocr_text.strip()[:12000], "Gemini Vision OCR"

def simulate_tenure(principal: float, annual_rate: float, months: int, extra_payment: float = 0.0) -> dict:
    r = (annual_rate / 12) / 100
    emi = (principal / months) if r == 0 else (principal * r * ((1 + r) ** months) / (((1 + r) ** months) - 1))
    balance = principal
    actual_months = 0
    total_paid = 0.0
    while balance > 0.01 and actual_months < months * 2:
        actual_months += 1
        interest = balance * r
        payment = emi + extra_payment
        if balance + interest <= payment:
            total_paid += balance + interest
            balance = 0.0
        else:
            balance -= (payment - interest)
            total_paid += payment
    return {
        "emi": emi,
        "actual_months": actual_months,
        "total_interest": max(0.0, total_paid - principal),
        "total_payable": total_paid,
    }

def build_comparison_df(principal: float, annual_rate: float, selected_months: int, extra_payment: float = 0.0) -> pd.DataFrame:
    tenures = sorted(set((12, 24, 36, 48, 60, selected_months)))
    base_interest = simulate_tenure(principal, annual_rate, selected_months, extra_payment)["total_interest"]
    rows = []
    for t in tenures:
        m = simulate_tenure(principal, annual_rate, t, extra_payment)
        diff = m["total_interest"] - base_interest
        diff_str = (
            "Baseline (Selected)"
            if t == selected_months
            else (f"Saves ₹{abs(diff):,.2f}" if diff < 0 else f"+₹{diff:,.2f} extra")
        )
        rows.append({
            "Plan": f"⭐ {t} Months" if t == selected_months else f"{t} Months",
            "Base EMI": f"₹{m['emi']:,.2f}",
            "Monthly Outflow": f"₹{(m['emi'] + extra_payment):,.2f}",
            "Actual Payoff": f"{m['actual_months']} mos",
            "Total Interest": f"₹{m['total_interest']:,.2f}",
            "Total Payable": f"₹{m['total_payable']:,.2f}",
            "Interest vs. Selected": diff_str,
        })
    return pd.DataFrame(rows)

def build_amortization_df(principal: float, annual_rate: float, months: int, extra_payment: float = 0.0) -> pd.DataFrame:
    r = (annual_rate / 12) / 100
    emi = (principal / months) if r == 0 else (principal * r * ((1 + r) ** months) / (((1 + r) ** months) - 1))
    balance = principal
    rows = []
    for m in range(1, months + 1):
        if balance <= 0.01:
            break
        interest = balance * r
        principal_paid = min(balance, (emi - interest) + extra_payment)
        balance = max(0.0, balance - principal_paid)
        rows.append({
            "Month": m,
            "Principal Paid (INR)": round(principal_paid, 2),
            "Interest Paid (INR)": round(interest, 2),
            "Remaining Balance (INR)": round(balance, 2),
        })
    return pd.DataFrame(rows)

def create_pdf_bytes(report_text: str) -> bytes:
    """Renders clean, Markdown-stripped PDF bytes safe for Latin-1 core fonts."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(pdf.epw, 10, "Equipment Loan Plan Summary", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    clean_text = (
        report_text.replace("₹", "INR ")
        .replace("**", "")
        .replace("### ", "")
        .replace("## ", "")
        .replace("# ", "")
    )
    clean_text = clean_text.encode("latin-1", "replace").decode("latin-1")

    pdf.set_font("Helvetica", size=11)
    for line in clean_text.splitlines():
        pdf.set_x(pdf.l_margin)
        if line.strip() == "":
            pdf.ln(3)
        else:
            pdf.multi_cell(pdf.epw, 6, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())

def send_pdf_to_telegram(pdf_bytes: bytes, caption: str) -> tuple:
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or st.secrets.get("TELEGRAM_BOT_TOKEN", "")).strip()
    chat_id = (os.getenv("TELEGRAM_CHAT_ID") or st.secrets.get("TELEGRAM_CHAT_ID", "")).strip()
    if not token or not chat_id:
        return False, "Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID in .env or Streamlit Secrets."

    url = "https://api." + f"telegram.org/bot{token}/sendDocument"
    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
    header = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="chat_id"\r\n\r\n{chat_id}\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="caption"\r\n\r\n{caption}\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="document"; filename="equipment_loan_plan.pdf"\r\n'
        f"Content-Type: application/pdf\r\n\r\n"
    ).encode("utf-8")
    body = header + pdf_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            if res.get("ok"):
                return True, "PDF report sent to your Telegram bot!"
            return False, f"Telegram API error: {res}"
    except Exception as e:
        return False, f"Failed to send PDF: {e}"

# --- 3. Interactive Sidebar Controls ---
with st.sidebar:
    st.header("📄 Vendor Quote / Invoice (Optional)")
    uploaded_doc = st.file_uploader(
        "Upload PDF, Scanned Invoice, or Photo",
        type=("pdf", "png", "jpg", "jpeg", "webp"),
        help="Supports digital PDFs, scanned PDFs, and mobile invoice photos via Gemini Vision OCR.",
    )
    quote_text = ""
    if uploaded_doc is not None:
        file_sig = f"{uploaded_doc.name}_{uploaded_doc.size}"
        if st.session_state.get("cached_doc_sig") != file_sig:
            with st.spinner("Reading document (running Gemini Vision OCR if scanned/photo)..."):
                try:
                    extracted, mode = extract_invoice_content(uploaded_doc)
                    st.session_state["cached_doc_sig"] = file_sig
                    st.session_state["cached_doc_text"] = extracted
                    st.session_state["cached_doc_mode"] = mode
                except Exception as e:
                    st.error(f"Document OCR failed: {e}")

        quote_text = st.session_state.get("cached_doc_text", "")
        extract_mode = st.session_state.get("cached_doc_mode", "")
        if quote_text:
            st.success(f"Loaded `{uploaded_doc.name}` via **{extract_mode}**")
            with st.expander("Preview Extracted Invoice Text"):
                st.text(quote_text[:1200] + ("..." if len(quote_text) > 1200 else ""))

    st.divider()
    st.header("⚙️ Loan & Currency Controls")
    currency = st.selectbox(
        "Equipment Currency",
        tuple(CURRENCY_CONFIG.keys()),
        index=0,
        format_func=lambda code: CURRENCY_CONFIG[code]["label"],
        disabled=bool(quote_text),
    )

    cfg = CURRENCY_CONFIG[currency]
    step_size = st.selectbox(
        f"Cost Step Increment ({currency})",
        options=cfg["steps"],
        format_func=lambda x: f"± {x:,.0f} {currency} per click",
        disabled=bool(quote_text),
    )

    cost_fmt = "%.0f" if currency in ("JPY", "KRW") else "%.2f"
    equip_cost = st.number_input(
        f"Equipment Cost ({currency})",
        min_value=cfg["min"],
        max_value=cfg["max"],
        value=cfg["default"],
        step=step_size,
        format=cost_fmt,
        help=f"Allowed range: {cfg['min']:,.0f} to {cfg['max']:,.0f} {currency}. Each +/- click adjusts by {step_size:,.0f} {currency}.",
        disabled=bool(quote_text),
    )
    if not quote_text:
        st.caption(f"💬 **{amount_to_words(equip_cost, currency)}**")
        st.caption(
            f"Entered: **{equip_cost:,.2f} {currency}** | "
            f"Range: **{cfg['min']:,.0f}** – **{cfg['max']:,.0f}** | Step: **±{step_size:,.0f}**"
        )

    down_payment_pct = st.slider("Down Payment (%)", min_value=0, max_value=50, value=0, step=5)
    tenure_months = st.slider("Loan Tenure (Months)", min_value=6, max_value=84, value=36, step=6)

    interest_rate = st.slider(
        "Annual Interest Rate (%)",
        min_value=0.1,
        max_value=25.0,
        value=cfg["rate"],
        step=0.1,
        help="Supports ultra-low Japanese financing (0.1%–2.0%) up to higher-yield currencies.",
    )
    st.caption(f"Range: **0.1%** – **25.0%** | Suggested default for {currency}: **{cfg['rate']}%**")

    extra_payment = st.number_input(
        "Optional Extra Monthly Payment (INR)",
        min_value=0.0,
        max_value=500_000.0,
        value=0.0,
        step=1_000.0,
        format="%.2f",
        help="Allowed range: 0 to 500,000 INR. Each +/- click adjusts by 1,000 INR.",
    )
    st.caption(f"💬 **{amount_to_words(extra_payment, 'INR')}**")
    st.caption(f"Entered: **{extra_payment:,.2f} INR** | Range: **0** – **500,000** | Step: **±1,000**")

    custom_notes = st.text_input("Optional Special Instructions", placeholder="e.g., Compare against a 24-month tenure")

# --- 4. Main Workspace ---
input_mode = st.radio(
    "Input Mode",
    ("🎛️ Sidebar Controls / Invoice Upload", "💬 Natural Language Instruction"),
    horizontal=True,
)

nl_prompt = ""
if input_mode == "💬 Natural Language Instruction":
    nl_prompt = st.text_area(
        "Describe your loan request in plain English (any unmentioned settings inherit from the left sidebar):",
        value="Tell me the EMI in INR for a loan of 20K USD at 3% rate with initial 20% down payment.",
        height=90,
        placeholder="e.g., Calculate EMI in INR for 3,000,000 JPY equipment at 1.5% interest for 48 months with 15% down payment.",
    )
else:
    col1, col2, col3 = st.columns(3)
    col1.metric("Purchase Price", f"📄 {uploaded_doc.name[:22]}" if quote_text else f"{equip_cost:,.2f} {currency}")
    col2.metric("Down Payment", f"{down_payment_pct}%")
    col3.metric("Loan Terms", f"{tenure_months} mos @ {interest_rate}%")

if st.button("🚀 Run AI Agent", type="primary", use_container_width=True):
    session_report_file = f"equipment_loan_plan_{uuid.uuid4().hex[:8]}.txt"

    if input_mode == "💬 Natural Language Instruction":
        if not nl_prompt.strip():
            st.warning("Please enter a loan instruction first.")
            st.stop()
        invoice_context = (
            f"\nAn invoice is also uploaded in the sidebar:\n--- QUOTE START ---\n{quote_text}\n--- QUOTE END ---\n"
            if quote_text
            else ""
        )
        prompt = (
            f"User Instruction: {nl_prompt.strip()}\n"
            f"{invoice_context}\n"
            f"Sidebar Fallback Defaults (use these ONLY if the user did not specify them in their instruction above):\n"
            f"- Equipment Price & Currency: {equip_cost:,.2f} {currency}\n"
            f"- Down Payment: {down_payment_pct}%\n"
            f"- Loan Tenure: {tenure_months} months\n"
            f"- Annual Interest Rate: {interest_rate}%\n"
            f"- Extra Monthly Payment: {extra_payment:,.2f} INR\n\n"
            f"Execution Steps:\n"
            f"1) Determine the final equipment price, currency, down payment %, tenure (months), annual interest rate %, and extra monthly payment (INR) by combining the user's explicit instruction with the sidebar fallbacks (and uploaded invoice if referenced).\n"
            f"2) Deduct the down payment % from the equipment price to find the net financed amount in the source currency, then convert that net financed amount into INR using `convert_currency_to_inr`.\n"
            f"3) Calculate the exact monthly EMI in INR using `calculate_loan_plan`.\n"
            f"4) Save a clear executive summary report to '{session_report_file}' using `save_report_to_file`, then present the summary."
        )
    elif quote_text:
        prompt = (
            f"Read this extracted vendor quote/invoice text to identify the vendor name, equipment item, currency, and total price:\n"
            f"--- QUOTE START ---\n{quote_text}\n--- QUOTE END ---\n"
            f"1) Apply a {down_payment_pct}% down payment to that quoted equipment price to find the financed amount in the quote's currency, then convert that financed amount into INR using `convert_currency_to_inr`.\n"
            f"2) Calculate the monthly EMI for that exact INR principal over {tenure_months} months at {interest_rate}% annual interest"
            f"{f' including an extra monthly payment of {extra_payment:,.2f} INR' if extra_payment > 0 else ''}.\n"
            f"3) Save a clear executive summary report (including vendor & item details) to '{session_report_file}'. "
            f"{f'Additional request: {custom_notes}' if custom_notes else ''}"
        )
    else:
        financed_amount = equip_cost * (1 - down_payment_pct / 100.0)
        prompt = (
            f"I am buying equipment costing {equip_cost:,.2f} {currency} with a {down_payment_pct}% down payment "
            f"(so the financed amount is {financed_amount:,.2f} {currency}). "
            f"1) Convert {financed_amount:,.2f} {currency} into INR using live exchange rates. "
            f"2) Calculate the monthly EMI for that exact INR principal over {tenure_months} months at {interest_rate}% annual interest"
            f"{f' including an extra monthly payment of {extra_payment:,.2f} INR' if extra_payment > 0 else ''}. "
            f"3) Save a clear executive summary report to '{session_report_file}'. "
            f"{f'Additional request: {custom_notes}' if custom_notes else ''}"
        )

    llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", temperature=0)
    agent = create_agent(llm, tools=(convert_currency_to_inr, calculate_loan_plan, save_report_to_file))

    with st.spinner("Agent is querying live FX rates, running simulations, and generating your report..."):
        result = agent.invoke({"messages": [{"role": "user", "content": prompt}]})

    tool_logs = []
    financed_inr = None
    parsed_params = {"rate": interest_rate, "months": tenure_months, "extra": extra_payment}

    for msg in result["messages"]:
        if getattr(msg, "type", "") == "tool":
            tool_logs.append((msg.name, msg.content))
            if msg.name == "convert_currency_to_inr":
                m = re.search(r"Converted Amount:\s*₹([0-9,]+\.\d+)", msg.content)
                if m:
                    financed_inr = float(m.group(1).replace(",", ""))
            elif msg.name == "calculate_loan_plan":
                pm = re.search(r"\[Params:\s*rate=([0-9.]+),\s*months=(\d+),\s*extra=([0-9.]+)\]", msg.content)
                if pm:
                    parsed_params = {
                        "rate": float(pm.group(1)),
                        "months": int(pm.group(2)),
                        "extra": float(pm.group(3)),
                    }

    report_text = ""
    if os.path.exists(session_report_file):
        with open(session_report_file, "r", encoding="utf-8") as f:
            report_text = f.read()
        try:
            os.remove(session_report_file)
        except OSError:
            pass

    st.session_state["tool_logs"] = tool_logs
    st.session_state["summary_md"] = result["messages"][-1].text
    st.session_state["report_text"] = report_text or result["messages"][-1].text
    st.session_state["financed_inr"] = financed_inr
    st.session_state["sim_params"] = parsed_params

if "summary_md" in st.session_state:
    with st.expander("🔍 View Autonomous Tool Execution Log", expanded=True):
        for idx, (t_name, t_out) in enumerate(st.session_state["tool_logs"], start=1):
            st.write(f"**Step {idx} (`{t_name}`):** {t_out}")

    st.subheader("Executive Summary")
    st.markdown(st.session_state["summary_md"])

    fin_inr = st.session_state.get("financed_inr")
    params = st.session_state.get("sim_params")
    if fin_inr and fin_inr > 0 and params:
        st.divider()
        st.subheader("⚖️ Side-by-Side Multi-Tenure Comparison")
        df_comp = build_comparison_df(fin_inr, params["rate"], params["months"], params["extra"])
        st.dataframe(df_comp, use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("📊 Interactive Amortization Breakdown")
        df_amort = build_amortization_df(fin_inr, params["rate"], params["months"], params["extra"])
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Monthly Principal vs. Interest Paid (INR)**")
            st.area_chart(df_amort.set_index("Month").loc[:, ("Principal Paid (INR)", "Interest Paid (INR)")])
        with c2:
            st.markdown("**Remaining Loan Principal Balance (INR)**")
            st.line_chart(df_amort.set_index("Month").loc[:, ("Remaining Balance (INR)",)])
        with st.expander("📅 View Month-by-Month Amortization Schedule"):
            st.dataframe(df_amort, use_container_width=True, hide_index=True)

    st.divider()
    rep_txt = st.session_state["report_text"]
    pdf_data = create_pdf_bytes(rep_txt)

    dl_col1, dl_col2, dl_col3 = st.columns(3)
    dl_col1.download_button(
        "⬇️ Download TXT Report",
        data=rep_txt,
        file_name="equipment_loan_plan.txt",
        mime="text/plain",
        use_container_width=True,
    )
    dl_col2.download_button(
        "📄 Download PDF Report",
        data=pdf_data,
        file_name="equipment_loan_plan.pdf",
        mime="application/pdf",
        use_container_width=True,
    )
    if dl_col3.button("📲 Send PDF to Telegram", use_container_width=True):
        with st.spinner("Sending PDF to Telegram..."):
            ok, msg = send_pdf_to_telegram(pdf_data, "📑 Equipment Loan Report (Streamlit Web App)")
        if ok:
            st.success(f"✅ {msg}")
        else:
            st.error(f"❌ {msg}")
