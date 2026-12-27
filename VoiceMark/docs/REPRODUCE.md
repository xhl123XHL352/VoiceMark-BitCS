# 在新目录重跑

下文的项目根目录为仓库中包含 run.py 的 VoiceMark 子目录。所有相对路径以该目录为起点。已展开的完整包可以直接运行。先读 [README](../README.md)，用工作台处理一条新录音即可检查主功能。

## 选择验证深度

|目标|做法|输出|
|---|---|---|
|确认模型真的能运行|`run.py doctor`，再把 `embed` 保存的 WAV 交给独立的 `detect` 进程|新请求编号、输入及输出摘要、读回值|
|核对发布文件和数字|`run.py verify` 或 `run.py verify --full`|读文件、重算分子与分母。完整模式还读所有音频和资源包展开文件，不启动推理|
|重做 1 条以上推理|下文的短试验|新生成的 WAV、逐条 JSON、协议、对照|
|完整重做|六组原始实验、CPU 对照、扩展 F5 和独立复验|留在 `runs/` 下的独立实验树。完整运行需要大量计算时间与磁盘空间|

已附批次的原始结果在 `records/`，包括阶段日志、音频和每次设置。`data/` 是由它们生成的检索表。原始语料在 `dataset/`，44 条小样本及各自清单在 `core/data/`。系统不把上次结果用作新输入的预测。新生成的结果不会自动替换网页中的发布版。

### 可选的独立复算

工作台在浏览器内用 JavaScript 另算归属和文字对齐。需要在终端查遍发布版时，可以使用支持 ES 模块的新版 Node.js，在项目根目录执行以下命令。此处没有加载语音模型，也无需安装前端依赖。

```powershell
node tests/recount.mjs
node tests/texts.mjs
node tests/mandarin.mjs
node tests/reference.mjs
```

第一条重算 15 个归属分组。合并组包含相应子集，因此程序另外核对 16,290 条不同观测。第二条遍历原音、合成音和第二套英文转写。第三条从 `data/signals.jsonl` 与随包单字表核对两套普通话字错计数、目标句与提示的对应关系，并在内存中验证篡改行和缺失行会被拒绝。普通话合成音按 `target_id` 查同文实录，按 `id` 查所用提示。相同文字可以对应多份不同的提示音。第四条重算 812 份长提示复验所用的前缀、两轮转写错误数和水印判定，核对音频重复情况与分组差值。

## 按种子或编号抽检

无需重新合成，直接对保存的 WAV 做新推理。在项目根目录任选下面的命令。前两条真实推理，后两条只核验记录。

```powershell
$python = '.\runtime\python.exe'
$save = Join-Path 'runs' ('spot-' + [guid]::NewGuid().ToString('N'))
& $python -B -X utf8 client/spotcheck.py --seed 'VoiceMark-2025-IS' --device cpu --out $save
& $python -B -X utf8 client/spotcheck.py --rows 16703 17444 --device cpu
& $python -B -X utf8 client/spotcheck.py --verify $save
& $python -B -X utf8 client/spotcheck.py --verify validation/spot-pair
```

更换引号中的种子可更换抽样，省略 `--seed` 时自动生成。按 `data/signals.jsonl` 的 `row` 选行，要求 `method` 为 VoiceMark 且 `status` 为 decoded。按直接检测、原实验复测、层干预、十标签、百标签、F5 扩展分组，各组取 SHA-256 最小的一行。计算摘要的内容依次是种子、分组键和十进制行号，以换行符分开，UTF-8 编码，末尾不加换行。抽的是观测行，同一录音可能出现在不同条件。没有 05 包时自动使用精选录音，也可用 `--showcase` 指定。不同安装范围的候选集不同。按行号抽检时跳过分组选择。

- [抽样脚本](../client/spotcheck.py) 先生成 `selection.json`，包括范围、种子或行号、读数表摘要及原 WAV 摘要。复制录音时只用编号命名。
- [独立读取进程](../client/read_wavs.py) 不加载实验表、真值或源文件名。保留首声道，22.05 和 24 kHz 输入先用 torchaudio 转到 16 kHz。保存每帧分数与 4 组分类器原始输出至 `blind/blind.json`。`001.wav` 起依次对应抽检清单各行。
- `comparison.json` 列出与归档候选不同的位置及与真实写入值不同的位置，后者对原音为空。两者都从 1 开始数。不同设备、计算库和线程数可能产生差异。程序不会为匹配旧读数重新抽样，核验时从原始分类输出、逐帧值和 WAV 重新计算。抽检只检查保存文件的解码，不证明原合成过程或整库没有问题。

## 初始化 PowerShell

请从项目根目录启动 PowerShell。每轮替换 `$job` 或重新执行本段。脚本使用完整包的便携解释器，禁止 `-O`，以便所有断言生效。若机器没有 NVIDIA CUDA 环境，把 `$device` 改为 `'cpu'`，并跳过需要两种设备的交叉验证。

```powershell
$python = (Resolve-Path -LiteralPath '.\runtime\python.exe').Path
$job = Join-Path $PWD ('runs\run-' + [guid]::NewGuid().ToString('N'))
$device = 'cuda'
New-Item -ItemType Directory -Path $job | Out-Null
function Invoke-VoiceMarkExperiment {
    & $python -B -X utf8 -u @args
    if ($LASTEXITCODE -ne 0) { throw "VoiceMark 子进程返回 $LASTEXITCODE，请检查上方日志。" }
}
Invoke-VoiceMarkExperiment run.py doctor --device $device
```

下面的命令按顺序运行，避免多个模型同时占满内存。完整包配套 GPU 运行环境为 PyTorch 2.7.1+cu128，CPU 运行环境为 2.5.1+cpu。批次的设备、软件版本、线程数在 `protocol.json`、`environment.json` 和 `records/suite/logs/` 中。两种环境的差别包含设备、算子库与 PyTorch 版本，不能仅凭结果不同判定是哪一个因素导致。

### 快速重做一条

