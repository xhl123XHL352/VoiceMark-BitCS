# 模型、语料与代码来源

本机课程实践使用已有推理权重。这里记录获取位置、版本与用途，便于审查和本地重建。各组件的原有许可和署名继续适用。安装分组及下载方式见工作台 README 第 3 节。下表记录页面标注，不能代替对每个权重文件、代码依赖及生成音频的分发审查。

## 核心模型

- 论文为 Li 等人在 Interspeech 2025 发表的 [VoiceMark: Zero-Shot Voice Cloning-Resistant Watermarking Approach Leveraging Speaker-Specific Latents](https://www.isca-archive.org/interspeech_2025/li25g_interspeech.pdf)。复现使用作者发布的 [VoiceMark 演示工程](https://huggingface.co/spaces/haiyunli/VoiceMark/tree/a22fdf3a853d75ef0b7ca0096c90a5cd8ffef274)。固定版本为 `a22fdf3a853d75ef0b7ca0096c90a5cd8ffef274`。[上游 README](https://huggingface.co/spaces/haiyunli/VoiceMark/blob/main/README.md) 标注 GPL，未细分版本。
- [模型结构](https://huggingface.co/spaces/haiyunli/VoiceMark/blob/main/models.py)、[SpeechTokenizer](https://huggingface.co/spaces/haiyunli/VoiceMark/tree/main/speechtokenizer)、原示例和预训练参数来自作者。保留在 `core/assets/voicemark/`，依 [文件锁](../core/configs/assets.lock.json) 校验。工作台程序从已验证的网络载入参数，用 [重新实现的写入器和读取器](../studio/replica.py) 推理。公开演示仓库不等同于论文的完整训练流程。
- [示例的十个标签与门槛](https://huggingface.co/spaces/haiyunli/VoiceMark/blob/main/app.py) 和 [按组数值距离](https://huggingface.co/spaces/haiyunli/VoiceMark/blob/main/infer.py) 用作应用级对照。虽然上游函数名含 hamming，base=16 时求的是四组数值绝对差之和。用 [测试](../tests/test_rules.py) 直接抽取固定版本两个函数，与本项目实现逐例比较，无需启动 Gradio。
- 声学层的干预和标签匹配改动位于 `studio/`、`lab/`。原工程的数据清单、实验逻辑及其第三方调用保留在 `core/`，作了本地运行适配。所有统计图由新批次原始记录生成。未拷入历史预测表、已写好的报告或汇报材料。另从小组原 HTML 提取 [8 份历史水印提示音](../samples/demo-inputs/index.json)，与原项目 ZIP 的 WAV 摘要逐一核对。仅用于 MaskGCT 复验的输入，全部读回和克隆重新执行。另外用 [提取脚本](../tools/audioseal_prompt.py) 从原 HTML 找到 [一份 AudioSeal 提示音](../samples/audioseal-input/index.json)，与原 ZIP 中的写入和合成输入摘要核对。其余七份旧提示按缺失处理。历史表对照位于 `validation/archive/`，不作为新实验观测。

## 语料

|语料与署名|范围与处理|原始条款及来源|
|---|---|---|
|V. Panayotov、G. Chen、D. Povey、S. Khudanpur 等，LibriSpeech|直接写入和 F5 配对使用 test-clean 2,513 条、test-other 87 条。另 32 人的 test-other 用于 640 条归属复验。dev-clean 和 dev-other 用于新增验证。保留原 FLAC，按清单取句。额外保留一条未入实验清单的 dev-clean 录音供验收。|[OpenSLR 12](https://www.openslr.org/12)，CC BY 4.0|
|J. Yamagishi、C. Veaux、K. MacDonald 等，CSTR VCTK Corpus 0.92|主清单 2,000 条及小样本，mic1。全量以原有清单和每条文件摘要确定，测试时重采样。|[爱丁堡大学数据页](https://datashare.ed.ac.uk/handle/10283/3443) 及 [附带许可](https://datashare.ed.ac.uk/bitstreams/956a1688-0b59-428c-8a2f-10837433dde3/download)，CC BY 4.0|
|A. Conneau 等，Google FLEURS|普通话 cmn_hans_cn 的 test，200 个文本编号，各取一条，保留附带转写。另取[一段原样 WAV](../tests/fixtures/fresh-zh.wav)做接口验收，未计入实验。可核对[来源与筛选规则](../tests/fixtures/origin-zh.json)。来源没有可用的说话人编号。|[数据卡](https://huggingface.co/datasets/google/fleurs) 及 [固定来源](https://huggingface.co/datasets/google/fleurs/tree/70bb2e84b976b7e960aa89f1c648e09c59f894dd/data/cmn_hans_cn)，CC BY 4.0|

[CC BY 4.0 条款](https://creativecommons.org/licenses/by/4.0/)。加水印、重采样、压缩、克隆、盲听对照均为课程实验加工。加工后的文件与原始语料分目录保存。示例新句由项目提供或来自抽样清单，音色和识别结果仅用于方法对照。请对自有录音或已获授权的声音开展实验，避免用声音冒充他人。作者演示原附的短音频与本地评测样本分开存放。

## 扩展实验组件

|组件|固定来源或上游入口|本机用途与分发核对|
|---|---|---|
|F5-TTS Base|[SWivid/F5-TTS](https://huggingface.co/SWivid/F5-TTS/tree/84e5a410d9cead4de2f847e7c9369a6440bdfaca)|32 步生成。预训练模型卡标注 CC BY-NC 4.0，注意非商业限制。|
|Vocos|[charactr/vocos-mel-24khz](https://huggingface.co/charactr/vocos-mel-24khz/tree/0feb3fdd929bcd6649e0e7c5a688cf7dd012ef21)|F5 声码器。[模型卡](https://huggingface.co/charactr/vocos-mel-24khz) 标注 MIT。|
|CosyVoice-300M|[FunAudioLLM](https://huggingface.co/FunAudioLLM/CosyVoice-300M/tree/24c40509c3c5ea6fe06b5f8790ff99e3714a6bee)|零样本克隆，内含 CAMPPlus。模型卡标注 Apache-2.0。|
|MaskGCT|[Amphion/MaskGCT](https://huggingface.co/Amphion/MaskGCT/tree/265c6cef07625665d0c28d2faafb1415562379dc)|分阶段合成。[模型卡](https://huggingface.co/amphion/MaskGCT) 标注 CC BY-NC 4.0。|
|w2v-BERT 2.0|[facebook/w2v-bert-2.0](https://huggingface.co/facebook/w2v-bert-2.0/tree/da985ba0987f70aaeb84a80f2851cfac8c697a7b)|MaskGCT 表示提取，模型卡标注 MIT。|
|AudioSeal|[模型仓库](https://huggingface.co/facebook/audioseal) 与 [源码](https://github.com/facebookresearch/audioseal)|16 位基线，模型卡标注 MIT。|
|WavMark|[wavmark/wavmark](https://github.com/wavmark/wavmark)|16 位基线。保留未返回载荷的状态。代码库标注 MIT。|
|Timbre|[TimbreWatermarking](https://github.com/TimbreWatermarking/TimbreWatermarking)|10 位基线，源码标注 GPL-3.0，单独保留该位宽和候选库。|
|EnCodec|[facebookresearch/encodec](https://github.com/facebookresearch/encodec)|24 kHz 声码器与重编码对照，使用前需区分源码与权重条款。|
|Whisper base.en 和 base|[20240930 代码和权重来源](https://github.com/openai/whisper/blob/v20240930/whisper/__init__.py) · [许可](https://github.com/openai/whisper/blob/v20240930/LICENSE) · [模型使用限制](https://github.com/openai/whisper/blob/main/model-card.md)|英文与普通话自动转写。11 包附带两个权重，源码与权重使用 MIT 许可。自动识别可能有漏词、重复或额外生成的文字。原始转写保留，未人工修订。|
|OpenCC 1.1.9|[TSCharacters.txt](https://github.com/BYVoid/OpenCC/blob/ver.1.1.9/data/dictionary/TSCharacters.txt) · [本地来源与许可](../third_party/OpenCC/README.md)|普通话字错率补充对照。只使用单字表，主列保留原字形。|
|质量评估|[pesq 0.0.4](https://pypi.org/project/pesq/0.0.4/)、[pystoi](https://github.com/mpariente/pystoi)|Windows 版包含本机编译的 PESQ 接口 `labpack/wb.c` 和 `wb.dll`。仅用于本地研究，公开分发前另核验底层 PESQ 参考实现条款。|
|FFmpeg|[FFmpeg](https://ffmpeg.org/legal.html)|本地调用扩展包中的二进制处理 Opus、MP3。版本和可执行文件摘要可查新语料 protocol.json。|

F5、Vocos 的逐文件版本见 [assets.lock.json](../core/configs/assets.lock.json)。CosyVoice、MaskGCT、W2V 的版本见 [other.lock.json](../core/configs/other.lock.json)。其他基线来源和文件摘要见 [compare.py](../core/compare.py)。运行时及扩展环境的压缩包与清单均在本机保存。权重和运行环境未提交到 Git。安装包仅用于本次本机复现，未对可公开分发性作统一保证。若准备对外共享，建议优先提供官方固定版本的获取路径，复核许可、署名、非商业要求和再分发义务。
