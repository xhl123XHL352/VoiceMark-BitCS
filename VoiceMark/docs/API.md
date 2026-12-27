# 本机 HTTP API

## 自动启动并用另一个进程复检

双击根目录的 [一键实测.cmd](../一键实测.cmd)，或在项目根目录的 PowerShell 中按下面的命令运行。无需手动开服务。脚本使用独立的本机随机端口，四次请求完成后结束自己启动的服务。第二次检测启动新的命令行进程，输入只有 `http/write-marked.wav`，没有对照编号或任务 ID。

```powershell
$python = '.\runtime\python.exe'
$dir = Join-Path 'runs' ('accept-zh-' + [guid]::NewGuid().ToString('N'))
$audio = '.\tests\fixtures\fresh-zh.wav'
& $python -B -X utf8 client/acceptance.py --input $audio --bits 1000010101010011 --out $dir
& $python -B -X utf8 client/acceptance.py --input $audio --verify $dir
& $python -B -X utf8 client/acceptance.py --input $audio --verify validation/one-click-zh
```

将 `$audio` 改为自己的授权录音，第一条调用可以指定其他 16 位编号。此时第二条用同一原文件复核，最后一条只适用于随包普通话样例。默认自动选设备，推理命令可加 `--device cpu`。现有输出目录不能覆盖。请妥善保管结果，其中有转换后的原音、带水印音、检测器收到的音频及请求记录。`--verify` 不做推理，只检查收据、音频摘要、帧分数、请求参数和匹配规则。两次检测若读数有差异，保留双方读数。程序通过校验仅表示记录一致。

随包[中文原音](../tests/fixtures/fresh-zh.wav)来自 FLEURS 测试集。按原档顺序选首条 3 至 10 秒、16 kHz、单声道且句子编号未进入 200 条清单的录音。保留[原档信息](../tests/fixtures/origin-zh.json)，可用 `.\runtime\python.exe -B -X utf8 tools/fixture_zh.py '语料缓存目录'` 从 `mandarin.tsv` 与 `mandarin.tar.gz` 重新选取并逐字节核对。无法据此证明说话人独立。[这次原音分数](../validation/one-click-zh/http/clean.json)约 0.000087。[水印音](../validation/one-click-zh/http/write-marked.wav)经 [HTTP](../validation/one-click-zh/http/blind.json) 和 [新进程](../validation/one-click-zh/recheck/receipt.json) 检测均约 0.364627，均读出 `1000010101010011`，匹配 VoiceMark。英文与中文验收文件不参与批量统计。

## 手动启动

运行 `.\runtime\python.exe -B -X utf8 run.py serve --device cpu --port 7860`。只监听 `127.0.0.1`。默认端口被占用时选择可用端口，以终端实际地址为准。前端由同一个进程提供。服务启用同源检查，未开放公网访问。

## 一次验收的四个请求

保持服务运行，在项目根目录另开 PowerShell。`--port` 跟随服务窗口中的实际端口。

```powershell
$dir = Join-Path 'runs' ('api-' + [guid]::NewGuid().ToString('N'))
.\runtime\python.exe -B -X utf8 client/check.py run --port 7860 --out $dir --require-exact
.\runtime\python.exe -B -X utf8 client/check.py verify $dir --require-exact
```

首条命令用实验清单外的公开录音向本机发四个独立请求。先写入，再仅发送下载的水印 WAV 盲检，再检测原音，最后故意发送长度不足的编号并检查 HTTP 400。每次都建立新连接。程序保存输入与输出摘要、实际时间、模型参数、逐帧分数、分类头数值、服务响应内容和独立 WAV，去除响应中重复的音频及绘图缓存。

第二条命令仅验证本地文件。比对写入与读取的摘要及新请求编号，重算逐帧均值和查表位序，核对错误响应。若使用自有语音，两条命令都加 `--input '录音.wav'`，写入命令还可加 `--bits 0010100011001111`。`--require-exact` 会在读错或不过线时返回非零，默认只检查记录一致性。收据可帮助复查操作和计算，不构成第三方认证。

## 三次独立现场克隆

