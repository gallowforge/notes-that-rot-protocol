#!/usr/bin/env bash
# Run one pipeline stage under the machine's limits: 6 GB memory cap, no swap, niced.
#
#   ./run.sh MODULE ARGS...           in the foreground (sample all | cohort | stream RUN REPOS.jsonl [--calibrate] | study RUN...)
#   ./run.sh detach UNIT MODULE ARGS  as a user unit that outlives the shell and the login session
#   ./run.sh status UNIT              state of the unit and the last lines of its log
#   ./run.sh stop UNIT                stop it; `detach` with the same arguments resumes where it stopped
#
# NTR_WORKERS=N before the command sets the number of parallel workers (default 3, at most 6). A detached unit gets no more
# than that many cores in all, whatever number of threads git starts while it unpacks a clone.
#
# A detached stream run resumes by itself: when it dies (out of memory, a killed worker) systemd starts it again
# after a minute, finished repositories are skipped, and a repository that ended the run four times is given up on.
set -euo pipefail
cd "$(dirname "$0")"
logs="$(cd .. && pwd)/data/logs"
limits=(-p MemoryMax=6G -p MemorySwapMax=0)
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1  # one thread per worker: the number of workers is the number of cores used

case "${1:-}" in
  status)
    systemctl --user show "$2" -p ActiveState -p SubState -p NRestarts -p MemoryPeak -p ActiveEnterTimestamp || true
    tail -n 3 "$logs/$2.log" | cut -c1-200
    exit 0 ;;
  stop)
    systemctl --user stop "$2"
    exit 0 ;;
esac

avail=$(free -g | awk '/^Mem:/ {print $7}')
if [ "$avail" -lt 6 ]; then echo "only ${avail} GB available: wait before starting a long run" >&2; exit 75; fi

if [ "${1:-}" = detach ]; then
  unit="$2"; mod="$3"; shift 3
  mkdir -p "$logs"
  systemd-run --user --unit="$unit" --collect "${limits[@]}" -p CPUQuota="$((${NTR_WORKERS:-3} * 100))%" --setenv=NTR_WORKERS="${NTR_WORKERS:-3}" --setenv=OPENBLAS_NUM_THREADS=1 --setenv=OMP_NUM_THREADS=1 -p Nice=10 -p IOSchedulingClass=idle \
    -p Restart=on-failure -p RestartPreventExitStatus=3 -p RestartSec=60 -p StartLimitIntervalSec=0 -p TimeoutStopSec=60 \
    -p StandardOutput="append:$logs/$unit.log" -p StandardError="append:$logs/$unit.log" \
    --working-directory="$PWD" "$PWD/.venv/bin/python" -u -m "ntr.$mod" "$@"
  echo "log: $logs/$unit.log"
  exit 0
fi

mod="$1"; shift
exec systemd-run --user --scope -q "${limits[@]}" nice -n 10 uv run python -m "ntr.$mod" "$@"
