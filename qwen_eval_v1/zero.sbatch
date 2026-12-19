#!/bin/bash
#SBATCH --partition=booster
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=4
#SBATCH --gres=gpu:4
#SBATCH --cpus-per-task=72
#SBATCH --time=00:20:00
#SBATCH --output=zero-%j.log
set -eo pipefail
cd "$SLURM_SUBMIT_DIR"
module load PyTorch/2.9.1
source qwen_env/bin/activate
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false
export RUN_DIR="results/zero-${SLURM_JOB_ID}"
mkdir -p "$RUN_DIR"
python rnaffinity_sft_v1/verify.py
srun --ntasks=4 python -u qwen_eval_v1/eval.py predict
python qwen_eval_v1/eval.py score
