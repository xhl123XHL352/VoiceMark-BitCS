# VoiceMark 分阶段推理与评测

本指南在项目的 code 目录中使用。课程演示可单独打开 02_VoiceMark_Demo.html。只需核对数字时回到上一级执行 python -B verify.py。项目的目录结构、作者代码出处和复现范围见 [README.md](../README.md)。

## 初次运行

推荐 Linux x86_64、Ubuntu 22.04、Python 3.10，使用可写的数据盘。运行前确认有 ffmpeg、gcc、g++、git、unzip、Python 头文件和 venv。需要联网安装依赖和下载公开模型。代码包附实际用过的 FLAC 子集，含 LibriSpeech 32 条及 VCTK 测试 12 条和留作扩展的 60 条。不会把其他文件当作测试数据。

    sha256sum -c SHA256SUMS
    bash run.sh 00
    bash run.sh 01
    bash run.sh 02

默认模式是 CPU。00 建立隔离环境、运行测试并核验 SpeechTokenizer 和 VoiceMark 文件。01 跑作者 5 个示例。02 用固定清单生成原音、无水印重建、带水印音频与 100 个候选编号，输出 runs/libri32 与 runs/vctk12。均可重复命令续跑，避免改动既有清单、种子、代码和设备设置。

如只完成直接检测，到 02 即可查看 runs/libri32/REPORT.md 和 runs/vctk12/REPORT.md。表格中的未计算项留空。最终音质以 05、07 的报告为准。

## 跑克隆、编辑与听评材料

    bash run.sh 03
    bash run.sh 04
    bash run.sh 05
    bash run.sh 06
    bash run.sh 07

| 阶段 | 实验与输出 |
|---|---|
| 03 | 仅安装所用推理依赖，下载 F5、Vocos 及基线权重。未包含 F5 的 Gradio、训练与 ASR 功能。 |
| 04 | 8 个说话人各两种提示语音，F5 生成 16 条续读。核验配对种子、输出哈希、预测和帧级分数。 |
| 05 | CPU 跑四种方法的 10 个条件，8 条原音重编码对照，另在 44 条原音上跑四种方法的客观音质。WavMark 使用官方滑窗，较慢。 |
| 06 | 同一 8 组再生成 24 条 AudioSeal、Timbre、WavMark 提示的 F5 续读，按各自解码器评测。 |
| 07 | 重新生成 VoiceMark.html、REPORT.md、runs/summary.json、listening/SMOS.html 与听评密钥。 |

生成续读时只输入参考文本、参考音频和新句，不做语音识别。F5 的 base 权重与论文所用具体版本不能确认为同一版。候选并列规则、滤波及压缩参数详见报告。F5 在 CPU 上会耗时很久，先完成 02，再按需求继续。已安装依赖和权重无需重装，优先复用本地文件。

## 扩展克隆器

需要额外的网络流量、CPU 时间和磁盘。CosyVoice 主权重约 2.3 GB。MaskGCT 加 W2V-BERT 约 8.9 GB，另有依赖与下载分块。数据盘建议预留 35 GB 以上，这只是容量规划。每种环境独立安装。模型下载会校验哈希。断网可重复运行相应阶段。

    bash extra_env.sh cosy
    bash run.sh 08
    bash extra_env.sh mask
    bash run.sh 09
    bash run.sh 07

要补齐其余三种水印的克隆对照，完成 05 和 08 后可以单独跑 10，完成 05 和 09 后可以单独跑 11。每个阶段额外合成 24 条。最后再运行 07。中断后按原设置重跑该阶段，已有音频与中间文件会先核对 SHA-256。模型权重不随包分发。

    bash run.sh 10
    bash run.sh 11
    bash run.sh 07

08 使用 CosyVoice-300M，09 使用 Amphion MaskGCT 的英语推理路径。均在相同的前 8 条上分别用原音、带水印提示合成，判定 VoiceMark。09 分批执行 W2V-BERT、离散编码、语义扩散、声学扩散与波形还原，各部分退出后释放模型。各阶段重置成对种子，和官方单进程的随机流有区别。首次下载要访问 Hugging Face 与 GitHub。仅在各自的 decode.json 存在且哈希一致时，07 才纳入相应结果。完成情况请读 LOCAL_RESULTS.md，预置脚本不表示该阶段在 AutoDL 实测过。

## 补充检查

