#!/bin/bash
# laptop-side helper. Put server address in .server_host (e.g. ubuntu@1.2.3.4). Never commit it.
HOST_FILE=".server_host"
HOST="${TG_AGENT_HOST:-$(cat $HOST_FILE 2>/dev/null)}"
if [ -z "$HOST" ]; then echo "echo ubuntu@YOUR-SERVER-IP > .server_host"; exit 1; fi
KEY=~/.ssh/tg-agent.pem
CMD=$1
case $CMD in
  status) ssh -i $KEY -o ConnectTimeout=10 $HOST "systemctl is-active tg-agent; systemctl show -p User --value tg-agent; ps -eo args | grep '[a]gent.py' | head" ;;
  logs) ssh -i $KEY $HOST "tail -n 100 ~/tg-agent/logs/run.out; echo ---TRAIL---; tail -n 50 ~/tg-agent/logs/trail.log" ;;
  trail) ssh -i $KEY $HOST "tail -n 25 ~/tg-agent/logs/trail.log" ;;
  restart) ssh -i $KEY $HOST "sudo systemctl restart tg-agent && sleep 2 && systemctl is-active tg-agent" ;;
  stop) ssh -i $KEY $HOST "sudo systemctl stop tg-agent" ;;
  start) ssh -i $KEY $HOST "sudo systemctl start tg-agent" ;;
  deploy) rsync -avz --exclude .venv --exclude secrets --exclude workspace --exclude logs -e "ssh -i $KEY" ./ $HOST:~/tg-agent/ ;;
  ssh) ssh -i $KEY $HOST ;;
  *) echo "usage: scripts/server.sh {status|logs|trail|restart|stop|start|deploy|ssh}" ;;
esac