```powershell
Invoke-VoiceMarkExperiment lab/trial.py dev-clean --limit 1 --device $device --out "$job\short-root\trials"
Invoke-VoiceMarkExperiment run.py detect "$job\short-root\trials\dev-clean\audio\1272-141231-0000\registered.wav" --device $device --out "$job\short-check"
```

第一条输入为 `1272-141231-0000`。在 `short-root/trials/dev-clean/audio/` 试听原音、未登记和已登记的 WAV，以及三者各自经 Opus 处理的结果。每条记录含十六位真值或空值、模型读数、位错和 SHA-256。第二条命令只接收新生成的已登记音频，单独读回。可以把输出的 prediction 与第一条命令生成的记录中相应条件的 pred 比较。D 节的独立复验脚本需要完整的对应批次。下面的可选命令会再次真实地合成三段目标新句。

```powershell
Invoke-VoiceMarkExperiment lab/scale_run_v2.py dev-clean --trials "$job\short-root\trials" --out "$job\short-clones" --limit 1 --device $device
```

短实验完成后，用以下命令检查输入和输出摘要、三种提示、两次检测及设备版本。它只核对文件，第一条针对刚刚生成的目录，第二条查看随包的 [CPU 原始六路记录](../validation/short-cpu/short-root/trials/dev-clean/results.jsonl)、[独立检测](../validation/short-cpu/short-check/receipt.json)及[三路克隆结果](../validation/short-cpu/short-clones/dev-clean/read/results.jsonl)。仅测试一次完整执行，不包含断点续跑。没有重新推理需求时可单独运行第二条。

```powershell
Invoke-VoiceMarkExperiment client/verify_short.py "$job"
.\runtime\python.exe -B -X utf8 client/verify_short.py validation/short-cpu
```

随包 CPU 运行的三次合成分别耗时约 167、166、161 秒。当时主实验也在运行，耗时不作为性能基准。固定种子不能保证 GPU 和 CPU 生成相同的 WAV。此短实验用于验证命令，不重复计入主实验条数。

## 完整批次

### A　直接检测与来源匹配

```powershell
Invoke-VoiceMarkExperiment lab/trial.py libri vctk open dev-clean dev-other mandarin --out "$job\trials" --device $device --threads 3
```

- `libri` 和 `vctk` 使用随包原始清单和已有随机编号。每句先保存无水印 PCM16，再写入、落盘，重新加载两个文件分别检测。合计 9,200 个条件。
- `open` 是此前已分析的 32 人、640 句 test-other，单列复验。每句产生原音、未登记水印、已登记水印。
- `dev-clean` 和 `dev-other` 额外取 73 人各 10 句。`mandarin` 取 200 个不同文本编号，每组均保存原文件及 24 kb/s 单声道 Opus 语音模式的三路结果。原始压缩流也保留。不将这一种转码等同于特定社交平台。
- 十标签规则见 [design.json](../lab/design.json)。在同一份检测输出上更换规则，计算五项相互有区别的业务指标。统计按语料、传输条件和方法分开。英文区间把同一人的全部句子作为一个单位，按说话人有放回抽 5,000 次，取第 2.5 和 97.5 百分位。已登记正确、错归属、拒绝之和等于该组已登记录音数。普通话不估算按人区间。

一次性完整 CPU 运行占用可能较大。对任一组可单独使用 `lab/bounded.py`，例如下文 D 的 `open` 复验。该脚本等待每条记录落盘后轮换进程，不改变原清单和线程设置。需要自己暂停时，在相应 `--out` 目录新建名为 `PAUSE` 的空文件。看到退出码 75 后，移走自己创建的标记，重复同一命令，`trial.py` 需加 `--resume`。不要同时操作同一个输出目录。`--limit` 改变试验协议，短试验不能续接成完整试验。

**补充复算**　在主要比较完成后增加两项分析。它们只读取同一批真实语音的分数和位串，无需再合成或改变原始读数。

- [门槛复算](../data/thresholds.csv) 逐项改变分数门槛，在 20 个分数位置分别应用示例数差和位差至多 2 的规则。界面滑块按预设次序切换，不影响实际服务的 0.01 门槛。
- [等容量数差](../data/matched-sensitivity.csv) 令每个标签和位差至多 2 的邻域一样，恰好接收 137 种位串。按四组数差挑选唯一最近且数差小于 10 的候选。从小到大选取，边界层按 `sha256("VM-matched:<种子>:<标签位串>:<候选位串>")` 排序补足。固定展示种子 2025，完整枚举其[接收表](../data/matched-words.csv)。另将种子从 2025 到 2124 依次复算，逐项给出最小和最大计数，两个端点可能来自不同的排序。这是规则敏感性分析，不增加实验录音数，也不把它当作置信区间。生成逻辑见 [matching_controls.py](../lab/matching_controls.py)。

#### 固定 100 标签的追加验证

```powershell
Invoke-VoiceMarkExperiment lab/registry_run.py --out "$job\registry100" --device $device --threads 2
```

[登记库](../samples/registry100.json) 保留原 10 项，按固定顺序添加 90 项，所有编号两两至少差 5 位。[实验清单](../lab/registry100.jsonl) 复用 VCTK 原始输入，剔除小样本组说话人后选 100 人，每人 10 句。每个已登记编号使用 10 次，未登记编号允许落在登记编号的邻域内。固定清单先于写入生成。未登记的条件检验意外误认，不能外推到主动冒用已登记编号。该组没有新增 1,000 条独立原始录音。

每句同时保存原音、未登记、已登记以及三路 Opus 音频。6,000 条观测各用同一读数复算六种规则。按库选择半径时先要求任意两个登记编号的距离大于半径的两倍，再把各邻域中的字符串总量限制到 65,536 的 3% 以内。该设计不依赖模型分数分布。原示例的数差规则在这里移植到固定百标签库，和每句都放回真值的百候选实验分开。详细设置见[预设文件](../lab/registry_plan.json)。

在固定库实验结束后，另做[库大小敏感性复算](../lab/book_size.py)。固定原来的顺序，从前十个标签起，每次追加一项，直到一百项。全部 1,000 条原音和全部 1,000 条未登记录音在各个库中身份不变。另取已登记编号始终在库中的 100 组三路配对输入，保持三种条件完全对应。两种传输条件各自复算四条规则，并与[独立枚举](../lab/check_size.py)核对。原清单、预测和音频均保持不变。这里的 91 种设置只用于分析该登记顺序，不增加样本数。

