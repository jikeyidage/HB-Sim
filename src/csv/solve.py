import csv
import glob
import os

def merge_all_csv():
    input_dir = "./"          # CSV 文件目录
    output_file = "solve_pim_11_17_freq.csv"

    csv_files = sorted(glob.glob(os.path.join(input_dir, "combined_results_pim_11_17_freq.csv")))
    if not csv_files:
        print("[ERROR] 没找到 CSV 文件")
        return

    # --- 你最终想要的列顺序 ---
    final_fields = [
        "model", "length", "request", "hw","act_freq",
        "hw_latency_sum", "hw_energy_sum"
    ]

    all_rows = []

    for csv_file in csv_files:
        with open(csv_file, "r") as f:
            reader = csv.DictReader(f)

            for row in reader:
                # 取原 CSV 的字段
                new_row = {
                    "model": row.get("model", ""),
                    "length": row.get("length", ""),
                    "request": row.get("request", ""),
                    "hw": row.get("hw", ""),
                    "act_freq": row.get("act_freq", 0),

                    # 重命名
                    "hw_latency_sum": row.get("latency_sum", 0),
                    "hw_energy_sum": row.get("energy_sum", 0),
                }
                all_rows.append(new_row)

    # --- 写出合并后的文件 ---
    with open(output_file, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=final_fields)
        writer.writeheader()
        writer.writerows(all_rows)

    print(f"[DONE] 合并完成，输出文件：{output_file}")


if __name__ == "__main__":
    merge_all_csv()
