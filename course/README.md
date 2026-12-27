# 课程前端与八页演示

本目录对应 [PR #39](https://github.com/lym-lab/algorithm_research_frontend/pull/39) 的[前端提交 1ab8718](https://github.com/xhl123XHL352/algorithm_research_frontend/tree/1ab8718bd4244af4c8b4d9fc6e2dfb819ce8f4fb)。`site/` 为该版构建产物，`voicemark_a021/server.py` 与该提交的接口文件一致。方法 ID 为 `voicemark_a021`，组号 A021。平台代码由课程组提供，团队实现方法配置、样例和推理接入。

## 使用现成页面

在仓库根目录按[安装说明](../README.md)准备核心权重，执行 `python -B run_course.py --open course`，另开终端执行 `python -B check_service.py`。Windows 便携版将两处 `python` 替换为 `.\VoiceMark\runtime\python.exe`。本机服务只启用 VoiceMark，监听回环地址。用课程接口下载的 WAV 可在 `/demo` 再次检测。需完整三方法对照时按[课程实验说明](../COURSE.md)启动独立 Demo。

## 使用原始 PR 工程

在已经安装好推理依赖的环境，从本仓库根目录运行 `python -B course/voicemark_a021/server.py --project .`。服务使用默认端口 7861，读取原路径 `code/assets/` 或已安装的 `VoiceMark/core/assets/`。如需明确指定新版资产，可传 `--assets VoiceMark/core/assets`。

另开终端，在两个工程同级目录克隆前端，按[提交分支 README](https://github.com/xhl123XHL352/algorithm_research_frontend/blob/1ab8718bd4244af4c8b4d9fc6e2dfb819ce8f4fb/README.md)安装 Node 依赖。

```powershell
git clone --branch voicemark_submission https://github.com/xhl123XHL352/algorithm_research_frontend.git
cd algorithm_research_frontend
git checkout --detach 1ab8718bd4244af4c8b4d9fc6e2dfb819ce8f4fb
npm install
$env:VM_LIVE = '1'
npm test
npm run build
npm run dev -- --strictPort
```

浏览器打开 [5173 端口方法页](http://127.0.0.1:5173/#/methods/voicemark_a021)。验证两条样例、下载文件、重新上传并切换为仅检测。如果只检查静态页面，省去 `VM_LIVE` 时会跳过真实推理测试。独立端口模式与根目录的同源网关使用相同表单协议。

## 组件来源

[课程平台](https://github.com/lym-lab/algorithm_research_frontend)提供原始页面。构建中使用的第三方组件许可见 [React](licenses/react.txt)、[React DOM](licenses/react-dom.txt)、[Scheduler](licenses/scheduler.txt) 和 [Lucide](licenses/lucide-react.txt)。样例语音来自 LibriSpeech，使用说明见[数据来源](../code/SCALE.md)。
