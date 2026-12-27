# A021 代码版本与验收记录

[项目首页](README.md) · [课程版实验](COURSE.md) · [工作台指南](VoiceMark/README.md) · [课程前端](course/README.md) · [云端记录](DEPLOY.md)

## 目录与版本

这一版在[课程版 6c3f0a1](https://github.com/xhl123XHL352/VoiceMark-BitCS/tree/6c3f0a11d94faec4f94afa11b3cb46795045ef09)上增加水印工作台。下载后进入能直接看到 `install.py` 和 `verify.py` 的目录。外层目录可以改名，下列相对路径参与程序导入、结果复算和文件校验。

| 位置 | 用途 |
| --- | --- |
| [VoiceMark/](VoiceMark/) | 工作台、独立检测、分层对照、来源核验、数据与实验协议。子目录指南中的命令从此处执行。 |
| [code/](code/) 和 [results/](results/) | 对应原课程报告的阶段脚本、逐条结果、部署截图和图表。原始实验结果与八页 HTML 沿用课程版内容。 |
| [course/](course/) | 课程 PR #39 的方法接口、样例及构建页面。独立前端使用 7861，同源演示由 [run_course.py](run_course.py) 提供 17861 端口。 |
| [install.py](install.py) 和 [prepare_from_course.py](prepare_from_course.py) | 前者读取工作台分卷，后者从课程权重包中仅提取两份兼容的核心模型。选择一种即可。 |
| [SHA256SUMS](SHA256SUMS) | 覆盖此版本的公开文件，清单自身除外。模型和本地产物独立存放。 |

课程接口优先使用 `code/assets/voicemark/`。原路径下两份核心权重都不存在时，程序会查找 `VoiceMark/core/assets/voicemark/`。如遇残缺或损坏的旧权重，先核实原文件。工作台使用后一个目录。AudioSeal、WavMark 的完整对照按[课程版指南](COURSE.md)另行准备。

## 复查顺序

以下命令从仓库根目录执行，使用 Python 3.10。便携安装完成后，Windows 下可将 `python` 换成 `.\VoiceMark\runtime\python.exe`。

1. 无需模型即可运行 `python -B verify.py` 和 `python -B VoiceMark/run.py verify`。前者检查课程记录与演示，后者复算工作台统计。校验期间请保留文件名、换行和文件内容。
2. 按[安装说明](README.md#安装与模型权重)准备模型及依赖。已有 Python 和 02 包时，可先执行 `python -B install.py --packages packages --kit core --check-only --deep`，核对成功后去掉 `--check-only` 执行安装。
3. 运行 `python -B check_cpu.py`。脚本发送写入、盲检、原音检测和非法编号请求，结束服务后另开进程读取输出 WAV。结果保存在 `VoiceMark/runs/` 下。
4. 运行 `python -B run_course.py --open course`。在第二个终端执行 `python -B check_service.py`，看到 `A021_CHECK_PASS` 后可在页面手动复查。用 Ctrl+C 停止本机服务。
5. 如需检查原始前端工程，按[课程接口测试说明](course/README.md)运行带 `VM_LIVE=1` 的测试。工作台单测从 `VoiceMark/` 执行 `python -B -m unittest discover -s tests -v`。

## 本地验收结果

在 Windows x64 的独立检出目录中使用 Python 3.10、PyTorch 2.5.1 CPU 和经过摘要核对的模型进行验证。路径包含中文和空格。下表分开记录从保存结果复算的数据与本次重新执行的推理。

| 检查 | 观察结果 |
| --- | --- |
| 课程数据复算 | 4,600 对直接检测、30 次登记表重分组、64 条克隆核验记录及 99 段内嵌音频通过检查。 |
| 工作台数据复算 | 1,518 项源码、样例与索引通过校验，逐行核对 35,830 条主要观测。 |
| 工作台新推理 | 用 [fresh.flac](VoiceMark/tests/fixtures/fresh.flac) 写入 `0010100011001111`，HTTP 和新进程均读回 16/16 位。号码没有登记，来源核验给出拒绝。非法长度请求返回 HTTP 400。 |
| 课程前端与八页 Demo | 表单写入 `0000100001000001`，登记表第 2 行唯一匹配。下载同一 WAV 后调用 Demo 接口，读回 16/16 位。 |
| 独立课程 PR 接口 | 8 项测试通过。两条样例分别读对 16 位、14 位，后者转人工复核。 |
| 工作台浏览器 | Chromium 下完成 40 项检查，核对 845 份试听 WAV。覆盖上传、播放、下载、再次盲检、重采样、登记表、普通话与窄屏交互。 |
| 工作台单元测试 | 56 项通过。保留录音边界测试需 05 录音包，基础环境按测试条件跳过 1 项。 |

### 可复用的权重和扩展资源

本次用课程包中的 VoiceMark 和 SpeechTokenizer 重建了 `VoiceMark-02-core.zip`。其大小为 568,338,249 字节，SHA-256 为 `0825c202278cb2c66f31a7920447232257ef5b82242a53ef213f243f465c883f`，与[分卷清单](VoiceMark/locks/packs.json)一致。导入前同时核对[两个模型各自的摘要](VoiceMark/locks/02-core.jsonl)。重复安装会保留已核对的文件。

本次实测采用已有 Python 环境。对网盘 03 至 12 包核对了随源码提供的清单信息，实际分卷需下载后按摘要核对。准备齐全部资源时，运行 `python -B install.py --kit full --packages packages --check-only --deep`，再去掉 `--check-only` 执行安装。安装完成后执行 `python -B VoiceMark/run.py verify --full`，检查全部资源、原始记录和重建表格。

### 华为云增量部署

2026 年 12 月 28 日，在原 ECS 上使用 [eb7a13b](https://github.com/xhl123XHL352/VoiceMark-BitCS/tree/eb7a13b68427a6adab5d329279e3c88d50ab6ec7) 的模型推理与页面代码。校验 1,952 个源文件及 27 个离线安装相关文件后，通过本版本的 [云端入口](cloud/serve_ecs.py) 共用模型。两端服务的实测结果、启动和访问方式见 [部署记录](DEPLOY.md#华为云实测)。工作台的三路对照与课程表单采用不同的登记表和匹配规则，统计口径见[项目首页](README.md#如何读两组实验结果)。
