# -*- coding: utf-8 -*-
"""MiniMax H3 桌面生成器轻量后端（纯标准库 + PyAV 音视频拼接）。"""
import base64
import glob
import http.server
import json
import mimetypes
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

APP_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(APP_DIR)
COMFY_DIR = os.path.join(ROOT_DIR, "ComfyUI")
PYTHON_EMBEDED = os.path.join(ROOT_DIR, "python_embeded", "python.exe")
if not os.path.exists(PYTHON_EMBEDED):
    _alt_py = os.path.join(ROOT_DIR, "python_embeded", "Scripts", "python.exe")
    if os.path.exists(_alt_py):
        PYTHON_EMBEDED = _alt_py
LONG_TEMPLATE_PATH = os.path.join(APP_DIR, "long_video_template.json")
PROFILE_PATH = os.path.join(APP_DIR, "profile.json")

COMFY_HOST = "127.0.0.1"
COMFY_PORT = 8188
COMFY_URL = f"http://{COMFY_HOST}:{COMFY_PORT}"
MS_BASE = "https://www.modelscope.cn/models/Comfy-Org/MiniMax-H3/resolve/master"

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def load_profile():
    prof = {"tier": "rtx50", "sage_mode": "sageattn_qk_int8_pv_fp8_cuda++", "label": "RTX 50 系专属版"}
    if os.path.exists(PROFILE_PATH):
        try:
            with open(PROFILE_PATH, "r", encoding="utf-8") as f:
                prof.update(json.load(f))
        except Exception:
            pass
    return prof


def get_gpu_info():
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.used,driver_version", "--format=csv,noheader,nounits"],
            text=True,
            creationflags=CREATE_NO_WINDOW,
            timeout=5,
        ).strip()
        parts = [p.strip() for p in out.splitlines()[0].split(",")]
        return {
            "name": parts[0],
            "vram_total_mb": int(parts[1]),
            "vram_used_mb": int(parts[2]),
            "driver": parts[3],
        }
    except Exception:
        return {"name": "未检测到 NVIDIA 显卡", "vram_total_mb": 0, "vram_used_mb": 0, "driver": "-"}


def get_extra_output_dir():
    return os.environ.get("H3_OUTPUT_DIR") or os.path.join(COMFY_DIR, "output")


def get_extra_input_dir():
    return os.environ.get("H3_INPUT_DIR") or os.path.join(COMFY_DIR, "input")


def get_models_dirs():
    dirs = [os.path.join(COMFY_DIR, "models")]
    extra = os.environ.get("H3_MODELS_DIR")
    if extra and os.path.isdir(extra):
        dirs.insert(0, extra)
    return dirs


class AppState:
    def __init__(self):
        self.lock = threading.Lock()
        self.profile = load_profile()
        self.comfy_proc = None
        self.comfy_ready = False
        self.comfy_starting = False
        self.task_running = False
        self.task_cancel = False
        self.task_type = ""
        self.task_progress = 0
        self.task_status = "就绪"
        self.logs = []
        self.last_videos = []
        self.dl_running = False
        self.dl_status = ""
        self.dl_progress = 0
        self.should_exit = False
        self.last_heartbeat = time.time()
        self.close_timer = None

    def log(self, msg):
        ts = time.strftime("%H:%M:%S")
        line = f"[{ts}] {msg}"
        with self.lock:
            self.logs.append(line)
            if len(self.logs) > 200:
                self.logs = self.logs[-200:]


STATE = AppState()


def kill_comfy_all():
    """彻底停止后台 ComfyUI 进程（含 8188 端口残留进程），确保显存完全释放。"""
    if STATE.comfy_proc and STATE.comfy_proc.poll() is None:
        try:
            STATE.comfy_proc.terminate()
            STATE.comfy_proc.wait(timeout=3)
        except Exception:
            try:
                STATE.comfy_proc.kill()
            except Exception:
                pass
    if os.name == "nt":
        try:
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command",
                 f"(Get-NetTCPConnection -LocalPort {COMFY_PORT} -State Listen -ErrorAction SilentlyContinue).OwningProcess"],
                text=True,
                creationflags=CREATE_NO_WINDOW,
                timeout=5,
            ).strip()
            for line in out.splitlines():
                pid_s = line.strip()
                if pid_s.isdigit() and int(pid_s) != os.getpid():
                    subprocess.run(["taskkill", "/F", "/T", "/PID", pid_s], creationflags=CREATE_NO_WINDOW, timeout=5)
        except Exception:
            pass
    STATE.comfy_ready = False


