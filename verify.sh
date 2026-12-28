#!/bin/sh
set -eu
cd "$(dirname "$0")"
for file in *.command *.sh init-coros start-coros-ui wifi-setup; do
    sh -n "$file"
done
python3 -m py_compile *.py send-encoder-event
python3 test-volume.py
python3 test-catalog.py
stage=$(mktemp -d "${TMPDIR:-/tmp}/qc-state.XXXXXX")
trap 'rm -rf "$stage"' EXIT
"${CC:-cc}" -std=c11 -Wall -Wextra -Werror test-sharc.c -o "$stage/test-sharc"
"$stage/test-sharc"
python3 test-wifi.py
node -e '
const html = require("fs").readFileSync("preset-editor.html","utf8");
const code = html.split("<script>")[1].split("</script>")[0];
new Function(code);
if (/loadSample\(|atob\(/.test(code)) throw Error("Unexpected embedded preset");
'
./build-libraries.sh
echo 'Host checks and ARM builds passed.'
