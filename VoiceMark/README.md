# VoiceMark 语音水印工作台

《语音识别与合成》课程实践，复现 Interspeech 2025 的 [VoiceMark](https://www.isca-archive.org/interspeech_2025/li25g_interspeech.pdf)。可以给一段未见过的录音写入 16 位编号，从导出的 WAV 独立读回，再观察换句克隆或压缩后还能读对多少位。工作台同时比较两种来源匹配规则。

本指南以含 run.py 的 VoiceMark 子目录为工作目录。首次使用 GitHub 源码时，请先读第 3 节。

**拿到已展开的完整目录，直接双击 [启动工作台.cmd](./启动工作台.cmd)。** 保持终端窗口打开，等待本机网页自动弹出。推荐 Chrome 或 Edge。只在本机运行，无需帐号。请只使用自己录制或有权使用的语音。

[重新运行实验](docs/REPRODUCE.md) · [接口与请求示例](docs/API.md) · [代码、模型、语料来源](docs/SOURCES.md) · [结果索引](data/summary.json) · [逐条观测](data/signals.jsonl) · [版本与文件校验](locks/packs.json)

**只想快速验收**　双击 [一键实测.cmd](./一键实测.cmd)。它会自动选择设备，用随包公开英文录音写入水印，完成四次本机请求，关闭服务，再启动新进程仅从导出的 WAV 盲读。音频和记录保存在 `runs/accept-…` 新目录。[英语 CPU 实测](validation/one-click-cpu/acceptance.json) 和 [普通话 GPU 实测](validation/one-click-zh/acceptance.json) 都读对 16 位，前者是未登记编号，后者匹配 VoiceMark。可用 `.\runtime\python.exe -B -X utf8 client/acceptance.py --verify validation/one-click-cpu` 只查记录。[替换录音与复核中文结果](docs/API.md) 见接口说明。

## 1　先做一次真实的写入和检测

1. 在「水印工作台」选择「写入水印」。上传新录音，也可以使用麦克风，或先选「英语短句」。
2. 任意填写 16 个 0 和 1，例如 `0010100011001111`。点击「写入并检测」。切换原音与水印音，试听、查看频谱和逐帧分数。下载**带水印的 WAV**，并用「导出记录」保存本次 JSON。
3. 切到「独立检测」，重新上传刚下载的 WAV。把对照编号留空，运行检测。此时请求只携带音频。可核对新的输入 SHA-256 与上一步水印音轨的摘要。「独立复检」按钮也会发出一次单独请求。
4. 用同一方法检测原音。模型总能输出候选位串，只有分数过线且符合匹配规则才给出标签。自行填写的编号可能读回完全正确，同时被判为未登记。
5. 在「三路归属对照」选择一个已登记标签和一个未登记编号，勾选 Opus。系统从同一份原音生成三份录音，再分别转码，显示六次真实检测及两种规则的决定。要复现下方验收案例，点「载入验收录音与编号」，再点击运行。它只填入未进主清单的 FLAC 与两种编号，重新执行模型。也可以打开「归属实验」中的已有记录，点「从原音重做三路对照」。
6. 在「现场克隆」选一条 2 至 10 秒的授权录音，填写准确转写和长度相近的新句。系统先写入，再用 F5-TTS 合成新句，最后只检测生成的语音。默认整理全大写英文句子，也可取消勾选对比。程序对原音和新句分别做独立转写，显示与目标的差异及声纹相似度。普通话同时给出原字形和统一繁简后的计错结果。[三次现场克隆的命令与摘要](validation/live-clone/runs.json) 可用 [接口说明](docs/API.md) 中的校验命令复核。导出的记录包含识别文字。按[CPU 复验](validation/live-clone-cpu/runs.json)及上述 GPU 记录的起止时间，单次克隆命令含加载模型，CPU 约 107 至 158 秒，GPU 约 52 至 56 秒，不计后续独立盲读。只代表本机三条样例。切换到「克隆对照」可直接试听已完成的三模型配对试验。
7. 在任一结果中点「换库核对」，切换固定 10 标签、100 标签，或者自己填写名称与编号。可把上面写入的编号登记为一项，看看同一条读数的归属如何变化。点「导出核对记录」保存库、对应音轨摘要、最近距离和判断依据。换库操作不再次推理，刷新页面后临时清单清空。

一般输入支持 WAV、FLAC、MP3、OGG、AIFF，0.5 至 30 秒，最大 24 MiB，8 至 192 kHz，单声道或双声道。取第一声道，转为 16 kHz 单声道 PCM16。建议用清晰、无音乐的人声。太短、静音、格式错误或超长的文件会被拒绝。浏览器录音需要麦克风权限，切换栏目或隐藏页面会停止录音。录音后可以先试听，点击运行才会提交给本机模型。[Chrome](validation/capture-chrome/capture.json) 和 [Edge](validation/capture-msedge/capture.json) 的自动测试使用公开 WAV 模拟设备，覆盖授权等待、停录、写入和盲检，未测试实体麦克风。

运行入口默认尝试 GPU，CUDA 环境不可用时可以双击 [使用CPU启动.cmd](./使用CPU启动.cmd)。服务只监听 `127.0.0.1`。默认端口为 7860，端口占用时看终端打印的地址。按 Ctrl+C 结束服务，再次双击可重启。浏览器当前页面只保留最近六次结果，刷新后清空。需要留存时主动下载。服务端的临时任务记录不作为实验数据发布。

**独立验收案例**　[CPU 验收记录](validation/loopback-cpu/index.json) 和 [CUDA 验收记录](validation/loopback-cuda/index.json) 使用未出现在实验清单中的 `tests/fixtures/fresh.flac`。当次写入 `0010100011001111` 后，从[另存的 WAV](validation/loopback-cpu/write-marked.wav) 盲读出相同的 16 位。它没有登记在十标签库里。原示例给出 `World Peace`，改进规则拒绝归属。[原音检测](validation/loopback-cpu/clean.json) 也超过存在门槛，但两条规则都没有认领。可点击 [盲检记录](validation/loopback-cpu/blind.json) 和 [异常响应](validation/loopback-cpu/invalid.json) 核对，也可以按 [接口验收命令](docs/API.md) 用新录音再做一次。

[浏览器三路实测](validation/browser-cpu/receipt-pair-5.json) 用的是同一条 FLAC，可以直接听 [原音](validation/browser-cpu/challenge-clean.wav)、[未登记写入](validation/browser-cpu/challenge-unknown.wav) 和 [已登记写入](validation/browser-cpu/challenge-registered.wav)。未登记那一路的四组数值差总和为 9，示例门槛是小于 10。按位比较时，最近的两个标签都相差 5 位，程序拒绝归属。已登记那一路两种规则都正确。点击 [窄屏实测截图](validation/browser-cpu/challenge.png) 查看实际界面。可用 `runtime\python.exe -B -X utf8 client/verify_browser.py validation/browser-cpu` 离线复核导出记录及音轨。

**试一个接近登记编号的反例**　按第 5 步运行，选择「未登记」音轨（位串 `0010 1000 1100 1111`）。在「换库核对」中选择自定义登记库，只填一行 `单比特近邻  1010100011001111`，点击「按此清单重算」。这个临时标签与读回编号只差首位。按库选半径会认领它，分类头复核则建议拒绝。在[实测记录](validation/browser-review/review.json)中，首组标签类号为 5，读回类号为 4，权重比约为 1.38 × 10⁻⁶。可核对[截图](validation/browser-review/review.png)。这是手工构造的近邻库，录音和权重来自本机实际推理，不能用这一例推算自然发生率。

[浏览器 GPU 实测](validation/browser-gpu/browser.json) 另含中英文现场克隆、下载和独立检测，共 10 次请求。可直接听[英文新句](validation/browser-gpu/clone-en.wav)与[普通话新句](validation/browser-gpu/clone-zh.wav)。前者读对全部 16 位、转写词错 0/6。后者读错 2 位，仍匹配 VoiceMark，转写原字形错 8/19，统一繁简后错 1/19（“印”被转写成“应”）。[界面截图](validation/browser-gpu/mandarin.png) 与 [原始转写](validation/browser-gpu/receipt-clone-8.json) 可交叉核对。这两条为功能验收，没有加入批量实验。复核时把上条命令的路径改为 `validation/browser-gpu`。

### 在同一段录音上检查论文方法

选择「分层对照」，点击「载入分层验收录音与编号」和「开始分层对照」。保持原音和编号不变，先用前三个声学层，再切到「仅语义层」重新运行。比较原音、只重建、标准写入、自选层四份文件。标准写入用第 2 至 8 层。网页从 1 开始编号，原始记录中的 `rvq_indices` 是从 0 开始的代码下标。

随包 [前三个声学层记录](validation/layers/early3.json) 和 [语义层记录](validation/layers/semantic.json) 使用未进入批量实验的验收录音。编号为 `1000 0100 0101 1100`。两次标准路径均正确 16/16 位，[前三个声学层](validation/layers/early3-selected.wav) 正确 10/16 位，[只写语义层](validation/layers/semantic-selected.wav) 正确 7/16 位。两次[标准写入](validation/layers/early3-marked.wav) 都与作者实现在本机生成的 WAV 逐字节一致。可打开[逐层曲线](validation/layers/layers.png)或运行 `runtime\python.exe -B -X utf8 client/verify_layers.py validation/layers`。一条录音只用于演示，批量结果请在「数据检索 → 模型分层」查看 44 条录音的 9 个条件。

## 2　命令行操作

下面的 PowerShell 命令均从工作台目录执行。每次使用新的输出目录。有空格的路径请加引号。

```powershell
$python = '.\runtime\python.exe'
& $python -B -X utf8 run.py doctor --device cpu
$dir = Join-Path 'runs' ('quick-' + [guid]::NewGuid().ToString('N'))
& $python -B -X utf8 run.py embed '.\tests\fixtures\fresh.flac' --bits 0010100011001111 --out "$dir\write" --device cpu
& $python -B -X utf8 run.py detect "$dir\write\marked.wav" --out "$dir\read" --device cpu
& $python -B -X utf8 run.py detect '.\tests\fixtures\fresh.flac' --out "$dir\clean" --device cpu
& $python -B -X utf8 run.py edit "$dir\write\marked.wav" --effect opus24 --out "$dir\opus" --device cpu
& $python -B -X utf8 run.py layers '.\tests\fixtures\fresh.flac' --bits 1000010001011100 --levels 01110000 --out "$dir\layers" --device cpu
& $python -B -X utf8 client/verify_layers.py "$dir\layers" --input '.\tests\fixtures\fresh.flac'
& $python -B -X utf8 run.py pair '.\samples\libri.wav' --bits 1000010101010011 --unknown 0000000011110000 --effect opus24 --out "$dir\pair" --device cpu
```

`tests/fixtures/fresh.flac` 是未进入 6,170 条实验清单的 LibriSpeech dev-clean 录音 [2277-149896-0006](tests/fixtures/origin.json)。录音本身留作验收，同一人另有 10 句在 [dev-clean 清单](lab/dev-clean.jsonl) 中。该例只用于验收新文件的推理流程，不计入样本量。`--out` 目录包含 WAV 和 `receipt.json`。可加 `--bits` 对照提取结果，独立检测时不需要真值。请保留前导零。

```powershell
& $python -B -X utf8 run.py clone '.\samples\libri.wav' --bits 1000010101010011 --ref 'WE HAD METERS IN WHICH THERE WERE TWO BOTTLES OF LIQUID' --target 'A short walk by the river.' --out "$dir\clone"
& $python -B -X utf8 run.py serve --open --port 7860
```

|入口|是否运行模型|用途|
|---|---|---|
|[模型自检.cmd](./模型自检.cmd) 或 `run.py doctor`|是|用样例写入、导出、重新检测，检查模型、环境和结果|
|`run.py embed / detect / edit / layers / pair / clone`|是|提交新的输入，生成新结果|
|`client/check.py run` 或 `client/check.py verify`|仅 `run` 通过本机服务运行|保存或核对一次全新写入、独立盲检、原音检测和异常请求|
|[快速核验.cmd](./快速核验.cmd) 或 `run.py verify`|否|检查源码、已安装的核心权重、主表和内置案例，独立复算位错及归属统计|
|[核验项目.cmd](./核验项目.cmd) 或 `run.py verify --full`|否|需要完整 12 包。读取全套文件及原始音频，检查记录、命令、模型与资源指纹，重建汇总并逐项比对|
|`lab/` 的推理脚本|是|按清单重做实际推理、对照、跨设备验证。命令见 [复现说明](docs/REPRODUCE.md)|
|网页的「克隆对照」「归属实验」「数据检索」|打开时否|来自本机实测文件。点击复检或重跑会切换到真实请求|

## 3　从 GitHub 源码安装

下列安装命令在含 `install.py` 的仓库根目录运行。工作台自己的目录为 `VoiceMark/`。本指南中其他章节提到的项目根目录均指包含 `run.py` 的这个子目录。

### Windows x64 离线安装

从[百度网盘](https://pan.baidu.com/s/1ozKwF1zpKbVXbvZ5ReEwKw?pwd=8181)下载对应分组，提取码 `8181`。保留原 ZIP 名称。将压缩包放在仓库根目录的 `packages` 下，或者放在任意目录并在提示时粘贴路径。双击仓库根目录的 `安装资源.cmd`，选 1 安装基础环境，完成后双击 `启动工作台.cmd`。安装程序读取本仓库现有源码，无需下载 01。

|组合|资源包编号|用途|
|---|---|---|
|`base`|02、03|CPU 写入、盲检、三路对照和精选录音|
|`live`|02、03、06、07、08、11|现场克隆、转写、处理与音色比较|
|`demo`|在 live 上增加 05|全部实测音频回放|
|`full`|02 至 12|全部模型、语料、实验记录和 CUDA|
|`cpu`|02 至 11|完整数据和 CPU 环境|
|`core`|02|已有 Python 与依赖时仅安装两份权重|

使用 Python 3.10 或 3.11 可执行下列命令复查下载文件。第一条只检查。第二条执行安装。建议选取短目录，避免 Windows 的路径长度限制。

```powershell
python -B -X utf8 install.py --packages packages --kit base --check-only --deep
python -B -X utf8 install.py --packages packages --kit base
cd VoiceMark
```

### 只安装核心依赖

本节及后续章节均在包含 run.py 的 VoiceMark 子目录执行。Windows 虚拟环境用户如需自动验收，可从上一级目录执行 python -B check_cpu.py。

在有 Python 3.10 的 64 位 Windows 上，可在干净的 Git 工作树中另建虚拟环境。此路径需要可访问 Python 包源，核心权重也可从 02 离线补齐。

```powershell
py -3.10 -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cpu
& $python -m pip install -r requirements.txt
& $python -B -X utf8 run.py weights
& $python -B -X utf8 run.py doctor --device cpu
& $python -B -X utf8 run.py serve --device cpu --open
```

`run.py weights` 从锁定的 [作者版本](https://huggingface.co/spaces/haiyunli/VoiceMark/tree/a22fdf3a853d75ef0b7ca0096c90a5cd8ffef274) 补齐核心模型，下载后逐项校验。已解压正确的 02 包即可跳过。只装核心依赖不包含克隆模型、FFmpeg 和批量评测工具。若出现 `libsndfile.dll` 加载错误，检查是否误装了不带 DLL 的通用包。Windows x64 对应 `soundfile-0.13.1-py2.py3-none-win_amd64.whl`。干净安装实测使用独立的 3.10.9 解释器、从清单解析的本地 wheel 和 02 核心权重，记录见 [安装清单](validation/clean-install/install.json) 与 [自检结果](validation/clean-install/doctor.json)。

### 权重位置

以 `core/assets/voicemark/` 为起点。原始清单、仓库版本及文件大小保存在 [assets.lock.json](core/configs/assets.lock.json)。

|文件|SHA-256|
|---|---|
|`voicemark.pth`|`ff9975b18ee175ad05ac0edac88583db468fd56867b3bcdd2efa6584de85bfe4`|
|`speechtokenizer/pretrained_model/SpeechTokenizer.pt`|`d04593b6c9a4b475f91ca481141a6ef5b23e6ac112f347dd2b2717f193c1c728`|

02 核心包为 `VoiceMark-02-core.zip`，SHA-256 为 `0825c202278cb2c66f31a7920447232257ef5b82242a53ef213f243f465c883f`。07 至 11 是扩展权重。请按 [模型与语料来源](docs/SOURCES.md) 核对每个组件的许可和使用范围。此处记录本地重建方法，不代表整个包可公开再分发。

## 4　核查实验和案例

**现场复算来源归属**　在「归属实验」选「英文验证 · 合并」与「原文件」，展开「在浏览器里从逐条读数复算归属」。浏览器读取 730 组三路实测，按 8 种规则独立重算 40 项计数。可在下拉框查看每个反例，导出复算明细。要重新运行模型，在录音详情点击「从原音重做三路对照」。可核对[输入接口](docs/API.md)、[浏览器计算代码](public/recount.js)、[各组计数](data/attribution.csv)和[区间](data/intervals.csv)。

这批原文件来自 73 名说话人。每列的分母分别为 730。后面三列统计同一批已登记水印，和应为 730。

|规则|原音误认|未登记误认|已登记正确|已登记错归|已登记拒绝|
|---|---:|---:|---:|---:|---:|
|示例数差|173|307|712|5|13|
|逐位唯一最近，最多错 2 位|3|21|707|0|23|

这 73 名英文说话人与开发阶段的 32 人、直接检测的 LibriSpeech 说话人均不重叠。未登记误认减少 286 次，其中阻止 292 次，又新增 6 次。按人核对，72 人减少，1 人增加。按说话人配对重抽 5,000 次，误认率的变化为 −39.18 个百分点，95% 区间为 −42.74 至 −35.62 个百分点。已登记正确减少 5 次，其中 13 次从正确变为拒绝，8 次恢复正确。更严格的规则会多拒绝一部分真实来源。这里只比较同一批检测输出上的来源匹配。克隆和 Opus 传输需切换条件另查。

**从同一条录音查到九份输出**　选择「英文验证 · dev-clean」和「F5 换句克隆」，在「逐条听证据」打开「读对了仍误认」。展开「对照同一输入的所有录音」。以 `2412-153948-0003` 为例，未登记编号 `0110 1100 1111 0010` 在原文件、Opus 和 F5 新句中都完整读回，仍被认给 Audio Watermarking。该标签是 `0110 1100 1110 0010`，只在从左第 12 位与它不同，落在两位容错范围内。切换到其他格子可直接试听或下载该条件的 WAV，并可导出整组记录。每种条件的写入真值和原始输入摘要均经过检查，F5 提示摘要还须对应同一路的原文件。

**现场随机抽检**　双击 [随机抽检.cmd](./随机抽检.cmd)，按新种子从六类 VoiceMark 实测中各抽一条。先保存行号和录音摘要，再将按顺序编号的 WAV 交给新进程，最后对比分数、过线判断和读回编号。可查 [抽样计划](validation/spot-sample/selection.json)、[独立进程输出](validation/spot-sample/blind/blind.json) 和 [逐行比较](validation/spot-sample/comparison.json)。基础包在随包样例中选，完整音频包在全部可抽检记录中选。还可以自己出题，见 [按种子或编号抽检](docs/REPRODUCE.md)。

**用文件核对实验来源**　在「数据检索」最上方展开「从文件反查实验记录」，拖入本机文件，或直接输入观测行号、完整 SHA-256。用「同一 WAV 出现两次读数」可以查到 [2300-131720-0041](samples/libri.wav)。在主表第 3753、16704 条中，这是同一份文件，候选从左数第 13、14、16 位不同。两次的分数都约为 0.0000021，均未达到 0.01。点行号可查看这次处理的参数和实际读数，展开关联记录可以追到使用这份提示的合成音。另存 WAV 后再拖回核对，改文件名不影响结果。索引未命中只表示没有找到完全相同的文件字节。[支持的记录范围](docs/API.md) 包括两轮英文合成与追加复验。

**同一个文件为什么会有不同的候选**　在上述示例展开「同一份 WAV，换设备或线程重读」。用 33 条重叠录音的原音和两份不同的水印音共 99 份文件，每份读取六次。相同运行库与线程数下，换设备有 1 份候选不同，过线判断变化为 0 份。只换 CPU 线程数或仅在 CPU 更换运行库，候选均未变化。原来的 CPU、GPU 两组设置，各自重读对应的 66 份音频，编号、分数和过线判断逐条一致。

对 `2300-131720-0041` 的 188 帧逐帧比较，第一层量化向量仅第 60 帧不同。其码本下标分别为 756 与 783。将编码输出、量化向量、检测头运行环境作八种交叉组合。只换量化向量，四对比较都改变了第 4 组的候选类别（6 与 13）。其余两项各自单独交换，均为 0/4 对改变编号。这是对一次候选差异的定位，不能推断带水印语音的总体错误原因。查看[运行设定](lab/readback_plan.json)、[逐个文件的读数和重组结果](validation/readback/summary.json)、[复算程序](lab/check_readback.py)。

**复查两处错误**　从工作台目录执行 `.\runtime\python.exe -B -X utf8 client/spotcheck.py --device cpu --rows 16703 17444`。这是新版索引行号，分别对应原表含表头第 4、745 行。[两条独立复检](validation/spot-pair/comparison.json) 保留真实错位。复检与归档相符的录音，同样可能解码失败。

- **核对重复编号**。在「数据检索 → 直接检测」展开「为什么 4,600 条录音只有 4,448 个不同的写入值？」。浏览器会读取[逐对数据](data/signals.jsonl)中直接检测的原音和水印记录，分别按输入摘要、WAV 摘要和写入值[复算](public/assignments.js)。源文件、标准化原音和水印音各有 4,600 种摘要。原清单按句分配随机编号，4,299 个编号只出现一次，146 个出现两次，3 个出现三次。因此 149 个重复编号涉及 301 条录音，其中 148 个编号跨说话人。直接检测按句计分，读回编号本身不能唯一指向一个人。专门的归属试验另用登记库。
  选 `1100101000110011` 后点「筛出这些水印音」。记录 #1398、#4080、#5140 对应三名不同的说话人，第二条错一位。三个各出现三次的编号都附带原音和水印音，基础安装也能试听。全局搜索用 `wm=` 加完整位串只查写入值，普通搜索也会匹配读回值。
- **直接写入**。数据检索页的「直接检测」对应 2,600 条 LibriSpeech 和 2,000 条 VCTK。每句保存原音和水印音。LibriSpeech 的提示实际包含 test-clean 2,513 条和 test-other 87 条，后一组来自同一名说话人。实验计划中的「test-clean 2600」表述有误，保留原计划供核查，统计以 [逐条清单](lab/libri.jsonl) 和 [子集结果](data/libri-split.csv) 为准。逐位正确的分母是 73,600 位，整串正确的分母是 4,600 条。
- **克隆对照**。三种生成模型各比较 8 条原音提示和 8 条水印提示。可选原句式和改句式，另有三种水印基线。选择 MaskGCT 可继续比较不同线程设置与留存提示音，逐个试听提示和生成音。主组和追加复验分开统计。
- **F5 扩展**。在「数据检索」的「F5 扩展」中，4,600 条直接检测清单分别用原音与水印提示合成目标新句，另 930 条按原音、未登记和已登记三路合成。11,990 份输出均单独保存和盲读。可展开语句与音色复核，核对原音与新句的实际转写、WER 或 CER 以及 CAMPPlus 结果。在「读回编号的同时，新句和音色也匹配吗」中，可以定位仅有一项通过的例子。选中带水印提示生成的新句，试听同一目标、同一种子、以原音为提示的对照。其他两种克隆器只做小样本对照。
- **整串读对与检测过线**。同一份 4,600 条清单，直接写入后有 4,377 条整串正确且过线。带水印提示换句后读对 71,262/73,600 位，整串正确 3,631 条，其中 3,629 条分数达到 0.01。只比较整串时，有 842 条先对后错，也有 96 条先错后对。点「查看读对但未过线的录音」可听 [p293_132](samples/showcase/2291f6df80b3c8b68f46e805d25932544fe465418cf2c55825cd91acb6500e5a.wav) 和 [p339_249](samples/showcase/00edd64388ab3440f8437c6394bd9f9a8760a4f1c1d00fed8e240fe388ab9965.wav)。两条的转写都与新句一致，水印分数分别约 0.00037、0.00295。可查 [独立进程复检](validation/spot-gate/comparison.json)。另一支用原音作提示，4,600 条合成音中有 925 条存在分数过线，过线也不代表被认给某个已登记来源。
- **目标句复用**。在「数据检索 → F5 扩展」展开「目标句会重复使用」，比较按提示录音和按目标句等权的整串过线率。点击「最多 … 次」调出同一目标句的全部对应提示，也可以在搜索框输入 `=` 加完整目标文字。检查 [逐句行号](data/f5-target-usage.csv) 和 [两种计数方式](data/f5-target-balance.csv)。
- **两套英文转写**。在「数据检索 → F5 扩展」展开「换一套识别权重」，可查看 Whisper base.en 和 base 对同一段录音的识别结果。点击行号对照原文与逐词差异，或者选择转写不同的录音试听。两套识别器都可能出错。主结果保留 base.en。见[逐条转写](data/second-transcripts.csv)、[分组统计](data/second-asr.csv) 与[处理范围](lab/second_asr_plan.json)。可直接听 [VCTK 的 p376_131 水印新句](samples/showcase/722bbf4ff7fea5a6b5aacd54116f75e257f5bca073efa0838e00534763509b61.wav)。这段 0.725 秒的语音读对全部 16 位，目标只有 3 个词，两套模型分别记了 60 次与 2 次编辑。
- **长提示裁剪复验**。在「F5 扩展」展开「长提示被裁短后，参考文字还匹配吗？」。F5 自动裁短了 406 组较长的提示音，原先仍配参考全文。复验只转写实际保留的片段，从原文取与它最接近的前缀。两路共 812 份新合成，均未替换原实验。水印提示的主转写词错率由 4,999/14,260（35.06%）降至 941/14,260（6.60%）。另一套转写也从 5,132/14,260（35.99%）降至 989/14,260（6.94%）。新句的平均时长从 8.81 秒增至 12.48 秒。水印整串正确且过线由 330/406 变为 340/406，新增 30 条、失去 20 条。按说话人配对重抽，差值的 95% 区间为 −0.79 至 +5.88 个百分点，包含 0。不能据此断言水印恢复有稳定提升。查看[分组计数](data/f5-reference-counts.csv)、[差值区间](data/f5-reference-intervals.csv)与[逐句记录](data/f5-reference-records.jsonl)。
- **对听两条转写差异最大的长句**。按主转写编辑次数的变化，取减少和增加最多的水印新句。`8555-284447-0015` 有 56 个目标词，[全文条件](samples/showcase/b448bc83cd1bef26017e74991f1fbfded0220acd518f6b106c045f38639fd0fe.wav)与[前缀条件](samples/showcase/76e0c38285fd80a53777159492c0ce4e8056e4d727be4ce47dace77716d503ec.wav)的编辑次数是 53 和 0。`5105-28240-0023` 有 32 个目标词，[全文条件](samples/showcase/c133d667155afc2d9bb8e29cf943e9f93214c8e2661c5cd728762431c7da02ea.wav)与[前缀条件](samples/showcase/0e2afd8819c33595b8f27a88ef5fd7404d2a1b9c7db7ec5cab4eba729829911d.wav)的主转写编辑次数是 19 和 69。同一对 WAV 的另一套识别结果是 19 和 3。主转写在第二份音频的末尾反复输出相同短语，是否存在实际重复需要结合试听判断。两组的四份水印候选都正确。例子按极值选出，不能代替总体均值。
- **普通话同句试听**。打开「数据检索 → F5 扩展 → 普通话字错率为什么会超过 100%？」。浏览器从 200 份实录与 600 份合成音的逐条转写复算字错率。129 个不同目标句都能找到同文实录。可选目标、切换三种提示条件、展开两种字形的逐字对齐、导出所有结果。600 份合成音中，原字形字错率超过 100% 的有 6 份，集中在两句。默认第一句可对听 [9.66 秒的实录](samples/showcase/c8e604839d5f110c724ff7e59107cee7d1dfb24c9a127284d5af1938a9158e17.wav) 和 [4.576 秒的合成音](samples/showcase/8998e07942000142efbbc003d5c77b0158a2b8f1b88aefd4de6b831220f61a8c.wav)。后者只有 36 个参考字符，自动转写却有 441 个字符，按当前对齐计 35 次替换、405 次插入。转写中的重复内容要结合录音判断。同文实录仅供核对内容，不能据此比较说话人身份。
- **全大写对照**。首轮英文合成暴露出目标词错率过高、音色仍可能匹配的问题。保留 730 组三路的 2,190 条首轮音频，扩展主表中 LibriSpeech 的参考及目标文本按[第二轮规则](lab/scale_plan_v2.json)调整大小写和句末标点。选择「两轮英文文本对照」可以试听同一提示、目标词和种子的两次合成。选择「调整后词错数增加」或「调整后编号由通过变失败」查看反例。[逐条两轮记录](data/f5-text-pairs.csv) 和 [配对统计](data/f5-text-effect.csv) 分开保存，首轮不重复计入样本量。
- **拆分英文文字的影响**。打开「F5 扩展 → 拆开文字调整」，切换参考句大小写、目标句大小写和目标句末的句号。73 人各取一份已登记提示，每人八种条件均重新合成、盲读、转写。可试听成对新句和导出对应的八条结果。见 [实验设计](lab/factor_plan.json)、[条件计数](data/f5-factor-conditions.csv) 和 [逐条数据](data/f5-factor-records.csv)。
- **归属实验**。开发阶段的 640 条、另取的 730 条英文和 200 条普通话单列。选择同一组的原文件、Opus 或 F5 生成条件，对照原音误认、未登记误认、已登记正确、错归属和拒绝。有说话人编号的组提供配对重抽区间。普通话按文本编号去重，不推断人数。
- **分类头复核**。在「归属实验」底部查看已登记标签在四个分类头中的名次和权重，试听“读对仍误认”与“原本正确，复核后拒绝”的对照。对原有的三路 WAV 再盲读，复验不扩大样本量。对真实新输入，点击「换库核对」→「当前音轨 · 查看分类头复核依据」可看到同样的建议。默认判定保持不变。见 [追加设定](lab/support_plan.json)、[对照计数](data/support-metrics.csv)、[配对区间](data/support-intervals.csv)。
- **固定 100 标签**。在「归属实验」切换到百标签组。复用 VCTK 清单中的 100 人各 10 句，另做写入和转码。按库设置的逐位半径为 1。同一批读数也按半径 2 计算，可直接检查减少误认的同时多拒绝了多少条已登记水印。展开「只增加登记标签」可拖动标签数，检查固定读数在 91 个库大小下的变化。[方案与抽样](lab/registry_plan.json) 和 [各条件分子与分母](data/registry-metrics.csv) 可单独核查。
- **定位失败**。检索 `4507-16021-0051` 的 `wm_identity`，差异位置从 1 开始数。检索 `1995-1836-0000` 的 CosyVoice 改句式。页面用实际结果生成位串和错位标记。WavMark 无载荷的条目计入整串失败，逐位准确率和百选一指标留空。Timbre 只比较 10 位。
- **核对原始音频**。点一条记录即可试听、下载、导出 JSON。CSV 导入表格时须将位串列设为文本。`sha256` 是当前 WAV 摘要，`source_sha256` 指原始语料，克隆记录的 `prompt` 指提示音。相同 PDF 数字、旧表或文件名都不能替代这些记录。
- **重复与差异**。在「数据检索 → 交叉复验」按同一 WAV 的 SHA-256 查 `2300-131720-0041` 的两次原音读数。也可查 VCTK 的 `p268_327` 的新计时、四种检测器的二次盲检及重复分数。重跑发现的差异一并保留。不能凭这些现象直接判断旧材料的真实性。
- **AudioSeal 同串核查**。在「交叉复验」打开「AudioSeal 的重复候选」。用 730 对原音与写入音核对候选分布。选择第 650 至 657 行中的一句，试听不同提示及合成条件，下载音频与实测记录。仅 1 份旧提示能在原演示中找到。检测器可能在分数为零时返回位串，候选相同不能证明有水印或复制。见 [配对计数](data/audioseal-counts.csv) 和 [逐句记录](data/audioseal-cosy.csv)。[与原始表格的逐组对照](validation/archive/audioseal-replay.csv) 显示，8 句共 34 次合成有 21 次与旧候选相同，输出文件摘要相同为 0 次。第 655、656 行选 4 线程写入后，两种合成线程设置都重复读到 `0101100111110100`，可并排试听。第 651、653 行的旧候选在本次四种条件下仍未复现。
- **原表对照**。在「数据检索 → 交叉复验 → 往期表格与本次复测」点开原表第 4、745 行，也可筛选「与原表读回不同」。结果卡里的「核对原表记录」并排展示旧表声明和本次实测。旧数值只来自原 ZIP 的 CSV，本版 WAV、分数和图表均由重新推理生成。[对照清单](validation/archive/review-rows.csv) 保留重点行，[全量对照](validation/archive/checks.csv) 含每个原始行号及新观测编号，[同组正例](validation/archive/positive-groups.csv) 的两套正确位数从各自的读回串重算。第 4 行涉及的前四位 `1011` 读成 `1110`，从左起第 2、4 位有错。第 745 行读回 `1011 1011 1010 0100`，与本次相同，16 位中正确 5 位。改句式 CosyVoice 整组的旧表为 66/128，本次为 63/128。
- **设备凭证**　在「交叉复验」查看「旧包的显卡型号能核实吗」。[核查脚本](tools/compare_archive.py) 只读原包。旧包记录了 CUDA 和四对读数。同步脚本第 47 行直接写入 A800 型号，本地所给 ZIP 缺少可独立确认该型号的运行输出和传输包。本版 LibriSpeech 主试验使用 RTX 4080 Laptop GPU，详见 `records/trials/libri/protocol.json`。其他批次按各自记录区分 CPU 和 GPU。
- **听评**。完整包的 `records/suite/listening/SMOS.html` 含 40 对可盲听文件。没有收集真人主观评分。PESQ、STOI、SI-SNR 是客观测量，不能填作 SMOS。

## 5　实现边界

本项目使用作者公开的 SpeechTokenizer、网络定义和预训练权重。工作台 [重新实现了写入器和读取器](studio/replica.py)，按组内最低有效位在前的顺序查表，保留 RVQ 第 1 层，在第 2 至 8 层写入，解码时从编码输出中减去第 1 层量化表示。示例位串 `1000 0100 0101 1100` 的常规十六进制显示是 `845C`，模型查表下标依次为 1、2、10、3。层干预只改推理时参与写入的层。没有重训模型或复现训练消融。公开检查点显示 epoch 46，与论文描述的 30 轮没有经证实的对应关系。

**如何核查重新实现的部分**　在「数据检索 → 交叉复验」比较两套写入和读取路径。[交叉检查脚本](lab/independent_check.py) 从 6,170 份原始录音开始，按同一预处理重做 7,740 份写入，输出 WAV 的 SHA-256 均与本轮参考实现一致。另将实测中的原音、水印和转码结果共 16,700 份 WAV 交由工作台重新读取，候选位串和过线判断均与本轮参考实现一致。详见 [结果索引](data/summary.json) 的 `rechecks.independent`。这项一致性核对共用作者的权重和底层网络，结果一致的录音仍可能读错写入的编号。

[匹配代码](studio/decision.py) 保留示例的存在分数门槛 0.01。示例将四组普通数值的绝对差相加，小于 10 时归给最近的标签，并列取首个。改进规则使用逐位距离，要求最近标签唯一且距离至多 2。十个固定标签之间的最小距离为 5，因此半径 2 的邻域互不重叠。未登记编号也可能落在这些邻域里。改进的是归属判断，不能恢复被克隆器破坏的位串，拒绝归属也不能证明无水印。

在[换库功能](studio/registry.py)中，服务根据登记编号的最小逐位距离先保证各接收范围互不重叠，再选使总覆盖不超过全部 65,536 种位串的 3% 的最大整数半径。3% 是这次选定的覆盖上限，实际语音的误认率要另测。固定十标签接收 1,370 种串，固定百标签接收 1,700 种。百标签另用 VCTK 的录音和新编号，不能将两组间的差异全部归因于库大小。

论文百候选实验把真值放进候选库。这里用真值加 99 个不重复的干扰编号，若真值与其他编号并列最近则平分命中概率。它与无水印原音过线率、十标签误认率有不同分母。存在分数是逐帧输出均值，不是校准后的来源概率。以上实验不能用作身份认证或法律意义上的所有权证明。

`core/` 保留原工程的实验封装与上游代码，`studio/` 提供本机服务与独立实现，`public/` 是前端，`lab/` 是重跑、交叉验证及统计入口。`dataset/`、`records/`、`runtime/`、`labpack/` 和 `accelerator/` 属于本地资源包。新实验放在 `runs/`，保持随包证据不变。
