# VoiceMark · 零样本语音克隆后的水印与来源核验

课程项目 A021。复现 Interspeech 2025 的 VoiceMark 推理与评测，补充配对克隆、编辑、客观音质和模拟录音登记场景。根目录中的 `02_VoiceMark_Demo.html` 保留了原演示全部八页，增加了录音处理与误报对照。报告由小组另行提交。

[下载离线 Demo（约 38 MB）](https://raw.githubusercontent.com/xhl123XHL352/VoiceMark-BitCS/main/02_VoiceMark_Demo.html) · [下载完整项目](https://github.com/xhl123XHL352/VoiceMark-BitCS/archive/refs/heads/main.zip) · [分阶段实验](code/GUIDE.md) · [部署指南](DEPLOY.md)

仅试听和查看实验结果时，可将 Demo 链接另存为 HTML 文件，再用浏览器打开。运行实验时，下载完整项目并解压，或执行以下命令。

```bash
git clone https://github.com/xhl123XHL352/VoiceMark-BitCS.git
cd VoiceMark-BitCS
python -B verify.py
```

## 三个入口

| 需要做什么 | 在仓库根目录执行 | 预期 |
|---|---|---|
| 先看实验 | 直接用浏览器打开 `02_VoiceMark_Demo.html` | 离线回放和 4,600 对误报实验，无需联网或权重 |
| 检查数字 | `python -B verify.py` | Python 3.10+ 标准库，重算并校验统计、登记试验、音频，最后显示 PASS |
| 对新音频实际推理 | 准备下方的环境和权重后执行 `python -B code/live.py` | 从终端显示的地址访问，进入“上传录音 · 写入与检测” |

### 权重与下载

网页推理涉及三个可选水印方法。下面的链接指向本次使用的固定上游版本，下载器会检查文件摘要。克隆器不参与网页实时推理，批量合成另按 [GUIDE.md](code/GUIDE.md) 获取上游权重。

<!-- CLASS_SHARE -->
本组离线权重包为 `VoiceMark_Weights.zip`（671,831,411 字节）。可从本地归档安装，也可直接从下列上游链接下载。归档 SHA-256 为 `e5d21da5cb4b2992fae3d0b80e8bf7f2f6c30cc8884852be2231f0f8cc0327b3`。

| 功能 | 上游权重与完整性依据 |
|---|---|
| VoiceMark | [voicemark.pth](https://huggingface.co/spaces/haiyunli/VoiceMark/resolve/a22fdf3a853d75ef0b7ca0096c90a5cd8ffef274/voicemark.pth) 和 [SpeechTokenizer.pt](https://huggingface.co/spaces/haiyunli/VoiceMark/resolve/a22fdf3a853d75ef0b7ca0096c90a5cd8ffef274/speechtokenizer/pretrained_model/SpeechTokenizer.pt)，见 [assets.lock.json](code/configs/assets.lock.json) |
| AudioSeal | [写入器](https://huggingface.co/facebook/audioseal/resolve/3c19eba53390776cf2cc9ed5f6c9ac67ce72ecba/generator_base.pth) 和 [检测器](https://huggingface.co/facebook/audioseal/resolve/3c19eba53390776cf2cc9ed5f6c9ac67ce72ecba/detector_base.pth) |
| WavMark | [16 位载荷模型](https://huggingface.co/M4869/WavMark/resolve/0ad3c7b74f641bddb61f6b85cdf2de0d93a5bfef/step59000_snr39.99_pesq4.35_BERP_none0.30_mean1.81_std1.81.model.pkl)，与 AudioSeal 的摘要均在 [compare.py](code/compare.py) |

### 新录音运行步骤

在含有 `verify.py` 的仓库根目录执行，使用 64 位 Python 3.10。建议从空虚拟环境开始。Windows 的本地功能测试采用 PyTorch 2.5.1 CPU。权重文件只从已知上游取得，核对完摘要才加载。

```bash
python -m venv .live
source .live/bin/activate  # Windows PowerShell 改用 .\.live\Scripts\Activate.ps1
python -m pip install torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r code/requirements-live.txt
python -B code/prepare.py --all
python -B code/live.py
```

上面的命令从固定的上游版本下载权重。如果已有本组离线包，请将它放到仓库目录的上一级，把安装权重这一步换成 `python -B code/prepare.py --all --archive ../VoiceMark_Weights.zip`。只用 VoiceMark 时，安装 `code/requirements-core.txt` 代替 live 依赖，准备权重时去掉 `--all`。也可以在安装后用 `python -B code/prepare.py --check --all` 单独检查。Windows 若未激活环境，可用 `.live\Scripts\python.exe` 替代后续命令中的 python。

1. 在同一机器打开 [本机页面](http://127.0.0.1:7860/)。双击 HTML 只提供离线分析，上传需从服务地址进入。
2. 首页点“上传录音 · 写入与检测”。使用“随附的 5 秒样音”，或上传获得授权的 2–30 秒、最大 8 MiB 的单声道或双声道 WAV。采样率支持 8、12、16、22.05、24、32、44.1 和 48 kHz。按作者接口取第一声道并转为 16 kHz。
3. 输入 16 位二进制编号，点“写入并回读”。服务返回水印音频，可试听并下载。点“把输出作为新输入”后再点“仅检测输入”，独立复核同一文件。单独检测未知录音时可清空对照编号。
4. 测试来源时可展开 VoiceMark 登记表，每行一个编号。试填 `1000010001011100` 和 `0111100111100001`。若第一行重复两次应拒绝匹配。AudioSeal、WavMark 各用自己的解码器，分数不可横比。
5. 本地服务一次只处理一个请求，推理结束后清除临时录音。慢速 CPU 首次加载和 WavMark 可能需要数分钟。请等待页面状态变化。终端按 Ctrl+C 结束。建议用短语音做第一次测试。

## 复查新实验

首页点“4,600 对 · 误报实验”，切换语料和判据。两套语料分别有 2,600 与 2,000 对，原音及其水印版同组。按清单顺序，以每 100 条模拟一个登记项目。原音没有可接受的来源。逐条决定时只看模型分数、读出的编号和候选表。仅评估阶段使用真实行号。与检测页中每条另配 99 个随机候选的 FAR 定义分开计算。

| 判据 | 原音误收 / 4,600 | 水印通过 / 4,600 | 其中正确来源 | 其中错误来源 | 拒绝水印 |
|---|---:|---:|---:|---:|---:|
| 平均分 ≥ 0.01 | 1,108 | 4,600 | 不分配 | 不分配 | 0 |
| 平均分 ≥ 0.50 | 92 | 2,985 | 不分配 | 不分配 | 1,615 |
| ≥ 0.01 且唯一全匹配 | 0 | 4,368 | 4,368 | 0 | 232 |
| ≥ 0.01 且唯一最近、至多错一位 | 21 | 4,424 | 4,417 | 7 | 176 |

对照作者公开示例的完整判据时，保留 10 个预设编号，对过线读数按四个十六进制数值的绝对差之和寻找首个最小值，最小值小于 10 才返回结果。4,600 条原音误收 483 条，使用相同预设表要求唯一全匹配后误收 1 条。这组为负样本专测。另用模拟项目各 100 条的同一登记表，作者匹配规则误收 1,082 条原音，水印音认对 4,491 条、误归 109 条。严格规则少认对 123 条，同时消除了本次固定分组中的 109 次误归。详见报告表 16。

对每个语料内部以种子 2025–2054 重排 30 次，严格规则误收 0–6 条。固定分组下 232 条拒绝包括 222 个错码和 10 次同组重号。允许拒绝归属无法恢复 CosyVoice 丢掉的编号。样本是模拟登记场景，不能推断任意规模的线上误报率。

```bash
python -B code/registry_eval.py
python -B code/app_rules.py
python -B code/smoke_live.py
```

第一条用已保存预测重建逐条决策、重排记录与克隆对照，写入 `rebuilt/registry/`，不改原始结果。第二条重放公开示例的判定，输出 app_rules.json 与 app_rules.csv。第三条需要本机三种权重的服务正在运行，对一条样音执行写入、下载、检测及输入错误检查。已测结果见 [live_check.json](results/live_check.json)。独立测试命令为 `cd code` 后运行 `python -B -m pytest -q -p no:cacheprovider`。

[接口、华为云 ECS 运行步骤与排错](DEPLOY.md)　·　[分阶段的全部评测流程](code/GUIDE.md)　·　[登记实验记录](results/registry/summary.json)

## 如何核对原始记录

进入含有 `verify.py` 的仓库根目录，用 Python 3.10 或更高版本执行下面的命令。根目录 README 允许补入分享地址，不计入代码摘要。只需标准库，核验期间无需联网、安装推理环境或启动显卡。

```bash
python -B verify.py
```

程序检查文件摘要、样本来源与逐条 CSV 记录，逐条重算 4,600 个水印编号的错误位和候选归属，核对 176 行客观质量记录及三种克隆器的解码结果。程序还会核对 4 条跨设备对照，不将它们再次计数。默认校验根目录中的演示与统计表。若要核对另存到仓库上一级目录的独立演示文件，可显式指定网页路径。

```bash
python -B verify.py "../02_VoiceMark_Demo.html"
```

## 浏览配对录音

用 Chrome 或 Edge 打开本目录的 `02_VoiceMark_Demo.html`。所有示例声音、频谱和逐帧分数都已嵌入网页。网页回放本次模型输出，现场不需要服务器。按 F 全屏，左右方向键切页，空格播放或暂停。

1. 在“从原音听到克隆”页选择同一名说话人。按 1 至 4 顺序比较原音、水印原句、普通克隆和带水印提示生成的克隆。
2. 在 F5-TTS 与 CosyVoice 之间切换，观察真实编号、预测编号和自动转写。两种模型分别读对 128/128 位和 64/128 位。朗读正确与编号正确是两个需要分别核对的问题。
3. 在“三个问题，三个分数”页改变阈值，再到频谱页拖动时间轴，查看同一句话在不同方法下的差异。

## 对照报告查找代码与记录

| 报告内容 | 源码入口，均在 code/ 下 | 本次输出，均在 results/ 下 |
|---|---|---|
| 第 2 章　嵌入与解码 | `assets/voicemark/models.py`、`vmkit/model.py` | `official_check.json` |
| 第 3 章　汉明距离与候选归属 | `vmkit/metrics.py`、`vmkit/evaluate.py` | `runs/libri32/candidates/` |
| 第 4 章　直接检测 | `scale_data.py`、`scale_eval.py`、`scale_report.py` | `scale_snapshot.csv`、`gpu_check.json` |
| 第 5 章　克隆与句式对照 | `vmkit/clone.py`、`other_models.py`、`mask_staged.py`、`clone_audit.py` | `predictions.csv`、`clone_audit.json`、`sentences/` |
| 第 6 章　编辑与客观音质 | `compare.py`、`objective.py`、`figure3.py` | `quality.csv`、`figure3.json` |
| 第 7 章　来源核验 | `registry_eval.py`、`registry_plots.py`、`live.py` | `registry/`、`live_check.json` |
| 第 8 章　论文对照 | `paper_grid.py`、`configs/paper_targets.json` | `paper_comparison.csv` |
| 演示与插图 | `show.py`、`showcase.html`、`report_plots.py` | `runs/summary.json`、`runs/figure3.json` |

`results/` 顶层提供报告对应的表格，`results/runs/` 与 `results/scale/` 保留绘图和生成报告所用的原始数值记录及清单。逐位编号有前导零，导入表格软件时请指定文本类型。重跑模型会写入 `code/runs/`，与本次记录分开。

## 重画报告插图或重建 Word

以下命令在仓库根目录执行。公开版封面将姓名留空。若需填写，可在本地通过环境变量 `VM_LEAD` 和 `VM_MEMBER` 分别指定组长和组员的署名。使用独立的报告环境，安装宋体、黑体和 Times New Roman。已附 5 幅引用图与 12 幅实测图。两项绘图程序分别生成 10 张主实验图和 2 张登记实验图，Word 程序直接读取已附图片。

```bash
python -m pip install python-docx==1.2.0 matplotlib==3.9.2 numpy==1.26.4
python -B code/report_plots.py results/runs rebuilt/figures
python -B code/registry_plots.py
python -B code/paper_report.py results/runs rebuilt/VoiceMark_Report.docx
```

## 重新生成批量实验结果

在 Linux 独立实验目录中进入 `code/`，使用 Python 3.10，准备好 ffmpeg、GCC、G++、Git 与 venv。首次安装及获取模型需要联网。阶段 00 安装基础环境并校验模型，01 使用作者的 5 条样例，02 处理项目附带的 LibriSpeech 和 VCTK 小样本。

```bash
cd code
bash run.sh 00
bash run.sh 01
bash run.sh 02
```

克隆器、编辑、诊断实验、重建网页与扩展检测的先后顺序见 [分阶段指南](code/GUIDE.md)。重新生成演示依赖合成波形。可按指南完成配对实验再执行阶段 07。随附的 HTML 可直接播放。共享机器只使用已分配且空闲的 GPU，监测到其他任务后停止。默认不会自动申请显卡。

## 数据与公开来源

- [Li 等，Interspeech 2025](https://www.isca-archive.org/interspeech_2025/li25g_interspeech.pdf) 提供复现目标和报告的论文插图。
- [作者的 VoiceMark Space](https://huggingface.co/spaces/haiyunli/VoiceMark/tree/a22fdf3a853d75ef0b7ca0096c90a5cd8ffef274) 的模型结构、SpeechTokenizer、推理程序与作者样例原样保留在 `code/assets/voicemark/`，上游说明及许可元数据见该目录的 README.md。实验封装、数据处理、评测和展示代码位于该目录之外。第三方克隆器、基线库及预训练权重按配置下载，安装入口见阶段 00、03 与 extra_env.sh。
- 语料来源、署名和抽样细节见 [SCALE.md](code/SCALE.md)。代码包含小样本、全部扩展清单与预测，未打包 4,600 条原音、全部中间 WAV、虚拟环境及大型权重。阶段 15 可重新获取并校验扩展集。完整波形按指南重算，打包的前端已经包含本组演示所用音频。
- 4,600 条是独立抽样的原句检测。克隆主实验每种模型使用相同的 8 对提示。未重新训练模型、执行全文规模的克隆网格或采集 15 人主观听评数据。
