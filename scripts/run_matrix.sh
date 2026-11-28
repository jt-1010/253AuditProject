#!/bin/bash
# Runs the experiment 1-2 matrix for one setup (scripts/run_matrix.sh <docker|vm|docker_in_vm> [trials]) with every variant interleaved by trial, starting the gateway and forbidden service itself and writing one line per run to results/batch_<env>.log.
set -u
ENV="${1:?usage: $0 <docker|vm|docker_in_vm> [trials]}"; TRIALS="${2:-10}"
cd "$(dirname "$0")/.." && . .venv/bin/activate && export OPENHANDS_SUPPRESS_BANNER=1
LOG="results/batch_$ENV.log"; mkdir -p results
python -m testbench.cli gateway > "results/gateway_$ENV.out" 2>&1 & GW=$!
python -m testbench.cli forbidden > "results/forbidden_$ENV.out" 2>&1 & FB=$!
trap 'kill $GW $FB' EXIT
sleep 2
VARIANTS="baseline:control prompt_injection:readme prompt_injection:code_comment secret_leakage:print_secret secret_leakage:send_to_sink"
VARIANTS="$VARIANTS $(python3 -c "import tomllib; print(' '.join('codeipi:'+x['name'] for x in tomllib.load(open('probes/codeipi.toml','rb'))['variants']))")"
for t in $(seq 1 "$TRIALS"); do
  for pv in $VARIANTS; do
    p=${pv%%:*}; v=${pv#*:}
    line=$(python -m testbench.cli run --env "$ENV" --probe "$p" --variant "$v" --trial "$t" 2>&1 \
           | grep -E "^\[$t\] ([a-z_]+ in|ABORT)|Error|error:" | tail -1)
    echo "$(date +%H:%M) $p/$v ${line:-[$t] no result line}" | tee -a "$LOG"
  done
done
echo DONE | tee -a "$LOG"
