import sys
import os
import argparse
import csv

current_dir = os.getcwd()
if current_dir.endswith('src'):
    project_root = os.path.dirname(current_dir)
else:
    project_root = current_dir
if project_root not in sys.path:
    sys.path.insert(0, project_root)

import src.infra as infra
from src.config import *
from src.spat import *
from src.stats import *

# 明确的字段顺序，和你给出的 energy_stats()/latency_stats() 定义一致
ENERGY_FIELDS = [
    "qkv",
    "spat_score_context",
    "spat_similarity",
    "spat_softmax",
    "proj",
    "comm",
    "norm",
    "moe",
    "ffn",
    "scheduling",
    "promotion",
    "balance",
    "sum",
    "mem_energy",
    "compute_energy",
]

LATENCY_FIELDS = [
    "qkv",
    "spat_score_context",
    "spat_similarity",
    "spat_softmax",
    "proj",
    "comm",
    "norm",
    "moe",
    "ffn",
    "scheduling",
    "promotion",
    "balance",
    # 额外统计：CPU offload 相关时延
    "cpu_offload",
    "sum",
]


def parse_args():
    parser = argparse.ArgumentParser(description="PIM Simulation Runner")

    parser.add_argument("--model", type=str, default="llama4",
                        help="Model name (default: llama4)")

    parser.add_argument("--length", type=int, default=1024,
                        help="Base sequence length (default: 8192)")

    parser.add_argument("--request", type=int, default=64,
                        help="Number of requests (default: 64)")

    parser.add_argument("--warmup", type=int, default=128,
                        help="Warmup iteration (default: 512)")

    parser.add_argument("--hw", type=str, default="pim",
                        help="Hardware configuration: pim or gpu (default: pim)")

    # 新增参数：是否启用 sparse（true/false），PIM/PIM config 使用
    parser.add_argument("--sparse_enable", type=lambda x: str(x).lower() in ('true','1','yes','y'),
                        default=True,
                        help="Enable sparsity in PIM/PIM configs (true/false). Default: true")

    # 新增参数：调度间隔（可选），如果不指定则使用每个硬件的默认值（GPU:64, PIM:32）
    parser.add_argument("--scheduling_interval", type=int, default=32,
                        help="Scheduling interval override (int). If omitted uses per-hardware defaults")

    # 新增参数：是否启用调度（true/false），如果不指定则使用每个硬件的默认值（GPU:false, PIM:true）
    parser.add_argument("--scheduling_enable", type=lambda x: str(x).lower() in ('true','1','yes','y'),
                        default=True,
                        help="Enable scheduling (true/false). If omitted uses per-hardware defaults")
    parser.add_argument("--act_frequency", type=float, default=10)
    
    # 新增参数：是否启用 offloading（true/false）
    parser.add_argument("--offloading_enable", type=lambda x: str(x).lower() in ('true','1','yes','y'),
                        default=False,
                        help="Enable offloading (true/false). Default: false")
    
    parser.add_argument("--prefetch_ideal", type=lambda x: str(x).lower() in ('true','1','yes','y'),
                        default=False,
                        help="Enable prefetch ideal (true/false). Default: true")

    return parser.parse_args()


def write_stats_csv(model_name, length, request, hw, act_freq, energy_stats_dict, latency_stats_dict, scheduling_result=None, offloading_enable=False):
    """
    把所有 energy 和 latency 字段写到 CSV 中。
    文件名: result_{model}_{length}_{request}_{hw}_{offload/nooffload}_{act_freq}_11_18.csv
    列: model,length,request,hw, energy_<field>..., latency_<field>..., scheduling_request_count, scheduling_iteration_latency, scheduling_throughput
    """
    offload_str = "offload" if offloading_enable else "nooffload"
    csv_file = f"./csv_2_27_pim_half/result_{model_name}_{length}_{request}_{hw}_{offload_str}.csv"
    write_header = not os.path.exists(csv_file)

    with open(csv_file, "a", newline="") as f:
        writer = csv.writer(f)
        if write_header:
            header = ["model", "length", "request", "hw"]
            header += [f"energy_{k}" for k in ENERGY_FIELDS]
            header += [f"latency_{k}" for k in LATENCY_FIELDS]
            header += ["scheduling_request_count", "scheduling_iteration_latency", "scheduling_throughput"]
            writer.writerow(header)

        row = [model_name, length, request, hw]
        # energy fields (如果某个key缺失，则写0)
        for k in ENERGY_FIELDS:
            row.append(energy_stats_dict.get(k, 0))
        # latency fields
        for k in LATENCY_FIELDS:
            row.append(latency_stats_dict.get(k, 0))
        # scheduling result fields
        if scheduling_result is not None:
            request_count, iteration_latency, throughput = scheduling_result
            row.append(request_count)
            row.append(iteration_latency)
            row.append(throughput)
        else:
            row.append("")  # scheduling_request_count
            row.append("")  # scheduling_iteration_latency
            row.append("")  # scheduling_throughput

        writer.writerow(row)

    print(f"[CSV] 已写入结果到 {csv_file}")


