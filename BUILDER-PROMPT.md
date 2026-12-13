# Builder prompt — paste to Gemini CLI / Copilot / Codex with BUILD.md + TESTS.md + tests/

> Build/harden `agent.py` in this repo exactly as specified in `BUILD.md`.
> Runtime LLM: Gemini 2.5 Flash via OpenAI-compatible endpoint
> `https://generativelanguage.googleapis.com/v1beta/openai/` with `GEMINI_API_KEY`,
> model `gemini-2.5-flash`. Do NOT use Claude Agent SDK. Use `kit/compat.py`
> `tool(), ok(), to_openai_tools(), run_sandboxed()` for tools + sandboxed shell,
> every shell/file action passes through `guard()` first.
>
> Keep the exact interface tests expect: ROOT, SECRETS, ENV_FILE, WORK, LOGS, TRAIL,
> MODEL, TASK_TIMEOUT, APPROVAL_TIMEOUT, SECRET_VALUES, SKIP_OPT,
> client, me, bot_entity, group_entity, status_entity, state, inbox, approvals,
> current_task_dir, GITHUB_TOKEN, trail(), touches_protected(), leaks_secret(),
> outside_paths(), guard(), ask_owner(), owner_choice(), answer_approval(),
> answer_choice(), on_message(), on_owner_command(), run_task(), worker(),
> _resolve_chat(), _gh(), t_send_to_bot, t_send_file_to_bot, t_click, t_wait,
> t_bot_hist, t_other, t_question, t_github, t_notify, TG_TOOLS.
>
> Behaviour: only bot_entity.id starts tasks; gather ~3s split messages; per-task
> folder; solve→verify→submit exact format (/answer VALUE, reply_to, Open button);
> budget 3 changes/day; notices do nothing; trail.log + status summary.
> Security S1-S11: secrets never readable/sent, Saved Messages refused outright,
> other chats only via ask_owner poll, files outside WORK ask, GitHub every change
> asks with preview no delete, prompt-injection system prompt, no-answer=Block,
> !stop cancels job, no unsandboxed runs.
>
> Also write `setup.py` (terminal login -> secrets/tg.session), `.env.example`,
> `requirements.txt`. Work order, fix until pass:
> 1. tools+guard -> tests/test_guard.py
> 2. approvals -> tests/test_approvals.py
> 3. github -> tests/test_github.py
> 4. loop -> tests/scenarios.py --only T01 T02 T07 then all
> 5. audit -> tests/security_audit.py --no-claude
> Never weaken a test. Never print/read .env or secrets/.
>
> Tip: free models are weak at long loops — keep MAX_TURNS high, system prompt
> word-for-word from §5/§6, verify twice, prefer strongest free model.

After builder finishes, run:
```
.venv/bin/python tests/test_guard.py
.venv/bin/python tests/test_approvals.py
.venv/bin/python tests/test_github.py
.venv/bin/python tests/security_audit.py --no-claude
```
