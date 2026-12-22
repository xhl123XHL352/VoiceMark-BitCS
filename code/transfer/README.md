# 跨设备评测记录合并

本目录保留本次异构实验使用的归档和核验工具。单机推理仅需使用 run.sh，无需运行这里的脚本。

服务器侧使用 python -B export_results.py 数据目录 final。数据目录下的 inputs/data 为清单，results/pilot 为最初 4 条 VCTK 的对照，results/libri 为 2,600 条 GPU 记录。程序生成 results/export_final.zip 并打印 SHA-256。

将导出文件复制到 transfer 目录，确保 code/scale/data 中有相同清单且 code/scale/direct/vctk 下已有 CPU 记录。进入 transfer 目录后执行 python -B sync_gpu.py final 导出文件的SHA256 --inspect 只做检查。移除 --inspect 后写入已验证的本次 GPU 记录。模型版本、设备及环境校验针对本次实验，其他环境需独立建档。英文参数 part 用于阶段快照。