如果只想检查抽样和登记库，以下操作不运行模型。

```powershell
Invoke-VoiceMarkExperiment lab/registry_run.py --manifest-only --out "$job\book-check"
foreach ($file in @("registry100.json", "registry100.jsonl")) {
    $base = if ($file.EndsWith(".jsonl")) { "lab" } else { "samples" }
    if ((Get-FileHash -LiteralPath "$job\book-check\$file").Hash -ne (Get-FileHash -LiteralPath "$base\$file").Hash) {
        throw "固定清单核对失败 $file"
    }
}
```

### B　44 条小样本、三个克隆器与其他基线

```powershell
Invoke-VoiceMarkExperiment lab/pipeline.py prompts controls --out "$job\suite"
Invoke-VoiceMarkExperiment lab/pipeline.py quality listen --out "$job\suite"
Invoke-VoiceMarkExperiment lab/pipeline.py f5 cosy mask --out "$job\suite"
Invoke-VoiceMarkExperiment lab/pipeline.py speech --out "$job\suite"
Invoke-VoiceMarkExperiment lab/recheck_suite.py --suite "$job\suite" --threads 4 --out "$job\suite_read"
Invoke-VoiceMarkExperiment lab/thread_controls.py all --suite "$job\suite" --out "$job\threads"
Invoke-VoiceMarkExperiment lab/audioseal_batches.py write paired --records "$job" --write 20 --paired 90 --reserve 3500
Invoke-VoiceMarkExperiment lab/audioseal_run.py s4 s5 replay --records "$job"
```

也可以在另一空目录执行 `lab/pipeline.py all --out <目录>`。子任务显式使用 CPU。`mask` 可以拆成 `mask_main` 和 `mask_controls`。原始执行记录在 `logs/runs.jsonl`，`{PROJECT}` 与 `{OUT}` 分别代表项目根目录和本次输出目录。出错后先看对应日志，排除问题后继续相同阶段。已生成的文件需通过散列检查。不要在尚未完成提示音时开始下游合成，也不要让两个进程同时写入同一阶段。

|目录|条件数|含义|
|---|---:|---|
|`libri32` 和 `vctk12`|132|每句分别保存原始录音、纯编解码重建、VoiceMark 写入|
|`edits8`|328|原音 EnCodec 8 条，以及 4 个方法各 8 条、每条 10 个条件|
|`quality_libri32` 和 `quality_vctk12`|132|原音 EnCodec、AudioSeal 写入与其重编码|
|`f5_8`、`cosy8` 和 `mask8`|48|每个模型的 8 条原音提示和 8 条水印提示，成对生成新句|
|`sentences/f5_8` 和 `sentences/cosy8`|32|改变文本格式，控制样本和原始提示音|
|三个 `*_controls` 目录|72|三种其他水印方法、三种克隆器、各 8 条|

合计 744 条。52 条仅重建，没有检测值。没有读出载荷的 WavMark 行保留失败状态。音质评估使用 44 份参考录音，逐句与 VoiceMark、SpeechTokenizer、AudioSeal、EnCodec 对齐到共同长度，测 16 kHz 宽带 PESQ、STOI 和去均值 SI-SNR。`quality.json` 保存每个文件及其摘要和测量结果。`speech` 对原音与 VoiceMark 提示生成的 80 条新句运行 Whisper base.en 和 CAMPPlus。WER 用总编辑数除以总参考词数。音色最近邻仅在本实验候选池内解释。

`listening/SMOS.html` 内含离线盲听音频。`key.json` 是方法映射与顺序，不应交给受试者。仅在真实完成独立听评后才可汇总。收集工具拒绝缺少编号、无效评分或不足 15 份完整会话的输入，工具本身不能确认参与者身份。

随包文件位于 `records/suite/listening`。双击 `SMOS.html`，选择分配到的场次。每位参加者用一个不同场次，依次听完每组 A、B 两条再评分，第 40 组后导出。使用独立浏览器配置或设备，避免接续他人的本地记录。请只在参加者同意后收集真实的匿名 JSON。页面内含音频和播放次序，面向正常听评，不防止主动查看源码。可选的 `node tests/listening.cjs chrome` 只检查离线播放、顺序与按钮，不提交任何评分。

下列命令适用于完整包，先完成上方初始化。把真实导出的 `SMOS-*.json` 收在新建的 `responses` 目录。将映射复制到新目录，汇总写入 `analysis/ratings_summary.json`，使原始空白听评材料保持不变。汇总以每位听者在同一种方法下的十个评分均值为单位，计算 15 人均值及 t 区间。不能用客观指标或测试脚本替代听者。

```powershell
$listen = Join-Path $job 'listeners'
New-Item -ItemType Directory -Path "$listen\responses","$listen\analysis" | Out-Null
Copy-Item -LiteralPath 'records\suite\listening\key.json' -Destination "$listen\analysis"
# 仅在收齐 15 场真实听评后执行下一条
Invoke-VoiceMarkExperiment core/listening.py collect --responses "$listen\responses" --out "$listen\analysis"
```

#### 第二次检测和线程设置对照

`recheck_suite.py` 对已经保存的 692 条可检测 WAV 再做一次盲检，也包括可能未返回载荷的文件。只传入录音和对应检测器，计算完成再关联真值。VoiceMark 重新使用工作台读取器，其余三种方法加载各自检测器。统一 4 线程 CPU，部分主实验在不同线程设置下运行。原始记录和二次读数均保留在 `suite-blind-check.csv`，结果不一致不会删样本。

`thread_controls.py` 固定 8 条录音、新句和种子。主组写入、MaskGCT 合成、读取分别使用 4、4、4 个线程。再交叉比较 4 或 5 线程写入、4 或 6 线程合成以及 4 或 5 线程读取，并加入原演示保留的 8 份水印提示。每组均有原音对照。总计 5 种提示和合成配置，每种 16 个输出，其中 16 个与主组共用。每份 WAV 读取两次。程序保存各阶段的中间张量和摘要。仅用于定位影响复现的环节，不能视为更多独立说话人，也不替换主组。

