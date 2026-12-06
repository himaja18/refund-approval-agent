import os
import re
import json
from typing import TypedDict

import openai
from dotenv import load_dotenv
from openai import OpenAI
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from langgraph.checkpoint.memory import InMemorySaver

load_dotenv()
client = OpenAI(
    api_key=os.getenv("LLM_API_KEY"),
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
)

# True = test the flow without calling Gemini (simple pretend versions of the AI desks)
# False = use Gemini for real
PRETEND_MODE = True

# Company rule: refunds above this amount need a manager
AUTO_APPROVE_LIMIT = 50


# ---------- The folder (state) that travels from desk to desk ----------
class RefundCase(TypedDict, total=False):
    message: str    # what the customer wrote
    amount: float   # how much they want back (0 = not mentioned)
    reason: str     # the real problem
    decision: str   # approved, rejected, needs_manager, or need_amount
    reply: str      # what we send the customer


def ask_gemini(instructions, text):
    response = client.chat.completions.create(
        model="gemini-3.8-flash",
        messages=[
            {"role": "system", "content": instructions},
            {"role": "user", "content": text},
        ],
    )
    return response.choices[0].message.content.strip()


# ---------- Desk 1: Reader (AI) ----------
def reader_agent(case: RefundCase):
    # Job: read the message and fill in amount and reason
    if PRETEND_MODE:
        found = re.search(r"\d+(\.\d+)?", case["message"])
        amount = float(found.group()) if found else 0.0
        return {"amount": amount, "reason": case["message"]}

    instructions = (
        "You read customer refund requests. Reply with only JSON, like this: "
        '{"amount": 40, "reason": "charged twice"}. '
        "If no amount is mentioned, use 0."
    )
    text = ask_gemini(instructions, case["message"])
    text = text.removeprefix("```json").removesuffix("```").strip()  # remove code fences if added
    try:
        data = json.loads(text)
        return {"amount": float(data["amount"]), "reason": str(data["reason"])}
    except (ValueError, KeyError, TypeError):
        # Could not read the reply: treat the amount as unknown, so it is never auto-approved
        return {"amount": 0.0, "reason": "unclear request"}


# ---------- Desk 2: Rules (plain code, no AI) ----------
def rules_desk(case: RefundCase):
    # Job: apply the company rule
    if case["amount"] <= 0:
        return {"decision": "need_amount"}
    if case["amount"] <= AUTO_APPROVE_LIMIT:
        return {"decision": "approved"}
    return {"decision": "needs_manager"}


# ---------- Desk 3: Manager (a real person) ----------
def manager_desk(case: RefundCase):
    # Job: pause the flow and wait for a human yes or no
    answer = interrupt({"amount": case["amount"], "reason": case["reason"]})
    if str(answer).strip().lower() in {"y", "yes"}:
        return {"decision": "approved"}
    return {"decision": "rejected"}


# ---------- Desk 4: Reply (AI) ----------
def reply_agent(case: RefundCase):
    # Job: write the customer a short message that matches the decision
    templates = {
        "approved": f"Your refund of ${case['amount']:.2f} has been approved.",
        "rejected": "We reviewed your request and cannot approve this refund. A support agent will contact you.",
        "need_amount": "Thanks for contacting us. How much would you like refunded?",
    }
    if PRETEND_MODE:
        return {"reply": templates[case["decision"]]}

    instructions = (
        "You write short, polite replies to telecom customers about refund requests. "
        "Say exactly what the decision note says. Do not promise anything else."
    )
    note = f"Customer message: {case['message']}\nDecision note: {templates[case['decision']]}"
    return {"reply": ask_gemini(instructions, note)}


# ---------- The sign after the rules desk (conditional edge) ----------
def after_rules(case: RefundCase):
    if case["decision"] == "needs_manager":
        return "manager"
    return "reply"


# ---------- Build the flowchart ----------
builder = StateGraph(RefundCase)
builder.add_node("reader", reader_agent)
builder.add_node("rules", rules_desk)
builder.add_node("manager", manager_desk)
builder.add_node("reply", reply_agent)

builder.add_edge(START, "reader")
builder.add_edge("reader", "rules")
builder.add_conditional_edges("rules", after_rules, ["manager", "reply"])
builder.add_edge("manager", "reply")
builder.add_edge("reply", END)

graph = builder.compile(checkpointer=InMemorySaver())  # the checkpointer lets the flow pause and resume


# ---------- Run one case ----------
if __name__ == "__main__":
    config = {"configurable": {"thread_id": "case-1"}}  # an ID for this folder
    message = input("Customer message: ")
    try:
        result = graph.invoke({"message": message}, config)

        if "__interrupt__" in result:  # the flow paused at the manager desk
            details = result["__interrupt__"][0].value
            print(f"\nManager review needed: ${details['amount']:.2f} for '{details['reason']}'")
            answer = input("Approve this refund? (yes/no): ")
            result = graph.invoke(Command(resume=answer), config)

        print("\nAmount:", result["amount"])
        print("Decision:", result["decision"])
        print("Reply to customer:", result["reply"])
    except openai.APIError:
        print("Sorry, the assistant is busy right now. A support agent will contact you.")