#!/bin/bash
# The collector's response and SSH stderr are private. Release only validated JSON.
set +x
set -euo pipefail
export LC_ALL=C
reject() { printf '%s\n' 'Diagnostic transport or validation failed.' >&2; exit 1; }
[[ $# == 1 ]] || reject
case "$1" in build|system|release|health|all) module=$1 ;; *) reject ;; esac
[[ ${DIAG_HOST-} =~ ^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$ ]] || reject
[[ ${DIAG_PORT-} =~ ^[1-9][0-9]{0,4}$ ]] && (( 10#$DIAG_PORT <= 65535 )) || reject
# One externally verified Ed25519 key for the fixed alias. No wildcard host pins.
[[ ${DIAG_KNOWN_HOST-} =~ ^ekiden-diagnostics\ ssh-ed25519\ [A-Za-z0-9+/]{68}$ ]] || reject
[[ -n ${DIAG_SSH_KEY-} && -d ${RUNNER_TEMP-} ]] || reject
umask 077
tmp=$(/usr/bin/mktemp -d -- "$RUNNER_TEMP/ekiden-diag.XXXXXXXX")
trap '/bin/rm -rf -- "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
printf '%s\n' "$DIAG_SSH_KEY" > "$tmp/key"
printf '%s\n' "$DIAG_KNOWN_HOST" > "$tmp/known_hosts"
unset DIAG_KNOWN_HOST DIAG_SSH_KEY
# Only publicly reachable commit IDs from this exact main revision may be displayed.
# All other well-formed SHAs are visible solely in the private SSH response.
git rev-list --max-count=10000 HEAD > "$tmp/commits" || reject
set +e
/usr/bin/env -i HOME="$tmp" PATH=/usr/bin:/bin LC_ALL=C /usr/bin/timeout -k 2s 45s \
    /usr/bin/ssh -F /dev/null -nT -i "$tmp/key" -p "$DIAG_PORT" -l ekiden-diag \
    -o HostKeyAlias=ekiden-diagnostics -o HostKeyAlgorithms=ssh-ed25519 \
    -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=$tmp/known_hosts" \
    -o GlobalKnownHostsFile=/dev/null -o UpdateHostKeys=no -o VerifyHostKeyDNS=no \
    -o BatchMode=yes -o PreferredAuthentications=publickey -o IdentitiesOnly=yes \
    -o IdentityAgent=none -o ClearAllForwardings=yes -o ForwardAgent=no \
    -o ConnectionAttempts=1 -o ConnectTimeout=6 -o ServerAliveInterval=5 -o ServerAliveCountMax=2 \
    -- "$DIAG_HOST" "diagnose-$module" 2>/dev/null | \
    /usr/bin/python3 -IB ops/diagnostic_public.py "$module" "$tmp/commits" > "$tmp/summary"
status=("${PIPESTATUS[@]}")
set -e
[[ ${status[0]} == 0 && ${status[1]} == 0 ]] || reject
/bin/cat -- "$tmp/summary"
