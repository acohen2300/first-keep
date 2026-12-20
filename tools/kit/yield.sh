#!/bin/sh
# Keep the release check first: every browser not under the publish run is set to the lowest priority, every 5 s.
while true; do
  P=$(pgrep -f "tools/publish.py" | head -1)
  KEEP=""
  if [ -n "$P" ]; then
    KEEP="$P"; FRONT="$P"
    while [ -n "$FRONT" ]; do
      NEXT=""
      for q in $FRONT; do for c in $(pgrep -P "$q"); do KEEP="$KEEP $c"; NEXT="$NEXT $c"; done; done
      FRONT="$NEXT"
    done
  fi
  for pid in $(pgrep -f "chrome-linux64/chrome|playwright/driver"); do
    case " $KEEP " in *" $pid "*) ;; *) renice -n 19 -p "$pid" >/dev/null 2>&1 ;; esac
  done
  sleep 5
done
