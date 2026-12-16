# MiniMax-H3-Desktop

> 嫌 ComfyUI 满屏连线节点太劝退？这是一个专为 **MiniMax H3（音画同步开源视频模型）** 打造的极简无黑框桌面外壳，基于 ComfyUI 后端，开箱即用，对新手小白极度友好。

![界面预览](assets/ui_preview.png)

## 核心特性

- **原生无黑框桌面体验**：仅 ~20 KB 的原生 Win32 `.exe` 启动器（C# 编译，无 PyInstaller 误报烦恼），自动在后台拉起 ComfyUI 引擎并打开独立桌面窗口。
- **单段极速生成（文生视频 / 图生视频）**：下拉选择本地模型与 LoRA，支持上传首帧图，内置 **4 步 Turbo LoRA + SageAttention 2.2 + Triton** 加速链，RTX 5060 Ti 实测 4 步采样仅需约 35 秒。
- **多段无缝长视频（自动合并）**：基于 `comfyui-h3-motion-context` 实现 Latent 段间无缝衔接，支持用 `===` 分隔多段分镜脚本 + 上传 1~3 张参考图全程锁定主角长相，全部生成完毕后使用 PyAV 自动拼接为一条完整的 MP4 长视频。
- **8G 显存专项防爆优化**：自动检测显存并开启 `--lowvram`，串联 `MiniMaxChunkFeedForward` + `VAEDecodeTiled`，提供界面一键“8G 显存安全模式”开关。
- **国内高速下载 & 一键环境体检**：内置 **ModelScope 魔搭社区**国内直连免梯子高速模型下载（支持断点续传）；内置 Windows 一键环境体检（抓取显卡、驱动、虚拟内存、代理与系统崩溃日志）。
- **彻底退出释放显存**：支持点击右上角【退出并释放显存】或关闭窗口 5 秒后自动回收后台 ComfyUI 进程，绝不残留占显存。

---

## 目录结构

```text
MiniMax-H3-Desktop/
├── app/
│   ├── launcher_server.py        # 轻量本地服务（纯 Python 标准库 + PyAV 拼接）
│   ├── index.html                # 单文件深色桌面端前端界面
│   ├── long_video_template.json  # 多段无缝长视频 API 模板
│   ├── diagnose.ps1              # Windows 环境一键体检脚本
│   └── profile.example.json      # 显卡加速档位配置示例（RTX 30/40 vs RTX 50）
├── launcher/
│   ├── Launcher.cs               # 原生无黑框 Win32 EXE 启动器源码
│   ├── app.ico                   # 应用图标
│   └── build_exe.bat             # 一键编译生成 MiniMax_H3_视频生成器.exe
├── workflows/
│   ├── MiniMax_H3_RTX50_加速工作流.json    # RTX 50 系 (SageAttention FP8++)
│   └── MiniMax_H3_RTX3040_加速工作流.json  # RTX 30/40 系 (SageAttention Auto)
└── assets/
    └── ui_preview.png
```

---

## 硬件与环境要求

- **操作系统**：Windows 10 / 11 (x64)
- **显卡**：NVIDIA RTX 30 / 40 / 50 系（**8G 显存起**，不支持 10/20 系及 A 卡/核显）
  - **RTX 30 / 40 系**：推荐 `PyTorch 2.11+cu128` + `triton-windows` + `sageattention 2.2.0+cu128`
  - **RTX 50 系 (Blackwell)**：推荐 `PyTorch 2.12+cu130` + `triton-windows` + `sageattention 2.2.0+cu130`
- **内存与虚拟内存**：建议物理内存 ≥ 16 GB，并在大空间非系统盘设置 32~48 GB 虚拟内存（页面文件）。
- **ComfyUI 依赖**：
  - ComfyUI `>= v0.34.5`
  - 必需自定义节点：`comfyui-minimax-h3-turbo`、`comfyui-kjnodes`、`comfyui-h3-motion-context`、`comfyui-impact-pack`、`comfyui-easy-use`、`comfyui-mixlab-nodes`
  - Python 需已安装 `av`（PyAV，用于多段长视频自动合并）

---

## 快速部署使用

### 方式一：图形化一键安装程序（强烈推荐，新手首选）

无需提前安装 Python 或 Git，直接下载独立安装程序（仅 ~38 KB）：

- **[点击下载 `MiniMax_H3_Setup.exe`](https://github.com/2142982195-sudo/MiniMax-H3-Desktop/raw/main/MiniMax_H3_Setup.exe)**

双击打开安装向导后：
1. 程序会自动检测你的显卡型号并默认勾选 **RTX 50 系 (CUDA 13.0)** 或 **RTX 30/40 系 (CUDA 12.8)**；
2. 保持默认纯英文安装路径（如 `D:\MiniMax-H3-Desktop`）和勾选 **国内高速镜像**；
3. 点击 **【开始一键安装】**，全自动完成绿色 Python 3.13 + ComfyUI + PyTorch + Triton + SageAttention 2.2 + 全部 7 个必备插件 + 桌面快捷方式安装；
4. 安装完毕后打开软件，点左侧 **【模型下载】** 一键通过魔搭国内直连下载 MiniMax H3 模型，完成后点【刷新模型】即可出片！

### 方式二：手动集成到已有 ComfyUI

1. 将本仓库中的 `app/` 放到你的 ComfyUI 便携根目录（与 `python_embeded/`、`ComfyUI/` 同级）。
2. 复制 `app/profile.example.json` 为 `app/profile.json`，按显卡型号配置：
   - **RTX 50 系**：`"sage_mode": "sageattn_qk_int8_pv_fp8_cuda++"`
   - **RTX 30 / 40 系**：`"sage_mode": "auto"`
3. 双击 `launcher/build_exe.bat` 编译出根目录的 `MiniMax_H3_视频生成器.exe`（或直接运行 `python_embeded\python.exe -s app\launcher_server.py`）。

---

## 多段无缝长视频脚本格式

在【多段长视频】页签中，用单独一行 `===` 分隔段落，每段首行用 `& 秒数 &` 指定该段时长（建议 5~10 秒）：

```text
& 5 &
清晨的东京街头，穿着风衣的女孩撑着透明雨伞走在石板路上，镜头缓慢跟拍。
Audio: 温柔的雨滴声，远处电车驶过。
===
& 5 &
女孩停步微笑看向街角暖黄灯光的咖啡馆，推开木门走了进去。
Audio: 清脆的风铃声，舒缓的爵士钢琴音乐响起。
```

- 可选上传 **1~3 张主体/场景参考图**，全程跨段锁定人物长相与画风。
- 全部段落生成完毕后，会自动拼接为一条完整长视频并在右侧直接播放。

---

## 模型与依赖国内加速源

- **MiniMax H3 全套官方模型**：[ModelScope 魔搭 `Comfy-Org/MiniMax-H3`](https://www.modelscope.cn/models/Comfy-Org/MiniMax-H3)（国内直连免梯子，支持断点续传）
- **PyTorch CUDA 镜像**：南京大学镜像 `https://mirror.nju.edu.cn/pytorch/whl/cu128` / `cu130`
- **PyPI 镜像**：清华大学镜像 `https://pypi.tuna.tsinghua.edu.cn/simple`

## License

[MIT](LICENSE)
