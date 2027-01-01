import os
import urllib.request
import json
from dotenv import load_dotenv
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

@tool
def send_telegram_message(message_text: str) -> str:
    """Send the final equipment loan summary report directly to Telegram via Bot API."""
    print("\n[AGENT ACTION 4] -> Sending summary report to your Telegram bot...")
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    if not token or not chat_id:
        print("[TOOL WARNING]   -> Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID.")
        return "Skipped Telegram notification: credentials missing."

    url = "https://api." + f"telegram.org/bot{token}/sendMessage"
    payload = json.dumps({"chat_id": chat_id, "text": message_text}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("ok"):
                print("[TOOL RESULT]    -> Telegram notification sent successfully!")
                return "Telegram notification sent successfully!"
            return f"Telegram API error: {data}"
    except Exception as e:
        print(f"[TOOL ERROR]     -> {e}")
        return f"Failed to send Telegram message: {e}"

llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite")
agent = create_agent(
    llm,
    tools=[convert_usd_to_inr, calculate_emi, save_report_to_file, send_telegram_message]
)

prompt = (
    "I want to buy equipment costing $20,000 USD. "
    "1) Convert $20,000 USD into INR using live exchange rates, "
    "2) Calculate the monthly EMI for that exact INR amount on a 36-month loan at 9.2% annual interest, "
    "3) Save a neat summary report to a file named 'equipment_loan_plan.txt', and "
    "4) Send that exact neat summary report to Telegram using `send_telegram_message`. "
    "Then tell me when you are done."
)

print("Sending single goal to AI Agent...")
result = agent.invoke({"messages": [("user", prompt)]})
print("\n[FINAL REPLY FROM AGENT]:")
print(result["messages"][-1].text)
