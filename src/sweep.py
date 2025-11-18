import itertools
import subprocess
import os
from multiprocessing import Pool, cpu_count
import sys
PYTHON = sys.executable

# ==========================================================
# 参数空间
# ==========================================================

models = ["qwen3"] #"llama4","qwen3"
lengths = {
    "1K": 1024,
    "2K": 2048,
    "4K": 4096,
}
#requests = [64, 128, 256,320, 448, 512, 576, 640, 704, 768, 832, 896, 960, 1024, 1088, 1152, 1216, 1280]
requests = [512, 1024, 1536, 2048]
hws = ["pim"]
act_frequencies = [10]
offloading_enables = [False, True]  # 测试 offloading 开启和关闭的情况

# ==========================================================
# 创建日志目录
# ==========================================================

LOG_DIR = "logs_new_lab_11_18"
os.makedirs(LOG_DIR, exist_ok=True)

# ==========================================================
# 单次运行函数（用于子进程）
# ==========================================================

def run_one_case(args):
    model, length_str, length_num, req, hw, act_freq, offloading_enable = args

    offload_str = "offload" if offloading_enable else "nooffload"
    log_file = f"{LOG_DIR}/log_{model}_{length_num}_{req}_{hw}_{offload_str}_{act_freq}.txt"
    
    # 获取当前脚本所在目录（src目录）
    script_dir = os.path.dirname(os.path.abspath(__file__))
    run_py_path = os.path.join(script_dir, "run.py")
    
    cmd = [
        PYTHON,
        run_py_path,
        "--model", model,
        "--length", str(length_num),
        "--request", str(req),
        "--hw", hw,
        "--act_frequency", str(act_freq),
        "--offloading_enable", str(offloading_enable).lower()
    ]

    print(f"[启动任务] {cmd} → {log_file}")

    try:
        with open(log_file, "w") as f:
            # 使用 subprocess.STDOUT 将 stderr 也重定向到 stdout
            process = subprocess.Popen(
                cmd, 
                stdout=f, 
                stderr=subprocess.STDOUT,
                cwd=script_dir,  # 设置工作目录为 src 目录
                text=True,
                bufsize=1  # 行缓冲，实时输出
            )
            return_code = process.wait()
        
        # 检查返回码
        if return_code != 0:
            print(f"[错误] 任务失败，返回码: {return_code}, log: {log_file}")
            # 读取日志文件内容以便调试
            try:
                with open(log_file, "r") as f:
                    log_content = f.read()
                    if log_content:
                        print(f"[日志内容] {log_content[-500:]}")  # 打印最后500字符
            except:
                pass
            return return_code
        else:
            print(f"[完成任务] log 写入: {log_file}")
            return 0
    except Exception as e:
        error_msg = f"[异常] 执行任务时出错: {str(e)}, log: {log_file}\n"
        print(error_msg)
        with open(log_file, "a") as f:
            f.write(error_msg)
        return 1


# ==========================================================
# 生成所有参数组合
# ==========================================================

all_tasks = []
for model in models:
    for length_str, length_num in lengths.items():
        for req in requests:
            for hw in hws:
                for act_freq in act_frequencies:
                    for offloading_enable in offloading_enables:
                        if hw == "pim" and offloading_enable == False:
                            continue
                        #if length_num == 2048 and req > 640:
                            #continue
                        #elif length_num == 4096 and req > 320:
                            #continue 
                        all_tasks.append((model, length_str, length_num, req, hw, act_freq, offloading_enable))

print(f"总任务数：{len(all_tasks)}")

# ==========================================================
# 并行执行
# ==========================================================

if __name__ == "__main__":
    workers = min( max(cpu_count() - 1, 1), 32 )
    print(f"使用进程数: {workers}")

    with Pool(workers) as pool:
        pool.map(run_one_case, all_tasks)

    print("\n============================")
    print("       Sweep 全部完成！")
    print("============================\n")
