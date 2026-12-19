#!/bin/bash
set -e
if [ "$#" -gt 0 ]; then
  src="$1"
else
  shopt -s nullglob
  matches=(results/lora-*/epoch-3/adapter/adapter_model.safetensors)
  if [ "${#matches[@]}" -ne 1 ]; then
    printf 'Specify one directory with bash qwen_test_v1/submit.sh results/lora-JOBID\n'
    printf '%s\n' "${matches[@]}"
    exit 1
  fi
  src="${matches[0]%/epoch-3/*}"
fi
test -s "$src/summary.json" && test -s "$src/epoch-3/adapter/adapter_model.safetensors" || exit 1
sbatch -A "${SLURM_ACCOUNT:?Set SLURM_ACCOUNT}" qwen_test_v1/test.sbatch "$src"
