#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
热点工具 Web 可视化界面（无外部依赖版）
使用 Python 内置 http.server
"""

import json
import os
import sys
import time
import threading
import subprocess
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from datetime import datetime

# 修复 Windows 编码
if sys.stdout.encoding != "utf-8":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(BASE_DIR, ".env")
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
PLATFORMS_FILE = os.path.join(BASE_DIR, "platforms.json")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

# 全局进度状态
progress_state = {
    "current_step": "",
    "progress": 0,
    "status": "idle",
    "message": "",
    "logs": []
}
progress_lock = threading.Lock()


# ============================================================
# 配置管理
# ============================================================
def load_env():
    env_data = {}
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    key, _, value = line.partition("=")
                    env_data[key.strip()] = value.strip()
    return env_data


def save_env(env_data):
    with open(ENV_FILE, "w", encoding="utf-8") as f:
        f.write("# AI 模型配置\n")
        f.write(f"AI_API_KEY={env_data.get('AI_API_KEY', '')}\n")
        f.write(f"AI_BASE_URL={env_data.get('AI_BASE_URL', '')}\n")
        f.write(f"AI_MODEL={env_data.get('AI_MODEL', '')}\n")
        f.write(f"AI_MAX_TOKENS={env_data.get('AI_MAX_TOKENS', '2000')}\n")
        f.write(f"AI_TEMPERATURE={env_data.get('AI_TEMPERATURE', '0.9')}\n")
        f.write("\n# 微博自动发布（可选）\n")
        f.write(f"WEIBO_COOKIE={env_data.get('WEIBO_COOKIE', '')}\n")
        f.write(f"WEIBO_ENABLED={env_data.get('WEIBO_ENABLED', 'false')}\n")
        f.write(f"AUTO_CLIPBOARD={env_data.get('AUTO_CLIPBOARD', 'true')}\n")


def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_config(config):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def load_platforms():
    if os.path.exists(PLATFORMS_FILE):
        with open(PLATFORMS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "builtin": [
            {"key": "weibo", "name": "微博热搜", "enabled": True},
            {"key": "baidu", "name": "百度热搜", "enabled": True},
            {"key": "douyin", "name": "抖音热点", "enabled": True},
            {"key": "bilibili", "name": "Bilibili热门", "enabled": True},
            {"key": "xiaohongshu", "name": "小红书热点", "enabled": True},
        ],
        "custom": []
    }


def save_platforms(platforms):
    with open(PLATFORMS_FILE, "w", encoding="utf-8") as f:
        json.dump(platforms, f, ensure_ascii=False, indent=2)


# ============================================================
# HTTP 请求处理
# ============================================================
class RequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/" or path == "/index.html":
            self.serve_file(os.path.join(TEMPLATES_DIR, "index.html"), "text/html")
        elif path == "/api/config":
            self.api_get_config()
        elif path == "/api/progress":
            self.api_get_progress()
        else:
            super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode('utf-8') if content_length > 0 else "{}"

        try:
            data = json.loads(body) if body else {}
        except:
            data = {}

        if path == "/api/config/ai":
            self.api_save_ai_config(data)
        elif path == "/api/config/platforms":
            self.api_save_platforms(data)
        elif path == "/api/config/generation":
            self.api_save_generation(data)
        elif path == "/api/run":
            self.api_run_pipeline()
        else:
            self.send_error(404)

    def serve_file(self, filepath, content_type):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.end_headers()
            self.wfile.write(content.encode("utf-8"))
        except Exception as e:
            self.send_error(500, str(e))

    def send_json(self, data):
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def api_get_config(self):
        env_data = load_env()
        config = load_config()
        platforms = load_platforms()

        styles = []
        prompts_dir = os.path.join(BASE_DIR, "prompts")
        if os.path.exists(prompts_dir):
            for f in os.listdir(prompts_dir):
                if f.endswith(".txt") and f not in ["system.txt", "draft.txt"]:
                    style_name = f.replace(".txt", "")
                    styles.append({
                        "key": style_name,
                        "name": {
                            "weibo": "微博短帖",
                            "xiaohongshu": "小红书笔记",
                            "wechat": "微信公众号",
                            "general": "通用点评"
                        }.get(style_name, style_name)
                    })

        self.send_json({"env": env_data, "config": config, "platforms": platforms, "styles": styles})

    def api_get_progress(self):
        with progress_lock:
            self.send_json(progress_state)

    def api_save_ai_config(self, data):
        env_data = load_env()
        env_data.update({
            "AI_API_KEY": data.get("api_key", ""),
            "AI_BASE_URL": data.get("base_url", ""),
            "AI_MODEL": data.get("model", ""),
            "AI_MAX_TOKENS": str(data.get("max_tokens", 2000)),
            "AI_TEMPERATURE": str(data.get("temperature", 0.9))
        })
        save_env(env_data)
        self.send_json({"success": True, "message": "AI 配置已保存"})

    def api_save_platforms(self, data):
        save_platforms(data)
        self.send_json({"success": True, "message": "平台配置已保存"})

    def api_save_generation(self, data):
        config = load_config()
        config["generation"] = {
            "platforms": data.get("platforms", ["weibo", "xiaohongshu", "wechat", "general"]),
            "style": data.get("style", "entertainment_gossip")
        }
        save_config(config)
        self.send_json({"success": True, "message": "生成配置已保存"})

    def api_run_pipeline(self):
        global progress_state

        with progress_lock:
            if progress_state["status"] == "running":
                self.send_json({"success": False, "message": "已有任务在运行中"})
                return

            progress_state = {
                "current_step": "初始化",
                "progress": 0,
                "status": "running",
                "message": "开始执行...",
                "logs": []
            }

        def run_task():
            try:
                update_progress("抓取热点数据", 10, "正在抓取5平台热点...")
                result = subprocess.run(
                    [sys.executable, os.path.join(BASE_DIR, "hot_topics_pipeline.py")],
                    cwd=BASE_DIR,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace"
                )

                update_progress("抓取完成", 50, f"抓取完成")
                add_log(result.stdout[-500:] if result.stdout else "无输出")

                if result.returncode != 0:
                    update_progress("执行失败", 50, f"错误: {result.stderr}", "error")
                    return

                update_progress("AI 生成文案", 60, "AI 正在选题拟稿...")
                time.sleep(2)

                update_progress("生成完成", 100, "✅ 全部完成！文案已保存", "completed")

            except Exception as e:
                update_progress("执行出错", progress_state["progress"], str(e), "error")

        thread = threading.Thread(target=run_task)
        thread.daemon = True
        thread.start()

        self.send_json({"success": True, "message": "任务已启动"})

    def log_message(self, format, *args):
        pass  # 禁止默认日志输出


def update_progress(step, progress, message, status="running"):
    global progress_state
    with progress_lock:
        progress_state["current_step"] = step
        progress_state["progress"] = progress
        progress_state["message"] = message
        progress_state["status"] = status


def add_log(log_text):
    global progress_state
    with progress_lock:
        progress_state["logs"].append({
            "time": datetime.now().strftime("%H:%M:%S"),
            "text": log_text
        })


if __name__ == "__main__":
    port = int(os.environ.get("WEB_PORT", 5000))
    print("\n" + "="*60)
    print("  🚀 热点工具 Web 界面启动中...")
    print(f"  📱 请在浏览器打开: http://localhost:{port}")
    print("="*60 + "\n")

    server = HTTPServer(("0.0.0.0", port), RequestHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务器已停止")
        server.server_close()
