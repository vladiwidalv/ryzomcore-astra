#!/bin/bash
# Linux equivalent of leveldesign_dev.bat for the quick start in the ryzom container
cd /srv/ryzom
. /srv/ryzom/.nel/path_config.sh
export PATH="$RC_TOOLS_DIRS_RELEASE:$PATH"
cd code/nel/tools/build_gamedata
P="common/gamedev common/data_common common/data_shard common/leveldesign common/exedll common/cfg shard/data_shard shard/data_language shard/data_leveldesign shard/data_game_share"
date
for s in 1_export 2_build 3_install; do python3 $s.py -ipj $P; echo "$s EXIT=$?"; done
for s in b1_client_dev b2_shard_data b3_shard_dev; do python3 $s.py; echo "$s EXIT=$?"; done
date
echo LD_DONE
