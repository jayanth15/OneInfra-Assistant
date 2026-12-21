import logging
import re

from sqlmodel import Session

from app.agents.materials import AgentDeps, agent, normalize_output
from app.core.config import settings
from app.core.database import engine
from app.messaging.sender import whatsapp_sender
from app.messaging.templates import render_reply
from app.services.conversation_service import (
    add_message,
    ensure_contact,
    ensure_conversation,
)
from app.sessions.models import Session as ChatSession
from app.sessions.store import session_store
from app.workflows.models import WorkflowSummary

logger = logging.getLogger(__name__)

ACTIVATION_PHRASES = {"oneinfra ai"}
DEACTIVATION_PHRASES = {"stop ai", "stopai", "end ai", "end chat", "bye ai"}
SIMPLE_GREETINGS = {
    "hi", "hii", "hiii", "hello", "hey", "vanakkam", "namaste",
    "hai", "start", "good morning", "good afternoon", "good evening",
}

GREETING = (
    "\U0001f69b *{brand} on WhatsApp!* Vanakkam {name}, I can help you with M-Sand, P-Sand, "
    "blue-metal aggregates and WMM \u2014 prices, delivery to your area in Chennai, and "
    "enquiries. Say *stop ai* to reach a human. I'll auto-sleep after {mins} min idle."
)
FOLLOW_UP = (
    "Tell me which material you need \u2014 M-Sand, P-Sand, 20mm jelly, WMM or any other "
    "grade \u2014 and your delivery area in Chennai. I can share prices, check delivery, "
    "and raise a quote enquiry."
)
GOODBYE = "\U0001f44b *AI mode off.* You're back with the human now. Send any message to chat with me again."
EXPIRED = "\u23f1\ufe0f *AI session ended* after {mins} min idle. Send any message to chat again."


def _is_simple_greeting(text: str) -> bool:
    normalized = re.sub(r"[^\w\s]", "", text.lower())
    return " ".join(normalized.split()) in SIMPLE_GREETINGS


def _save_message(conversation_id: int, role: str, content: str) -> None:
    with Session(engine) as session:
        add_message(
            session,
            conversation_id,
            role=role,
            content=content,
            direction="outbound" if role == "assistant" else "inbound",
        )


class AssistantWorkflow:
    summary = WorkflowSummary(
        id="whatsapp-materials-assistant",
        name="WhatsApp Materials Assistant",
        description="Auto-starting conversational assistant for construction material prices, delivery, enquiries, and complaints.",
        trigger="Gupshup inbound text webhook (any message)",
        status="active",
        tools=["materials"],
    )

    async def notify_expired(self, phone: str) -> None:
        await whatsapp_sender.send_text(phone, EXPIRED.format(mins=settings.session_idle_minutes))

    async def _send_and_record(self, conversation_id: int, destination: str, text: str) -> None:
        await whatsapp_sender.send_text(destination, text)
        _save_message(conversation_id, "assistant", text)

    async def _send_first_contact_messages(
        self, destination: str, conversation_id: int, sender_name: str
    ) -> None:
        with Session(engine) as session:
            from app.services.catalog import get_company_info

            info = get_company_info(session)
        intro = info.get("intro_message") or GREETING.format(
            brand=info.get("name") or "OneInfra",
            name=sender_name or "there",
            mins=settings.session_idle_minutes,
        )
        follow_up = info.get("follow_up_message") or FOLLOW_UP
        for text in (intro, follow_up):
            if not text or not text.strip():
                continue
            try:
                await self._send_and_record(conversation_id, destination, text)
            except Exception:
                logger.exception("Failed to send first-contact message to %s", destination)

    async def _run_agent(self, session: ChatSession, text: str, phone: str) -> str:
        async with session.lock:
            prompt = f"{text}\n\n(User name: {session.name})" if session.name else text
            result = await agent.run(
                prompt,
                deps=AgentDeps(phone=phone),
                message_history=session.history or None,
            )
            session.history = result.all_messages()[-settings.session_max_history :]
            return render_reply(result.output)

    async def handle_message(self, destination: str, sender_name: str, text: str) -> None:
        with Session(engine) as session:
            from app.services.catalog import get_company_info

            ai_enabled = get_company_info(session).get("ai_enabled", True)

        normalized = " ".join(text.lower().split())

        # Always record the inbound message (customer -> us), regardless of
        # whether the AI is active or the user said the activation phrase.
        with Session(engine) as db_session:
            contact = ensure_contact(db_session, destination, sender_name)
            conversation = ensure_conversation(db_session, contact.id)  # type: ignore[arg-type]
            cid = conversation.id
            assert cid is not None
            add_message(
                db_session,
                cid,
                role="user",
                content=text,
                direction="inbound",
            )

            # Add a new customer to the enquiries CRM on their first message.
            from app.services.enquiry_service import ensure_enquiry

            ensure_enquiry(
                db_session,
                phone=destination,
                message=text,
                customer_name=sender_name or (contact.name if contact else ""),
                source="whatsapp",
            )

        if not ai_enabled:
            logger.info("AI assistant disabled; recorded message but not replying to %s", destination)
            return

        chat_session = await session_store.get_active(destination)

        if normalized in DEACTIVATION_PHRASES:
            if chat_session is not None:
                await session_store.end(destination)
                await whatsapp_sender.send_text(destination, GOODBYE)
            return

        is_new_session = False

        # Optional explicit trigger: "oneinfra ai" restarts the session, and
        # "oneinfra ai <question>" starts fresh with that question.
        if normalized in ACTIVATION_PHRASES or normalized.startswith("oneinfra ai "):
            first_prompt = ""
            if normalized.startswith("oneinfra ai "):
                first_prompt = text.strip()[len("oneinfra ai "):].strip()
            chat_session = await session_store.start(destination, sender_name)
            is_new_session = True
            if not first_prompt:
                await self._send_first_contact_messages(destination, cid, sender_name)
                return
            text = first_prompt
        elif chat_session is None:
            # No trigger word needed: any inbound message auto-starts the AI.
            chat_session = await session_store.start(destination, sender_name)
            is_new_session = True

        if is_new_session:
            await self._send_first_contact_messages(destination, cid, sender_name)
            if _is_simple_greeting(text):
                return

        chat_session.touch()

        try:
            reply = await self._run_agent(chat_session, text, destination)
        except Exception:
            logger.exception("Agent run failed for %s", destination)
            reply = "Sorry, something went wrong on my side. Please try again."

        reply = normalize_output(reply)
        try:
            await self._send_and_record(cid, destination, reply)
        except Exception:
            logger.exception("Failed to send WhatsApp reply to %s", destination)


assistant_workflow = AssistantWorkflow()
