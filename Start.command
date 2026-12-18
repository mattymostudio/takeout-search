#!/bin/sh
cd "$(dirname "$0")" || exit 1
python3 -B search.py || { echo 'Check the error above. Press Return to close.'; read -r answer; }