def comfy_req(path, data=None, timeout=20):
    url = COMFY_URL + path
    if data is None:
        req = urllib.request.Request(url)
    else:
        req = urllib.request.Request(
            url,
            data=json.dumps(data).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def check_comfy_online():
    try:
        comfy_req("/system_stats", timeout=3)
        return True
    except Exception:
        return False


def start_comfy_background(force_lowvram=None):
    if check_comfy_online():
        STATE.comfy_ready = True
        STATE.log("检测到 ComfyUI 引擎已在线，直接连接。")
        return

    with STATE.lock:
        if STATE.comfy_starting:
            return
        STATE.comfy_starting = True

    def _run():
        try:
            gpu = get_gpu_info()
            lowvram = force_lowvram if force_lowvram is not None else (gpu["vram_total_mb"] > 0 and gpu["vram_total_mb"] <= 12500)
            py = os.environ.get("H3_PYTHON_EXE") or (PYTHON_EMBEDED if os.path.exists(PYTHON_EMBEDED) else sys.executable)
            main_py = os.environ.get("H3_COMFY_MAIN") or os.path.join(COMFY_DIR, "main.py")
            if not os.path.exists(main_py):
                STATE.log(f"错误：找不到 ComfyUI/main.py ({main_py})")
                return

            env = os.environ.copy()
            for k in ("PYTHONHOME", "PYTHONPATH", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
                env.pop(k, None)
            env["NO_PROXY"] = "127.0.0.1,localhost"
            env["HF_ENDPOINT"] = "https://hf-mirror.com"
            env["PYTHONUTF8"] = "1"
            env["TRITON_DEFAULT_FP_FUSION"] = "1"

            cmd = [py, "-s", main_py, "--listen", COMFY_HOST, "--port", str(COMFY_PORT)]
            if lowvram:
                cmd.append("--lowvram")
            extra_yaml = os.environ.get("H3_EXTRA_YAML")
            if extra_yaml and os.path.exists(extra_yaml):
                cmd.extend(["--extra-model-paths-config", extra_yaml])
            out_dir = get_extra_output_dir()
            in_dir = get_extra_input_dir()
            os.makedirs(out_dir, exist_ok=True)
            os.makedirs(in_dir, exist_ok=True)
            cmd.extend(["--output-directory", out_dir, "--input-directory", in_dir])

            STATE.log(f"正在后台启动 ComfyUI 引擎 ({'8G低显存模式' if lowvram else '标准显存模式'})...")
            log_dir = os.path.join(COMFY_DIR, "user")
            os.makedirs(log_dir, exist_ok=True)
            engine_log_path = os.path.join(log_dir, "comfyui_engine.log")
            log_fp = open(engine_log_path, "wb")
            proc = subprocess.Popen(
                cmd,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log_fp,
                stderr=subprocess.STDOUT,
                creationflags=CREATE_NO_WINDOW,
            )
            log_fp.close()
            STATE.comfy_proc = proc

            def _drain():
                ansi_re = re.compile(r"\x1b\[[0-9;]*m")
                pos = 0
                while proc.poll() is None:
                    try:
                        with open(engine_log_path, "rb") as rf:
                            rf.seek(pos)
                            chunk = rf.read()
                            if chunk:
                                pos += len(chunk)
                                for line in chunk.decode("utf-8", errors="replace").splitlines():
                                    s = ansi_re.sub("", line).strip()
                                    if s and any(k in s for k in ("To see the GUI", "Prompt executed", "ERROR", "Error", "Traceback", "step ", "Loading")):
                                        STATE.log(f"[引擎] {s[:160]}")
                    except Exception:
                        pass
                    time.sleep(0.5)

            threading.Thread(target=_drain, daemon=True).start()

            for _ in range(90):
                if proc.poll() is not None:
                    STATE.log("引擎进程异常退出，请点击“环境体检”排查。")
                    break
                if check_comfy_online():
                    STATE.comfy_ready = True
                    STATE.log("ComfyUI 引擎启动成功，可以开始生成视频！")
                    break
                time.sleep(1.5)
        finally:
            STATE.comfy_starting = False

    threading.Thread(target=_run, daemon=True).start()


def scan_models():
    result = {"diffusion_models": [], "loras": [], "text_encoders": [], "vae": []}
    for key in result:
        seen = set()
        for base in get_models_dirs():
            folder = os.path.join(base, key)
            if not os.path.isdir(folder):
                continue
            for root, _, files in os.walk(folder):
                for fn in files:
                    if fn.lower().endswith((".safetensors", ".gguf", ".ckpt", ".pt")):
                        rel = os.path.relpath(os.path.join(root, fn), folder).replace("\\", "/")
                        if rel not in seen:
                            seen.add(rel)
                            result[key].append(rel)
        result[key].sort()
    return result


def concat_mp4_pyav(segment_files, out_path):
    """使用 PyAV 将多段音视频无缝拼接为一条完整长视频（帧级重编码，100% 杜绝音画不同步与时间戳错乱）。"""
    import av

    if len(segment_files) == 1:
        shutil.copy2(segment_files[0], out_path)
        return out_path

    first = av.open(segment_files[0])
    v_first = next((s for s in first.streams if s.type == "video"), None)
    a_first = next((s for s in first.streams if s.type == "audio"), None)
    fps = v_first.average_rate if (v_first and v_first.average_rate) else 24
    width = v_first.codec_context.width if v_first else 768
    height = v_first.codec_context.height if v_first else 448
    a_rate = a_first.codec_context.sample_rate if a_first else 44100
    a_layout = a_first.codec_context.layout.name if (a_first and a_first.codec_context.layout) else "stereo"
    first.close()

    out_c = av.open(out_path, mode="w")
    v_out = out_c.add_stream("libx264", rate=fps)
    v_out.width = width
    v_out.height = height
    v_out.pix_fmt = "yuv420p"
    v_out.options = {"crf": "18", "preset": "fast"}

    a_out = None
    resampler = None
    if a_first is not None:
        a_out = out_c.add_stream("aac", rate=a_rate)
        a_out.layout = a_layout
        resampler = av.audio.resampler.AudioResampler(format="fltp", layout=a_layout, rate=a_rate)

    try:
        for path in segment_files:
            in_c = av.open(path)
            has_v = any(s.type == "video" for s in in_c.streams)
            has_a = any(s.type == "audio" for s in in_c.streams) and a_out is not None
            if has_v:
                for frame in in_c.decode(video=0):
                    frame.pts = None
                    for pkt in v_out.encode(frame):
                        out_c.mux(pkt)
            in_c.close()

            if has_a:
                in_a = av.open(path)
                for frame in in_a.decode(audio=0):
                    frame.pts = None
                    for rf in resampler.resample(frame):
                        rf.pts = None
                        for pkt in a_out.encode(rf):
                            out_c.mux(pkt)
                in_a.close()

        for pkt in v_out.encode():
            out_c.mux(pkt)
        if a_out is not None:
            for rf in resampler.resample(None):
                rf.pts = None
                for pkt in a_out.encode(rf):
                    out_c.mux(pkt)
            for pkt in a_out.encode():
                out_c.mux(pkt)
    finally:
        out_c.close()

    return out_path


def wait_prompt(pid, timeout=1800):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if STATE.task_cancel:
            try:
                comfy_req("/interrupt", {})
            except Exception:
                pass
            raise RuntimeError("用户取消了生成任务")
        hist = comfy_req(f"/history/{pid}")
        if pid in hist:
            entry = hist[pid]
            status = entry.get("status", {})
            for m in status.get("messages", []):
                if m and m[0] == "execution_error":
                    d = m[1]
                    raise RuntimeError(f"节点 {d.get('node_type')} 报错: {d.get('exception_message', '')[:300]}")
            return entry
        time.sleep(2)
    raise RuntimeError("等待生成超时")


def build_single_prompt(cfg):
    sage_mode = STATE.profile.get("sage_mode", "auto")
    if cfg.get("disable_sage"):
        sage_mode = "disabled"

    seed = int(cfg.get("seed") or 0)
    if seed <= 0:
        seed = random.randint(1, 2**31 - 1)

    prompt = {
        "119": {"class_type": "VAELoader", "inputs": {"vae_name": cfg["video_vae"]}},
        "120": {"class_type": "VAELoader", "inputs": {"vae_name": cfg["audio_vae"]}},
        "128": {"class_type": "CLIPLoader", "inputs": {"clip_name": cfg["clip"], "type": "minimax", "device": "default"}},
        "127": {"class_type": "UNETLoader", "inputs": {"unet_name": cfg["unet"], "weight_dtype": "default"}},
        "136": {
            "class_type": "PathchSageAttentionKJ",
            "inputs": {"model": ["127", 0], "sage_attention": sage_mode, "allow_compile": False},
        },
        "137": {
            "class_type": "MiniMaxChunkFeedForward",
            "inputs": {"model": ["136", 0], "chunks": 2, "seq_threshold": 4096},
        },
        "134": {
            "class_type": "MiniMaxH3TurboLoRA",
            "inputs": {
                "model": ["137", 0],
                "lora_name": cfg["lora"],
                "strength": float(cfg.get("lora_strength", 1.0)),
                "low_vram": bool(cfg.get("low_vram", False)),
            },
        },
        "131": {
            "class_type": "MiniMaxH3ImageToVideo",
            "inputs": {
                "clip": ["128", 0],
                "vae": ["119", 0],
                "prompt": cfg["prompt"],
                "width": int(cfg["width"]),
                "height": int(cfg["height"]),
                "length": int(cfg["length"]),
            },
        },
        "129": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "135": {"class_type": "MiniMaxH3TurboSampler", "inputs": {}},
        "124": {"class_type": "BasicScheduler", "inputs": {"model": ["134", 0], "scheduler": "simple", "steps": int(cfg["steps"]), "denoise": 1.0}},
        "126": {"class_type": "BasicGuider", "inputs": {"model": ["134", 0], "conditioning": ["131", 0]}},
        "125": {
            "class_type": "SamplerCustomAdvanced",
            "inputs": {
                "noise": ["129", 0],
                "guider": ["126", 0],
                "sampler": ["135", 0],
                "sigmas": ["124", 0],
                "latent_image": ["131", 1],
            },
        },
        "121": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["125", 0], "vae": ["120", 0]}},
        "122": {
            "class_type": "VAEDecodeTiled",
            "inputs": {
                "samples": ["125", 0],
                "vae": ["119", 0],
                "tile_size": 512,
                "overlap": 64,
                "temporal_size": 64,
                "temporal_overlap": 8,
            },
        },
        "130": {"class_type": "CreateVideo", "inputs": {"images": ["122", 0], "audio": ["121", 0], "fps": 24.0}},
        "92": {
            "class_type": "SaveVideo",
            "inputs": {
                "video": ["130", 0],
                "filename_prefix": f"MiniMaxH3_App/single_{time.strftime('%m%d_%H%M%S')}",
                "format": "mp4",
                "codec": "h264",
            },
        },
    }

    if cfg.get("first_frame"):
        prompt["140"] = {"class_type": "LoadImage", "inputs": {"image": cfg["first_frame"]}}
        prompt["131"]["inputs"]["first_frame"] = ["140", 0]

    return prompt


