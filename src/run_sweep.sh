#!/bin/bash
# ==========================================================
# Sweep run.py 多参数组合
# ==========================================================

# Python 可执行文件
PYTHON=python

# 日志目录
LOG_DIR=logs_2_27_pim_half
mkdir -p $LOG_DIR

# ==========================================================
# 参数空间
# ==========================================================
models=("llama4" "qwen3")
lengths=("1K" "2K" "4K")
declare -A length_map=( ["1K"]=1024 ["2K"]=2048 ["4K"]=4096)
requests=(64 128 256)
hws=("pim")
offload_enabled=(True)
# ==========================================================
# 并行运行函数
# ==========================================================
MAX_JOBS=8 # 同时最多跑多少个任务

run_one_case() {
    local model=$1
    local length_str=$2
    local length_num=$3
    local req=$4
    local hw=$5
    local offloading_enable=$6

    local log_file="${LOG_DIR}/log_${model}_${length_num}_${req}_${hw}_${offloading_enable}.txt"
    echo "[启动任务] python run.py --model $model --length $length_num --request $req --hw $hw --offloading_enable $offloading_enable → $log_file"

    $PYTHON run.py --model "$model" --length "$length_num" --request "$req" --hw "$hw" --offloading_enable "$offloading_enable" >"$log_file" 2>&1 &

    # 限制后台任务数
    while [ $(jobs -rp | wc -l) -ge "$MAX_JOBS" ]; do
        sleep 1
    done
}

# ==========================================================
# 遍历所有参数组合
# ==========================================================
for model in "${models[@]}"; do
    for length_str in "${lengths[@]}"; do
        length_num=${length_map[$length_str]}
        for req in "${requests[@]}"; do
            for hw in "${hws[@]}"; do
                for offload in "${offload_enabled[@]}"; do
                    run_one_case "$model" "$length_str" "$length_num" "$req" "$hw" "$offload"
                done
            done
        done
    done
done

# 等待所有后台任务完成
wait

echo "============================"
echo "       Sweep 全部完成！"
echo "============================"