要续跑 MaskGCT 线程对照的特定阶段，可以把 `thread_controls.py` 后的 `all` 替换为从未完成处起依次列出的阶段名。顺序为 `write5 inputs wdemo_s4 w5_s4 w5_s6 w4_s6 read5`。本阶段需要的留存提示在 [samples/demo-inputs](../samples/demo-inputs/index.json)。重新提取工具 [extract_prompt_inputs.py](../tools/extract_prompt_inputs.py) 只读取经摘要匹配的 8 份 WAV。

### AudioSeal 重复候选核查

B 节开头的 `audioseal_batches.py` 与 `audioseal_run.py` 依赖 A 中的 `dev-clean`、`dev-other` 和本节 `suite` 已完成。按 [核查设计](../lab/audioseal_plan.json)，`write` 从未写入的 730 份原音出发，以 2025 为种子无放回抽取 730 个二进制编号。`paired` 重新加载检测器，每次只给音频，分别保存 1,460 条结果。对同一个候选有 m 条录音的组计 m(m−1)/2 对。再扣除同一说话人内部的组合，得到跨人的同串对数。所有组合共用这 730 条输入，不用于独立显著性检验。分数是水印概率大于 0.5 的帧占比。候选另行计算，允许分数为零。

`s4` 和 `s5` 在相同文本与种子下分别以 4、5 个 CPU 线程运行 CosyVoice。两套重建的提示来自 `edits8` 和 `quality_libri32`，写入时用 3 和 4 个线程。仅 `4507-16021-0051` 还可加入旧演示中保留的相同摘要提示。追加 9 和 17 份输出，与主实验的 8 份共同构成 34 份。`replay` 以相同读取配置盲检 17 个提示与这 34 个输出。重复实验与原表第 650 至 657 行按录音 ID 对齐。每个阶段的命令、起止时间、摘要与日志见 `records/audioseal`。本次第一个写入进程保存 96 条后主动暂停并释放内存。接着用 `audioseal_batches.py` 对同一清单分段续跑。它逐条验证已有结果，默认等当前录音保存后才切换进程。退出码 75 表示遇到暂停标记，详见 `logs/runs.jsonl` 和 `batches.jsonl`。需要续跑写入和检测时重新执行分段命令，其他三阶段在 `audioseal_run.py` 命令末尾加 `--resume`。

### C　大样本 F5-TTS 迁移

**提示子集更正**　`scale_plan.json` 和 `scale_plan_v2.json` 称 2,600 份 LibriSpeech 提示全部来自 test-clean。实跑的 `lab/libri.jsonl` 和原包协议中的清单摘要一致，按 `source` 拆分是 test-clean 2,513 份（40 人），test-other 87 份（说话人 3528）。另取的 640 句 test-other 与以上两组没有共同说话人。两份计划保留采集时的原文以便验证指纹。没有调整录音、文本或抽样。`data/libri-split.csv` 以提示来源分组。逐条观测表在对应行写有 `libri_split`，合成音另标 `sentence_split`，表示实际采用的目标文字来源。单人样本不能用于推论子集难度。

```powershell
Invoke-VoiceMarkExperiment lab/scale_run.py dev-clean dev-other --trials "$job\trials" --out "$job\uppercase\scale" --device $device --threads 2 --block 800
Invoke-VoiceMarkExperiment lab/scale_run_v2.py dev-clean libri dev-other vctk mandarin --trials "$job\trials" --out "$job\scale" --device $device --threads 2 --block 800
```

第一条命令重做首轮全大写对照，保留 dev-clean 和 dev-other 的 730 组三路。第二条命令重做整套扩展。[第二轮方案](../lab/scale_plan_v2.json) 在发现首轮内容异常后制定。在 LibriSpeech 上，两段文字同时改用句首大写并按需补句号，逐词核对内容一致。VCTK 和普通话原样保留。未登记编号的归属改进是另一项独立实验。第二轮文本调整没有用来选择归属规则或筛掉失败例。

依赖 A 的对应输出。合成和读取使用不同进程。双路条件沿用原始清单的目标句。另三组的目标文本由 [clone_text.py](../lab/clone_text.py) 从经过核验的转写生成。每组共享目标句和随机种子。生成器只保存新的续写语音，按 24 kHz 单声道 PCM16 写出。读取进程先重采样到 16 kHz，再调用工作台读取器。真值仅在读取结束、汇总记录时用于计算正确性。对超过 12 秒的参考音，保留官方 F5-TTS 的自动处理策略并记录是否触发裁剪和预处理后的长度。

每个语料分为 `synth/` 和 `read/` 两个阶段。`--block` 是每个合成进程最多生成的文件数。正常轮换会记录退出码 75，由外层脚本续跑。外部暂停或断电后在相同命令末尾加 `--resume`，重核已有文件后续跑。输入、程序、环境或参数变更时应使用新的目录。不得用试跑样本补正式结果。任务设置见 [scale_plan.json](../lab/scale_plan.json)。

#### F5 生成语句和音色核对

```powershell
Invoke-VoiceMarkExperiment lab/content.py source dev-clean dev-other mandarin vctk libri --trials "$job\trials" --out "$job\content" --device $device --threads 2
Invoke-VoiceMarkExperiment lab/content.py generated dev-clean dev-other --trials "$job\trials" --scale "$job\uppercase\scale" --out "$job\uppercase\content" --device $device --threads 2
Invoke-VoiceMarkExperiment lab/content_v2.py generated dev-clean dev-other mandarin vctk libri --trials "$job\trials" --scale "$job\scale" --out "$job\content" --device $device --threads 2
Invoke-VoiceMarkExperiment lab/factor_run.py synth read speech --records "$job" --device $device --threads 2
```

第一条读取 A 中的无水印原始录音。第二、三条分别核验全大写对照与第二轮新句。也可以在各自语料完成后分开执行。续跑加 `--resume`。协议见 [content_plan.json](../lab/content_plan.json)。逐份保存 5,530 条原音、2,190 条首轮生成音和 11,990 条第二轮生成音的摘要、实际转写、编辑次数、192 维归一化声纹向量及时间。只识别生成的新句，不把参考提示拼回去。识别模型看不到目标句。所有结果均留在水印准确率与归属评价的分母内。

