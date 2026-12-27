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

这是单独启动课程服务的本地方式，默认端口 17861。下文的云端部署使用两个不同端口。

## 华为云实测

2026 年 12 月 28 日，我们在华为云 ECS 原实例上更新了课程前端、八页 Demo 和语音水印工作台。Ubuntu 22.04.5 LTS，2 vCPU，4 GiB，Python 3.10.12，PyTorch 2.5.1 CPU。源码基线为 [eb7a13b](https://github.com/xhl123XHL352/VoiceMark-BitCS/tree/eb7a13b68427a6adab5d329279e3c88d50ab6ec7)。[服务入口](cloud/serve_ecs.py)让两个回环端口共用 VoiceMark、SpeechTokenizer 和推理锁。服务以非特权身份运行，录音通过 SSH 隧道送到云端。克隆对照使用预先生成的音频，云端运行水印推理与来源核验。

| 测试 | 结果 |
| --- | --- |
| 课程平台 /process | 写入 0000100001000001，回读 16/16，唯一匹配登记表第 2 行。主测试取回 WAV 及报告用时 5.44 秒。 |
| 八页演示 /api/process | 下载刚生成的 WAV，独立检测 16/16。再连续运行三次，两条接口均通过，WAV 摘要一致。 |
| 工作台 /api/embed 和 /api/detect | 写入 0010100011001111，盲检只发送导出的 WAV，读回 16/16，分数 0.7658。 |
| 工作台 /api/pair | 原音拒绝，未登记编号由误认 World Peace 改为拒绝，已登记编号正确匹配 VoiceMark。 |
| 输入检查 | 三位编号返回 HTTP 400，服务继续响应。 |

[原始终端输出](cloud/cloud-accepted.txt) · [连续三轮记录](cloud/rapid-checks.txt) · [Demo 复检截图](cloud/demo.png) · [工作台界面](cloud/studio.png)

![云端工作台的三路对照](cloud/pair.png)

### 在另一台 Linux 主机复核

按 [README](README.md#安装与模型权重) 安装 CPU 依赖和 02 核心权重。以下命令以项目根目录为当前目录，使用已激活的 Python 3.10 环境。运行时仅使用有权处理的录音。

~~~bash
python -B cloud/serve_ecs.py .
~~~

另开终端进入同一目录，依次执行。测试从本机服务取得随附样例，不需传入私人语音。

~~~bash
python -B check_service.py 17862
python -B cloud/probe_ecs.py
~~~

依次看到 A021_CHECK_PASS 和 A021_CLOUD_WORKBENCH_PASS 即表示本次检查通过。两份脚本的校验摘要记录在上面的终端输出中。工作台显示 845 条可直接试听的 WAV。以此方式部署时同一时刻只执行一次模型推理，建议先用 3 至 6 秒的样例核验。

### 已获实例访问权限时

在本地电脑执行以下命令，把 USER@ECS_HOST 替换为有权登录的账号和主机。保持转发窗口开启。

~~~bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:17862:127.0.0.1:17862 -L 127.0.0.1:17863:127.0.0.1:17863 USER@ECS_HOST
~~~

[课程方法页](http://127.0.0.1:17862/#/methods/voicemark_a021) · [深色演示](http://127.0.0.1:17862/demo) · [语音水印工作台](http://127.0.0.1:17863/)

在工作台点击“三路归属对照”，选择“载入验收录音与编号”，再点击“开始三路对照”。云端页面显示“CPU · 华为云 ECS”。关闭 SSH 转发后，网页不能继续通过该连接调用服务。未设置公网网页或开机自启。

### 前一次部署记录

[12 月 23 日的终端截图](results/huawei-cloud-inference.png)记录了原课程版监听 17861 时的实测。第一条课程样例的写入和回读耗时 4.28 秒，WAV 摘要与 12 月 28 日更新后的输出一致。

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