以下实验用于检查克隆是否读出目标句。先完成 08。若要检查 MaskGCT，请在 09 完成后再次跑 12。12 使用 CosyVoice 环境内的 CAMPPlus 和 Whisper base.en，首次需下载约 145 MB 的识别权重。13 和 14 依次生成两组大小写与标点对照，同步导出波形、频谱、编号和自动转写。两种文本格式的结果分开汇总。07 会重新生成演示页。补充检查不是论文表格的一部分。

    bash run.sh 12
    bash run.sh 13
    bash run.sh 14
    bash run.sh 07

在试听页选克隆器和样本。克隆轨道文字显示合成目标，展开下方的“对照转写”可核对实际识别内容。频谱页重做了论文图 3 的对照方式，可拖动同一根时间线观察五路帧分数。

## 4,600 条独立样本

先完成 00。阶段 15 可联网重建扩展数据。如果另有原音包 VoiceMark_Data4600.zip，可把其中的 VoiceMark/scale/data 目录复制到 code/scale/data 跳过下载。results/scale/data 仅供核验，不能代替音频。15 做全量校验，16、17 分别跑 2,000 条 VCTK 与 2,600 条 LibriSpeech 的直接嵌入和解码，18 严格核算。具体抽样规则、数据许可和阶段汇总见 SCALE.md。仅样本量和说话人总数对齐，不能宣称拿到原作者测试集。克隆与传统编辑的主实验使用小样本，独立报告。

    bash run.sh 15
    bash run.sh 16
    bash run.sh 17
    bash run.sh 18

## 空闲卡约束

run.sh 默认使用 CPU。若要用现有的空闲 GPU，在**新的解压目录**中先执行下列命令，再从 00 开始。需要与 PyTorch 2.5.1 cu121 兼容的 NVIDIA 驱动，不要在他人正使用的卡上运行。没有设置开机任务或定时重试。

    printf 'cuda\n' > .mode

入口 run.sh 在 GPU 任务前调用 idle_only.py。多卡、MIG、进程列表不可见、显存占用超过 128 MiB、利用率非零或出现其他进程时放弃启动。连续检查约 5 秒后才启动，运行中轮询 nvidia-smi，发现外来进程或无法核对 PID 时立即终止本次子进程组并以 75 退出。容器 PID 映射不一致也可能导致退出。轮询存在时间窗，无法保证零重叠。要求绝对不共用时保持默认 CPU 模式。仅在重新确认空闲后重跑中断阶段。单卡入口已在 Linux 模拟启动时忙碌和运行途中转忙。本次 A800 使用下面的多卡入口。

## 分数、盲听和记录

SMOS 页面为 15 个匿名场次生成各自的随机顺序。只把 SMOS.html 提供给自愿听评者，另存 key.json。每人独立完成 40 组，10 条参考音来自 8 条 LibriSpeech 和 2 条 VCTK，每条配 4 个版本。收齐 15 个匿名 JSON 后放在 responses 目录，保持文件名不变。运行以下命令可计算按听者聚合的均值和基于听者的 t 区间。

    .vm/bin/python listening.py collect --out listening --responses responses

原文未披露全部听评配对与顺序，本包方案为独立设计。工具不代填分数，缺少场次会报错。独立网页可在同一浏览器按场次保存进度，若浏览器禁用本地存储，请在本次打开期间完成并导出。

作者代码、论文、语料和许可链接见 LOCAL_RESULTS.md。请保留署名。结果和合成音频供课程研究使用。重算时可使用不同 CPU/GPU，浮点误差、音频库和批处理差异均可能改变数字。observed-*.txt 是本地环境记录。Linux 安装脚本按本地依赖调整，未在用户的 AutoDL 机器上安装验证。

## 从结果生成演示和报告

18 会更新 runs/scale_snapshot。完成 18 后再次执行 07 才会把扩展数据写进展示。也可先存部分结果，再运行 07。此时报告会明确显示已完成条数。

    .vm/bin/python scale_report.py --partial --snapshot runs
    bash run.sh 07

完整的原始证据可用下面的命令一键整理。请在 00 到 06 完成并执行过 07 后运行。若已跑 08 到 14，请在新增阶段结束后再执行一次 07。默认输出目录为 release，含独立 HTML、Markdown、代码包与证据包。程序重建 HTML 并逐字节核对，核算候选库、音频摘要和展开表。

    .vm/bin/python -B archive_runs.py release

**重建本次 Word 报告**需要保留项目的 results 目录，使用独立的报告环境，确保系统安装黑体、宋体与 Times New Roman，无需模型权重。本版预先排好 19 页，软件及字体版本差异可能影响分页。修改内容后请复核目录页码。

    python -m pip install python-docx==1.2.0
    python paper_report.py ../results/runs VoiceMark_Report.docx

