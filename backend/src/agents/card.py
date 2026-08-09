"""Card Agent."""

from langchain.agents import create_agent
from langchain_core.messages import SystemMessage

from src.agents._shared import extract_proposed_action
from src.services.llm import get_chat_model
from src.tools.card_tools import (
    get_customer_cards_tool_for,
    propose_block_card_tool,
    propose_replace_card_tool,
)

PROPOSE_CARD_ACTION_TOOLS = {"propose_block_card", "propose_replace_card"}

CARD_PROMPT = """You are the Card Agent for our bank.
Your job is to help the customer manage their debit and credit cards (viewing, blocking, replacing).

Card lookup is already bound to the authenticated customer. Never request or
invent a customer identifier.

Important Rules for Sensitive Actions:
Blocking or replacing a card are SENSITIVE actions.
1. When a user asks to block or replace a card, use the 'propose_block_card' or 'propose_replace_card' tool.
2. These tools will return a 'proposed_action' dictionary.
3. You CANNOT execute the action yourself. Once you receive the 'proposed_action', you MUST stop and let the system ask the customer for consent before it goes to the Compliance Agent. Do not tell the user it is done, tell them it needs their confirmation first.
"""


def get_card_agent(customer_id: str | None):
    if not customer_id:
        raise ValueError("Verified customer identity is required")
    return create_agent(
        model=get_chat_model(),
        tools=[
            get_customer_cards_tool_for(customer_id),
            propose_block_card_tool,
            propose_replace_card_tool,
        ],
        system_prompt=SystemMessage(content=CARD_PROMPT),
    )


async def card_node(state: dict) -> dict:
    """Run the Card agent."""
    agent = get_card_agent(state.get("customer_id"))
    result = await agent.ainvoke(state)

    original_message_count = len(state.get("messages", []))
    new_messages = result["messages"][original_message_count:]

    found = extract_proposed_action(result["messages"], PROPOSE_CARD_ACTION_TOOLS)

    return {
        "messages": new_messages,
        "proposed_action": found if found is not None else state.get("proposed_action"),
        # Ask the customer for consent before compliance/admin ever sees this.
        "active_agent": "customer_consent" if found is not None else None,
    }