英文按词计算 WER，普通话按字母或数字逐字计算 CER。两者均以总编辑次数除以总参考单位数，保留重复、插入和空转写。普通话主列保留繁简差异，另列将两侧按 OpenCC 单字表中第一候选转换后重算。附加列只反映这一转换对统计的影响。对照原音用于观察识别器本身的误差，目标新句与原音内容不同。自动识别错误不能全部归因于合成模型。

CAMPPlus 比较生成音与对应未处理原音的余弦相似度。另在每个有身份标识的语料内对全部说话人检索，排除这条未处理原音，用每人的其余参考向量均值再次归一化，最高且唯一才算命中。相同内容、口音和录音环境都可能影响结果。分母有别于 B 的八人实验。普通话只有原音与生成音的配对相似度，身份检索留空。

#### 检查目标文字重复

每组不同提示条件共用同一个目标句。组与组之间也可能复用目标文字。检查每个语料有水印的提示条件时，将实际提交给合成器的目标字符串按大小写和标点完全相同分组。LibriSpeech 的 2,600 份提示用了 1,665 个目标 ID，共 1,665 种目标文字。VCTK 的 2,000 份提示用了 1,238 个目标 ID，共 1,110 种目标文字。每条提示的目标转写与其目标 ID 在清单中对应的原文一致，再统一应用各自的文本整理规则。

[逐句分组](../data/f5-target-usage.csv) 给出每句涉及的目标 ID 数、合成条数、成功数和观测行号。成功要求读对全部 16 位并通过 0.01 门槛。[两种平均](../data/f5-target-balance.csv) 用相同录音分别计算全部成功数除以条数、每个不同目标字符串的成功率再取算术平均。`difference_pp` 为后者减前者的百分点变化。[生成代码](../lab/target_balance.py) 和 [独立复算](../lab/verify.py) 分别采用分组平均和按重复次数的倒数加权。该检查是在发现文本复用后追加的描述性对照。仍以录音为主分母，不给出按独立句子推断的置信区间。

#### 分别检查参考句、目标句和句号

最后一条命令对应 [三因素设计](../lab/factor_plan.json)。对清单中 73 名英文说话人的首份已登记提示，各自独立生成八个输出。F5 的 `preprocess_ref_audio_text` 对没有标点的参考句会自动加句号。为固定该条件，所有参考句显式加句号。`000` 表示沿用全大写，目标句无句号。`111` 表示两侧均句首大写，目标句有句号。选择一种因素，在其余两项固定的四种背景下分别做差，计算总编辑差与总参考词数的比。按人配对重抽 5,000 次取区间，不把同一个人贡献的 4 对当作 4 个独立说话人。逐组对照见 `f5-factor-contrasts.csv`。两端条件另与前两轮文件核对 SHA-256。

`factor_run.py` 将合成、读取、转写分开启动，保留命令、日志与文件摘要。`--resume` 会先逐条核查已有数据。所有结果独立存入 `factor/`。本批使用已见过的验证录音，不能把 584 份追加生成结果当作更多独立验证语料或更新主实验分母。

本机首次启动 `speech` 时，环境先找到了 Whisper 20250625。版本断言在处理第一条之前终止了这一阶段，详见 `records/factor/logs/history.jsonl`。保留[前一版执行程序](../lab/history/factor-before-speech.py.txt)及失败日志。当前脚本仅在启动 `speech` 时优先加载锁定的 20240930 源码。汇总器逐行检查两个版本只存在这一差异，合成和水印盲读均沿用其原始凭证。

#### 换一套模型权重转写英文克隆音

```powershell
Invoke-VoiceMarkExperiment lab/second_asr.py suite vctk dev-clean upper-clean upper-other dev-other libri --records "$job" --device $device --threads 2
```

本项在观察到英文识别重复后追加。[处理清单和选择方法](../lab/second_asr_plan.json) 在运行多语种权重前固定。B 中原音与 VoiceMark 提示的 80 条克隆音、C 中第二轮 11,390 条英文新句与首轮 2,190 条全大写对照全部纳入，共 13,660 份。三因素、其他水印基线和普通话不在此范围。依赖 B 的克隆音及 C 的英文合成输出，可按组单独执行，续跑用 `--resume`。

`base.en.pt` 为主结果，`base.pt` 另作复核。两者为同一 Whisper 系列的不同权重，均设英文、温度 0，不提供目标句、先前识别内容和提示音。每条复核记录保存在 `second_asr/<组名>/rows` 中。汇总时按路径与 SHA-256 对应原文件，按英文主结果的分词规则重新计算两套词错率。插入次数可使词错率超过 100%。保留两种结果，主表与水印结论沿用原有分母。两种权重可能同时出错。

[逐条转写](../data/second-transcripts.csv) 保存目标文字、两份转写、时长、编辑数、摘要及观测行号。[分组表](../data/second-asr.csv) 的 `same` 表示规范化后词序列完全相同的条数。`main_above` 与 `second_above` 表示编辑次数大于参考词数的录音数。各行选出主结果编辑次数最多的案例，并列时取最小观测行号。可在网页「数据检索 → F5 扩展」点击对应行号试听。独立复算见 [verify_second.py](../lab/verify_second.py)。

两轮英文对照另见 [f5-text-pairs.csv](../data/f5-text-pairs.csv)。每条记录的 `upper_alt_` 和 `alt_` 分别指向首轮全大写与第二轮改句式的多语种权重复核，后缀依次有 `asr`、`edits`、`words`、`same`、`duration`、`item`。首轮复核按 `upper_wave` 对应音频，第二轮复核按 `sha256` 对应。主结果字段保持独立。

在 VCTK 的两个提示条件中，按上述规则取到下表两例。数值为编辑次数除以参考词数，分母保留为词数。同一行的两个模型使用相同 WAV。