**重画图表**　configs/report_graphs 存放由逐条记录绘制的 10 张实测图。脚本以 Matplotlib tab10 配色绘制统计图，以 magma 绘制梅尔频谱。可将 VM_SONG 与 VM_LATIN 环境变量设为宋体、Times New Roman 字体文件路径。configs/paper_art 为原论文三幅插图及两个局部，图注与文后索引注明出处。图 1 至图 4、图 14 的原图可用 paper_sources.py 从 ISCA 版论文重新提取，脚本将核对 PDF 摘要。前两条命令可独立执行，第三条仅在需要从原论文重新提取时运行。

    python -m pip install matplotlib==3.9.2 numpy==1.26.4 PyMuPDF
    python report_plots.py ../results/runs ../rebuilt/figures
    python paper_sources.py li25g_interspeech.pdf

在 Windows 上装有 Microsoft Word 时，可在 PowerShell 中运行以下命令。Linux 可以使用 LibreOffice 的 soffice --headless --convert-to pdf VoiceMark_Report.docx，字体和分页需重新检查。

    ./export_pdf.ps1 -InputDocx VoiceMark_Report.docx

Word 稿包含针对本次主实验的分析。若新的主结果不同，脚本会停止，需按新结果修改解读。通用的 show.py、results.py 和逐条 CSV 无此限制。要重建本次课堂提交包，将同次生成的 Word、PDF 放到 release 中，文件名使用 VoiceMark_Report.docx 和 VoiceMark_Report.pdf，执行下列命令。

    python -B deliver.py release

## 扩展集的克隆、编辑与客观质量

阶段 16、17 只跑直接嵌入与解码。若需要按论文表 1 和表 3 的客观指标继续，另有 paper_grid.sh。它将 4,600 条独立抽样语音固定为 575 组，每组 8 条。vctk-000 到 vctk-249 与 libri-000 到 libri-324 互不重叠。每个编号对应一条输入语音，一位说话人可以有多条语音。原始清单和合成环境没有完全公开，按本方案全部跑完仍属于独立样本复现。

先完成 00、03、15，并按前文安装两套额外环境。只核对计划和音频可跳过 03 及额外环境。默认使用 CPU，以下各条命令都在解压后的实验根目录执行。

    .vm/bin/python -B paper_grid.py list > jobs.txt
    .vm/bin/python -B paper_grid.py verify-inputs
    bash paper_grid.sh vctk-000 prepare

先选一组，在同一目录依次执行以下阶段。每组需要 120 条合成语音，其中三种克隆器各自使用原声提示和四种水印提示。每组还包含 328 条编辑与重建记录以及 32 对客观质量测量。可使用 bash paper_grid.sh vctk-000 all 连续完成这一组。请保留同一组内的路径、设备、代码版本和种子。

    bash paper_grid.sh vctk-000 embed
    bash paper_grid.sh vctk-000 edits
    bash paper_grid.sh vctk-000 f5
    bash paper_grid.sh vctk-000 cosy
    bash paper_grid.sh vctk-000 mask
    bash paper_grid.sh vctk-000 check
    .vm/bin/python -B paper_grid.py merge --partial

每组写入 scale/grid/组名。check 核对源录音摘要、提示和目标文本、种子、输出音频、位预测、候选库距离和音质配对后生成 checked.json。merge 会重新核验所有已签出的组。带 --partial 时允许缺组，未跑满 4,600 条的表格放在 scale/grid/partial。只有通过全部校验才写入 scale/grid/full。两者均生成 table1.csv、table3_objective.csv、paper_comparison.csv 和 summary.json。SMOS 需真人听评，重训消融需匹配的权重。

全量计划会产生 69,000 条克隆语音及中间张量，计算与存储成本高。先用第一组的实际用时与磁盘占用估算总成本。下列批处理只适用于主动选择全量评测的情形，日常演示和阶段 00 至 18 均不会自动触发。

    while IFS= read -r job; do
      if [ ! -f "scale/grid/$job/checked.json" ]; then
        bash paper_grid.sh "$job" all </dev/null || exit $?
      fi
    done < jobs.txt
    .vm/bin/python -B paper_grid.py merge

## 怎样复核课堂实验

在另外提供的完整 WAV 证据包根目录执行 python -B paper_grid.py pilot 可用标准库复查已有的 8 条配对实验。在包含本次实验全部运行记录的工作目录运行 python -B paper_grid.py compare 可重建 paper_comparison.csv。原始参考数值及论文 PDF 摘要存于 configs/paper_targets.json。对照表的实测列与论文列独立，差值为实测减论文。幅度条件的两档和滤波条件的三档各按等权汇总。只要一条 WavMark 录音未返回载荷，整组 ACC 和 FAR 均留空，解码计数保留。表 2 完整模型行复用表 1 的 CosyVoice 结果。