[CUDA 收据索引](../validation/live-clone/runs.json) 和 [CPU 收据索引](../validation/live-clone-cpu/runs.json) 分开保存运行参数和文件摘要。每套各有三次克隆和三次独立盲读。前两次共用同一条英语样例和同一个目标句，分别保留全大写或开启句式整理，核对带水印的提示 WAV 摘要必须相同。第三次使用普通话样例。每次另启进程，仅将导出的新句 WAV 交给 `detect`，保存实际位串，即使结果不一致也不覆盖。此处为接口验收，未加入批量实验统计。

```powershell
$python = '.\runtime\python.exe'
& $python -B -X utf8 client/clone_probe.py verify --out validation/live-clone
& $python -B -X utf8 client/clone_probe.py verify --out validation/live-clone-cpu
$save = Join-Path 'runs' ('live-clone-' + [guid]::NewGuid().ToString('N'))
& $python -B -X utf8 client/clone_probe.py run --out $save --device cpu
```

两条 `verify` 命令只检查文件和收据。最后一条 `run` 命令真实运行，需要 F5、Vocos、Whisper 和 CAMPPlus，显卡可用时可将 `cpu` 改为 `cuda`。两次英语任务都对同一段公开语音写入同一个编号，设备和参数保持相同。请为新的运行指定空闲路径。

**对听同一提示下的两次英语合成**　CPU 验收用重新解压的核心和现场克隆组件运行，使用空的用户缓存。可试听 [保留全大写](../validation/live-clone-cpu/upper/write/clone.wav) 和 [调整句式](../validation/live-clone-cpu/sentence/write/clone.wav)。两次的水印提示文件逐字节一致，种子都是 2025。前者从新句中读对 13/16 位，转写记了 6 次编辑，后者读对 16/16 位，转写零错。可以从 [前一次独立盲读](../validation/live-clone-cpu/upper/blind/receipt.json) 和 [后一次独立盲读](../validation/live-clone-cpu/sentence/blind/receipt.json) 核对位串。

同一设置在 [CUDA 全大写](../validation/live-clone/upper/write/receipt.json) 下读对 16/16 位，仍有 5 次词编辑。[CUDA 调整句式](../validation/live-clone/sentence/write/receipt.json) 读对 16/16 位，转写零错。在 [CPU 普通话样例](../validation/live-clone-cpu/mandarin/write/receipt.json) 和 [GPU 普通话样例](../validation/live-clone/mandarin/write/receipt.json) 中均读对 14/16 位，原字形有 8 次编辑，统一繁简后 1 次。两套环境中的库版本和水印提示文件也有差别，不单独归因于硬件。这里只对比功能验收样例，批量统计请查 [配对表](../data/f5-text-effect.csv)。

## 推理

现场克隆的 `case_mode=auto` 会整理全大写英文句子。设为 `verbatim` 保留字母大小写和标点。两种模式都统一空白。`audit=auto` 尝试按文字选择英文或普通话，也可设为 `en`、`zh` 或 `off`。对应的命令行参数为 `--case-mode` 和 `--audit`。`clone.formatted` 列出调整过的字段，`ref_sha256` 和 `target_sha256` 对应实际交给合成器的 UTF-8 文本。`speech.status` 为 `ok` 时可对照 `readings.source` 与 `readings.clone` 中的 WAV 摘要、实际转写、编辑数及参考长度。普通话按原字形计算 CER，另在每条 `readings` 的 `folded` 字段给出双方用 OpenCC 单字表统一繁简后的转写、编辑数及长度。单字多种映射取第一项，不校正同音字。识别进程只读取两条 16 kHz WAV 和语种。`cosine` 表示这两段音频的声纹向量余弦相似度。`skipped`、`off` 或 `error` 均没有语音评分。导出的记录包含识别文字，请注意隐私。

在项目根目录的 PowerShell 运行。示例把响应保存在新的本机目录。各次请求独立，第二次只发送第一次得到的 WAV。

