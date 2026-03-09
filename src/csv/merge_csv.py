import os
import csv
import glob
import re # 导入 re 模块用于正则表达式

def combine_results_csv():
    """
    查找当前目录下所有符合 "result_*_*_*_pim_enable_11_17.csv" 格式的 CSV 文件，
    直接按内容合并到一个总 CSV 文件中（不再从文件名中提取 act_freq）。
    """
    # 定义输出文件名
    output_filename = "combined_results_pim_2_27.csv"
    
    # 使用 glob 模块查找所有匹配命名规则的源CSV文件
    source_files_pattern = "result_*_*_*_pim_enable_11_17.csv"
    source_files = glob.glob(source_files_pattern)

    if not source_files:
        print(f"未找到任何匹配的CSV文件。请检查文件名格式是否为 '{source_files_pattern}'")
        return

    print(f"找到以下文件将会被合并: \n{source_files}\n")

    # 用于标记是否已经写入了表头
    header_written = False
    total_rows_written = 0  # 记录合并的行数

    # 'w' 模式表示写入，如果文件已存在则会覆盖
    with open(output_filename, "w", newline="") as outfile:
        writer = csv.writer(outfile)

        # 遍历所有找到的源文件
        for filename in source_files:
            print(f"正在处理文件: {filename}...")

            try:
                # 'r' 模式表示读取
                with open(filename, "r", newline="") as infile:
                    reader = csv.reader(infile)

                    # 读取源文件的表头
                    try:
                        header = next(reader)
                    except StopIteration:
                        print(f"警告: 文件 {filename} 是空的，已跳过。")
                        continue

                    # 如果总输出文件还未写入表头，则写入第一份文件的表头
                    if not header_written:
                        writer.writerow(header)
                        header_written = True

                    # 逐行读取源文件数据并写入到总输出文件中
                    for row in reader:
                        if not row:
                            continue
                        writer.writerow(row)
                        total_rows_written += 1

            except Exception as e:
                print(f"处理文件 {filename} 时出错: {e}")

    print("-" * 30)
    if total_rows_written > 0:
        print(f"成功！所有数据已合并到 {output_filename}")
        print(f"共合并了 {len(source_files)} 个文件, 写入了 {total_rows_written} 条数据记录。")
    else:
        print(f"合并完成，但没有写入任何数据。请检查源文件是否包含数据。")


# --- 主程序入口 ---
if __name__ == "__main__":
    combine_results_csv()