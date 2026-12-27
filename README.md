# VoiceMark ｜零样本语音克隆后的水印与来源核验

《语音识别与合成》课程项目 A021 · 辛宏磊、于瀚博 · Interspeech 2025

给一段录音写入 16 位编号，让克隆模型用同一音色朗读新句子，再检查新录音能否恢复原编号。工作台把这一步和来源核验分开，便于观察什么时候能检出水印、读对编号，却仍然需要人工确认来源。

[论文原文](https://www.isca-archive.org/interspeech_2025/li25g_interspeech.pdf) · [课程成果 PR #39](https://github.com/lym-lab/algorithm_research_frontend/pull/39) · [原版八页 Demo](02_VoiceMark_Demo.html) · [工作台图文指南](VoiceMark/README.md) · [实验复现](VoiceMark/docs/REPRODUCE.md) · [华为云记录](DEPLOY.md) · [数据和模型来源](VoiceMark/docs/SOURCES.md)

## 从哪里开始

| 目标 | 操作 |
| --- | --- |
| 不装环境，直接试听 | 下载仓库并解压，浏览器打开 [02_VoiceMark_Demo.html](02_VoiceMark_Demo.html)。八页演示内含 99 段音频和原报告的来源核验实验。 |
| 给自己的录音写入水印 | 按下方步骤安装，运行 [启动工作台.cmd](启动工作台.cmd)。选择「写入水印」，下载 WAV，切到「独立检测」重新上传。 |
| 按课程平台验收 | 安装后双击 [启动课程演示.cmd](启动课程演示.cmd)。课程前端和八页 Demo 共用一个本机推理服务。 |
| 核对实验数值 | 在本仓库根目录用 Python 3.10 或 3.11 运行 `python -B verify.py` 与 `python -B VoiceMark/run.py verify`。这两条命令只核对已保存结果，无需模型。 |

请使用自有或获授权的语音。服务仅监听 `127.0.0.1`，按 Ctrl+C 停止。课程接口适合 2–30 秒的 WAV，建议第一次先用内置样例。

## 安装与模型权重

**[下载工作台资源包 · 百度网盘](https://pan.baidu.com/s/1ozKwF1zpKbVXbvZ5ReEwKw?pwd=8181)　提取码 `8181`**。基础推理只需 A 组。每个包的文件名、大小和 SHA-256 见 [资源清单](VoiceMark/locks/packs.json)。仓库已包含源码，无需寻找 01 包。

### Windows x64 便携安装

1. 克隆或下载源码，完整解压到短目录，例如 `D:\A021`。进入能看到 `install.py` 的目录。仓库外层可以改名，保留内部 `VoiceMark/`、`code/`、`course/` 和 `results/`。
2. 从网盘 A 组取出 `VoiceMark-02-core.zip` 和 `VoiceMark-03-cpu.zip`，保持原名与压缩状态。可直接放在根目录新建的 `packages\` 下，也可以保留网盘的 A 至 E 分组。
3. 双击 [安装资源.cmd](安装资源.cmd)，如有提示，粘贴资源目录并选择 1。安装程序先核对源码及所选压缩包，再逐文件检查内容。基础权重和便携环境会存入 `VoiceMark/` 内的对应目录。
4. 双击 [启动工作台.cmd](启动工作台.cmd) 或 [启动课程演示.cmd](启动课程演示.cmd)。窗口显示本机地址。首次载入模型可能需要几分钟。安装好的工作台可直接使用，建议保留资源 ZIP 供后续增装或核验。

### 已有 Python 或只下载核心权重

在仓库根目录运行。建议使用 64 位 Python 3.10。Windows PowerShell 示例使用独立虚拟环境，首次安装依赖需要联网。将 A 组的 02 包放在 `packages`，此路径无需下载 03 包。

```powershell
py -3.10 -m venv VoiceMark\.venv
$py = '.\VoiceMark\.venv\Scripts\python.exe'
& $py -m pip install torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cpu
& $py -m pip install -r VoiceMark/requirements.txt
& $py -B -X utf8 install.py --kit core --packages packages --deep
& $py -B -X utf8 check_cpu.py
& $py -B -X utf8 VoiceMark/run.py serve --device cpu --open
```

Linux x86_64 使用相同的核心包和依赖。以下命令在仓库根目录运行。

```bash
python3.10 -m venv VoiceMark/.venv
source VoiceMark/.venv/bin/activate
python -m pip install torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r VoiceMark/requirements.txt
python -B install.py --kit core --packages packages --deep
python -B check_cpu.py
python -B VoiceMark/run.py serve --device cpu
```

已有 [课程版 VoiceMark_Weights.zip](https://pan.baidu.com/s/1bi6N4wtAlURyDBjS18BMrg?pwd=j8rj)（提取码 `j8rj`）时，可以用同一 Python 环境执行 `python -B prepare_from_course.py ../VoiceMark_Weights.zip` 代替上面的 `install.py`。也可用 `python -B VoiceMark/run.py weights` 从作者的固定版本获取模型。三条路径任选其一，都会校验 VoiceMark 和 SpeechTokenizer 的文件摘要。两种 ZIP 的内部目录不同，不能互相改名代用。

## 三个验收入口

| 入口 | 启动与观察 |
| --- | --- |
| 工作台 | 在安装好依赖的环境执行 `python -B VoiceMark/run.py serve --device cpu --open`。选英语短句并输入 `0010100011001111`，下载后重新上传且留空对照编号。该样例应读对 16 位。编号没有登记时，来源可显示拒绝。 |
| 课程前端 | 执行 `python -B run_course.py --open course`，进入 [方法页](http://127.0.0.1:17861/#/methods/voicemark_a021)。第一条样例回读 16/16，登记表第 2 行唯一匹配。第二条回读 14/16，转人工复核。 |
| 八页演示 | 启动课程前端后访问 [本机 Demo](http://127.0.0.1:17861/demo)。首页可以上传录音，历史实验可逐段试听。与课程接口共用 VoiceMark。 |

在另一终端用同一 Python 环境运行 `python -B check_service.py`。它会从课程页面取样，调用 `/process` 写入，再把下载的 WAV 交给 `/api/process` 独立检测。两次读数均应为 `0000100001000001`，最后显示 `A021_CHECK_PASS`。如用自定义端口 18001，服务命令增加 `--port 18001`，检查改为 `python -B check_service.py 18001`。

课程页面来自 [PR #39 的前端源码](https://github.com/xhl123XHL352/algorithm_research_frontend/tree/1ab8718bd4244af4c8b4d9fc6e2dfb819ce8f4fb)。[接入说明](course/README.md)列出独立启动、前端构建和测试方法。工作台接口与课程表单分别见[工作台 API](VoiceMark/docs/API.md)和[课程服务](course/voicemark_a021/server.py)。

## 扩展功能与资源

| 安装菜单 | 网盘分组 | ZIP 合计 | 支持的功能 |
| --- | --- | ---: | --- |
| 1 · base | A | 1.68 GiB | CPU 写入、盲检、课程前端、精选试听和归属对照 |
| 2 · live | A、B | 6.26 GiB | 增加 F5-TTS 现场克隆、转写、音色比较和音频处理 |
| 3 · demo | A、B、C | 14.78 GiB | 增加全部实测音频回放 |
| 4 · full | A 至 E | 29.23 GiB | 全部语料、模型、实验记录和 Windows CUDA 环境 |
| 5 · cpu | A 至 D | 23.89 GiB | 完整实验资源，省去 CUDA 环境 |
| 6 · core | 仅 A 组 02 | 0.53 GiB | 复用已有 Python 环境，只安装核心权重 |

只有 02 包时，请从终端运行上面的 Python 命令。双击安装脚本需要 03 包来启动便携 Python。扩展包面向 Windows x64。保留足够空间同时存放 ZIP 和解压文件。已有 Python 时，可从根目录执行 `python -B install.py --packages packages --kit base --check-only --deep`，只核对下载内容。可将 `base` 替换为表中其他组合，去掉 `--check-only` 即执行安装。手动安装只用权重时选 `--kit core`。完整核验 `python -B VoiceMark/run.py verify --full` 需要 02 至 12 全部资源。

## 如何读两组实验结果

| 实验 | 统计单位与结论 | 可复核材料 |
| --- | --- | --- |
| 报告第 7 章 · 项目录音 | 4,600 对原音和水印音，分成 46 张登记表。固定分组要求唯一全匹配后，原音误收从 1,082 降至 0，水印错归从 109 降至 0，232 条转人工复核。30 次重新分组中，每轮仍有 0–6 条原音误收。 | [四组消融](results/registry/paired_rules.json) · [逐轮结果](results/registry/paired_seeds.csv) · [实验细节](COURSE.md) |
| 工作台 · 固定标签 | 73 名说话人的 730 组英语验证录音，使用 10 个登记标签。允许半径为 2 的唯一最近匹配后，未登记水印被误分配从 307 降至 21，正确归属从 712 降至 707，错归从 5 降至 0，拒绝从 13 增至 23。 | [逐组计数](VoiceMark/data/attribution.csv) · [置信区间](VoiceMark/data/intervals.csv) · [决策规则](VoiceMark/studio/decision.py) |

工作台保存 35,830 条主要观测，覆盖直接写入、归属、模型对照、分层干预、F5 扩展与百标签登记。多种条件可能来自同一段录音。两组实验的负样本定义和登记表不同，分别统计。项目使用论文公开预训练模型开展推理与评测。

## 课程提交与实验记录

- **A021**　[辛宏磊](https://github.com/xhl123XHL352)负责水印写入与检测、音频编辑、来源核验与系统部署。[于瀚博](https://github.com/Hamburger-yhb)负责语音克隆、句式对照和音质评测。
- [华为云 ECS 实测](DEPLOY.md#华为云实测)　2026 年 12 月 28 日在原 2 vCPU、4 GiB 实例上部署课程前端、八页 Demo 和新版工作台。课程写入与 Demo 复检均为 16/16 位，工作台另写一组编号并只凭 WAV 盲检，也恢复 16/16 位。[实测日志](cloud/cloud-accepted.txt) · [云端工作台截图](cloud/studio.png) · [三路归属对照](cloud/pair.png) · [连续复检](cloud/rapid-checks.txt)
- [课程版完整实验说明](COURSE.md)保留原有阶段、AudioSeal 和 WavMark 实测方式、论文表格与代码的对应关系。[发布检查](RELEASE.md)说明文件组织、运行范围和检查命令。
- [模型来源与许可](VoiceMark/docs/SOURCES.md)及[原始语料署名](code/SCALE.md)列出第三方来源。原始音频、模型和依赖各自的使用条件继续适用。大型权重和运行环境与源码分开保存。