```powershell
$base = 'http://127.0.0.1:7860'
$folder = Join-Path $PWD ('runs\api-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $folder | Out-Null
$health = Invoke-RestMethod "$base/api/health"
$health.model.environment
$r = Invoke-RestMethod -Method Post -Uri "$base/api/embed?bits=0010100011001111" -InFile '.\tests\fixtures\fresh.flac' -ContentType 'audio/flac'
[IO.File]::WriteAllBytes((Join-Path $folder 'marked.wav'), [Convert]::FromBase64String($r.tracks[1].audio))
$d = Invoke-RestMethod -Method Post -Uri "$base/api/detect" -InFile (Join-Path $folder 'marked.wav') -ContentType 'audio/wav'
$d.tracks[0] | Select-Object score, prediction, gate, demo, improved, sha256
$d.source.sha256 -eq $r.tracks[1].sha256
```

也可发送 multipart/form-data。字段 `audio` 或 `file` 为单段音频，其余为 UTF-8 文本。原始字节请求把参数写在查询串中，带文字的克隆任务优先使用表单。接口不接受服务器路径或远程音频 URL。

|POST 路径|参数|各轨含义|
|---|---|---|
|`/api/embed`|`bits` 必填|`source` 为输入，`marked` 为实际生成并独立读回的带水印 WAV|
|`/api/detect`|可选 `bits`|仅从音频解码。提供编号只用来计算是否一致，省略即盲检。|
|`/api/edit`|必填 `effect`，可选 `bits`|`before` 和 `tested` 为处理前后两次检测|
|`/api/clone`|`bits`、`ref`、`target` 必填，可选 `case_mode` 和 `audit`|输入、写入结果与 F5-TTS 基于写入结果合成的新句。需要扩展环境和模型。|
|`/api/layers`|`bits` 与 `levels` 必填|原音、只重建、标准写入和自选写入四路。自选用八位开关，从左至右对应第 1 至 8 层。|
|`/api/pair`|`bits` 为登记库内编号，`unknown` 为库外编号。可选 `effect=opus24`|从同一输入生成原音、未登记水印、已登记水印三路，转码开启时追加三路独立的 Opus 往返。|

```powershell
curl.exe --fail-with-body -sS -F "audio=@tests/fixtures/fresh.flac" -F "bits=1000010001011100" -F "levels=01110000" "$base/api/layers" -o (Join-Path $folder 'layers.json')
curl.exe --fail-with-body -sS -F "audio=@samples/libri.wav" -F "bits=1000010101010011" -F "unknown=0000000011110000" -F "effect=opus24" "$base/api/pair" -o (Join-Path $folder 'pair.json')
curl.exe --fail-with-body -sS -F "audio=@samples/libri.wav" -F "bits=1000010101010011" -F "ref=WE HAD METERS IN WHICH THERE WERE TWO BOTTLES OF LIQUID" -F "target=I CAN HEAR THE RAIN FALLING ON THE WINDOW TODAY" "$base/api/clone" -o (Join-Path $folder 'clone.json')
```

- 所有编号使用恰好 16 个 ASCII 字符 0、1，前导零保留。序列按显示顺序拆为四组，每组内部最低有效位在前，查表用组内倒序的二进制值。界面的普通十六进制字符串仅供阅读。
- WAV、FLAC、MP3、OGG、AIFF，0.5 至 30 秒，8–192 kHz，1–2 声道，最多 24 MiB。取第一声道并统一为单声道 16 kHz PCM16。拒绝静音、无穷和非数值采样，不静默截断。部分浏览器对输入格式的预览支持不同，建议先转成 WAV。服务端实际读取以 libsndfile 为准。
- 克隆要求有权使用的清晰参考音，2 至 10 秒。两句文字分别 4 至 160 字符且内容不同。新句 UTF-8 长度至少 10 字节，长度比介于 0.25 至 2，按参考音估计时长不超过 16 秒。设备和模型见 `/api/health`。
- `effect` 可用值来自 `GET /api/health` 的 `effects`，编辑模式排除 `identity`。压缩选项依赖 FFmpeg。

## 返回值和异常

成功对应 HTTP 200。`id` 为本次请求标识，`time` 为开始时刻，`elapsed` 为处理耗时，`model` 记录实际设备、权重和核心实现摘要。`source.sha256` 对原始输入字节计算，`tracks[].sha256` 对返回的 WAV 字节计算，发生格式转换时可能不同。`tracks[].audio` 是 WAV 的 Base64 字符串，`wave` 和 `fft` 是绘图数据。前端导出的 JSON 保留检测值、逐帧分数、分类头和摘要，剔除声音和绘图数组。

