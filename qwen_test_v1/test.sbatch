#!/bin/bash
#SBATCH --partition=booster
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=4
#SBATCH --gres=gpu:4
#SBATCH --cpus-per-task=72
#SBATCH --time=00:40:00
#SBATCH --output=test-%j.log
set -eo pipefail
cd "$SLURM_SUBMIT_DIR"
module load PyTorch/2.9.1
source qwen_env/bin/activate
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false
export RUN_DIR="results/test-${SLURM_JOB_ID}"
export LORA_DIR="${1:?missing training directory}"
mkdir -p "$RUN_DIR"
python rnaffinity_sft_v1/verify.py
srun --ntasks=4 --kill-on-bad-exit=1 python -u qwen_test_v1/run.py predict
python qwen_test_v1/run.py score