def parse_long_segments(raw, default_dur=5):
    parts = [p.strip() for p in re.split(r"^\s*===\s*$", raw.strip(), flags=re.M) if p.strip()]
    segs = []
    for p in parts:
        dur = default_dur
        m = re.search(r"&\s*(\d+(?:\.\d+)?)\s*&", p)
        if m:
            dur = float(m.group(1))
            p = p.replace(m.group(0), "", 1).strip()
        p = p.replace("&", "＆")
        if p:
            segs.append((dur, p))
    return segs


def run_single_job(cfg):
    STATE.task_running = True
    STATE.task_cancel = False
    STATE.task_type = "single"
    STATE.task_progress = 10
    STATE.task_status = "正在提交单段生成任务..."
    try:
        if not check_comfy_online():
            raise RuntimeError("ComfyUI 引擎尚未就绪，请稍候片刻")
        prompt = build_single_prompt(cfg)
        t0 = time.time()
        resp = comfy_req("/prompt", {"prompt": prompt, "client_id": str(uuid.uuid4())})
        pid = resp["prompt_id"]
        STATE.log(f"单段任务已提交 (ID: {pid[:8]})，正在采样与解码...")
        STATE.task_progress = 35
        STATE.task_status = "正在生成音画视频..."

        entry = wait_prompt(pid)
        elapsed = time.time() - t0
        out_dir = get_extra_output_dir()
        found = []
        for node_out in entry.get("outputs", {}).values():
            for item in node_out.get("images", []) + node_out.get("videos", []):
                fn = item.get("filename", "")
                if fn.lower().endswith((".mp4", ".webm", ".mkv")):
                    sub = item.get("subfolder", "")
                    full = os.path.join(out_dir, sub, fn)
                    if os.path.exists(full):
                        found.append(full)
        if not found:
            raise RuntimeError("生成完成但未找到输出视频文件")
        STATE.last_videos = found + STATE.last_videos[:9]
        STATE.task_progress = 100
        STATE.task_status = f"生成完成！耗时 {elapsed:.1f} 秒"
        STATE.log(f"单段视频生成成功 ({elapsed:.1f}s): {os.path.basename(found[0])}")
    except Exception as e:
        STATE.task_status = f"失败: {e}"
        STATE.log(f"[错误] {e}")
    finally:
        STATE.task_running = False