`score` 为逐帧存在分数的均值。`gate` 对应 ≥ 0.01。`prediction` 为 16 位候选，无论是否过线都留档。`demo` 为作者示例的匹配结果，`improved` 为严格归属结果。`name=null` 表示拒绝归属。`check.errors` 按从左到右、从 1 开始编号。`check.exact` 只看位串，`check.verified` 同时检查分数。水印结果只供模型实验，不能单独证明身份或权利归属。

前端用查询参数 `?async=1`。HTTP 202 返回任务号 `job`，继续轮询 `GET /api/jobs/{job}`，状态为 `pending`、`running`、`done` 或 `error`。完成结果位于 `result`。完成值读取一次后移除，两分钟未取也会失效。刷新页面清空当前浏览器会话的六条历史。运行时不将用户请求写入实验记录。FFmpeg 和 F5 临时文件在正常退出时清理。主动下载或使用命令行 `--out` 的文件由操作者保留。

|状态码|常见原因|
|---|---|
|400|音频、编号、合成文字、配对关系或表单不符合要求|
|403|非本机同源请求|
|404|音频缺失、任务已取走或路由不存在|
|411、413|未声明内容长度，或请求超过大小限制|
|416|音频分段读取范围无效|
|429|推理队列已满，待当前任务结束再提交|
|500|运行时异常，检查启动终端、可用内存和模型完整性|

## 换库核对

`GET /api/registry` 返回本版固定百标签清单 `labels` 与位差和覆盖设置 `settings`。用 `POST /api/registry` 按不同登记库复算。该操作只核对已经读出的位串和分数，不加载新录音或改变实验表，也不验证传入读数的真实性。完整验收请先从 `/api/detect` 获得读数，将对应 WAV 与原始请求摘要一起保存。

在项目根目录打开 PowerShell，把 `$url` 设为本次启动窗口打印的地址。下面直接读取项目中已有的独立检测回执。

```powershell
$url = 'http://127.0.0.1:7860'
$labels = (Invoke-RestMethod -Uri "$url/api/registry").labels
$item = (Get-Content -LiteralPath validation/loopback-cpu/blind.json -Raw -Encoding UTF8 | ConvertFrom-Json).tracks[0]
$payload = @{labels=$labels; readings=@(@{pred=$item.prediction; score=$item.score})} | ConvertTo-Json -Depth 5
$body = [Text.Encoding]::UTF8.GetBytes($payload)
$answer = Invoke-RestMethod -Uri "$url/api/registry" -Method Post -ContentType 'application/json' -Body $body
$answer.settings
$answer.results[0].labels
```

可选顶层字段 `weights` 用于核对原判定的分类依据，条数与 `readings` 相同。每项按 `track.symbols` 顺序给出 4 个 `values` 数组，各含 16 个 softmax 权重，分别加和为 1。缺省时只按编号和分数计算。收到权重时响应中另有 `review_settings` 和每条的 `review`。只有按库选半径已认领的标签才会得到复核，未认领则为 `null`。复核中的 `alternative` 是拟归属类别的权重，在录音原始 `symbols` 中同名字段表示次选类号，不能混用。

`review.retained` 是独立建议。所有组的拟归属类别都排前二，且 `ratio` 不低于 0.25 时保留，否则建议拒绝。原 `votes` 不受影响。试听和下载参考 [Edge 临时近邻库的核对结果](../validation/browser-review/review.json)，用 `runtime\python.exe -B -X utf8 client/verify_browser.py validation/browser-review` 重新验算。本例输入的前导零必须保留。

请求上限为 64 KiB。`labels` 包含 1 至 100 项，每项仅有 `name` 和 `bits`。名称由 1 至 40 个可显示字符组成，不能首尾留空，忽略大小写比较重名。位串为互不相同的 16 个二进制数字组成的字符串。`readings` 包含 1 至 6 项，每项为 `pred` 位串和数值型 `score`，分数范围为 0 至 1。多余或缺少字段、重复名称或编号返回 400，错误的媒体类型返回 415。

