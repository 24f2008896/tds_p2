# TDS P2 Agent Starter (Gemini free-tier) — START HERE

You opened `22f2000145/tds-p2-agent-kit` as reference. That repo has NO agent code,
only spec + tests. This starter gives you everything to run.

## Files
- `agent.py` — full agent (guard, approvals, 9 tools, worker, Gemini loop, owner cmds)
- `setup.py` — one-time Telegram login -> `secrets/tg.session`
- `.env.example` — copy to `.env`, fill keys
- `requirements.txt`, `tg-agent.service`, `scripts/server.sh`
- `BUILDER-PROMPT.md` — paste to your AI coder to harden solving logic
- `CHECKLIST.md` — test order

## 1. Laptop setup (10 min)
```bash
git init -b main
# copy these starter files in, OR: git clone <kit> then overwrite agent.py/setup.py with these
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# fill .env: TG_API_ID/HASH from my.telegram.org, GEMINI_API_KEY from aistudio.google.com, MODEL=gemini-2.5-flash
python setup.py
# type login code from Telegram app IN TERMINAL. Never paste it elsewhere.
```
Send `/start` to `@tdsiitmbot` yourself once.

## 2. Test with kit (clone kit separately for tests)
```bash
git clone https://github.com/22f2000145/tds-p2-agent-kit /tmp/kit
cp -r /tmp/kit/tests ./tests && cp -r /tmp/kit/kit ./kit
.venv/bin/python tests/test_guard.py
.venv/bin/python tests/test_approvals.py
.venv/bin/python tests/test_github.py
.venv/bin/python tests/security_audit.py --no-claude
```

## 3. Live test on laptop
```bash
.venv/bin/python agent.py
# from phone: send /test_agent to @tdsiitmbot -> should get Correct
# check logs/trail.log
```

## 4. Move to 24/7 server (so you can sleep)
Ubuntu VM (AWS t3.micro / GCP e2-micro / Oracle free / old laptop):
```bash
sudo apt update && sudo apt install -y python3-venv git bubblewrap socat
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
sudo timedatectl set-timezone Asia/Kolkata
git clone <your-private-repo> tg-agent && cd tg-agent
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
# scp .env and secrets/ from laptop (never via git):
# scp -i key .env ubuntu@server:~/tg-agent/.env
# scp -i key -r secrets ubuntu@server:~/tg-agent/
sudo cp tg-agent.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now tg-agent
echo ubuntu@YOUR-IP > .server_host
scripts/server.sh status
```
STOP the laptop copy before starting server copy. Only ONE running copy per login.

## 5. Owner controls (in private group 🤖 TDS P2 Agent)
`!status !stop !pause !resume !allow N !block N !trail !selftest !alltests !shutdown confirm`

## Golden rules
- Never paste login code, .env, session, tokens in any chat.
- Keep repo PRIVATE. `.env secrets/ *.session` never in git.
- `STOP_AT=2026-12-25` then terminate VM + revoke tokens.
