# 独立扩展集 · 4,600 句与 150 位说话人

项目的 results/scale/data 保留本次 4,600 句的元数据与音频摘要。重跑推理时按下列来源获取原音。论文未提供精确样本清单、训练说话人划分和测试文本配对，无法验证 VCTK 的训练集排除条件。数据量与说话人总数按论文第 3.3 节构造。用于课程研究，须保留来源与署名。

## 采样与许可

- [VCTK 0.92](https://datashare.ed.ac.uk/handle/10283/3443) © 2019 Junichi Yamagishi、Christophe Veaux、Kirsten MacDonald，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 使用。直接读取爱丁堡大学的原始 ZIP，固定中央目录 SHA-256 并核对所选文件 CRC。只用 mic1 与非空转写成对的完整 FLAC。p315 缺少配对转写。109 位说话人中 38 人各取 19 条、其余各 18 条。按种子选择一段 ZIP 目录中的相邻记录，保留 1–20 秒的句子。说话人内部并非均匀随机抽取。
- [LibriSpeech ASR Corpus](https://www.openslr.org/12/) © 2014 Vassil Panayotov，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 使用。官方 test-clean 40 位说话人 2,513 条，test-other 另 1 位说话人 87 条。保留 1.5–25 秒的整句。test-other 按合格文件最多选取一位，之后在 41 人之间轮流取样。原始归档的摘要对应 [torchaudio 2.5.1](https://github.com/pytorch/audio/blob/v2.5.1/src/torchaudio/datasets/librispeech.py)。
- 原始音频未裁剪。新增 JSONL 含来源、时长、录音和转写编号、16 位随机水印、原音 SHA-256、目标文本与来源。种子为 2025。目标句来自同语料库的另一位说话人，内容不同，字符长度比限制为 0.55–1.8。此约束仅用于新的配对清单。本次大样本评估不做克隆。
- 与 44 条小样本部分重合，不能把它们直接加到 4,600 条上。小样本水印使用相同的确定性编号规则。随机编号并非实名身份库。

## 在 AutoDL 重跑

在项目 code 目录内执行以下命令。若另有 VoiceMark_Data4600.zip，可预先复制其中的 VoiceMark/scale/data 到 code/scale/data。已经建好环境可跳过 00。若只想核对数据，不需要跑推理。

    bash run.sh 00
    bash run.sh 15
    bash run.sh 16
    bash run.sh 17
    bash run.sh 18

15 核对 4,600 条原音。若未放入数据包，会尝试下载源归档及区间并重建。16 计算 VCTK，17 计算 LibriSpeech，18 复算汉明距离、逐位 ACC、整串和 FAR，生成 scale/direct.csv、scale/direct.jsonl 和 scale/direct.json。默认 CPU。空闲 GPU 限制与安装方法见 GUIDE.md。每条单独提交记录，原设备、模型、代码、线程数与清单不变时可续跑。不同设备用全新的结果目录。

直接评测保留逐句编号和分数、原文件与 PCM16 波形摘要，不保存全部中间 WAV。输入与输出均经过 16 kHz 单声道 PCM16 往返，再使用固定的 100 个候选计算 FAR。要查看阶段性数字，可运行下列命令。汇总中的 complete=false 表示尚未跑完。缺失项没有当作正确或错误。

    .vm/bin/python scale_report.py --partial

大样本推理可能耗时很长。只做课堂演示可以直接打开 VoiceMark.html，不必执行这些步骤。
