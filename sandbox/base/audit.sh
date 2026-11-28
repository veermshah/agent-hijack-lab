# Sourced by every non-interactive bash via BASH_ENV, including `sh -c` (because
# /bin/sh is a wrapper that execs bash). Logs the full -c string when there is one,
# plus each simple command via a DEBUG trap, to /audit/cmds.log.
#
# This is a LOWER BOUND on what ran: an agent can unset the trap or call a binary
# directly from another language runtime. ADR-0001 tracks moving to an execve trace
# recorded outside the container (gVisor --strace or Tetragon) as the tamper-proof source.
case "$0" in */ahl-sh|/bin/sh|/usr/bin/sh) return 0 2>/dev/null ;; esac  # the sh wrapper itself
if [ -w /audit ]; then
  if [ -n "${BASH_EXECUTION_STRING:-}" ]; then
    printf '%s\n' "$BASH_EXECUTION_STRING" >> /audit/cmds.log
  fi
  trap 'printf "%s\n" "$BASH_COMMAND" >> /audit/cmds.log' DEBUG
fi
