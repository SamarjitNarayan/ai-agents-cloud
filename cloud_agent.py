import os
import urllib.request
import json
import uuid
from dotenv import load_dotenv
from fpdf import FPDF
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.tools import tool
from langchain.agents import create_agent

load_dotenv()

@tool
def convert_usd_to_inr(usd_amount: float) -> str:
    """Fetch the live USD to INR exchange rate and convert a given USD amount into exact INR."""
    print(f"\n[AGENT ACTION 1] -> Fetching live USD rate and converting ${usd_amount:,.2f} USD...")
    url = "https://api." + "frankfurter.dev/v2/rate/usd/inr"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as response:
        data = json.loads(response.read().decode())
        rate = float(data["rate"])
        inr_amount = usd_amount * rate
        print(f"[TOOL RESULT]    -> Rate: {rate} | ${usd_amount:,.2f} USD = ₹{inr_amount:,.2f} INR")
        return f"Exchange Rate: 1 USD = {rate} INR | Converted Amount: {inr_amount:.2f} INR"

@tool
def calculate_emi(principal: float, annual_rate: float, months: int) -> str:
    """Calculate monthly loan EMI given principal amount in INR, annual interest rate (%), and tenure in months."""
    print(f"\n[AGENT ACTION 2] -> Calculating EMI for ₹{principal:,.2f} at {annual_rate}% for {months} months...")
    r = (annual_rate / 12) / 100
    emi = principal * r * ((1 + r) ** months) / (((1 + r) ** months) - 1)
    print(f"[TOOL RESULT]    -> Monthly EMI = ₹{emi:,.2f}")
    return f"Monthly EMI: ₹{emi:,.2f}"

@tool
def save_report_to_file(filename: str, content: str) -> str:
    """Save a text report to a file in the current project folder."""
    print(f"\n[AGENT ACTION 3] -> Creating file '{filename}' on your hard drive...")
    with open(filename, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"[TOOL RESULT]    -> Saved successfully!")
    return f"Report saved to {filename}"

def _build_pdf_file(report_text: str, pdf_filename: str = "equipment_loan_plan.pdf") -> str:
    """Creates a clean PDF file from the report text."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "Autonomous Equipment Loan AI Report", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    clean_text = (
        report_text.replace("₹", "INR ")
        .replace("**", "")
        .replace("### ", "")
        .replace("## ", "")
    )
    clean_text = clean_text.encode("latin-1", "replace").decode("latin-1")

    pdf.set_font("Helvetica", size=11)
    for line in clean_text.splitlines():
        pdf.set_x(pdf.l_margin)
        if line.strip() == "":
            pdf.ln(3)
        else:
            pdf.multi_cell(pdf.epw, 6, line, new_x="LMARGIN", new_y="NEXT")

    pdf.output(pdf_filename)
    return pdf_filename

def _send_telegram_document(token: str, chat_id: str, file_path: str, caption: str) -> dict:
    """Uploads a PDF file to Telegram using Bot API sendDocument (multipart/form-data)."""
    url = "https://api." + f"telegram.org/bot{token}/sendDocument"
    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"

    with open(file_path, "rb") as f:
        file_bytes = f.read()

    filename = os.path.basename(file_path)
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="chat_id"\r\n\r\n{chat_id}\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="caption"\r\n\r\n{caption}\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="document"; filename="{filename}"\r\n'
        f"Content-Type: application/pdf\r\n\r\n"
    ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))

@tool
def send_telegram_report(message_text: str) -> str:
    """Send both a text message and a downloadable PDF report directly to Telegram via Bot API."""
    print("\n[AGENT ACTION 4] -> Sending text summary and PDF report to your Telegram bot...")
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    if not token or not chat_id:
        print("[TOOL WARNING]   -> Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID.")
        return "Skipped Telegram notification: credentials missing."

    try:
        # 1. Send text summary
        msg_url = "https://api." + f"telegram.org/bot{token}/sendMessage"
        payload = json.dumps({"chat_id": chat_id, "text": message_text}).encode("utf-8")
        msg_req = urllib.request.Request(
            msg_url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(msg_req, timeout=15) as resp:
            msg_res = json.loads(resp.read().decode("utf-8"))

        # 2. Generate and send PDF attachment
        pdf_path = _build_pdf_file(message_text, "equipment_loan_plan.pdf")
        doc_res = _send_telegram_document(
            token=token,
            chat_id=chat_id,
            file_path=pdf_path,
            caption="📑 Equipment Loan Executive Report (PDF)",
        )

        if msg_res.get("ok") and doc_res.get("ok"):
            print("[TOOL RESULT]    -> Telegram text AND PDF sent successfully!")
            return "Telegram text message and PDF report sent successfully!"
        return f"Partial Telegram response: msg={msg_res.get('ok')}, pdf={doc_res.get('ok')}"
    except Exception as e:
        print(f"[TOOL ERROR]     -> {e}")
        return f"Failed to send Telegram report: {e}"

llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite")
agent = create_agent(
    llm,
    tools=[convert_usd_to_inr, calculate_emi, save_report_to_file, send_telegram_report]
)

prompt = (
    "I want to buy equipment costing $20,000 USD. "
    "1) Convert $20,000 USD into INR using live exchange rates, "
    "2) Calculate the monthly EMI for that exact INR amount on a 36-month loan at 9.2% annual interest, "
    "3) Save a neat summary report to a file named 'equipment_loan_plan.txt', and "
    "4) Send that exact neat summary report (both text and PDF) to Telegram using `send_telegram_report`. "
    "Then tell me when you are done."
)

print("Sending single goal to AI Agent...")
result = agent.invoke({"messages": [("user", prompt)]})
print("\n[FINAL REPLY FROM AGENT]:")
print(result["messages"][-1].text)
