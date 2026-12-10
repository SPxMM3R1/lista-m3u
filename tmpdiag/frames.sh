#!/bin/bash
# uso: frames.sh ronda
r=$1; mkdir -p f
python3 -c "import json;[print(f'{k}\t{u}') for k,(i,n,u) in enumerate(json.load(open('tmpdiag/tanda1.json')))]" | \
  xargs -P 16 -L 1 bash -c 't=$(date -u +%H%M); timeout 45 ffmpeg -loglevel quiet -y -i "$1" -frames:v 1 -vf scale=480:-1 -q:v 7 "f/r'$r'-$0-$t.jpg" </dev/null || echo "no abre $0"'