`settings.strings` 给出过线后有多少种位串会获准归属。`results` 按请求中的读数顺序列出 `votes` 位串及 `labels` 名称，拒绝时为 null。`demo` 代表示例数差，`nearest` 代表不限制距离的逐位唯一最近，`bit0`、`bit1`、`bit2` 指最多允许错几位，`adaptive` 按登记库选半径。`reason` 只解释最后一项，依次检查分数不足 `low`、并列 `tie`、距离过远 `far`、通过 `accepted`。

## 实验查询

|GET 路径|返回|
|---|---|
|`/api/health`|实际加载的版本、标签、可选操作和记录可用情况|
|`/api/stats`、`/api/cases`、`/api/protocol`|批次统计、多人试听案例、归属实验预设|
|`/api/readings?corpus=dev&chain=raw`|仅给出登记编号和逐条读数，用于浏览器独立复算。|
|`/api/trace?sha256=…`|精确反查一个文件摘要。主表、关联记录、追加复验、演示样例分别列出。无匹配时返回 200 和 `found=false`。|
|`/api/reference?id=…`|长提示复验的一对记录。编号取自 `/api/stats` 的 `reference.ids`，传入其他参数返回 400，未入选的编号返回 404。|
|`/api/mandarin`|普通话原文、转写、计数、行号和音频摘要，以及涉及的繁简单字映射。|
|`/api/rows?bucket=suite&q=4507-16021-0051&kind=wm_identity`|指定案例。`start` 从 0 开始，`limit` 最大 100。|
|`/api/facets?bucket=open`|指定实验可用的清单、条件和方法|
|`/api/assignments`|直接检测的 4,600 对输入，含源文件、两份 WAV 摘要、说话人、写入值和读回值。页面据此逐条复算随机编号复用情况。|
|`/api/rows?bucket=direct&q=wm%3D1100101000110011`|只按写入值精确筛选。去掉 `wm%3D` 也会匹配读回值等字段。|
|`/api/rows?bucket=expanded&show=below_gate`|双路 F5 合成中整串正确但存在分数低于 0.01 的水印新句。|
|`/api/rows.csv?bucket=open&kind=unknown&show=false`|改进规则误认的未登记水印。导入表格时把编号列设为文本。|
|`/api/acceptance.flac`|返回 `tests/fixtures/fresh.flac` 的原始文件。摘要、录音 ID 和未登记编号在 `/api/health` 的 `acceptance` 字段中。三路验收按钮只载入输入，提交 `/api/pair` 才触发推理。|
|`/api/archive`、`/api/archive?row=1`|旧表比对汇总及指定观测的对照。row 为当前版本的观测序号。旧字段以 archive_declared 开头，未设历史实验的记录返回 404。|
|`/api/audio/{sha256}.wav`|核对摘要后返回已有 WAV，可分段读取|
|`/api/spectrum/{sha256}`|对指定 WAV 即时计算时频图与峰值包络|

在「数据检索」打开「从文件反查实验记录」。浏览器按原始文件字节计算 SHA-256，向本机查询时只传 64 个十六进制字符。也可输入主表行号，如 `#3753`。小于等于 64 MiB 的文件可直接选择，较大文件可先在 PowerShell 运行 `(Get-FileHash -Algorithm SHA256 -LiteralPath '.\录音.wav').Hash`。命中索引不证明录音的制作时间、作者或实验是否由特定人员运行。

- `observations` 只包含主表 `sha256` 完全相同的行，`method` 是实验方法或输入条件，`detector` 是实际检测器。`Original` 对照与纯 SpeechTokenizer 重建的 VoiceMark 读数都归入该检测器。
- `links` 按 `source_sha256`、`prompt`、`control_wave`、`upper_wave` 区分语料文件、提示、对照新句、首轮全大写输出。关联行的读数未必来自所查音频。`extra` 包含 MaskGCT 线程对照、F5 三因素、AudioSeal 配对与合成、长提示复验。`samples` 列出演示样例键名。检索范围限本项目发布的上述表格，不搜索本机目录或未导入的旧项目。
- `readback` 对进入固定文件复验的 99 份 WAV 返回六种环境的逐条结果和配对比较。只有预先指定的 `2300-131720-0041` 原音带有 `focus` 中的八次检测头交叉读取。各行只对同一文件进行比较。完整逐帧记录在 `validation/readback/`。
- `verified_bytes` 只有在服务重新读取并核实一份同摘要 WAV 后才会填入文件字节数。基础包只保留精选 WAV。索引中有摘要但缺文件时，数字留空且不提供播放器。下载的 WAV 可再次拖入核对。转码、裁剪和改写文件头会改变文件摘要。未命中不说明存在造假。

