#!/bin/sh
cd "$(dirname "$0")" || exit 1
export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
export QC_WIFI=off
exec ./run-coros.sh uio
