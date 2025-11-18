#!/bin/bash
# ==========================================================
# Sweep run.py 多参数组合
# ==========================================================

# Python 可执行文件
PYTHON=python3

# 日志目录
LOG_DIR=logs
mkdir -p $LOG_DIR

# ==========================================================
# 参数空间
# ==========================================================
models=("llama4" "qwen3")
lengths=("64K" "128K" "256K")
declare -A length_map=( ["64K"]=65536 ["128K"]=131072 ["256K"]=262144 )
requests=(64 128 256)
hws=("pim" "gpu")

# ==========================================================
# 并行运行函数
# ==========================================================
run_one_case() {
    local model=$1
    local length_str=$2
    local length_num=$3
    local req=$4
    local hw=$5

    local log_file="${LOG_DIR}/log_${model}_${length_num}_${req}_${hw}.txt"
    echo "[启动任务] python run.py --model $model --length $length_num --request $req --hw $hw → $log_file"

    $PYTHON run.py --model "$model" --length "$length_num" --request "$req" --hw "$hw" >"$log_file" 2>&1 &

    # 限制后台任务数
    while [ $(jobs -rp | wc -l) -ge 16 ]; do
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
                run_one_case "$model" "$length_str" "$length_num" "$req" "$hw"
            done
        done
    done
done

# 等待所有后台任务完成
wait

echo "============================"
echo "       Sweep 全部完成！"
echo "============================"
