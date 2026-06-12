#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
热点抓取 + 文案生成 一体化脚本
抓取5平台热点 → AI选题拟稿 → 生成4种文案 → 保存文件
"""

import requests
import json
import os
import re
import time
import sys
import io
import glob
import argparse
import traceback
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional

# 修复 Windows 控制台编码
if sys.stdout.encoding != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
if sys.stderr.encoding != "utf-8":
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# 加载 .env
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:
    pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HOT_DIR = os.path.join(BASE_DIR, "热点")
CONTENT_DIR = os.path.join(BASE_DIR, "生成内容")

# ============================================================
# 配置管理
# ============================================================
class Config:
    def __init__(self):
        self._json = {}
        config_path = os.path.join(BASE_DIR, "config.json")
        if os.path.exists(config_path):
            with open(config_path, "r", encoding="utf-8") as f:
                self._json = json.load(f)
        if not os.environ.get("AI_API_KEY"):
            env_path = os.path.join(BASE_DIR, ".env")
            if os.path.exists(env_path):
                self._load_env(env_path)

    def _load_env(self, path: str):
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    key, _, value = line.partition("=")
                    key = key.strip()
                    value = value.strip()
                    if value and not os.environ.get(key):
                        os.environ[key] = value

    def env(self, key: str, default: str = "") -> str:
        return os.environ.get(key, default)

    def json_get(self, path: str, default=None):
        keys = path.split(".")
        obj = self._json
        for k in keys:
            if isinstance(obj, dict) and k in obj:
                obj = obj[k]
            else:
                return default
        return obj


# ============================================================
# 热点抓取部分
# ============================================================
REQUEST_TIMEOUT = 15
MAX_RETRIES = 2
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json, text/html, */*", "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}


def get_session():
    s = requests.Session()
    s.headers.update(HEADERS)
    return s


def safe_request(session, url, **kwargs):
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = session.get(url, timeout=REQUEST_TIMEOUT, **kwargs)
            resp.raise_for_status()
            return resp
        except:
            if attempt == MAX_RETRIES:
                return None
            time.sleep(1)
    return None


def strip_html(html):
    text = re.sub(r'<[^>]+>', '', html)
    return text.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>').strip()


def truncate(text, max_len=200):
    if not text:
        return ""
    text = text.replace('\n', ' ').replace('\r', '').strip()
    return text[:max_len] + "..." if len(text) > max_len else text


class WeiboScraper:
    name = "微博热搜"
    key = "weibo"

    def scrape(self):
        session = get_session()
        safe_request(session, "https://weibo.com/")
        session.headers.update({"Referer": "https://weibo.com/", "X-Requested-With": "XMLHttpRequest"})
        resp = safe_request(session, "https://weibo.com/ajax/side/hotSearch")
        if not resp:
            return self._scrape_mobile()
        try:
            data = resp.json()
            items = []
            for i, item in enumerate(data.get("data", {}).get("realtime", [])[:50]):
                word = item.get("word", "")
                if not word:
                    continue
                items.append({"rank": i + 1, "title": word, "hot_value": item.get("num", 0),
                             "label": item.get("label_name", ""), "url": f"https://s.weibo.com/weibo?q=%23{word}%23", "summary": ""})
            return {"success": True, "items": items, "count": len(items)} if items else self._scrape_mobile()
        except:
            return self._scrape_mobile()

    def _scrape_mobile(self):
        session = get_session()
        session.headers.update({"Accept": "application/json, text/plain, */*", "Referer": "https://m.weibo.cn/"})
        resp = safe_request(session, "https://m.weibo.cn/api/container/getIndex?containerid=106003type%3D25%26t%3D3%26disable_hot%3D1%26filter_type%3Drealtimehot")
        if not resp:
            return {"success": False, "error": "所有接口均失败"}
        try:
            data = resp.json()
            items = []
            for card in data.get("data", {}).get("cards", []):
                for item in card.get("card_group", []):
                    desc = item.get("desc", "")
                    if desc:
                        items.append({"rank": len(items) + 1, "title": desc, "hot_value": item.get("desc_extr", ""),
                                     "url": item.get("scheme", "") or f"https://s.weibo.com/weibo?q=%23{desc}%23", "summary": ""})
            return {"success": True, "items": items[:50], "count": min(len(items), 50)} if items else {"success": False, "error": "解析失败"}
        except:
            return {"success": False, "error": "解析失败"}


class BaiduScraper:
    name = "百度热搜"
    key = "baidu"

    def scrape(self):
        session = get_session()
        session.headers.update({"Referer": "https://top.baidu.com/board?tab=realtime"})
        for platform in ["pc", "wise"]:
            resp = safe_request(session, f"https://top.baidu.com/api/board?platform={platform}&tab=realtime")
            if not resp:
                continue
            try:
                items = []
                self._extract_items(resp.json(), items)
                if items:
                    return {"success": True, "items": items[:50], "count": min(len(items), 50)}
            except:
                continue
        return {"success": False, "error": "请求失败"}

    def _extract_items(self, obj, items, depth=0):
        if depth > 6 or len(items) >= 50:
            return
        if isinstance(obj, dict):
            word = obj.get("word", "") or obj.get("query", "")
            if word and len(word) > 1:
                items.append({"rank": len(items) + 1, "title": word, "hot_value": obj.get("hotScore", ""),
                             "summary": truncate(obj.get("desc", ""), 200), "url": obj.get("url", "") or obj.get("rawUrl", "") or obj.get("appUrl", "")})
            for v in obj.values():
                self._extract_items(v, items, depth + 1)
        elif isinstance(obj, list):
            for v in obj:
                self._extract_items(v, items, depth + 1)


class DouyinScraper:
    name = "抖音热点"
    key = "douyin"

    def scrape(self):
        session = get_session()
        session.headers.update({"Referer": "https://www.douyin.com/"})
        resp = safe_request(session, "https://www.douyin.com/aweme/v1/web/hot/search/list/?device_platform=webapp&aid=6383")
        if not resp:
            return {"success": False, "error": "请求失败"}
        try:
            items = []
            for i, item in enumerate(resp.json().get("data", {}).get("word_list", [])[:50]):
                word = item.get("word", "")
                items.append({"rank": i + 1, "title": word, "hot_value": item.get("hot_value", 0),
                             "event_time": item.get("event_time", ""), "url": f"https://www.douyin.com/search/{requests.utils.quote(word)}", "summary": ""})
            return {"success": True, "items": items, "count": len(items)}
        except Exception as e:
            return {"success": False, "error": f"解析失败: {e}"}


class BilibiliScraper:
    name = "Bilibili热门"
    key = "bilibili"

    def scrape(self):
        session = get_session()
        session.headers.update({"Referer": "https://www.bilibili.com/v/popular/all"})
        resp = safe_request(session, "https://api.bilibili.com/x/web-interface/popular?ps=50&pn=1")
        if not resp:
            return {"success": False, "error": "请求失败"}
        try:
            items = []
            for i, item in enumerate(resp.json().get("data", {}).get("list", [])[:50]):
                stat = item.get("stat", {})
                bvid = item.get("bvid", "")
                desc = item.get("desc", "")
                summary = truncate(desc, 200) if desc else (item.get("rcmd_reason", {}).get("content", "") if isinstance(item.get("rcmd_reason"), dict) else "")
                items.append({"rank": i + 1, "title": item.get("title", ""), "author": item.get("owner", {}).get("name", ""),
                             "play": stat.get("view", 0), "danmaku": stat.get("danmaku", 0), "like": stat.get("like", 0),
                             "url": f"https://www.bilibili.com/video/{bvid}", "summary": summary})
            return {"success": True, "items": items, "count": len(items)}
        except Exception as e:
            return {"success": False, "error": f"解析失败: {e}"}


class XiaohongshuScraper:
    name = "小红书热点"
    key = "xiaohongshu"

    def scrape(self):
        session = get_session()
        session.headers.update({"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"})
        safe_request(session, "https://www.xiaohongshu.com/")
        resp = safe_request(session, "https://www.xiaohongshu.com/explore")
        if not resp:
            return {"success": False, "error": "请求失败"}
        try:
            match = re.search(r'window\.__INITIAL_STATE__\s*=\s*({.*?})\s*</script>', resp.text, re.DOTALL)
            if not match:
                return {"success": False, "error": "页面解析失败"}
            data = json.loads(match.group(1).replace("undefined", "null"))
            feeds = data.get("feed", {}).get("feeds", []) or data.get("explore", {}).get("feeds", [])
            items = []
            for i, feed in enumerate(feeds[:30]):
                note = feed.get("noteCard", {}) or feed
                title = note.get("displayTitle", "") or note.get("title", "")
                if not title:
                    continue
                interact = note.get("interactInfo", {})
                items.append({"rank": i + 1, "title": title, "hot_value": interact.get("likedCount", "") if isinstance(interact, dict) else "",
                             "url": f"https://www.xiaohongshu.com/explore/{feed.get('id', '')}", "summary": truncate(note.get("desc", ""), 200), "note": "来自探索页推荐"})
            return {"success": True, "items": items, "count": len(items)} if items else {"success": False, "error": "未找到数据"}
        except Exception as e:
            return {"success": False, "error": f"解析失败: {e}"}


SCRAPERS = [
    ("weibo", WeiboScraper, "微博热搜"),
    ("baidu", BaiduScraper, "百度热搜"),
    ("douyin", DouyinScraper, "抖音热点"),
    ("bilibili", BilibiliScraper, "Bilibili热门"),
    ("xiaohongshu", XiaohongshuScraper, "小红书热点"),
]


def scrape_hot_topics():
    """抓取热点并保存JSON"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    os.makedirs(HOT_DIR, exist_ok=True)
    all_results = {}

    for key, scraper_cls, name in SCRAPERS:
        print(f"▶ {name} ...", end=" ", flush=True)
        try:
            result = scraper_cls().scrape()
            all_results[key] = {"platform": name, "success": result.get("success", False), "count": result.get("count", 0),
                               "data": result.get("items", []), "error": result.get("error"), "scrape_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
            print(f"✅ {result.get('count', 0)} 条" if result.get("success") else f"❌ {result.get('error', '未知错误')}")
        except Exception as e:
            print(f"❌ 异常: {e}")
            all_results[key] = {"platform": name, "success": False, "error": str(e), "data": []}
        time.sleep(0.5)

    filepath = os.path.join(HOT_DIR, f"热点_{timestamp}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump({"scrape_time": timestamp, "scrape_timestamp": int(time.time()), "platforms": all_results}, f, ensure_ascii=False, indent=2)

    success_count = sum(1 for v in all_results.values() if v.get("success"))
    total_items = sum(v.get("count", 0) for v in all_results.values())
    print(f"\n✅ 热点已保存: {filepath}")
    print(f"   成功: {success_count}/{len(SCRAPERS)} 个平台，共 {total_items} 条\n")

    return filepath, all_results


# ============================================================
# 文案生成部分
# ============================================================
@dataclass
class Topic:
    title: str
    platforms: list = field(default_factory=list)
    hot_value: float = 0
    summaries: list = field(default_factory=list)
    urls: dict = field(default_factory=dict)
    score: float = 0


class TopicSelector:
    def __init__(self, config):
        self.total = config.json_get("topic_selection.total_topics", 10)
        self.threshold = config.json_get("topic_selection.dedup_threshold", 0.6)
        self.exclude = config.json_get("topic_selection.exclude_keywords", [])

    def select(self, hot_data):
        all_topics = []
        platforms = hot_data.get("platforms", {})
        for pkey, pdata in platforms.items():
            if not pdata.get("success"):
                continue
            for item in pdata.get("data", []):
                title = item.get("title", "")
                if not title or len(title) < 2 or any(kw in title for kw in self.exclude):
                    continue
                all_topics.append({"title": title, "platform": pkey, "hot_value": self._parse_hot(item.get("hot_value", 0)),
                                  "summary": item.get("summary", ""), "url": item.get("url", ""), "rank": item.get("rank", 99)})

        merged = {}
        for t in all_topics:
            found = False
            for key in merged:
                if self._similarity(t["title"], key) >= self.threshold:
                    entry = merged[key]
                    if t["platform"] not in entry["platforms"]:
                        entry["platforms"].append(t["platform"])
                    entry["hot_value"] = max(entry["hot_value"], t["hot_value"])
                    if t["summary"] and t["summary"] not in entry["summaries"]:
                        entry["summaries"].append(t["summary"])
                    entry["urls"][t["platform"]] = t["url"]
                    entry["best_rank"] = min(entry.get("best_rank", 99), t["rank"])
                    found = True
                    break
            if not found:
                merged[t["title"]] = {"title": t["title"], "platforms": [t["platform"]], "hot_value": t["hot_value"],
                                     "summaries": [t["summary"]] if t["summary"] else [], "urls": {t["platform"]: t["url"]}, "best_rank": t["rank"]}

        max_hot = max((v["hot_value"] for v in merged.values()), default=1) or 1
        scored = []
        for entry in merged.values():
            norm_hot = entry["hot_value"] / max_hot
            cross_bonus = len(entry["platforms"]) / len(platforms) if platforms else 0
            rank_score = max(0, 1 - (entry.get("best_rank", 50) / 60))
            summary_bonus = 0.15 if entry["summaries"] else 0
            entry["score"] = norm_hot * 0.4 + cross_bonus * 0.3 + rank_score * 0.15 + summary_bonus + 0.1
            scored.append(entry)

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:self.total]

    def _parse_hot(self, val):
        if isinstance(val, (int, float)):
            return float(val)
        val = str(val).strip().replace(",", "")
        if "万" in val:
            try:
                return float(val.replace("万", "")) * 10000
            except:
                return 0
        try:
            return float(val)
        except:
            return 0

    def _similarity(self, a, b):
        if a == b:
            return 1.0
        ngrams_a = set(a[i:i+2] for i in range(len(a)-1))
        ngrams_b = set(b[i:i+2] for i in range(len(b)-1))
        if not ngrams_a or not ngrams_b:
            return 0.0
        return len(ngrams_a & ngrams_b) / len(ngrams_a | ngrams_b)


class AIGenerator:
    def __init__(self, config):
        self.api_key = config.env("AI_API_KEY")
        self.base_url = config.env("AI_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
        self.model = config.env("AI_MODEL", "deepseek-chat")
        self.max_tokens = int(config.env("AI_MAX_TOKENS", "2000"))
        self.temperature = float(config.env("AI_TEMPERATURE", "0.9"))

    def generate(self, prompt, system_prompt=""):
        if not self.api_key or self.api_key == "你的API密钥填在这里":
            raise RuntimeError("请先在 .env 文件中配置 AI_API_KEY！")
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        url = f"{self.base_url}/chat/completions"
        for attempt in range(3):
            try:
                resp = requests.post(url, headers=headers, json={"model": self.model, "messages": messages,
                                   "max_tokens": self.max_tokens, "temperature": self.temperature}, timeout=120)
                if resp.status_code == 429:
                    wait = min(2 ** attempt * 5, 30)
                    print(f"    ⏳ API限流，等待{wait}秒...")
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"]
            except requests.exceptions.Timeout:
                if attempt == 2:
                    raise RuntimeError("AI API 请求超时")
                time.sleep(2)
            except requests.exceptions.HTTPError as e:
                raise RuntimeError(f"AI API 错误: {e}\n  响应: {resp.text[:200]}")
        raise RuntimeError("AI API 多次重试后仍失败")


@dataclass
class FormattedContent:
    platform: str
    text: str
    title: str = ""
    body: str = ""
    tags: str = ""

    def full_text(self):
        parts = []
        if self.title:
            parts.append(self.title)
            parts.append("")
        parts.append(self.body or self.text)
        if self.tags:
            parts.append("")
            parts.append(self.tags)
        return "\n".join(parts)


class ContentFormatter:
    PLATFORM_NAMES = {"weibo": "微博", "xiaohongshu": "小红书", "wechat": "微信公众号", "general": "通用"}

    def format(self, platform, raw):
        text = self._strip_ai_preamble(raw)
        handler = {"weibo": self._fmt_weibo, "xiaohongshu": self._fmt_xiaohongshu,
                  "wechat": self._fmt_wechat, "general": self._fmt_general}.get(platform, self._fmt_general)
        return handler(text)

    def _fmt_weibo(self, text):
        text = re.sub(r'#([^#\s]{2,20})(?=\s|$)', r'#\1#', text)
        return FormattedContent(platform="weibo", text=text[:500] if len(text) > 500 else text, body=text)

    def _fmt_xiaohongshu(self, text):
        title, body, tags = "", text, ""
        lines = text.split("\n")
        body_lines, in_body = [], False
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("标题") and ("：" in stripped or ":" in stripped):
                title = stripped.split("：", 1)[-1].split(":", 1)[-1].strip().lstrip("📌✨🔥💡🎯").strip()
            elif stripped.startswith("正文") and ("：" in stripped or ":" in stripped):
                in_body = True
            elif stripped.startswith("标签") and ("：" in stripped or ":" in stripped):
                tags = stripped.split("：", 1)[-1].split(":", 1)[-1].strip()
                in_body = False
            elif in_body:
                body_lines.append(line)
        if body_lines:
            body = "\n".join(body_lines).strip()
        return FormattedContent(platform="xiaohongshu", text=text, title=title, body=body, tags=tags)

    def _fmt_wechat(self, text):
        title, body = "", text
        m = re.search(r'【标题】(.+?)(?:\n|$)', text)
        if m:
            title = m.group(1).strip()
            body = text.replace(m.group(0), "", 1).strip()
        m2 = re.search(r'【正文】\s*', body)
        if m2:
            body = body[m2.end():].strip()
        return FormattedContent(platform="wechat", text=text, title=title, body=body)

    def _fmt_general(self, text):
        return FormattedContent(platform="general", text=text, body=text)

    def _strip_ai_preamble(self, text):
        garbage = ["好的，", "好的！", "好的，这", "当然可以", "以下是", "没问题", "这是", "好的下面是", "让我来"]
        lines = text.split("\n")
        start = 0
        for i, line in enumerate(lines):
            stripped = line.strip()
            if not stripped:
                continue
            if any(stripped.startswith(g) for g in garbage) and len(stripped) < 30:
                start = i + 1
            else:
                break
        return "\n".join(lines[start:]).strip() if start else text.strip()


def load_prompt(filename):
    path = os.path.join(BASE_DIR, "prompts", filename)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def format_topics_for_prompt(topics):
    platform_names = {"weibo": "微博", "baidu": "百度", "douyin": "抖音", "bilibili": "B站", "xiaohongshu": "小红书"}
    lines = []
    for i, t in enumerate(topics, 1):
        platforms = "、".join(platform_names.get(p, p) for p in t["platforms"])
        hot = f"🔥{t['hot_value']:,.0f}" if t['hot_value'] > 0 else ""
        line = f"{i}. [{t['title']}] ({hot}  平台: {platforms})"
        if t["summaries"]:
            line += f"\n   背景: {t['summaries'][0][:150]}"
        lines.append(line)
    return "\n".join(lines)


def generate_content(hot_path, config):
    """基于热点JSON生成文案"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    print("📖 读取热点数据...")
    with open(hot_path, "r", encoding="utf-8") as f:
        hot_data = json.load(f)

    print("🎯 选择热门话题...")
    topics = TopicSelector(config).select(hot_data)
    print(f"  已选择 {len(topics)} 个话题:")
    for t in topics[:5]:
        platforms = "、".join(t["platforms"])
        hot_str = f" 🔥{t['hot_value']:,.0f}" if t["hot_value"] > 0 else ""
        print(f"    {t['title']}{hot_str}  [{platforms}]")
    if len(topics) > 5:
        print(f"    ... 还有 {len(topics) - 5} 个话题")

    if not topics:
        print("  ⚠️ 没有可用话题")
        return None

    print("\n✍️  AI 生成内容（两步法）...")
    generator = AIGenerator(config)
    formatter = ContentFormatter()
    system_prompt = load_prompt("system.txt")
    topics_text = format_topics_for_prompt(topics)

    # Step 1: 选题拟稿
    print("  📝 第一步：AI 选题拟稿...", end=" ", flush=True)
    try:
        draft = generator.generate(load_prompt("draft.txt").format(topics_text=topics_text), system_prompt)
        print(f"✅ ({len(draft)} 字)")
        draft_dir = os.path.join(CONTENT_DIR, timestamp[:8])
        os.makedirs(draft_dir, exist_ok=True)
        with open(os.path.join(draft_dir, f"{timestamp[9:]}_选题大纲.txt"), "w", encoding="utf-8") as f:
            f.write(draft)
    except Exception as e:
        print(f"❌ {e}")
        return None
    time.sleep(0.5)

    # Step 2: 生成各平台文案
    platforms = config.json_get("generation.platforms", ["weibo", "xiaohongshu", "wechat", "general"])
    prompt_files = {"weibo": "weibo.txt", "xiaohongshu": "xiaohongshu.txt", "wechat": "wechat.txt", "general": "general.txt"}
    results = {}

    for platform in platforms:
        pf = prompt_files.get(platform, "general.txt")
        print(f"  ✏️  生成 {formatter.PLATFORM_NAMES.get(platform, platform)} ...", end=" ", flush=True)
        try:
            prompt = load_prompt(pf).format(draft=draft)
            raw = generator.generate(prompt, system_prompt)
            content = formatter.format(platform, raw)
            results[platform] = content
            print(f"✅ ({len(content.full_text())} 字)")
        except Exception as e:
            print(f"❌ {e}")
        time.sleep(0.5)

    if not results:
        print("\n  ⚠️ AI 生成全部失败")
        return None

    # 保存文件
    print("\n💾 保存内容...")
    for platform, content in results.items():
        date_str = timestamp[:8]
        time_str = timestamp[9:]
        names = {"weibo": "微博", "xiaohongshu": "小红书", "wechat": "微信公众号", "general": "通用"}
        out_dir = os.path.join(CONTENT_DIR, date_str)
        os.makedirs(out_dir, exist_ok=True)
        filepath = os.path.join(out_dir, f"{time_str}_{names.get(platform, platform)}.txt")
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content.full_text())
        print(f"  📄 [{names.get(platform, platform)}] {filepath}")

    print(f"\n✅ 完成！生成 {len(results)} 篇内容")
    print(f"📁 文件位置: {os.path.join(CONTENT_DIR, timestamp[:8])}\\")
    return results


# ============================================================
# 主流程
# ============================================================
def main():
    parser = argparse.ArgumentParser(description="热点抓取 + 文案生成一体化脚本")
    parser.add_argument("--skip-scrape", action="store_true", help="跳过抓取，直接用最新热点生成文案")
    parser.add_argument("--input", "-i", help="指定热点JSON文件")
    parser.add_argument("--platforms", "-p", help="目标平台（逗号分隔）")
    args = parser.parse_args()

    config = Config()

    print(f"\n{'='*60}")
    print(f"   🚀 热点抓取 + 文案生成 一体化工作流")
    print(f"   ⏰ {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*60}\n")

    # Step 1: 抓取热点
    if args.skip_scrape:
        if args.input:
            hot_path = args.input
        else:
            pattern = os.path.join(HOT_DIR, "热点_*.json")
            files = glob.glob(pattern)
            if not files:
                print("❌ 未找到热点数据文件！请先运行抓取")
                return
            files.sort(key=os.path.getmtime, reverse=True)
            hot_path = files[0]
        print(f"📡 跳过抓取，使用已有热点: {os.path.basename(hot_path)}\n")
    else:
        print("📡 Step 1/2: 抓取热点数据...\n")
        hot_path, _ = scrape_hot_topics()
        print()

    # Step 2: 生成文案
    print("🎨 Step 2/2: 生成文案...\n")
    generate_content(hot_path, config)


if __name__ == "__main__":
    main()