def run_long_job(cfg):
    STATE.task_running = True
    STATE.task_cancel = False
    STATE.task_type = "long"
    STATE.task_progress = 5
    STATE.task_status = "正在解析多段分镜脚本..."
    try:
        if not check_comfy_online():
            raise RuntimeError("ComfyUI 引擎尚未就绪，请稍候片刻")
        segs = parse_long_segments(cfg["script"], default_dur=float(cfg.get("default_dur", 5)))
        if not segs:
            raise RuntimeError("分镜提示词为空，请至少输入一段提示词")

        with open(LONG_TEMPLATE_PATH, "r", encoding="utf-8") as f:
            base_tpl = json.load(f)

        run_name = f"long_{time.strftime('%m%d_%H%M%S')}"
        seed = int(cfg.get("seed") or 0) or random.randint(1, 2**31 - 1)
        sage_mode = "disabled" if cfg.get("disable_sage") else STATE.profile.get("sage_mode", "auto")

        blocks = []
        for i, (dur, body) in enumerate(segs, 1):
            dur_txt = str(int(dur)) if float(dur).is_integer() else str(dur)
            blocks.append(f"## 第 {i:02d} 段\n& {dur_txt} &\n{body}")
        script_text = "\n===\n".join(blocks)

        total = len(segs)
        STATE.log(f"开始多段无缝长视频任务：{run_name}（共 {total} 段）")
        out_dir = get_extra_output_dir()
        seg_files = []
        t_all = time.time()

        for idx in range(total):
            STATE.task_status = f"正在生成第 {idx + 1} / {total} 段..."
            STATE.task_progress = int(10 + (idx / total) * 80)
            wf = json.loads(json.dumps(base_tpl))
            wf["127"]["inputs"]["unet_name"] = cfg["unet"]
            wf["128"]["inputs"]["clip_name"] = cfg["clip"]
            wf["119"]["inputs"]["vae_name"] = cfg["video_vae"]
            wf["120"]["inputs"]["vae_name"] = cfg["audio_vae"]
            wf["331"]["inputs"]["lora_name"] = cfg["lora"]
            wf["331"]["inputs"]["low_vram"] = bool(cfg.get("low_vram", False))
            wf["141"]["inputs"]["sage_attention"] = sage_mode
            wf["124"]["inputs"]["steps"] = int(cfg.get("steps", 4))
            wf["115"]["inputs"]["megapixels"] = float(cfg.get("megapixels", 0.35))
            wf["399"]["inputs"]["value"] = script_text
            wf["200"]["inputs"]["value"] = total
            wf["203"]["inputs"]["value"] = run_name
            wf["202"]["inputs"]["value"] = seed
            wf["314"]["inputs"]["value"] = idx
            wf["326"]["inputs"]["signal_opt"] = False

            ref_slots = ["309", "261", "262", "263", "264", "265", "266", "267", "268"]
            for slot_idx, img_fn in enumerate((cfg.get("ref_images") or [])[:len(ref_slots)]):
                if img_fn:
                    wf[ref_slots[slot_idx]] = {
                        "class_type": "LoadImage",
                        "inputs": {"image": img_fn},
                        "_meta": {"title": f"参考图 {slot_idx + 1}"},
                    }

            t0 = time.time()
            resp = comfy_req("/prompt", {"prompt": wf, "client_id": str(uuid.uuid4())})
            pid = resp["prompt_id"]
            STATE.log(f"已提交第 {idx + 1}/{total} 段 (ID: {pid[:8]})")
            entry = wait_prompt(pid)
            STATE.log(f"第 {idx + 1}/{total} 段完成 ({time.time() - t0:.1f}s)")

            # 找本段生成的 mp4
            seg_found = None
            for node_out in entry.get("outputs", {}).values():
                for item in node_out.get("images", []) + node_out.get("videos", []):
                    fn = item.get("filename", "")
                    if fn.lower().endswith(".mp4"):
                        full = os.path.join(out_dir, item.get("subfolder", ""), fn)
                        if os.path.exists(full):
                            seg_found = full
            if not seg_found:
                pattern = os.path.join(out_dir, "MiniMaxH3_segments", run_name, f"segment_{idx + 1}_*.mp4")
                matches = sorted(glob.glob(pattern))
                if matches:
                    seg_found = matches[-1]
            if seg_found:
                seg_files.append(seg_found)

        if not seg_files:
            raise RuntimeError("未找到分段输出视频文件")

        STATE.task_status = "正在自动无损拼接完整长视频..."
        STATE.task_progress = 93
        merged_dir = os.path.dirname(seg_files[0])
        merged_path = os.path.join(merged_dir, f"完整长视频_{run_name}.mp4")
        concat_mp4_pyav(seg_files, merged_path)

        total_elapsed = time.time() - t_all
        STATE.last_videos = [merged_path] + STATE.last_videos[:9]
        STATE.task_progress = 100
        STATE.task_status = f"长视频全部完成并已自动合并！总耗时 {total_elapsed:.1f} 秒"
        STATE.log(f"完整长视频已生成: {merged_path}")
    except Exception as e:
        STATE.task_status = f"失败: {e}"
        STATE.log(f"[错误] {e}")
    finally:
        STATE.task_running = False


