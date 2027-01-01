#!/bin/bash
# Ryzom Core Astra pilot: start or stop the web stack and the shards inside the "ryzom" container.
#   ryzom-astra-ctl.sh start|stop|status
set -u
C=ryzom
ex()  { docker exec "$C" bash -lc "$1"; }
exr() { docker exec -u root "$C" bash -lc "$1"; }
firewall() {
	for port in 9040 9041 9042; do
		iptables -C INPUT -p tcp --dport $port ! -i lo -j DROP 2>/dev/null || iptables -I INPUT -p tcp --dport $port ! -i lo -j DROP
	done
}
# servdash keeps the last state: after a stop (F8) its services must be started again with F7
start_all() { sleep 3; ex "tmux send-keys -t $1 F7"; }
wait_port() { for i in $(seq 1 60); do ss -ltn | grep -q ":$1 " && return 0; sleep 2; done; return 1; }
case "${1:-}" in
start)
	firewall
	docker start "$C" >/dev/null
	exr 'mkdir -p /tmp/ryzom-runtime && chown ryzom:ryzom /tmp/ryzom-runtime && chmod 700 /tmp/ryzom-runtime && mkdir -p /var/run/mysqld && ln -sf /tmp/ryzom-runtime/ryzomcore_mysql_9040.sock /var/run/mysqld/mysqld.sock'
	ex 'tmux has-session -t web 2>/dev/null || tmux new-session -d -s web -x 200 -y 50 "bash /srv/ryzom/web_on.sh"'
	start_all web
	wait_port 9040 || { echo "MariaDB did not start"; exit 1; }
	wait_port 9042 || { echo "nginx did not start"; exit 1; }
	ex 'tmux has-session -t unifier 2>/dev/null || tmux new-session -d -s unifier -x 200 -y 50 "bash /srv/ryzom/shard_unifier.sh"'
	start_all unifier
	wait_port 46993 || { echo "login service did not start"; exit 1; }
	ex 'tmux has-session -t mainland 2>/dev/null || tmux new-session -d -s mainland -x 200 -y 60 "bash /srv/ryzom/shard_mainland.sh"'
	start_all mainland
	for i in $(seq 1 90); do ss -lun | grep -q ':47911 ' && break; sleep 2; done
	echo started
	;;
stop)
	# the mainland first, so that the characters are saved while the unifier is still there
	# stop_all waits until every service has exited by itself, so the EGS saves the characters
	for d in mainland unifier web; do
		ex "timeout 320 python3 /srv/ryzom/code/deploy/tools/servdash_call.py stop_all '{\"dashboard\":\"$d\",\"wait_seconds\":300}'" 2>/dev/null \
			|| ex "tmux send-keys -t $d F8" 2>/dev/null
	done
	sleep 3
	ex 'tmux kill-server' 2>/dev/null || true
	echo stopped
	;;
status)
	ex 'tmux ls' 2>/dev/null; ss -lun | grep -E ':(4791[12]|4291[12]) ' | awk '{print $4}'
	;;
*) echo "usage: $0 start|stop|status"; exit 2 ;;
esac
