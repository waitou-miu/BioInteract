#!/bin/bash
#SBATCH --partition=booster
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=4
#SBATCH --gres=gpu:4
#SBATCH --cpus-per-task=72
#SBATCH --time=02:00:00
#SBATCH --output=agent-%j.log
set -eo pipefail
cd "$SLURM_SUBMIT_DIR"
module load PyTorch/2.9.1
source qwen_env/bin/activate
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false PYTHONDONTWRITEBYTECODE=1
export MASTER_ADDR=127.0.0.1 MASTER_PORT=$((19000+SLURM_JOB_ID%20000))
export RUN_DIR="results/agent-${SLURM_JOB_ID}"
mkdir -p "$RUN_DIR"
python scientific_agent_v1/verify.py
srun --ntasks=4 --kill-on-bad-exit=1 python -u scientific_agent_v1/train.py