def run_download_job(items):
    STATE.dl_running = True
    STATE.dl_progress = 0
    models_root = get_models_dirs()[0]
    files_map = {
        "fl2va_int8": ("diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors", "单段主模型 INT8 (19.5GB)"),
        "fl2va_fp8": ("diffusion_models/minimax_h3_fl2va_pruned_fp8_scaled.safetensors", "单段主模型 FP8 (19.5GB)"),
        "ref2va_int8": ("diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors", "长视频主模型 INT8 (19.5GB)"),
        "ref2va_fp8": ("diffusion_models/minimax_h3_ref2va_pruned_fp8_scaled.safetensors", "长视频主模型 FP8 (19.5GB)"),
        "clip_nvfp4": ("text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "文本编码器 Qwen3VL NVFP4 (14.6GB)"),
        "vae_video": ("vae/minimax_h3_video_vae_fp16.safetensors", "视频 VAE (4.85GB)"),
        "vae_audio": ("vae/minimax_h3_audio_vae_fp32.safetensors", "音频 VAE (0.56GB)"),
        "lora_fl2v_4step": ("loras/minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors", "单段 4步加速 LoRA (1.82GB)"),
        "lora_ref2v_4step": ("loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors", "长视频 4步加速 LoRA (1.82GB)"),
    }
    try:
        selected = [k for k in items if k in files_map]
        total = len(selected)
        for i, k in enumerate(selected, 1):
            rel, label = files_map[k]
            dst = os.path.join(models_root, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            url = f"{MS_BASE}/{rel}"
            STATE.dl_status = f"[{i}/{total}] 正在魔搭直连下载: {label}..."
            STATE.dl_progress = int(((i - 1) / max(total, 1)) * 100)
            STATE.log(f"开始下载 {label} -> {dst}")
            res = subprocess.run(
                ["curl.exe", "-L", "-C", "-", "--retry", "5", "-o", dst, url],
                creationflags=CREATE_NO_WINDOW,
            )
            if res.returncode != 0:
                raise RuntimeError(f"下载失败: {label} (exit={res.returncode})")
        STATE.dl_progress = 100
        STATE.dl_status = "所选模型全部下载完成！点击“刷新模型列表”即可使用。"
        STATE.log("模型下载任务全部完成。")
    except Exception as e:
        STATE.dl_status = f"下载中断: {e}"
        STATE.log(f"[下载错误] {e}")
    finally:
        STATE.dl_running = False


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _send_json(self, obj, code=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(n) if n > 0 else b"{}"
        return json.loads(body.decode("utf-8"))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/" or path == "/index.html":
            with open(os.path.join(APP_DIR, "index.html"), "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if path == "/api/status":
            STATE.last_heartbeat = time.time()
            if STATE.close_timer is not None:
                STATE.close_timer.cancel()
                STATE.close_timer = None
            if not STATE.comfy_ready:
                STATE.comfy_ready = check_comfy_online()
            gpu = get_gpu_info()
            with STATE.lock:
                self._send_json({
                    "profile": STATE.profile,
                    "gpu": gpu,
                    "comfy_ready": STATE.comfy_ready,
                    "comfy_starting": STATE.comfy_starting,
                    "comfy_url": COMFY_URL,
                    "task_running": STATE.task_running,
                    "task_type": STATE.task_type,
                    "task_progress": STATE.task_progress,
                    "task_status": STATE.task_status,
                    "logs": STATE.logs[-40:],
                    "videos": [{"path": p, "name": os.path.basename(p)} for p in STATE.last_videos if os.path.exists(p)],
                    "dl_running": STATE.dl_running,
                    "dl_status": STATE.dl_status,
                    "dl_progress": STATE.dl_progress,
                })
            return

        if path == "/api/models":
            self._send_json(scan_models())
            return

        if path == "/api/diagnose":
            ps1 = os.path.join(APP_DIR, "diagnose.ps1")
            if not os.path.exists(ps1):
                ps1 = os.path.join(ROOT_DIR, "4_一键环境体检.ps1")
            if not os.path.exists(ps1):
                self._send_json({"ok": False, "report": f"未找到体检脚本: {ps1}"})
                return
            with open(ps1, "r", encoding="utf-8-sig") as f:
                script_body = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\r\n" + f.read()
            enc = base64.b64encode(script_body.encode("utf-16-le")).decode("ascii")
            res = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=CREATE_NO_WINDOW,
            )
            self._send_json({"ok": res.returncode == 0, "report": res.stdout or res.stderr})
            return

        if path == "/api/video":
            qs = urllib.parse.parse_qs(parsed.query)
            vp = qs.get("path", [""])[0]
            if not vp or not os.path.isfile(vp):
                self.send_error(404)
                return
            size = os.path.getsize(vp)
            ctype = mimetypes.guess_type(vp)[0] or "video/mp4"
            rng = self.headers.get("Range")
            if rng and rng.startswith("bytes="):
                start_s, end_s = rng.replace("bytes=", "").split("-")
                start = int(start_s) if start_s else 0
                end = int(end_s) if end_s else size - 1
                end = min(end, size - 1)
                length = end - start + 1
                self.send_response(206)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.send_header("Content-Length", str(length))
                self.end_headers()
                with open(vp, "rb") as f:
                    f.seek(start)
                    self.wfile.write(f.read(length))
            else:
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(size))
                self.end_headers()
                with open(vp, "rb") as f:
                    shutil.copyfileobj(f, self.wfile)
            return

        self.send_error(404)

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path

        if path == "/api/generate_single":
            if STATE.task_running:
                self._send_json({"ok": False, "error": "当前已有任务正在生成中"}, 400)
                return
            cfg = self._read_json()
            threading.Thread(target=run_single_job, args=(cfg,), daemon=True).start()
            self._send_json({"ok": True})
            return

        if path == "/api/generate_long":
            if STATE.task_running:
                self._send_json({"ok": False, "error": "当前已有任务正在生成中"}, 400)
                return
            cfg = self._read_json()
            threading.Thread(target=run_long_job, args=(cfg,), daemon=True).start()
            self._send_json({"ok": True})
            return

        if path == "/api/upload_image":
            data = self._read_json()
            b64 = data.get("data_base64", "")
            if "," in b64:
                b64 = b64.split(",", 1)[1]
            if not b64:
                self._send_json({"ok": False, "error": "未收到图片数据"}, 400)
                return
            ext = os.path.splitext(data.get("filename") or "frame.png")[1] or ".png"
            fn = f"h3_first_{time.strftime('%m%d_%H%M%S')}_{random.randint(100,999)}{ext}"
            in_dir = get_extra_input_dir()
            os.makedirs(in_dir, exist_ok=True)
            dst = os.path.join(in_dir, fn)
            with open(dst, "wb") as f:
                f.write(base64.b64decode(b64))
            self._send_json({"ok": True, "filename": fn})
            return

        if path == "/api/cancel":
            STATE.task_cancel = True
            self._send_json({"ok": True})
            return

        if path == "/api/download_models":
            if STATE.dl_running:
                self._send_json({"ok": False, "error": "当前已有下载任务在进行中"}, 400)
                return
            cfg = self._read_json()
            threading.Thread(target=run_download_job, args=(cfg.get("items", []),), daemon=True).start()
            self._send_json({"ok": True})
            return

        if path == "/api/open_folder":
            out_dir = get_extra_output_dir()
            os.makedirs(out_dir, exist_ok=True)
            if os.name == "nt":
                os.startfile(out_dir)
            self._send_json({"ok": True})
            return

        if path == "/api/open_model_folder":
            cfg = self._read_json()
            sub = cfg.get("subdir", "")
            allowed = {"diffusion_models", "loras", "text_encoders", "vae"}
            if sub not in allowed:
                self._send_json({"ok": False, "error": "不支持的模型目录"}, 400)
                return
            target = os.path.join(get_models_dirs()[0], sub)
            os.makedirs(target, exist_ok=True)
            if os.name == "nt":
                os.startfile(target)
            self._send_json({"ok": True, "path": target})
            return

        if path == "/api/window_closing":
            self._send_json({"ok": True})
            closed_at = time.time()
            def _check_auto_exit():
                if STATE.last_heartbeat < closed_at and not STATE.task_running and not STATE.dl_running:
                    kill_comfy_all()
                    os._exit(0)
            if STATE.close_timer is not None:
                STATE.close_timer.cancel()
            STATE.close_timer = threading.Timer(5.0, _check_auto_exit)
            STATE.close_timer.daemon = True
            STATE.close_timer.start()
            return

        if path == "/api/shutdown":
            self._send_json({"ok": True})
            def _bye():
                time.sleep(0.25)
                kill_comfy_all()
                os._exit(0)
            threading.Thread(target=_bye, daemon=True).start()
            return

        self.send_error(404)


def pick_port(start=8199):
    for p in range(start, start + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    return start


def open_app_window(url):
    edge_paths = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for exe in edge_paths:
        if os.path.exists(exe):
            subprocess.Popen(
                [exe, f"--app={url}", "--window-size=1280,820"],
                creationflags=CREATE_NO_WINDOW,
            )
            return
    import webbrowser
    webbrowser.open(url)


def main():
    no_browser = "--no-browser" in sys.argv
    port = pick_port(8199)
    url = f"http://127.0.0.1:{port}"
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    start_comfy_background()
    if not no_browser:
        threading.Timer(0.6, open_app_window, args=(url,)).start()
    print(f"MiniMax H3 Desktop App running at {url}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if STATE.comfy_proc and STATE.comfy_proc.poll() is None:
            STATE.comfy_proc.terminate()


if __name__ == "__main__":
    main()