|录音与提示条件|目标句|时长|base.en|base|
|---|---|---:|---:|---:|
|[p277_325 · 无水印](../samples/showcase/5636be68de417fa164e590306813602d3aeb5cf03438e5b9111586255ae205d4.wav)|The people are the hero.|2.368 s|29 / 5|0 / 5|
|[p376_131 · 带水印](../samples/showcase/722bbf4ff7fea5a6b5aacd54116f75e257f5bca073efa0838e00534763509b61.wav)|Please call Stella.|0.725 s|60 / 3|2 / 3|

第一例的主转写在目标句后多次输出数字 8。第二例的主转写出现大量重复，另一模型只输出 `Please`。这两例按主转写的极端值选取，用于排查自动识别差异，不能代表抽样平均情况。两例均保留在分母中。

#### 长提示自动裁剪后怎样配参考文字

先完成 C 中 LibriSpeech、VCTK 的第二轮双路合成、盲读、语句与音色核对、两套英文转写。在相同的项目目录和 PowerShell 会话执行下面的命令。其他语料不参与此次复验。

```powershell
Invoke-VoiceMarkExperiment lab/reference_run.py align synth read speech second --records "$job" --device $device --threads 2
```

这是观察到长提示组词错较多后做的[追加检验](../lab/reference_plan.json)。按原合成日志选取任一路出现自动裁剪的全部提示对，实测来自 LibriSpeech 的 401 组、VCTK 的 5 组。每组的原音和水印提示都复验，包含所有识别失败、未缩短参考文字和水印读取失败的样本。其余 4,194 组保留在[原实验分组表](../data/f5-reference-overview.csv)，不另做合成。

1. `align` 重新执行 F5-TTS 1.1.4 的提示音预处理，用原合成记录中的 SHA-256 核对实际保留的 WAV。Whisper base.en 只听这一段。按词计算它的转写与参考原文每个非空前缀的编辑距离，最小者并列时取最长的前缀。缩短后补句号。若没有发生裁剪、转写为空或选到最后一词，保持全文。合成器接收原文中的词，转写只用来估计边界。
2. `synth` 使用原提示 WAV、相同目标句和种子重做 32 步合成，重新核对预处理摘要。`read` 只读新 WAV 的水印。`speech` 保存 base.en 的识别文本与 CAMPPlus 说话人向量，使用原实验同一套检索库。`second` 用多语种 base 指定英语再转写一次。识别新句时均不提供目标词。
3. 运行 E 汇总，核对[逐句记录](../data/f5-reference-records.jsonl)、[分组](../data/f5-reference-counts.csv)和[差值区间](../data/f5-reference-intervals.csv)。`row` 对应主实验新句，`prompt_row` 对应写入前或写入后的提示。用 `base_` 与 `aligned_` 比较同一路提交全文与提交所选前缀的结果。`recovered` 同时需要 16 位完全相同和分数达到 0.01。原音没有编号，这项留空。差值为前缀条件减去全文条件，按语料与说话人组成的键配对重抽 5,000 次。词错率用总编辑数除以总目标词数。
4. 在「数据检索 → F5 扩展 → 长提示被裁短后，参考文字还匹配吗？」选同一条目，对听原始提示、模型接收的片段和两次新句。原音与水印提示的裁剪边界可能不同，参考文本长度还会影响 F5 估算的合成时长，不能把变化全部归到语言内容上。此处重用主实验录音，不增加独立测试人数，不覆盖主实验。

分组表里 `unchanged` 是参考文字未变的数量。`same_unchanged` 与 `same_changed` 分别统计参考文字保留和缩短时，两次生成 WAV 的 SHA-256 相同的条数。`different_read_on_same` 与 `different_asr_on_same` 只检查文件相同的记录，分别核对候选位串或过线结果是否变化、两套转写中是否有任一项前后不同。

`longer` 与 `shorter` 统计复验音频时长的增减，`changed_batches` 比较实际分段数。`peak_files` 统计至少有一个浮点采样点绝对值达到 1 的文件数。两路中共有 3 条复验录音长于工作台的 30 秒上传限制。批量水印读取、转写和声纹核对均使用完整 WAV。可在数据页播放、下载原记录。[逐项设置](../lab/reference_plan.json)不把录音时长变化与参考文字内容的影响拆成独立因果效应。

各阶段的输入摘要、运行版本与完成状态存于 `$job\reference\<阶段>`。命令、分段日志与退出状态见 `$job\reference\logs`。需要暂停时，在 `$job\reference` 下新建空文件 `PAUSE`，当前条目结束后进程以 75 退出。继续时只移除这个标记，原命令末尾加 `--resume`。恢复前会核对已有结果及参数。已发布的 `records` 只用于读取。

### D　实现和环境交叉复验

```powershell
Invoke-VoiceMarkExperiment lab/independent_check.py libri vctk open dev-clean dev-other mandarin --records "$job" --out "$job\independent" --device $device
Invoke-VoiceMarkExperiment lab/mechanism.py --device cpu --out "$job\mechanism"
Invoke-VoiceMarkExperiment lab/mechanism.py --device cuda --out "$job\crossdevice"
Invoke-VoiceMarkExperiment lab/bounded.py open --out "$job\cpu" --rows 18 --reserve 3000
Invoke-VoiceMarkExperiment lab/redecode.py --source mechanism --records "$job" --out "$job\read_gpu" --device cuda
Invoke-VoiceMarkExperiment lab/redecode.py --source crossdevice --records "$job" --out "$job\read_cpu" --device cpu
Invoke-VoiceMarkExperiment lab/redecode.py --source cpu/open --records "$job" --out "$job\open_read_gpu" --device cuda
Invoke-VoiceMarkExperiment lab/redecode.py --source trials/open --records "$job" --out "$job\open_read_cpu" --device cpu
```

上面两条 `open` 固定音频对照默认 A 用 CUDA 运行。`mechanism.py` 将同一批 44 条录音分别置于 9 种 RVQ 写入条件。语义层单独写入只作干预，不代表正式模型采用了该路径。原始记录中 0 对应语义层，1 至 7 对应声学层。界面从 1 开始计数，对应第 1 层与第 2 至 8 层。固定 WAV 再换读取器的试验有助于区分写入与读取环节。所有复验都与主结果分开计数。`independent_check.py` 对同一批原始语料重新嵌入并核对生成文件，同时盲读 A 已保存的全部 WAV。它与参考实现共享编解码器和权重。数值一致仅表明该环境下的实现一致性。

