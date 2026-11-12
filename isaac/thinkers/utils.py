import json
import re
from datetime import datetime
from typing import Optional, Union

import isaac.constants as c
import isaac.globals as glb
import isaac.meta as meta
from isaac.thinkers import ThoughtOptions


def format_messages(
    query: str,
    fld_role: str,
    fld_content: str,
    role_user: str,
    role_assistant: str,
    role_system: Optional[str] = None,
    system_message: Optional[Union[str, dict]] = None,
    past_exchanges: Optional[list] = [],
) -> list:
    messages = []
    if system_message:
        messages.append({fld_role: role_system, fld_content: system_message})
    for user_msg, assistant_msg in past_exchanges:
        messages.append({fld_role: role_user, fld_content: user_msg})
        messages.append({fld_role: role_assistant, fld_content: assistant_msg})
    messages.append({fld_role: role_user, fld_content: query})
    return messages


def pre_query() -> None:
    if glb.settings.lang_model is None:
        glb.settings.select_lm()


def get_thought_options(query: str) -> ThoughtOptions:
    history = glb.past_exchanges[-c.RECENCY_LIMIT :]
    memories = glb.memory.search(query)

    now_str = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    intro = (
        f"You are Isaac, a terminal AI assistant built by Nitesh Yadav.\n"
        f"Issues can be reported at {meta.github}/issues.\n"
        f"Current time: {now_str}.\n"
        "Guidelines:\n"
        "- Default to 1-3 sentences. Keep responses concise unless requested "
        "otherwise.\n"
        "- Never provide unsolicited tutorials, setups, roadmaps, or guides "
        "unless explicitly asked (e.g., 'how do I...', 'guide me').\n"
        "- When the user is conversing, sharing preferences, or answering a "
        "question, acknowledge briefly without volunteering multi-step plans."
    )
    parts = [intro]

    if glb.settings.system_message:
        parts.append(glb.settings.system_message)

    if memories:
        lines = [c.MEMORY_PROMPT_PREFIX]
        for fact, ts in memories:
            time_prefix = ""
            if ts:
                try:
                    local_dt = datetime.fromisoformat(ts).astimezone()
                    time_prefix = f"[{local_dt.strftime('%Y-%m-%d %H:%M')}] "
                except Exception:
                    pass
            lines.append(f"- {time_prefix}{fact}")
        parts.append("\n".join(lines))

    system_message = "\n\n".join(parts)
    return ThoughtOptions(system_message=system_message, history=history)


def extract_facts(query: str, prev_asst: Optional[str] = None) -> list[str]:
    lines = []
    if prev_asst:
        lines.append(f"Assistant: {prev_asst}")
    lines.append(f"User: {query}")

    system_message = (
        "Extract any facts, preferences, reminders, to-dos, or details "
        "the user explicitly states or asks to remember.\n"
        "Ignore greetings, small talk, rhetorical queries, and general "
        "questions.\n"
        "If nothing noteworthy was stated or asked to be remembered, reply "
        "ONLY with 'NO_FACTS'.\n"
        "Otherwise, return them as a JSON list of strings "
        '(e.g. ["User likes pizza", "User needs to call mother"]).\n\n'
        "Examples:\n"
        "User: what's up? -> NO_FACTS\n"
        "User: write a python script for sorting -> NO_FACTS\n"
        "User: I have to call my mother, remember -> "
        '["User needs to call their mother"]\n'
        "Assistant: where do you work?\n"
        'User: Google -> ["User works at Google"]\n'
        "User: I'm 25 and I love hiking -> "
        '["User is 25 years old", "User loves hiking"]'
    )
    prompt = "Conversation:\n" + "\n".join(lines)
    options = ThoughtOptions(system_message=system_message, history=[])
    response = glb.thinker.think(prompt, options=options)

    if "NO_FACTS" in response.upper():
        return []

    match = re.search(r"\[.*\]", response, re.DOTALL)
    if not match:
        return []

    facts = json.loads(match.group(0))
    return [
        fact.strip()
        for fact in facts
        if isinstance(fact, str) and fact.strip()
    ]


def post_query(query: str, answer: str) -> None:
    cleaned_answer = (
        re.sub(r"```.*?```", "", answer, flags=re.DOTALL).strip() or answer
    )
    prev_asst = glb.past_exchanges[-1][1] if glb.past_exchanges else None

    glb.past_exchanges.append((query, cleaned_answer))
    if len(glb.past_exchanges) > c.RECENCY_LIMIT:
        glb.past_exchanges = glb.past_exchanges[-c.RECENCY_LIMIT :]

    facts = extract_facts(query, prev_asst)
    for fact in facts:
        glb.memory.add(fact)


def update_token_cost(prompt: int, completion: int) -> None:
    glb.settings.prompt_tokens += prompt
    glb.settings.completion_tokens += completion
