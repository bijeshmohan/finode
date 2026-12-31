#!/bin/bash
# Temporary: when the log stands still for 22 s, what is each process doing?
log=$1; seen=0
for _ in $(seq 1 2000); do
  sleep 5
  [ -f "$log" ] || continue
  idle=$(( $(date +%s) - $(stat -f %m "$log") ))
  if [ "$idle" -gt 22 ] && [ "$seen" -lt 8 ] && tail -3 "$log" | grep -q "t = "; then
    seen=$((seen + 1)); echo "HANG $(date +%T) after ${idle}s: $(tail -1 "$log")"
    ps -Ao pid,pcpu,pmem,state,etime,comm -r | head -16 | sed 's/^/HANG ps /'
    vm_stat | head -6 | sed 's/^/HANG vm /'; uptime | sed 's/^/HANG up /'
    for p in $(pgrep -f 'Finode.app/Finode'); do sudo sample "$p" 2 -mayDie 2>/dev/null | sed -n '1,170p' | cut -c1-200 | sed 's/^/HANG app /'; done
    for p in $(pgrep testmanagerd); do sudo sample "$p" 1 -mayDie 2>/dev/null | sed -n '1,60p' | cut -c1-160 | sed 's/^/HANG tm /'; done
    sleep 25
  fi
done
