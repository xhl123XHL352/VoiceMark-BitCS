# 运行服务及对接现有系统

## 本地复核与云端记录

[项目首页](README.md)说明模型安装。课程接口与原八页演示可在同一个进程运行，在仓库根目录执行以下命令。

~~~bash
python -B run_course.py
~~~

另开终端进入相同目录，执行以下命令。

~~~bash
python -B check_service.py
~~~

课程服务使用 17861，工作台默认使用 7860。部署记录对应课程版的 VoiceMark 与 SpeechTokenizer。新增工作台的独立接口、克隆和转写扩展请按[工作台说明](VoiceMark/README.md)准备。本机执行检查命令得到的是本机结果。下节保留原云端部署时间和实测数据。

## 华为云实测

2026 年 12 月 23 日，我们在华为云实例 `ecs-2a36` 上用离线包部署了 VoiceMark 和 SpeechTokenizer。课程前端与本组演示共用一个推理服务，监听 `127.0.0.1:17861`。云端只运行 VoiceMark 水印推理，克隆对照页使用已保存的音频。

在已启动的云端离线包目录中，执行 `.vm/bin/python -B check_service.py` 可重复检查以下流程。脚本随云端离线包提供。本仓库单独运行 Demo 的方式见下文。

1. 检查课程首页、`/demo` 及两个健康检查接口。读取[课程配置](https://github.com/xhl123XHL352/algorithm_research_frontend/blob/voicemark_submission/public/methods/voicemark_a021.json)的第一条样例，录音编号为 `2300-131720-0041`。
2. 向 `POST /process` 提交原音、编号 `0000100001000001` 和登记表，下载 `marked.wav` 与 `report.json`。本次回读 16/16 位正确，唯一匹配第 2 行。这一步耗时 4.28 秒。
3. 将刚下载的 WAV 提交给 `POST /api/process`，使用 `detect` 模式重新检测。读出的 16 位编号与写入值一致。测试命令在脚本成功退出后打印 `A021_CHECK_PASS`。

[查看云端终端截图](results/huawei-cloud-inference.png)。本次生成的 WAV 的 SHA-256 为 `6e905632cfa79fdd59260b11636ea677175775ad4c64929dbbcde4ff303f679f`，用于标识本次测试文件。

有该实例访问权限时，在自己的电脑上运行以下命令，将 `USER@ECS_HOST` 换成实际的登录名和主机地址。

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:17861:127.0.0.1:17861 USER@ECS_HOST
```

保持转发窗口开启，访问[课程方法页](http://127.0.0.1:17861/#/methods/voicemark_a021)或[八页演示](http://127.0.0.1:17861/demo)。两处地址均为本机转发入口。没有实例权限时，可按[本组课程前端说明](https://github.com/xhl123XHL352/algorithm_research_frontend/tree/voicemark_submission#readme)在本机复核。

## 独立运行 Demo

浏览器页面、VoiceMark 写入和检测服务在同一地址运行。检测器使用真实模型，离线的克隆页播放已保存的音频。每次启动先检查作者公开权重的摘要，模型首次使用时才载入。服务只监听本机回环地址，默认端口 7860，支持 `--port`、`--threads`、`--assets` 与 `--html`。未安装附加模型时，页面禁用相应选项。

## HTTP 输入与输出

- GET `/` 返回与仓库同一份网页。GET `/api/health` 返回可用模型与接口版本。GET `/api/sample` 返回 5 秒示例 WAV。
- POST `/api/process` 的请求体为 WAV 二进制，设置 `Content-Type: audio/wav` 和 `X-VM-Client: 1`。用 `X-Method` 选择 VoiceMark、AudioSeal 或 WavMark，用 `X-Action` 选择 embed 或 detect。
- `X-Expected` 是 16 位二进制文本。写入必填，检测可省略。可选 `X-Bank` 为用空格分隔的登记编号，最多 100 个，只用于 VoiceMark。
- JSON 中 `bits` 为读数，`correct` 是读对位数，没有对照或没有输出时返回 null。`score` 为模型返回的分数，WavMark 为 null。登记核验通过时 `registry_row` 为从 1 开始的行号，未通过为 0，未启用为 null。写入结果中的 `wav_base64` 可直接解码写成 WAV。
- 400 / 413 表示格式和大小错误，403 表示来源或请求头不符，429 表示同一进程正在处理其他音频，503 请检查模型和依赖。服务没有用户管理功能，请勿将开发服务直接开放到公网。

如有课程统一前端，可由其同域后端按下例调用。单独的服务不包含未提供的课程系统鉴权协议。

```python
from pathlib import Path
import json, urllib.request, base64
def call(blob, mode):
    headers={'Content-Type':'audio/wav','X-VM-Client':'1','X-Method':'VoiceMark',
             'X-Action':mode,'X-Expected':'1000010001011100',
             'X-Bank':'1000010001011100 0111100111100001'}
    r=urllib.request.Request('http://127.0.0.1:7860/api/process',data=blob,headers=headers)
    with urllib.request.urlopen(r,timeout=600) as response:
        return json.load(response)
src=Path('code/assets/voicemark/audios/1.wav').read_bytes()
wav=base64.b64decode(call(src,'embed')['wav_base64'])
Path('output.wav').write_bytes(wav)
print(call(wav,'detect'))
```

## 在另一台 ECS 上单独运行 Demo

以下步骤使用仓库中的 `code/live.py` 启动独立演示，默认端口为 7860。请在 Linux x86_64 云主机的独立用户目录中按 [README](README.md) 准备 Python 3.10 环境及依赖。下例使用三种水印方法的完整权重，已部署的课程实例只需 VoiceMark 和 SpeechTokenizer。两种方式均通过 SSH 转发访问。

```bash
# 在已安装好依赖的服务器项目根目录执行
.live/bin/python -B code/prepare.py --all --check
.live/bin/python -B code/live.py --port 7860
```

在笔记本电脑上将下面的用户名和主机替换为实际值。登录使用自己的 SSH 认证，勿将凭据写入仓库。

```bash
ssh -N -L 17860:127.0.0.1:7860 USER@ECS_HOST
```

浏览器访问 `http://127.0.0.1:17860/`，再从本机执行 `python -B code/smoke_live.py http://127.0.0.1:17860`。保存服务健康响应、云主机上的测试输出和网页运行证据后，可向助教说明访问方式。此步骤依赖真实云主机及授权。若需面向多人提供网址，请由已有系统配置鉴权、HTTPS、访问限额和同源转发。完整克隆评测另按 code/GUIDE.md 执行。

## 常见问题

- 文件双击打开时只能离线回放。实时接口须通过服务地址进入。
- 旧 Python 或无虚拟环境时请检查实际运行的解释器。若只运行主模型，确认安装了 requirements-core.txt 和 CPU 版 torch、torchaudio。
- 如提示摘要不符，请检查权重是否为下载页面或 Git LFS 文本指针，重新执行 prepare.py，不要关闭校验。
- 输入静音、超长或受损会被拒绝。WavMark 有时返回空结果，这表示本次未解出编号。