主实验和扩展集的 2,000 条 VCTK 使用 CPU。其余 2,600 条 LibriSpeech 在一张 A800 上运行。扩展直接检测的低内存入口 lowmem.py 在 3 条复查录音上得到一致的预测和音频摘要。MaskGCT 的 CPU 内存映射入口 mask_mapped.py 用一条已有样本分段比对，语义、首层与完整声学码的 679、371、4,452 个离散值均一致。此核验只覆盖该样本。AutoDL 默认使用常规加载。预先验证了扩展清单和课堂实验的指标复算，未在远端全量执行 575 组评测。

## 代码导航

| 任务 | 入口 |
|---|---|
| 模型、输入、固定版本 | configs、vmkit/assets.py、vmkit/model.py、fetch_other.py、compact.py |
| 嵌入与比特、归属计算 | vmkit/evaluate.py、vmkit/metrics.py、vmkit/report.py |
| 三种克隆器与基线 | vmkit/clone.py、vmkit/decode_clones.py、other_models.py、mask_staged.py、clone_controls.py、mask_controls.py |
| 编辑与质量 | compare.py、objective.py |
| 交叉检查与文本对照 | crosscheck.py、clone_audit.py、sentence_case.py |
| 可视化与听评 | frames.py、figure3.py、show.py、showcase.html、listening.py、listening.html |
| 扩展抽样与汇总 | scale_data.py、scale_eval.py、scale_report.py、scale_pack.py |
| 分组运行与论文对照 | paper_grid.sh、paper_grid.py、configs/paper_targets.json |
| 报告、归档与核验 | results.py、paper_report.py、export_pdf.ps1、archive_runs.py、deliver.py、check_evidence.py、check_submission.py |
| 环境与测试 | run.sh、extra_env.sh、idle_only.py、test_guard.py、tests |


## 共享服务器上的扩展评测

本次服务器仅运行 4 条 VCTK 对照与 2,600 条 LibriSpeech 直接检测。使用 Python 3.10.12、PyTorch 及 torchaudio 2.7.1+cu128、NumPy 1.26.4、SciPy 1.15.3、SoundFile 0.13.1、einops 0.8.1、omegaconf 2.3.0。代码、依赖和缓存与语料、权重、结果分开存放。以下示例针对已有环境、已校验权重和解压语料的共享机器。此处将本项目 code 目录放在 C/package 下，模型源码和权重放在 D/inputs/assets/voicemark 下。将 C 和 D 设为各自获准使用的绝对路径，依次放好 C/package、C/env、D/inputs/data、D/inputs/assets/voicemark。只在调度器授权的卡上使用。指定物理卡编号与 UUID，守护脚本不自动选择其他卡。

    set -eu
    umask 077
    : "${C:?code root}" "${D:?data root}" "${GPU_UUID:?assigned GPU UUID}" "${VM_GPU_INDEX:?assigned GPU index}"
    export VM_GPU_INDEX
    mkdir -p "$C/tmp" "$C/home" "$C/cache" "$D/results"
    export TMPDIR="$C/tmp" HOME="$C/home" XDG_CACHE_HOME="$C/cache" CUDA_CACHE_DISABLE=1
    export TORCH_HOME="$C/cache/torch" HF_HOME="$C/cache/hf" PYTHONNOUSERSITE=1
    export OMP_NUM_THREADS=3 MKL_NUM_THREADS=3 OPENBLAS_NUM_THREADS=1
    cd "$C/package"
    "$C/env/bin/python" -Bsu idle_guard.py "$GPU_UUID" scale_eval.py libri --device cuda --threads 3 --root "$D/inputs" --assets "$D/inputs/assets/voicemark" --out "$D/results/libri" --start 0 --end 2600

多卡入口以 NVML 连续检查空闲状态 5 秒，启动后约每 120 毫秒检查一次计算和图形进程。设备身份不符、监控异常或检测到其他任务时终止本任务，保留已完成记录。轮询无法完全排除瞬时重叠。停止后先重新核对占用，禁止自动抢占重启。复跑 4 条对照时改用 vctk、--end 4 和独立的 --out 目录。合并时将两份正式结果分别置于 scale/direct/vctk 与 scale/direct/libri，scale/data 保留原清单，再执行 python -B scale_report.py --snapshot runs。不要合并对照记录。