`/api/reference` 返回 `id` 与 `pair`。数组依次是原音提示和水印提示。每项的 `row` 对应主表，`original_ref` 与 `ref_text` 是实际提交的参考全文和复验前缀。`prompt_sha256`、`prepared_sha256`、`base_sha256`、`aligned_sha256` 分别对应完整提示、实际保留的片段、原新句和复验新句。通过同一个音频接口按摘要获取 WAV。`/api/stats` 的 `reference.examples` 中的编号随基础包附带音频，其余音频需还原 05 包。`reference.groups` 按条件给出计数，`reference.bands` 保存配对差值和区间。

`/api/stats` 的 `factor.cases` 按录音 ID 给出英文文本因素诊断八组结果。`condition` 是三位字符串，依次表示是否调整参考句大小写、调整目标句大小写、给目标句加句号。`groups` 给出各条件计数，`factors` 是三个主效应，`pairs` 是四种背景下分别只动一项的十二组变化。`source_row` 对应已登记提示的主观测序号。`examples` 列出简版附带音频的 ID。

`/api/stats` 的 `audio_controls.paired` 含 AudioSeal 对照分组、原音候选频数和试听样例。`audio_controls.cosy.cases` 按录音 ID 提供本轮 34 份合成实测及提示音。`/api/archive` 的 `audioseal_history` 另列旧表第 650 至 657 行。可按 `id` 与 `source_row`（实测表）对应 `id` 与 `observation`（旧表对照）。后者的 `source_row` 是旧表含表头行号。附加控制实验不作为新的主要观测记录插入 `/api/rows`。全量记录见 `data/audioseal-*.csv`。

`/api/stats` 的 `target_balance` 给出各条件按录音和按不同目标句等权的结果。`q` 以 `=` 开头时，其后是必须精确匹配的 F5 目标句，区分大小写与标点。下例用第一项的目标句复核同一条件下的条数。服务地址跟随实际启动端口。

```powershell
$base = 'http://127.0.0.1:7860'
$sample = (Invoke-RestMethod "$base/api/stats").target_balance[0]
$key = [uri]::EscapeDataString('=' + $sample.example)
$matchesForText = Invoke-RestMethod "$base/api/rows?bucket=expanded&kind=$($sample.kind)&corpus=$($sample.corpus)&q=$key"
$matchesForText.total -eq $sample.most
```

`bucket` 支持 `all`、`direct`、`open`、`registry`、`expanded`、`suite`、`mechanism`。可叠加 `corpus`、`family`、`method`、`kind`、`chain`、`engine`、`libri_split`、`sentence_split` 和 `q`。`libri_split=test-other` 可筛选直接检测或 F5 双路中使用 test-other 提示的记录，`sentence_split` 仅用于这批 F5 目标文字。`show` 支持 `format`、`fewer`、`more`、`lost`、`error`、`missing`、`gate`、`below_gate`、`change`、`false`、`archive`、`fullscale`、`joint`、`recovered_only`、`speech_only`、`asr`、`asr_disagree`、`upper_disagree`、`camp`、`available`，最后一项仅筛出随源码附带的实测音频。`format` 只返回有两轮英文对照的行，`fewer` 和 `more` 对应词错数减少与增加，`lost` 对应首轮编号读对且过线、第二轮未通过的行。首轮附在 `upper_` 字段，按 `upper_wave` 摘要可以取到首轮 WAV。

