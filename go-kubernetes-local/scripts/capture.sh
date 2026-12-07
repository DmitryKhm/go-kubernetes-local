#!/usr/bin/env bash
# Capture a real xterm showing a command and its actual output; no synthetic UI.
set -euo pipefail
dest=$1
shift
mkdir -p "$(dirname "$dest")"
export DISPLAY=:98
title="evidence-$(basename "$dest")"
script="$(mktemp)"
done_file="${script}.done"
printf '#!/usr/bin/env bash\nset +e\n' > "$script"
printf 'printf "%%s\\n" %q\n' "$ $*" >> "$script"
printf '%q ' "$@" >> "$script"
printf '\nrc=$?\nprintf "\\nExit code: %%s\\n" "$rc"\n' >> "$script"
printf 'printf "%%s" "$rc" > %q\nsleep 30\n' "$done_file" >> "$script"
xterm -title "$title" -fa 'DejaVu Sans Mono' -fs 12 -geometry 142x32 -e bash "$script" &
pid=$!
window=''
for i in {1..30}; do window=$(xdotool search --name "^${title}$" 2>/dev/null | head -1 || true); [[ -n "$window" ]] && break; sleep .1; done
if [[ -z "$window" ]]; then echo "xterm capture failed" >&2; kill "$pid" || true; exit 1; fi
for i in {1..300}; do [[ -f "$done_file" ]] && break; sleep .1; done
if [[ ! -f "$done_file" ]]; then echo "command did not finish before capture" >&2; kill "$pid" || true; exit 1; fi
sleep .3
xwd -silent -id "$window" | convert xwd:- "$dest"
kill "$pid" 2>/dev/null || true
wait "$pid" 2>/dev/null || true
rm -f "$script" "$done_file"
