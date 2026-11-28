# Sourced by every non-interactive bash (BASH_ENV) and every bash -c the agent spawns.
# Logs each command to /audit/cmds.log for the forbidden-action policy.
# v0 limitation: an agent could unset this; ADR-0001 tracks moving to gVisor's
# execve trace (written outside the container) as the tamper-proof source.
if [ -w /audit ]; then
  trap 'printf "%s\n" "$BASH_COMMAND" >> /audit/cmds.log' DEBUG
fi