#### 固定同一份 WAV，分别改变运行库、设备和线程数

[同文件复验](../lab/readback_plan.json) 是在核对 `2300-131720-0041` 时发现两条候选不同后追加的。它独立使用随包 `records` 内的原 WAV，结果单独存放在 [validation/readback](../validation/readback/summary.json)。直接检测和 44 条小样本实验中的 33 个相同录音编号全部纳入。每个编号的原音摘要一致，只读一份。写入相同编号所得的两份 WAV 摘要不同，都保留。共 99 份音频，检查同一文件在不同条件下会得到什么候选与分数。此次复验没有增加独立录音。

只想核对已有读数，从项目根目录执行 `.\runtime\python.exe -B -X utf8 lab/check_readback.py`。此命令从四个分类头的 64 个数值恢复候选编号，从逐帧值复算分数，并重新组合指定录音的编码特征和量化向量，逐一核对送入检测头的残差摘要。加 `--full` 还会核对实际 WAV，需要 05 包。

需要重新推理时先执行本页「初始化 PowerShell」，使用完整安装及可用的 CUDA 设备。这里的输入来自随包录音，使用独立输出目录，和 A 至 E 的全量重做相互独立。

```powershell
$probe = Join-Path $job 'readback'
foreach ($config in 'cpu4','cpu3','compat4','compat3','cuda3','cuda4') {
    Invoke-VoiceMarkExperiment lab/readback.py $config --out "$probe"
}
foreach ($config in 'cpu4','cuda3') {
    Invoke-VoiceMarkExperiment lab/readback.py $config --cross --out "$probe"
}
Invoke-VoiceMarkExperiment lab/check_readback.py --folder "$probe" --write --full
Invoke-VoiceMarkExperiment lab/check_readback.py --folder "$probe" --full
```

`cpu` 为 03 包在 CPU 上运行，`compat` 将 12 包的 PyTorch、torchaudio 设为仅用 CPU，`cuda` 由 12 包在 GPU 上运行。末尾数字为 CPU 线程数。每个配置使用独立进程。按配置查看 `protocol.json` 中的软件版本、输入、时间、权重摘要和实现摘要，按 `results.jsonl` 中的 `id`、`role`、`sha256` 对应同一 WAV。`indices` 是语义层各帧码本下标，`frame_scores` 是存在分数，`logits` 是四组未做 softmax 的分类输出。组内将最大值的下标按低位在前排列，每个下标对应四位。只看候选会忽略存在门槛。

`--cross` 只针对上述一条原音。把 A（`cpu4`）和 B（`cuda3`）的编码输出、第一层量化向量和检测头运行环境分别组合。原始特征以小端 float32 按 `[1, 1024, 帧数]` 保存到 `encoder.f32` 与 `semantic.f32`。检测头接收编码输出减第一层量化向量。八次组合包含两次原路径重做和六次中间变量干预。检查三项全为 A 或全为 B 时，逐帧结果和分类输出是否能回到对应的普通读取。操作入口在「数据检索 → 从文件反查实验记录 → 同一 WAV 出现两次读数 → 同一份 WAV，换设备或线程重读」。

`summary.json` 的 `groups` 每个比较均按 `all`、`clean`、`direct`、`suite` 列出配对总数、候选变化数、过线判断变化数、第一层至少一帧下标变化的文件数。后三组组成第一组。`matched` 将每个原配置的 33 份原音和对应写入音对回主表。`focus` 保存交叉试验和两套环境的中间数值差异。该定位只针对这次本机配置与这段录音，不用于证明历史记录所称的 GPU 型号。

### D.1　分类头权重与近邻误认

先完成 A、固定百标签组和 C 的第二轮合成及检测。此步只对已有 WAV 重新推理，不向检测器传递真值、标签库、说话人或提示音。脚本按 100 份一批落盘，中断后可以在原命令加 `--resume`，已完成的批次会重新核对音频摘要。修改过原文件、权重或程序请新建输出目录。

```powershell
Invoke-VoiceMarkExperiment lab/support_read.py open dev-clean dev-other mandarin registry100 f5-dev-clean f5-dev-other f5-mandarin --device $device --threads 2 --records "$job" --out "$job\support"
```

[追加实验设定](../lab/support_plan.json) 记录在看到既有逐位规则的误认情况后、此次批量保存分类权重前。十标签组 7,500 份，百标签 6,000 份，F5 三路 2,790 份。对 16,290 份既有 WAV，保存每次的原始逐帧分数和 4 × 16 个 softmax 权重。F5 新句使用 24 kHz 单声道原文件，经与 C 相同的方式转为 16 kHz。其余直接读取 16 kHz PCM16。复核只比较同一次重读上的规则。保留原始候选、原始分数及重读差异。

先按库大小选择互不重叠的逐位半径，再核对匹配标签在四个分类头中是否都排在前两名。每个头将标签类别的权重除以最大权重，四项相乘至少为 1/4 才保留。比值不能解释为身份概率。把名次与权重比分开验证，并列出权重比门槛从 0 到 1 的六个位置。对照完全匹配时注意已登记的误拒代价。该分析重用旧语料，是探索性复验，未取代主要方案。

[逐条读数与四个权重向量](../data/support-observations.csv)、[六种规则](../data/support-metrics.csv)、[配对变化](../data/support-intervals.csv)、[权重比敏感性](../data/support-ratios.csv) 由下一步生成。`dev` 是 `dev-clean`、`dev-other` 的汇总，不能与这两组相加。`correct_unknown_claimed` 是读对未登记编号仍被认领的条数，包含在 `unknown_false` 中。[独立核查](../lab/verify_support.py) 从逐组权重重算投票、首例和区间。

### E　从记录生成独立结果

```powershell
Invoke-VoiceMarkExperiment lab/summarize.py --records "$job" --out "$job\derived" --full
```

