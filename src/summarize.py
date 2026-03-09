#!/usr/bin/env python
import os
import csv
import glob
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_DIR_GPU = os.path.join(BASE_DIR, "csv_2_25")       # gpu_latency (offload)
INPUT_DIR_PREFETCH = os.path.join(BASE_DIR, "csv_2_26_new_offloading")  # gpu_new_offloading_latency
INPUT_DIR_RIGHT = os.path.join(BASE_DIR, "csv_2_26_right_offloading")  # right_offloading 结果
INPUT_DIR_PREFETCH_27 = os.path.join(BASE_DIR, "csv_2_27_prefetch")    # 2_27 prefetch 结果
INPUT_DIR_PIM_HALF = os.path.join(BASE_DIR, "csv_2_27_pim_half")       # 2_27 PIM half offload 结果
OUTPUT_FILE = os.path.join(BASE_DIR, "summary_latency.csv")
OUTPUT_FILE_RIGHT = os.path.join(BASE_DIR, "summary_right_offloading.csv")
OUTPUT_FILE_PREFETCH_27 = os.path.join(BASE_DIR, "summary_2_27_prefetch.csv")
OUTPUT_FILE_PIM_HALF = os.path.join(BASE_DIR, "half.csv")

# 只保留 length 1K/4K, request 128/256
KEEP_LENGTHS = (1024, 4096)   # 对应 "1K", "4K"
KEEP_REQUESTS = (128, 256)

# 文件名形如：result_llama4_4096_64_gpu_nooffload.csv 或 result_llama4_4096_64_gpu_offload.csv
FNAME_RE = re.compile(
    r"^result_(?P<model>[^_]+)_(?P<length>\d+)_(?P<request>\d+)_(?P<hw>[^_]+).*\.csv$"
)

def length_to_label(length: int) -> str:
    if length == 1024:
        return "1K"
    if length == 4096:
        return "4K"
    return str(length)

def extract_info_from_filename(filename: str):
    m = FNAME_RE.match(filename)
    if not m:
        return None
    gd = m.groupdict()
    return gd["model"], int(gd["length"]), int(gd["request"]), gd["hw"]

def get_last_latency_sum(path: str):
    last_val = None
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if not row:
                continue
            v = row.get("latency_sum")
            if v not in (None, "", "NaN"):
                try:
                    last_val = float(v)
                except ValueError:
                    pass
    return last_val


def get_first_latency_sum(path: str):
    """获取 CSV 中第一条有效的 latency_sum（用于 prefetch 新数据在第二行的情况）."""
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if not row:
                continue
            v = row.get("latency_sum")
            if v not in (None, "", "NaN"):
                try:
                    return float(v)
                except ValueError:
                    continue
    return None


def _safe_float(v):
    if v in (None, "", "NaN"):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def get_last_row(path: str):
    """返回 CSV 中最后一行有效数据（字典）。"""
    last_row = None
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if not row:
                continue
            last_row = row
    return last_row