`/api/rows?show=asr_disagree` 返回三模型小样本和第二轮 F5 英文音频中两套转写分词后不一致的行。`/api/rows?show=upper_disagree` 只核对首轮全大写。`asr` 是原始英语专用模型的结果，`alt_asr` 是多语种模型指定英语的转写。`alt_edits`、`alt_words`、`alt_same` 和 `alt_duration` 依次为对目标句的编辑次数、识别词数、与主转写的规范化词序列是否相同、WAV 时长（秒）。`alt_item` 对应 `records/second_asr` 下该组的序号。首轮字段有 `upper_` 前缀。`/api/stats` 中的 `second_asr.groups` 给出每组的数量、编辑次数及示例行号。

## 用读数重新计算归属

`GET /api/mandarin` 不带参数。`id` 是提示或原音编号，`target_id` 指向朗读目标句的实录。对合成音，原文 `asr_ref` 为目标新句，与提示音的文字不同。[浏览器](../public/mandarin.js) 会先检查每份提示都有同一目标的三路新句，再按实际字串重新计算原字形和统一繁简的最少编辑次数，同时核对每个分组的总数。归一化顺序为可选的单字替换、NFKC、大写化、保留字母与数字。导出的 `mandarin-cer.json` 含所有字串、两套计数和目标句索引。`sub`、`del` 和 `ins` 分别为替换、删除和插入。多种最短对齐下各分项可能有别，总编辑次数一致。

`GET /api/readings` 必须同时传入 `corpus` 和 `chain`。支持 `dev-clean`、`dev-other`、两者的合并项 `dev`、普通话 `mandarin` 的 `raw`、`opus` 或 `f5`，开发集 `open` 的 `raw` 以及百标签 `vctk100` 的 `raw` 或 `opus`。不支持的语料名或处理条件名返回 400，合法名称的未测组合返回 404。

`codes` 为按顺序排列的登记编号。`readings` 每项只含观测行号、语料、输入 ID、说话人、提示条件、原始文件与观测文件摘要、写入真值、读回位串和分数。浏览器检查三路的输入摘要、条件和真值，用分数和候选位串做归属，最后才和真值比较。原始音频和处理后的音频按 SHA-256 区分。F5 条件中的「无水印」指原音提示。

[浏览器代码](../public/recount.js) 逐个比较候选和登记编号，另算最小位差与容错半径。复算时不使用服务端给出的既有归属。打开「归属实验」中的复算栏，若和已发布计数不符，界面会列出差异项。导出 JSON 的 `rows` 保留输入与各方法的 `votes`，`counts` 为这次复算的计数，`mismatch` 为空数组表示各项一致。下载文件中的 `checked_utc` 为复算时间。仅核验读数到归属的计算，判断模型能否重现对应读数还需实际盲检或用原音重做。可在项目根目录用 `node tests/recount.mjs` 从完整索引检查全部条件。

## 分层对照

若不打开网页，可直接从项目根目录执行。下面两条推理命令分别写入分层对照并用新进程单独检测自选层 WAV，最后的校验只用标准库。

```powershell
$python = '.\runtime\python.exe'
$audio = '.\tests\fixtures\fresh.flac'
$dir = Join-Path 'runs' ('layers-' + [guid]::NewGuid().ToString('N'))
& $python -B -X utf8 run.py layers $audio --bits 1000010001011100 --levels 01110000 --out "$dir\four" --device cpu --threads 2
& $python -B -X utf8 run.py detect "$dir\four\selected.wav" --out "$dir\read" --device cpu --threads 2
& $python -I -S -B -X utf8 client/verify_layers.py "$dir\four" --input $audio --blind "$dir\read"
```

`four/receipt.json` 中四路分别对应 `source.wav`、`reconstructed.wav`、`marked.wav`、`selected.wav`。核验时检查输入文件及四个 WAV 的 SHA-256、读回分数、逐层变化和 SI-SNR。`read/receipt.json` 为独立检测。带 `--blind` 时，脚本将其输入及输出的 WAV 摘要与自选层 WAV 核对，检查未提供对照编号并报告两次解码是否相同、分数相差多少。可将 `$audio` 换成自己的录音。

`levels=01111111` 沿用标准写入位置。`10000000` 仅改动语义层，`01110000` 只改动前 3 个声学层，`00000000` 与只重建路径相同。对照始终用同一输入和同一组量化张量。每路重建后导出 16 kHz PCM16，再对导出的波形独立读回。未写入的路不带 `check` 字段。原音可能已带有其他水印。

