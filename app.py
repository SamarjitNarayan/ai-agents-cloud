import os
import urllib.request
import json
import streamlit as st
from fpdf import FPDF
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.tools import tool
from langchain.agents import create_agent

load_dotenv()

st.set_page_config(page_title="Equipment Loan AI Agent", page_icon="🤖", layout="wide")
st.title("🤖 Autonomous Equipment Loan AI Agent")
st.caption("Interactive Financial Planning Agent | Live FX Rates + EMI & Prepayment Math + PDF Export")

# --- 1. Thread-Safe AI Tools ---
@tool
def convert_currency_to_inr(amount: float, source_currency: str) -> str:
    """Fetch live exchange rate for a source currency (USD, EUR, GBP, JPY, SGD) and convert amount into exact INR."""
    curr = source_currency.strip().lower()
    if curr == "inr":
        return f"Exchange Rate: 1 INR = 1.00 INR | Converted Amount: ₹{amount:,.2f} INR"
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
    emi = principal * r * ((1 + r) ** months) / (((1 + r) ** months) - 1)
    total_payable = emi * months
    total_interest = total_payable - principal

    if extra_monthly_payment <= 0:
        return (
            f"Monthly EMI: ₹{emi:,.2f} | "
            f"Total Payable: ₹{total_payable:,.2f} | "
            f"Total Interest: ₹{total_interest:,.2f}"
        )

    # Simulate accelerated payoff with extra monthly payment
    balance = principal
    actual_months = 0
    actual_interest = 0.0
    while balance > 0 and actual_months < months * 2:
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
        f"(saves {months_saved} months & ₹{interest_saved:,.2f} in interest)"
    )

@tool
def save_report_to_file(filename: str, content: str) -> str:
    """Save a clean plain-text report to a file in the current project folder."""
    with open(filename, "w", encoding="utf-8") as f:
        f.write(content)
    return f"Report saved to {filename}"

def create_pdf_bytes(report_text: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "Equipment Loan Plan Summary", ln=True)
    pdf.ln(4)
    pdf.set_font("Helvetica", size=11)
    clean_text = report_text.replace("₹", "INR ").encode("latin-1", "replace").decode("latin-1")
    pdf.multi_cell(0, 7, clean_text)
    return bytes(pdf.output())

# --- 2. Interactive Sidebar Controls ---
with st.sidebar:
    st.header("⚙️ Loan & Currency Controls")
    currency = st.selectbox("Equipment Currency", ["USD", "EUR", "GBP", "SGD", "JPY"], index=0)
    equip_cost = st.number_input(f"Equipment Cost ({currency})", min_value=500.0, max_value=1000000.0, value=20000.0, step=500.0)
    down_payment_pct = st.slider("Down Payment (%)", min_value=0, max_value=50, value=0, step=5)
    tenure_months = st.slider("Loan Tenure (Months)", min_value=6, max_value=84, value=36, step=6)
    interest_rate = st.slider("Annual Interest Rate (%)", min_value=5.0, max_value=18.0, value=9.2, step=0.1)
    extra_payment = st.number_input("Optional Extra Monthly Payment (INR)", min_value=0.0, max_value=200000.0, value=0.0, step=1000.0)
    custom_notes = st.text_input("Optional Special Instructions", placeholder="e.g., Compare against a 24-month tenure")

# --- 3. Main Workspace ---
col1, col2, col3 = st.columns(3)
col1.metric("Purchase Price", f"{equip_cost:,.0f} {currency}")
col2.metric("Down Payment", f"{down_payment_pct}%")
col3.metric("Loan Terms", f"{tenure_months} mos @ {interest_rate}%")

if st.button("🚀 Run AI Agent", type="primary", use_container_width=True):
    financed_amount = equip_cost * (1 - down_payment_pct / 100.0)
    prompt = (
        f"I am buying equipment costing {equip_cost:,.2f} {currency} with a {down_payment_pct}% down payment "
        f"(so the financed amount is {financed_amount:,.2f} {currency}). "
        f"1) Convert {financed_amount:,.2f} {currency} into INR using live exchange rates. "
        f"2) Calculate the monthly EMI for that exact INR principal over {tenure_months} months at {interest_rate}% annual interest"
        f"{f' including an extra monthly payment of {extra_payment:,.0f} INR' if extra_payment > 0 else ''}. "
        f"3) Save a clear executive summary report to 'equipment_loan_plan.txt'. "
        f"{f'Additional request: {custom_notes}' if custom_notes else ''}"
    )

    llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite")
    agent = create_agent(llm, tools=[convert_currency_to_inr, calculate_loan_plan, save_report_to_file])

    with st.spinner("Agent is querying live FX rates, running simulations, and generating your report..."):
        result = agent.invoke({"messages": [("user", prompt)]})

    with st.expander("🔍 View Autonomous Tool Execution Log", expanded=True):
        step = 1
        for msg in result["messages"]:
            if getattr(msg, "type", "") == "tool":
                st.write(f"**Step {step} (`{msg.name}`):** {msg.content}")
                step += 1

    st.subheader("Executive Summary")
    st.markdown(result["messages"][-1].text)

    if os.path.exists("equipment_loan_plan.txt"):
        with open("equipment_loan_plan.txt", "r", encoding="utf-8") as f:
            report_text = f.read()

        dl_col1, dl_col2 = st.columns(2)
        dl_col1.download_button(
            label="⬇️ Download TXT Report",
            data=report_text,
            file_name="equipment_loan_plan.txt",
            mime="text/plain",
            use_container_width=True
        )
        dl_col2.download_button(
            label="📄 Download PDF Report",
            data=create_pdf_bytes(report_text),
            file_name="equipment_loan_plan.pdf",
            mime="application/pdf",
            use_container_width=True
        )
