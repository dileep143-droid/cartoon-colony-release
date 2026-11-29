#!/usr/bin/env bash
# ig_slot.sh HH:MM  (29 Nov 2026) - wait on the GitHub runner until today's IST slot, then post 1 Reel per account.
# Skips the slot (Reel stays in the queue for tomorrow) if it is more than 150 min late or after 22:30 IST - never night posts.
# env: DRY, LANGS (space list), IG_TE / IG_HI / IG_EN, R2 secrets
SLOT="$1"
if [ -n "$SKIP_BEFORE" ] && [ "${SLOT/:/}" -lt "${SKIP_BEFORE/:/}" ]; then echo "RESULT slot $SLOT skipped (manual run: skip_before $SKIP_BEFORE)"; exit 0; fi
T=$(date -d "$(TZ=Asia/Kolkata date +%F) $SLOT +0530" +%s); N=$(date +%s)
if [ "$N" -lt "$T" ]; then echo "waiting $(( (T-N)/60 )) min for $SLOT IST"; sleep $((T-N)); fi
N=$(date +%s); LATE=$(( (N-T)/60 )); HM=$(TZ=Asia/Kolkata date +%H%M)
if [ "$LATE" -gt 150 ] || [ "$HM" -gt 2230 ]; then echo "RESULT slot $SLOT skipped: $LATE min late (now $HM IST)"; exit 0; fi
echo "slot $SLOT IST: posting now ($LATE min after the slot)"
for L in ${LANGS:-te hi en}; do
  case "$L" in te) V=IG_TE;; hi) V=IG_HI;; en) V=IG_EN;; *) echo "unknown $L"; continue;; esac
  if [ -z "${!V}" ]; then echo "RESULT $L no token (secret $V empty) - skipped"; continue; fi
  IG_TOKEN="${!V}" PER_RUN=1 python ig_daily.py "$L" || echo "RESULT $L post failed (see above) - next account"
done
