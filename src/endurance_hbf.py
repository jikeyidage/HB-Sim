import sys
import os
import math
import csv

# 确保可以以包形式导入 `src.*`（与 run.py 一致）
current_dir = os.getcwd()
if current_dir.endswith("src"):
    project_root = os.path.dirname(current_dir)
else:
    project_root = current_dir
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from src.config import make_model_config

# ========= HBF 总可写入字节数 =========
# 8 device * 4 HBF/device * 512 GB/HBF * 100000 P/E * 1.28 over-provision
TOTAL_BYTES = 8 * 4 * 512 * (1024 ** 3) * 100_000 * 1.28

# 固定的 QPS 配置
QPS_LIST = [0.1, 0.5, 0.9]

# length 以 "cluster 数" 表示：1K、2K、4K
LENGTH_CLUSTERS = [1024, 2048, 4096]  # 1K, 2K, 4K
CLUSTER_SIZE = 16  # 一个 cluster 有 16 个 token


def kv_size_bytes_per_request(model_name: str, length_clusters: int) -> int:
    """
    计算某个模型、某个 length 下，单个 request 的 KV 大小（字节数）
    length_clusters: 序列长度用 cluster 数表示（1K/2K/4K）
    """
    cfg = make_model_config(model_name)
    n_block = cfg["n_block"]
    n_kv_head = cfg["n_kv_head"]
    dhead = cfg["dhead"]
    cluster_size = cfg["cluster_size"]  # 理论上是 16

    # 总 token 数 = cluster 数 * 每个 cluster 的 token 数
    L_tokens = length_clusters * cluster_size

    # 每个 token 的 KV 大小（字节）：4 byte * n_block * n_kv_head * dhead
    bytes_per_token = 4 * n_block * n_kv_head * dhead

    # 单个 request 的 KV 大小
    return bytes_per_token * L_tokens


def lifetime_years(kv_size_bytes: float, qps: float) -> float:
    """
    按给定 QPS 计算 HBF lifetime（单位：年）
    """
    if qps <= 0:
        return math.inf
    seconds_per_year = 3600 * 24 * 365
    return TOTAL_BYTES / (kv_size_bytes * qps * seconds_per_year)


def main():
    models = ["llama4", "qwen3"]

    # 输出 CSV 文件放在当前脚本同一目录
    out_path = os.path.join(os.path.dirname(__file__), "endurance_hbf.csv")

    rows = []
    header = ["model", "length_tokens", "QPS", "KV_GB", "lifetime_years"]
    rows.append(header)

    for model in models:
        for length_clusters in LENGTH_CLUSTERS:
            kv_bytes = kv_size_bytes_per_request(model, length_clusters)
            kv_gb = kv_bytes / (1024 ** 3)
            length_tokens = length_clusters * CLUSTER_SIZE

            for qps in QPS_LIST:
                life = lifetime_years(kv_bytes, qps)
                rows.append(
                    [model, length_tokens, qps, f"{kv_gb:.3f}", f"{life:.2f}"]
                )

    # 写入 CSV 文件
    with open(out_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerows(rows)

    # 也打印一份到 stdout，方便直接看
    for r in rows:
        print(",".join(str(x) for x in r))


if __name__ == "__main__":
    main()