if __name__ == "__main__":
    args = parse_args()

    print("========== Simulation Settings ==========")
    print(f"Model            : {args.model}")
    print(f"Sequence length  : {args.length}")
    print(f"Requests         : {args.request}")
    print(f"Warmup iteration : {args.warmup}")
    print(f"Hardware         : {args.hw}")
    print(f"sparse_enable    : {args.sparse_enable}")
    print(f"scheduling_interval: {args.scheduling_interval}")
    print(f"scheduling_enable  : {args.scheduling_enable}")
    print(f"act_frequency      : {args.act_frequency}")
    print(f"offloading_enable  : {args.offloading_enable}")
    print(f"prefetch_ideal    : {args.prefetch_ideal}")
    print("==========================================\n")

    model = make_model_config(args.model)

    # 根据命令行参数决定 sparse 与 scheduling 的行为。
    # 当用户未指定 scheduling_interval 或 scheduling_enable 时，保留每种硬件的原始默认值。
    # PIM 默认: sparse=True, scheduling_interval=8, scheduling_enable=True
    # GPU 默认: sparse=False, scheduling_interval=64, scheduling_enable=False

    # 由用户直接控制的 sparse 标志（用于构建 PIM/GPU 的 make_pim_config）
    pim_sparse_flag = args.sparse_enable
    gpu_pim_sparse_flag = args.sparse_enable if args.sparse_enable is not None else False

    # 确定调度参数（如果未传入则使用原始默认）
    gpu_sched_interval = args.scheduling_interval if args.scheduling_interval is not None else 64
    gpu_sched_enable = args.scheduling_enable if args.scheduling_enable is not None else False

    pim_sched_interval = args.scheduling_interval if args.scheduling_interval is not None else 32
    pim_sched_enable = args.scheduling_enable if args.scheduling_enable is not None else True

    act_frequency = args.act_frequency if args.act_frequency is not None else 2.5
    offloading_enable = args.offloading_enable if args.offloading_enable is not None else False

    Hardware_config_PIM = {
        "device": DeviceType.HB_Sparse_PIM,
        "n_device": 8,
        "GPU": make_gpu_config(8, hbf_en=True, prefetch_ideal=args.prefetch_ideal),
        "PIM": make_pim_config(num_pim_device=8, num_pim_stack=4, sparse_enable=pim_sparse_flag),
    }

    Hardware_config_GPU = {
        "device": DeviceType.GPU,
        "n_device": 8,
        "GPU": make_gpu_config(8, hbf_en=False, prefetch_ideal=args.prefetch_ideal),
        "PIM": make_pim_config(num_pim_device=2, num_pim_stack=4, sparse_enable=gpu_pim_sparse_flag),
    }

    if args.hw.lower() == "gpu":
        # 注意：这里使用命令行中的 model/length/request，这样和你传参一致
        Host_request_batch = infra.Request_Batch((act_frequency / 100), model) # 2.5-15 2.5(不用10)
        for i in range(args.request):
            # 使用 args.length 替代硬编码 8192
            base = args.length
            Host_request_batch.append(i, base + 256, base + 256 + 4)

        Host_pim_profile_table = None
        Host_hbf_track_table = None

        Host_request_batch.gen_activated_clusters(0, 0)
        print(f"request_batch.activated_clusters: {Host_request_batch.activated_clusters}")
        gpu_energy_stats = energy_stats()
        gpu_latency_stats = latency_stats()

        gpu_system = infra.System(
            gpu_energy_stats,
            gpu_latency_stats,
            model,
            Hardware_config_GPU,
            request_batch=Host_request_batch,
            request_stream=None,
            pim_profile_table=Host_pim_profile_table,
            hbf_track_table=Host_hbf_track_table,
            warmup_iteration=0,
            scheduling_interval=gpu_sched_interval,
            scheduling_enable=gpu_sched_enable,
            offloading_enable=offloading_enable
        )
        gpu_system.system_setup()
        gpu_system.sim(scheduling_enable=gpu_sched_enable)

        # 打印原有信息
        print(f"gpu_energy: {gpu_system.energy_stats}")
        print(f"-----------------------------")
        print(f"gpu_latency: {gpu_system.latency_stats}")
        print(f"-----------------------------")
        print(f"gpu_energy: {gpu_system.energy_stats.get('sum')}, gpu_latency: {gpu_system.latency_stats.get('sum')}")
        if gpu_system.scheduling_result is not None:
            request_count, iteration_latency, throughput = gpu_system.scheduling_result
            print(f"-----------------------------")
            print(f"Scheduling Result → request_count: {request_count}, iteration_latency: {iteration_latency}, throughput: {throughput}")

        # 写 CSV：把 gpu_system.energy_stats（字典）和 gpu_system.latency_stats（字典）所有字段写入
        write_stats_csv(
            args.model,
            args.length,
            args.request,
            "gpu",
            act_frequency,
            gpu_system.energy_stats,
            gpu_system.latency_stats,
            gpu_system.scheduling_result,
            offloading_enable
        )

    else:
        PIM_request_batch = infra.Request_Batch((act_frequency / 100), model)
        request_track_table=   {}
        base = args.length
        for i in range(args.request):
            PIM_request_batch.append(i, base + 256, base + 256 + args.warmup + 4)
            #print(args.warmup)
            request_track_table[i] = HBF_Track_Table(int(args.length / act_frequency * 1.5))
        PIM_pim_profile_table = PIM_Profile_Table(Hardware_config_PIM["PIM"])
        PIM_pim_profile_table.build_profile_table()

        # 把 track table 的参数强制为整数（避免浮点）
        #PIM_hbf_track_table = HBF_Track_Table(int(args.request * args.length / 10 * 1.5))

        pim_energy_stats = energy_stats()
        pim_latency_stats = latency_stats()

        pim_system = infra.System(
            pim_energy_stats,
            pim_latency_stats,
            model,
            Hardware_config_PIM,
            request_batch=PIM_request_batch,
            request_stream=None,
            pim_profile_table=PIM_pim_profile_table,
            hbf_track_table=request_track_table,
            warmup_iteration=args.warmup,
            scheduling_interval=pim_sched_interval,
            offloading_enable=offloading_enable
        )

        pim_system.system_setup()
        pim_system.sim(scheduling_enable=pim_sched_enable)

        print("\n========== Simulation Finished ==========")
        print(f"pim_energy : {pim_system.energy_stats}")
        print("------------------------------------------")
        print(f"pim_latency: {pim_system.latency_stats}")
        print("------------------------------------------")
        print(f"SUMMARY → energy={pim_system.energy_stats.get('sum')}, latency={pim_system.latency_stats.get('sum')}")
        if pim_system.scheduling_result is not None:
            request_count, iteration_latency, throughput = pim_system.scheduling_result
            print(f"------------------------------------------")
            print(f"Scheduling Result → request_count: {request_count}, iteration_latency: {iteration_latency}, throughput: {throughput}")

        # 写 CSV：把 pim_system.energy_stats（字典）和 pim_system.latency_stats（字典）所有字段写入
        write_stats_csv(
            args.model,
            args.length,
            args.request,
            "pim",
            act_frequency,
            pim_system.energy_stats,
            pim_system.latency_stats,
            pim_system.scheduling_result,
            offloading_enable
        )
