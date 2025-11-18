#!/usr/bin/env python
# -*- coding: utf-8 -*-

import csv
from pathlib import Path


def main():
    # 根据自己情况修改目录；默认假设在项目根目录执行：python src/select_gpu_results.py
    base_dir = Path(__file__).resolve().parent
    src_dir = base_dir / "new_csv"

    if not src_dir.exists():
        print(f"[错误] 目录不存在：{src_dir}")
        return

    # 目标文件模式（只看 GPU + offload/nooffload）
    patterns = [
        "result_*_gpu_offload_11_18.csv",
        "result_*_gpu_nooffload_11_18.csv",
    ]

    files = []
    for pat in patterns:
        files.extend(src_dir.glob(pat))

    if not files:
        print(
            "[错误] 未找到任何 result_*_gpu_offload_11_18.csv 或 result_*_gpu_nooffload_11_18.csv 文件")
        return

    print(f"[信息] 找到 {len(files)} 个 CSV 文件")

    header = None
    # 分别存 offload / nooffload，按 (model, length) 分组保存所有候选行
    groups = {
        "offload": {},   # key: (model, length) -> [row, row, ...]
        "nooffload": {},
    }

    for path in files:
        flag = "offload" if "_gpu_offload_" in path.name else "nooffload"
        print(f"[读取] {path.name} ({flag})")

        with path.open("r", newline="") as f:
            reader = csv.DictReader(f)
            if header is None:
                header = reader.fieldnames
            rows = list(reader)

        if not rows:
            continue

        # 简单去重（有些文件同一行会重复写多次）
        seen = set()
        unique_rows = []
        for row in rows:
            key = tuple(sorted(row.items()))
            if key in seen:
                continue
            seen.add(key)
            unique_rows.append(row)

        # 先按 (model, length) 归组，后面再分别选 20ms 和 30ms 各一条
        for row in unique_rows:
            try:
                model = row["model"]
                length = row["length"]
                # 先检查字段是否存在并能转换，避免脏数据
                _ = float(row["scheduling_iteration_latency"])
            except Exception:
                # 字段缺失或无法转换就跳过
                continue

            group_key = (model, length)
            groups[flag].setdefault(group_key, []).append(row)

    if header is None:
        print("[错误] 所有文件都为空或解析失败")
        return

    # 写出 final_offload.csv / final_nooffload.csv
    # 对于每个 (model, length)：
    #  - 选一条最接近 20ms (0.02s) 的
    #  - 再选一条最接近 30ms (0.03s) 的（尽量与 20ms 的 request 不同）
    for flag, data in groups.items():
        out_path = src_dir / f"final_{flag}.csv"
        with out_path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=header)
            writer.writeheader()
            # 按 model, length 排序，方便查看
            total_rows = 0
            for (model, length), rows in sorted(data.items()):
                # 过滤一遍，确保 latency 可解析
                valid_rows = []
                for r in rows:
                    try:
                        lat = float(r["scheduling_iteration_latency"])
                        valid_rows.append((lat, r))
                    except Exception:
                        continue
                if not valid_rows:
                    continue

                # 选最接近 20ms 的一条
                target_20 = 0.02
                best_20_lat, best_20_row = min(
                    valid_rows, key=lambda x: abs(x[0] - target_20)
                )

                # 在剩余候选中选最接近 30ms 的一条；若没有剩余，就允许重复同一条
                target_30 = 0.03
                remaining = [(lat, r)
                             for (lat, r) in valid_rows if r is not best_20_row]
                if remaining:
                    best_30_lat, best_30_row = min(
                        remaining, key=lambda x: abs(x[0] - target_30)
                    )
                else:
                    best_30_lat, best_30_row = best_20_lat, best_20_row

                writer.writerow(best_20_row)
                writer.writerow(best_30_row)
                total_rows += 2

        print(f"[完成] 写入 {total_rows} 行到 {out_path}")


if __name__ == "__main__":
    main()
