#!/bin/bash
# Ryzom Core Astra: deploy or roll back the Aegus stage 1 content on the cloud VM (Linux Quick Start in Docker).
#   sudo deploy/aegus_deploy.sh install    backup, install into leveldesign, rebuild data, restart the world
#   sudo deploy/aegus_deploy.sh rollback   backup, restore the original leveldesign sources, rebuild data, restart
# Runs on the VM host. The quick start root is /opt/ryzom/root on the host and /srv/ryzom in the "ryzom" container.
set -euo pipefail
CMD="${1:-}"
[ "$CMD" = install ] || [ "$CMD" = rollback ] || { echo "usage: $0 install|rollback"; exit 2; }
HOST_ROOT=/opt/ryzom/root
C=ryzom
cx() { docker exec "$C" bash -lc "$1"; }
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# 1. Stop the world cleanly, so that the characters are saved, then back up state and built data
"$HERE/systemd/ryzom-astra-ctl.sh" stop
B=/opt/backups/ryzom-aegus-$CMD-$(date +%Y%m%d-%H%M%S)
mkdir -p "$B/pipeline/install"
(cd "$HOST_ROOT/pipeline/shard_dev" && tar cf "$B/shard_dev_state.tar" mysql mysql_files save_shard_bs save_shard_lgs live ./*.cfg)
cp -a "$HOST_ROOT/pipeline/shard" "$B/pipeline/"
for d in data_leveldesign leveldesign data_language; do cp -a "$HOST_ROOT/pipeline/install/$d" "$B/pipeline/install/"; done
mkdir -p "$B/client_bnp" && cp "$HOST_ROOT"/pipeline/client_patch/bnp/{leveldesign,packedsheets}.bnp "$B/client_bnp/"
(cd "$HOST_ROOT/leveldesign" && git rev-parse HEAD > "$B/leveldesign.rev" && git status --short > "$B/leveldesign.status")
echo "backup: $B"

# 2. Sources: the installer keeps the originals in leveldesign/.astra-aegus-1 and refuses foreign edits
AEGUS=/srv/ryzom/code/astra/leveldesign/aegus.py
if [ "$CMD" = install ]; then
	cx "test -d /srv/ryzom/leveldesign/.astra-aegus-1 || python3 $AEGUS install /srv/ryzom"
	cx "python3 $AEGUS verify /srv/ryzom"
else
	cx "python3 $AEGUS rollback /srv/ryzom"
fi

# 3. Rebuild the leveldesign data (the Linux equivalent of leveldesign_dev.bat), then the client packages
cx "bash /srv/ryzom/code/deploy/leveldesign_build.sh" | grep -aE "EXIT=|LD_DONE"
[ "$CMD" = install ] && cx "python3 $AEGUS verify-ids /srv/ryzom && python3 $AEGUS verify-ids /srv/ryzom --ids /srv/ryzom/pipeline/shard/data_leveldesign/sheet_id.bin"
cx ". /srv/ryzom/.nel/path_config.sh && export PATH=\"\$RC_TOOLS_DIRS_RELEASE:\$PATH\" && cd /srv/ryzom/code/nel/tools/build_gamedata && python3 d1_client_patch.py --bnponly" > /dev/null
if [ -d /opt/ryzom/dist/RyzomAstra/data ]; then
	cp "$HOST_ROOT"/pipeline/client_patch/bnp/{leveldesign,packedsheets}.bnp /opt/ryzom/dist/RyzomAstra/data/
fi

# 4. b3_shard_dev.py regenerated the frontend configs: put the public host name and QUIC certificate back
"$HERE/apply_public_host.sh" | tail -1
"$HERE/systemd/ryzom-astra-ctl.sh" start
echo "done: $CMD. Players must update data/leveldesign.bnp and data/packedsheets.bnp of their client."