def main():
    # (model, length, request) -> gpu_latency
    gpu_latencies = {}
    pattern_offload = os.path.join(INPUT_DIR_GPU, "result_*_gpu_offload.csv")
    for path in glob.glob(pattern_offload):
        fname = os.path.basename(path)
        info = extract_info_from_filename(fname)
        if info is None:
            continue
        model, length, request, _ = info
        if length not in KEEP_LENGTHS or request not in KEEP_REQUESTS:
            continue
        # gpu_latency 仍然取最后一条记录
        latency = get_last_latency_sum(path)
        if latency is not None:
            gpu_latencies[(model, length, request)] = latency

    # (model, length, request) -> gpu_prefetch_latency
    prefetch_latencies = {}
    pattern_prefetch = os.path.join(INPUT_DIR_PREFETCH, "result_*_gpu_offload.csv")
    for path in glob.glob(pattern_prefetch):
        fname = os.path.basename(path)
        info = extract_info_from_filename(fname)
        if info is None:
            continue
        model, length, request, _ = info
        if length not in KEEP_LENGTHS or request not in KEEP_REQUESTS:
            continue
        # prefetch 新数据在文件末尾一行，取最后一条有效 latency_sum
        latency = get_last_latency_sum(path)
        if latency is not None:
            prefetch_latencies[(model, length, request)] = latency

    # 只根据新 offloading 目录中的结果来汇总，
    # 即：只收取 csv_2_26_new_offloading 下 CSV 最后一行的 latency_sum
    keys = sorted(prefetch_latencies.keys())
    rows = []
    for (model, length, request) in keys:
        gpu_lat = gpu_latencies.get((model, length, request))
        prefetch_lat = prefetch_latencies.get((model, length, request))
        length_label = length_to_label(length)
        rows.append((model, request, length_label, gpu_lat, prefetch_lat))

    # 排序：model, request, length
    rows.sort(key=lambda x: (x[0], x[1], x[2]))

    os.makedirs(os.path.dirname(OUTPUT_FILE) or ".", exist_ok=True)
    with open(OUTPUT_FILE, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["model", "request", "length", "gpu_latency", "gpu_new_offloading_latency"])
        writer.writerows(rows)

    # ===== 2) 整理 csv_2_26_right_offloading：最后一行的 latency_sum / energy_*，
    # 同时区分 offloading / nooffloading =====
    right_off_rows = {}      # (model, length, request) -> (lat, e_sum, e_mem, e_comp)
    right_nooff_rows = {}    # 同上
    # 同时包含 offload / nooffload 两类结果
    pattern_right = os.path.join(INPUT_DIR_RIGHT, "result_*_gpu_*.csv")
    for path in glob.glob(pattern_right):
        fname = os.path.basename(path)
        info = extract_info_from_filename(fname)
        if info is None:
            continue
        model, length, request, _ = info
        last_row = get_last_row(path)
        if not last_row:
            continue

        lat = _safe_float(last_row.get("latency_sum"))
        e_sum = _safe_float(last_row.get("energy_sum"))
        e_mem = _safe_float(last_row.get("energy_mem_energy"))
        e_comp = _safe_float(last_row.get("energy_compute_energy"))

        key = (model, length, request)
        # 根据文件名判断是否为 offloading / nooffloading
        if "nooffload" in fname:
            right_nooff_rows[key] = (lat, e_sum, e_mem, e_comp)
        else:
            # 其余（包含 "offload"）视为 offloading 结果
            right_off_rows[key] = (lat, e_sum, e_mem, e_comp)

    # 合并 key，按 model, request, length 排序
    all_keys = sorted(set(right_off_rows.keys()) | set(right_nooff_rows.keys()))
    merged_rows = []
    for (model, length, request) in all_keys:
        length_label = length_to_label(length)
        off_vals = right_off_rows.get((model, length, request), (None, None, None, None))
        no_vals = right_nooff_rows.get((model, length, request), (None, None, None, None))
        merged_rows.append(
            (
                model,
                request,
                length_label,
                # offloading
                off_vals[0],
                off_vals[1],
                off_vals[2],
                off_vals[3],
                # nooffloading
                no_vals[0],
                no_vals[1],
                no_vals[2],
                no_vals[3],
            )
        )

    with open(OUTPUT_FILE_RIGHT, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "model",
                "request",
                "length",
                "latency_sum_offload",
                "energy_sum_offload",
                "energy_mem_energy_offload",
                "energy_compute_energy_offload",
                "latency_sum_nooffload",
                "energy_sum_nooffload",
                "energy_mem_energy_nooffload",
                "energy_compute_energy_nooffload",
            ]
        )
        writer.writerows(merged_rows)

    print(f"写入完成: {OUTPUT_FILE}")
    print(f"写入完成: {OUTPUT_FILE_RIGHT}")

    # ===== 3) 整理 csv_2_27_prefetch：对每个 case 取「最后一行」，并把该行的所有列都合并出来 =====
    pattern_prefetch27 = os.path.join(INPUT_DIR_PREFETCH_27, "result_*_gpu_offload.csv")
    prefetch27_rows = []
    header_27 = None

    for path in glob.glob(pattern_prefetch27):
        # 逐文件读取 header + 最后一行
        with open(path, newline="") as f:
            reader = csv.reader(f)
            try:
                file_header = next(reader)
            except StopIteration:
                continue

            if header_27 is None:
                header_27 = file_header
            # 如果后续文件 header 不同，这里简单忽略差异，仍按第一个 header 顺序输出

            last_row = None
            for row in reader:
                if row:
                    last_row = row

        if last_row:
            prefetch27_rows.append(last_row)

    # 如果没有任何数据文件，直接跳过
    if header_27 is not None:
        # 尽量按 (model, length, request) 排序
        try:
            idx_model = header_27.index("model")
            idx_length = header_27.index("length")
            idx_request = header_27.index("request")

            def sort_key(row):
                try:
                    return (
                        row[idx_model],
                        int(row[idx_request]),
                        int(row[idx_length]),
                    )
                except Exception:
                    return (row[idx_model], row[idx_request], row[idx_length])

            prefetch27_rows.sort(key=sort_key)
        except ValueError:
            # 找不到这些列名就不排序
            pass

        with open(OUTPUT_FILE_PREFETCH_27, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(header_27)
            writer.writerows(prefetch27_rows)

        print(f"写入完成: {OUTPUT_FILE_PREFETCH_27}")

    # ===== 4) 整理 csv_2_27_pim_half：对每个 case 取「最后一行」，并把该行的所有列都合并出来，输出 half.csv =====
    pattern_pim_half = os.path.join(INPUT_DIR_PIM_HALF, "result_*_pim_offload.csv")
    pim_half_rows = []
    pim_half_header = None

    for path in glob.glob(pattern_pim_half):
        with open(path, newline="") as f:
            reader = csv.reader(f)
            try:
                file_header = next(reader)
            except StopIteration:
                continue

            if pim_half_header is None:
                pim_half_header = file_header

            last_row = None
            for row in reader:
                if row:
                    last_row = row

        if last_row:
            pim_half_rows.append(last_row)

    if pim_half_header is not None:
        # 按 (model, length, request) 排序（如果列存在的话）
        try:
            idx_model = pim_half_header.index("model")
            idx_length = pim_half_header.index("length")
            idx_request = pim_half_header.index("request")

            def sort_key_half(row):
                try:
                    return (
                        row[idx_model],
                        int(row[idx_request]),
                        int(row[idx_length]),
                    )
                except Exception:
                    return (row[idx_model], row[idx_request], row[idx_length])

            pim_half_rows.sort(key=sort_key_half)
        except ValueError:
            # header 中缺少这些列名时，不排序
            pass

        with open(OUTPUT_FILE_PIM_HALF, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(pim_half_header)
            writer.writerows(pim_half_rows)

        print(f"写入完成: {OUTPUT_FILE_PIM_HALF}")

if __name__ == "__main__":
    main()