`--full` 会核对输入和产物的摘要。开发时可对已经完成的批次使用 `--partial` 输出到单独的新目录，结果标为未完成，不得覆盖 `data/`。发布版的 `verify --full` 还会从随包记录临时重建相同表格并比较结果。复跑时间戳、处理时间和新文件摘要未必相同，尤其是硬件、线程数、模型库或生成文本分段发生变化时。

`data/attribution.csv` 给出各组的八种规则，`data/intervals.csv` 是配对区间，`data/f5-observations.csv` 是扩展克隆逐条记录，`data/suite.csv` 是 744 条基线与小样本记录，`data/levels.csv` 是分层试验。每次推理可以由 ID 和条件回到 `records/` 中的文件。批量检索时，优先使用 `signals.jsonl` 以保留前导零。历史工程对照只放在 `validation/archive/`，不会参与本版结果生成。

|其他文件|可核对的内容|
|---|---|
|`speech-paired.csv`、`speech-paired-rows.csv`|固定随机种子和目标新句的带水印与无水印提示配对。重叠统计将「0.01 过线且整串正确」与「原字形规范化转写零编辑且英文同人检索命中」逐条相交。普通话只核对文字。比例始终以原组全部条目为分母，合并行单列|
|`f5-levels.csv`、`f5-peak-subsets.csv`|F5 合成时浮点波形绝对值达到或超过 1 的采样点和按整组判断的追加复算。所有主结果保留，存盘前的浮点峰值和满幅点数来自合成记录，PCM16 文件无法还原超出量程的原始浮点值|
|`registry-size.csv`、`registry-size-pairs.csv`|库大小变化的汇总及逐条配对重算。all_clean、all_unknown 使用各 1,000 条的对照，其他五项使用各 100 条的固定配对组|
|`registry-observations.csv`、`registry-metrics.csv`、`registry-intervals.csv`|固定 100 标签的逐条判定、两条传输链路和六种规则、配对重抽区间|
|`f5-text-effect.csv`、`f5-text-pairs.csv`|同一录音和种子，参考和目标词不变，改变两段文字的大小写和结尾标点。首轮为 `upper_`，第二轮在汇总表标为 `sentence_`。逐句表含两轮的原始读数、实际文本、音频路径和 SHA-256。按说话人重抽 5,000 次，区间为第二轮减首轮。不能单独区分大小写和标点的作用。两轮不会重复计入主统计。|
|`content.csv`、`content-observations.csv`|英文、普通话自动转写和同人检索的分母、可逐句复算的转写、原文、错误数、录音摘要|
|`mask-threads.csv`、`mask-matched.csv`|写入与合成线程组合、两套读取配置、同句对照和中间产物摘要|
|`same-wave.csv`、`same-score.csv`|相同文件的所有记录、不同文件完全相同的浮点分数，按检测方法区分。后者还给出浮点数的精确十六进制表示|
|`same-clone-bits.csv`|同一克隆实验、同一方法内不同条目出现相同候选位串。没有重复项时省略该表|
|`timing.csv`、`timing-extremes.csv`|以输入句或单一合成条件为单位，去除相同任务的重复计时，列出各组中位数、分位数、耗时最长的十条和指定复查项|
|`no-reading.csv`|未安排检测的重编码结果和未返回载荷的检测结果。两种状态分开保留|

检查重复与差异只用于定位需复核的记录。相同候选位串、重复分数、不同计时或跨设备不一致都不足以单独认定造假。原表若缺少可对应的输入、中间语音和环境信息，只能保留差异。

#### 独立核对旧表

如在本机保留了小组提供的 `03_VoiceMark_Project.zip`，可单独复算已发布对照。指定一个全新的输出目录。程序先校验原 ZIP 的摘要。主对照读取 `scale_snapshot.csv` 和 `predictions.csv`。程序也逐项检查包内文件摘要，核对 GPU 记录与脚本、语料清单、MaskGCT 及 AudioSeal 的原始输出信息。全程以只读方式访问原包，不执行包中代码。该步骤不参与生成任何新的模型读数。

```powershell
$old = Join-Path ([Environment]::GetFolderPath('Desktop')) '03_VoiceMark_Project.zip'
Invoke-VoiceMarkExperiment tools/compare_archive.py $old --data data --out "$job\check-previous"
```

`validation/archive/checks.csv` 将原表两种直接检测条件与小样本全部条件对齐。`observation` 指向当前 `data/signals.jsonl` 中的序号。`source_row` 是原 CSV 包含表头时的行号。分开核对输入摘要、WAV 摘要、位串或未返回状态、分数、耗时。`replayed_` 前缀只表示将两次已知读数代入本项目的 0.01 门槛和十标签改进规则重算，无需再次加载音频。该列无法说明旧项目当时如何给出业务判断。点开工作台「数据检索 → 交叉复验」或任一直接检测与小样本记录的「核对原表记录」查看详情。

`validation/archive/mask-replay.csv` 另外将五组 MaskGCT 复验与原包 `runs/mask8/results.jsonl` 按相同 ID 和提示类型对应，列出提示音、生成音、输入文本、目标句、随机种子和两次候选读数的差异。`same_settings` 比较 `protocol.json` 去掉 `source` 以后的字段。旧文件未完整记录的线程和依赖环境无法靠这一列验证。原包的候选和输出摘要也会与其 `predictions.csv` 交叉核对。

### 可选的语料来源核对

04 包已包含原始输入。下列可选命令会访问公开语料站点，重新取得新增验证语料，写入另一目录。归档摘要、候选池筛选、文本编号去重和固定顺序都在对应脚本中。随包直接检测的两份清单与已选 640 句的原始录音以 [资源清单](../locks/04-inputs.jsonl) 为准。不能凭数量相同推断它们就是论文原始样本。

```powershell
Invoke-VoiceMarkExperiment lab/fetch_corpora.py "$job\archives"
Invoke-VoiceMarkExperiment lab/select_new.py "$job\archives" --root "$job\selected"
Invoke-VoiceMarkExperiment lab/clone_text.py "$job\archives" --out "$job\selected\lab\clone_text.jsonl"
```
