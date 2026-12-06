# Refund Approval Agent

A LangGraph workflow that handles customer refund requests. AI agents read the request and write the reply, plain code applies the company rule, and refunds above a limit pause for a manager's approval before anything is sent.

## How it works

```mermaid
flowchart LR
    S[Customer message] --> R[Reader]
    R --> U[Rules]
    U -- amount missing --> P[Reply]
    U -- up to $50 --> P
    U -- over $50 --> M[Manager approval]
    M -- yes / no --> P
    P --> E[Reply to customer]
```

| Desk | Type | Job |
| --- | --- | --- |
| Reader | AI (Gemini) | Reads the message and extracts the amount and the reason as JSON |
| Rules | Plain code | Applies the company rule: amount missing → ask the customer; up to $50 → approve; over $50 → manager |
| Manager | Human | The workflow pauses and waits for a person to approve or reject |
| Reply | AI (Gemini) | Writes a short reply that states only the decision |

### LangGraph concepts used

- **State:** `RefundCase`, the folder that travels between desks and collects each desk's results.
- **Nodes:** the four desks.
- **Edges:** the arrows between desks, including a conditional edge after the rules desk.
- **Human in the loop:** `interrupt()` pauses the flow at the manager desk; `Command(resume=...)` continues it with the manager's answer. A checkpointer stores the paused case.

### Safety features

- A missing or unreadable amount is never auto-approved; the customer is asked for the amount.
- The approval rule is plain code, not AI, so it always behaves the same way.
- The reply agent is told to state only the decision and promise nothing else.
- If a Gemini request fails, the user gets a polite handoff message instead of a crash.

## How to run

Requires Python 3.10 or later and a Gemini API key from Google AI Studio.

1. Clone the repository and open the folder.
2. Create and turn on a virtual environment:
   `python3 -m venv .venv` then `source .venv/bin/activate`
3. Install the libraries:
   `pip install langgraph openai python-dotenv`
4. Create a file called `.env` containing:
   `LLM_API_KEY=your-gemini-key`
5. Run it:
   `python refund_agent.py`

`PRETEND_MODE = True` (at the top of `refund_agent.py`) runs the whole workflow without calling Gemini, using simple stand-ins for the AI desks. Set it to `False` to use Gemini.

Example messages: "I was charged twice, refund my $40" (approved), "I was charged twice" (asks for the amount), "Please refund 120 dollars" (manager review).

## Limitations

- The amount the customer states is trusted; it is not checked against billing records.
- Each run handles one message; the customer cannot reply with the missing amount in the same conversation.
- Paused cases are kept in memory only, so they are lost when the program ends.
- The $50 limit is fixed in the code.

## Next steps

- Add a verify desk that checks the claim against billing records.
- Let the customer reply with the missing amount in the same conversation.
- Store paused cases in a database so a manager can approve them later.
- Add a simple web page for the manager's approval queue.