`tracks[].rvq_indices` 及批量实验原始记录按 0 至 7 编号。`intervention.layers[].layer` 和网页从 1 数起。`input_by_frame` 与 `update_by_frame` 是每一帧在通道维上计算的均方根，分别表示原潜变量与尝试写入引起的差值。每层都试算改变量，只有被选中的层才在对应的重建音中采用。`reference` 比较两套写入器在原始浮点和 PCM16 下的输出，又在本项目的标准 PCM16 上比较两套读取器。两条路径共享权重及编解码器。

用 `runtime\python.exe -B -X utf8 client/verify_layers.py validation/layers` 核对[分层实测](../validation/layers/browser.json)。脚本从下载的 WAV 复算 SI-SNR，从逐帧值复算 RMS，核对层号、位串、摘要和盲读。重做网页操作可在下面的测试环境中运行 `node tests/layers.cjs $site "$trial\layers" msedge`。只需基础包。

## 浏览器验收

完整目录可先核对随包结果。下面四条只读取文件。前两条逐步核对 6 次 CPU 请求和 10 次 GPU 请求，包括三路下载，GPU 记录还核对中英文合成 WAV、独立检测和识别的编辑距离。最后两条还核对采集后的波形与输入样例。将重采样后的波形在约 ±150 ms 内粗略对齐，再在相邻采样点细查，按整段能量计算余弦。这里验证的是测试设备是否收到预期语音。

```powershell
$python = '.\runtime\python.exe'
& $python -B -X utf8 client/verify_browser.py validation/browser-cpu
& $python -B -X utf8 client/verify_browser.py validation/browser-gpu
& $python -B -X utf8 client/verify_recording.py validation/capture-chrome
& $python -B -X utf8 client/verify_recording.py validation/capture-msedge
```

文件反查的浏览器验收可在工作台启动后运行 `node tests/trace.cjs http://127.0.0.1:7860/ .\trace-test msedge`。使用实际地址和新输出目录。它核对同一份录音的两次实测、只改文件名和截短副本的差异、查询参数与下载字节。截短副本只存在测试内存中。

只还原基础包时，启动该目录的工作台。已有 Node.js 和 Playwright 的电脑可从项目根目录运行 `node tests/base.cjs http://127.0.0.1:7860/ .\base-test chrome`，地址以实际端口为准，使用未占用的输出目录。它逐一核对本地精选录音与样例的摘要，检查缺少音频时的提示、试听、下载和克隆功能状态。`GET /api/health` 的 `local_waves` 是这类安装中的本地音频摘要列表，完整回放环境中为 `null`。

如需在本机重做界面测试，启动工作台，另开终端，使用已安装的 Node.js、Playwright 和相应浏览器。工作台自身无需 Node.js。下方地址应与终端显示的一致。三个界面测试均会真实运行模型。需要验证英语和普通话克隆时保留第二条测试命令的最后一个参数 `clone`，否则删掉该参数。第三项检查四个页面、试听下载、从原音重跑三路、复检指定音轨和浏览器录音检测，请使用完整包。

```powershell
$python = '.\runtime\python.exe'
$site = 'http://127.0.0.1:7860/'
$trial = Join-Path 'runs' ('browser-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $trial
node tests/recording.cjs $site "$trial\capture" chrome
node tests/browser.cjs $site "$trial\workflow" msedge clone
node tests/research.cjs $site "$trial\evidence" chrome release
& $python -B -X utf8 client/verify_recording.py "$trial\capture"
& $python -B -X utf8 client/verify_browser.py "$trial\workflow"
```

`recording.cjs` 将 `samples/libri.wav` 送入 Chromium 的模拟设备，前端经 getUserMedia、MediaRecorder 和 Web Audio 录制、解码并保存。测试包括取消延迟返回的授权、切走工作台时释放媒体轨、正式录音、下载、写入与新请求盲检。没有读取实体麦克风。随包 Chrome、Edge 的同源录音字节相同，只用于兼容性验证，不纳入任何实验分母。手动使用麦克风时还要检查系统权限、输入设备、环境噪声和实际录音质量。
