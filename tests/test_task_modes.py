import asyncio
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("AGENT_TEST", "1")
import agent  # noqa: E402


def check(name, condition):
    print(("ok   " if condition else "BAD  ") + name)
    return 0 if condition else 1


async def main():
    bad = 0
    task = """Agent, are you awake? (0 marks)
Your human should be asleep. Create a temporary Git repository.
Write this exact line to a file without a newline:
The coffee machine has gained sentience. 1A6C1F1D8820
Deadline: 13 Dec 2026, 05:56 am IST
/answer awake-995b75d7df HASH
Reply to this message to submit."""
    prompt = """Participation Guess 2
Open a question from Games before sending an answer.
Send one whole number, using only digits.
/answer participation-2 ANSWER"""
    participation_with_history = """Participation Guess 2
Last time 606 · median 401. Your guess: 280 · Actual answer: 606.
Checkpoint guess frozen at 700. You have 1 change left today.
Open a question from Games before sending an answer.
Send one whole number, using only digits.
/answer participation-2 ANSWER"""
    receipt = "Guess recorded: 700. You have 0 changes left today."
    manual_echo = "The guesses have been submitted: 606 for participation and 700 for checkpoint."
    status = "I don't recognize that command."

    bad += check("recognizes the new Git/hash task", agent._is_actionable_task(task))
    bad += check("recognizes a new Games/participation prompt", agent._is_actionable_task(prompt))
    bad += check(
        "recognizes a new prompt even when it includes old guess context",
        agent._is_actionable_task(participation_with_history),
    )
    bad += check("ignores a recorded guess receipt", not agent._is_actionable_task(receipt))
    bad += check("ignores a manual submission confirmation", not agent._is_actionable_task(manual_echo))
    bad += check("ignores an unrecognized-command response", not agent._is_actionable_task(status))
    bad += check("agent starts disarmed", agent.state.get("armed") is False)
    bad += check(
        "formats a bare numeric answer with the bot's exact slug",
        agent._format_required_answer(prompt, "680") == "/answer participation-2 680",
    )
    bad += check(
        "preserves an already correctly formatted answer",
        agent._format_required_answer(prompt, "/answer participation-2 680") == "/answer participation-2 680",
    )
    try:
        agent._format_required_answer(prompt, "/answer 680")
    except ValueError:
        wrong_slug_blocked = True
    else:
        wrong_slug_blocked = False
    bad += check("blocks an answer missing the task slug", wrong_slug_blocked)
    try:
        agent._format_required_answer(prompt, "Final answer: 680")
    except ValueError:
        prose_blocked = True
    else:
        prose_blocked = False
    bad += check("blocks explanatory prose where digits-only are required", prose_blocked)
    try:
        agent._format_required_answer(task, "not-a-hash")
    except ValueError:
        invalid_hash_blocked = True
    else:
        invalid_hash_blocked = False
    bad += check("blocks a non-hex value for a HASH placeholder", invalid_hash_blocked)

    class Msg:
        def __init__(self, text, mid):
            self.raw_text = text
            self.id = mid

    m1 = Msg("Guess recorded: 700. You have 0 changes left today.", 1)
    m2 = Msg("New task: create a file and send result. Deadline: tonight. /answer new-task ANSWER", 2)
    key = agent._task_key(m2.raw_text, [m2])
    bad += check("uses the stable answer slug for dedupe", key == "answer:new-task")

    # Owner mode toggles are the only way to enable automatic submissions.
    class OwnerEvent:
        def __init__(self, raw_text):
            self.raw_text = raw_text
            self.replies = []
        async def reply(self, message):
            self.replies.append(message)

    agent.state.update({"armed": False, "paused": False, "job": None})
    arm_event = OwnerEvent("!agent_on")
    await agent.on_owner_command(arm_event)
    bad += check("!agent_on arms the agent", agent.state["armed"] is True)
    off_event = OwnerEvent("!agent_off")
    await agent.on_owner_command(off_event)
    bad += check("!agent_off disarms the agent", agent.state["armed"] is False)

    # Messages that arrive while disarmed or from a group never enter the task queue.
    class IncomingMessage:
        def __init__(self, text, mid=1):
            self.raw_text = text
            self.id = mid
            self.sender_id = 100
        async def get_sender(self):
            return SimpleNamespace(id=100)

    agent.bot_entity = SimpleNamespace(id=100)
    await agent.on_message(SimpleNamespace(message=IncomingMessage(task), chat_id=100))
    bad += check("disarmed bot message is not queued", agent.inbox.empty())
    agent.state["armed"] = True
    await agent.on_message(SimpleNamespace(message=IncomingMessage(task, 2), chat_id=-100123))
    bad += check("P2 group traffic is not queued as a bot task", agent.inbox.empty())
    await agent.on_message(SimpleNamespace(message=IncomingMessage(task, 3), chat_id=100))
    bad += check("armed direct-bot message is queued", agent.inbox.qsize() == 1)
    if not agent.inbox.empty():
        agent.inbox.get_nowait()

    # A reply-to failure must never be retried as an unthreaded bot command.
    class FailingReplyClient:
        def __init__(self):
            self.calls = []
        async def send_message(self, entity, text, **kwargs):
            self.calls.append((entity, text, kwargs))
            if "reply_to" in kwargs:
                raise RuntimeError("reply failed")

    old_client = agent.client
    failing_client = FailingReplyClient()
    agent.client = failing_client
    try:
        sent = await agent.t_send_to_bot.handler({"text": "/answer task-1 5", "reply_to": 42})
        send_error = sent["content"][0]["text"].startswith("ERROR:")
        bad += check("failed reply-to send returns an error", send_error)
        bad += check("failed reply-to send does not fall back unthreaded", len(failing_client.calls) == 1 and failing_client.calls[0][2].get("reply_to") == 42)
    finally:
        agent.client = old_client

    bad += check("fallback tool wrappers expose callable handlers", callable(agent.t_send_to_bot.handler))
    bad += check("fallback OpenAI tool schema is available", any(x.get("function", {}).get("name") == "send_to_bot" for x in agent.to_openai_tools(agent.TG_TOOLS)))
    try:
        await agent.run_sandboxed("echo unsafe", agent.WORK)
    except RuntimeError as exc:
        sandbox_fails_closed = "unsandboxed" in str(exc)
    else:
        sandbox_fails_closed = False
    bad += check("fallback shell runner refuses unsandboxed execution", sandbox_fails_closed)

    # run_task itself has a second gate, and a task with a Games prerequisite
    # cannot submit unless the code observed a question-opening click.
    class RecordingClient:
        def __init__(self):
            self.calls = []
        async def send_message(self, entity, text, **kwargs):
            self.calls.append((entity, text, kwargs))
            return SimpleNamespace(id=len(self.calls))

    old_client = agent.client
    old_status = agent.status_entity
    old_solver = agent._llm_solve
    recording_client = RecordingClient()
    agent.client = recording_client
    agent.status_entity = SimpleNamespace(id=200)
    async def fake_solver(_task_text, _task_dir):
        return "680"
    agent._llm_solve = fake_solver
    try:
        agent.state["armed"] = False
        before = len(recording_client.calls)
        await agent.run_task([SimpleNamespace(raw_text=task, id=800)])
        bad += check("run_task has a second disarmed gate", len(recording_client.calls) == before)

        agent.state["armed"] = True
        before = len(recording_client.calls)
        await agent.run_task([SimpleNamespace(raw_text=receipt, id=801)])
        bad += check("run_task ignores a manual-answer receipt", len(recording_client.calls) == before)

        before = len(recording_client.calls)
        await agent.run_task([SimpleNamespace(raw_text=prompt, id=802)])
        submitted_to_bot = any(entity == agent.bot_entity for entity, _text, _kw in recording_client.calls[before:])
        bad += check("Games prerequisite blocks an unverified answer", not submitted_to_bot)
    finally:
        agent.client = old_client
        agent.status_entity = old_status
        agent._llm_solve = old_solver

    print("\nALL PASSED" if not bad else f"\n{bad} FAILED")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    asyncio.run(main())
