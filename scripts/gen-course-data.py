#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把「李一舟 / 2026」目录里的课程录音稿 PDF、课件与资料，结构化成 data/course.json。

组织规则（重要）：每一个「带日期的子目录」= 一次课。目录里通常有一份录音总结
（主讲内容）+ 若干配套资料（课件 / 手册 / 案例 / docx）。总结作为该课正文，其余文件
挂到该课的 materials。例如 1212/ 里「12-12 课程总结」是正文，「GEO 15页课件」是资料。

用法：
    python scripts/gen-course-data.py [源目录] [输出json]

默认源目录：C:\\Users\\64549\\Desktop\\李一舟\\2026
默认输出：  <项目根>/data/course.json

之后拿到更早的 100+ 节课，只需按同样结构（每个日期一个子目录）放进目录，
重跑本脚本即可增量重建。人工精修字段写在 data/course-overrides.json
（按 relPath 或 lesson.id 作 key，脚本会 merge）。
"""
import os
import re
import sys
import json
import glob
import datetime

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None
try:
    import docx
except ImportError:
    docx = None
try:
    from PIL import Image
except ImportError:
    Image = None

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_SRC = r"C:\Users\64549\Desktop\李一舟\2026"
DEFAULT_OUT = os.path.join(ROOT, "data", "course.json")
OVERRIDES = os.path.join(ROOT, "data", "course-overrides.json")

# ---------------------------------------------------------------- 主题分类规则
THEMES = [
    {"id": "frontier", "name": "前沿技术", "desc": "大模型、智能体、算力芯片与技术边界的最新进展",
     "kw": ["大模型", "gpt", "opus", "glm", "deepseek", "kimi", "agent", "智能体", "算力", "芯片",
            "gpu", "模型", "grok", "gemini", "codex", "coding", "递归", "agi", "gpt-6", "5.2"]},
    {"id": "outlook", "name": "趋势展望", "desc": "资本格局、产业走向与对未来 3—10 年的判断",
     "kw": ["资本", "泡沫", "ipo", "投资", "大变局", "格局", "大势", "宏观", "未来", "判断", "市值",
            "上市", "anthropic", "openai", "spacex", "斩杀线", "垄断", "周期"]},
    {"id": "practice", "name": "实操落地", "desc": "工具上手、工作流搭建与可直接照做的操作步骤",
     "kw": ["实操", "工作流", "上手", "搭建", "安装", "剪辑", "提词器", "录", "配置", "skill", "技能包",
           "workbuddy", "codebuddy", "codex", "缓存", "优化", "手册", "自动化", "agent", "提示词"]},
    {"id": "business", "name": "商业变现", "desc": "一人公司、获客成交与真实业务里的 AI 化改造",
     "kw": ["一人公司", "创业", "变现", "获客", "商业", "客户", "fde", "财税", "实体", "门店", "代理",
            "运营", "赚钱", "现金流", "外贸", "品牌"]},
    {"id": "content", "name": "内容创作", "desc": "选题、文案、短视频与个人 IP 的工业化生产",
     "kw": ["文案", "视频", "爆款", "短视频", "选题", "贴图号", "自媒体", "内容", "口播", "公众号",
           "创作者", "视频号", "抖音", "小红书", "写作", "标题"]},
    {"id": "knowledge", "name": "知识库与沉淀", "desc": "个人知识库、记忆系统与经验的可复用沉淀",
     "kw": ["知识库", "知识宫殿", "记忆", "沉淀", "second brain", "笔记", "归档", "复盘"]},
]

TYPE_RULES = [
    ("答疑", "答疑专题"),
    ("创业分享", "创业分享"),
    ("双周观察", "双周观察"),
    ("直播课", "直播课"),
    ("手册", "实战手册"),
    ("课件", "课程课件"),
    ("案例", "实战案例"),
    ("商业计划书", "实战案例"),
    ("vi", "实战案例"),
    ("清单", "工具清单"),
    ("总结", "课程总结"),
    ("课程", "课程总结"),
    ("note", "课程笔记"),
]

TOP_LEVEL_RE = re.compile(r"^\s*[一二三四五六七八九十]、\s*(核心速览|核心内容|主体内容|学员复习与行动|常见问题|模块|附录)")
# 判断一个文件是否像「主讲录音总结」（相对配套资料优先作正文）
TRANSCRIPT_HINT = ["总结", "summary", "周课", "每周课程", "答疑", "创业分享", "双周观察", "直播课", "note", "课程分享"]


def clean_lines(text):
    return [raw.replace("\u3000", " ").rstrip() for raw in (text or "").splitlines()]


def grab_meta(text):
    """PDF 常在字段名/值中间硬折行（如「参与」「者：一舟」分两行），
    先把头部若干行拼回一整串，再按字段切分。"""
    meta = {"duration": "", "participants": "", "kind": ""}
    lines = [l.strip() for l in text.splitlines()]
    # 头部：从第一行到「一、核心速览」之前，拼成连续串（中文折行无需空格）
    head_lines = []
    for ln in lines:
        if re.match(r"^[一二三四五六七八九十]、", ln) or ln.startswith("核心速览"):
            break
        if ln:
            head_lines.append(ln)
        if len("".join(head_lines)) > 400:
            break
    head = "".join(head_lines)
    # 字段值截止到竖线或下一个已知字段名
    stop = r"[｜|]|\s*(?:参与者|时长|类型|场景|主讲|日期)[：:]|(?:一、|核心速览)"
    patterns = [
        ("时长", "duration"),
        ("参与者", "participants"),
        ("类型", "kind"),
        ("场景", "kind"),
    ]
    for key, field in patterns:
        if field == "kind" and meta["kind"]:
            continue
        m = re.search(rf"{key}[：:]\s*(.+?)(?={stop}|$)", head)
        if m:
            val = m.group(1).strip(" ｜|、")
            if field == "kind" and not meta["kind"]:
                meta["kind"] = val[:60]
            elif field != "kind":
                meta[field] = val[:90]
    return meta


def infer_title(filename, text_lines):
    """用文件名做干净标题（去掉日期前缀、-总结/-Summary 等后缀）。"""
    name = os.path.splitext(filename)[0]
    title = name
    title = re.sub(r"^20\d{2}[-_]\d{2}[-_]\d{2}[_\s]*", "", title)
    title = re.sub(r"^\d{2}-\d{2}[_\s]+", "", title)
    title = re.sub(r"_\d{6,}$", "", title)
    title = re.sub(r"[-_](总结|Summary|note|学员脱敏版|学员版)\b", "", title, flags=re.I)
    title = re.sub(r"[_\-]+", " ", title)
    title = re.sub(r"\s+", " ", title).strip(" ：:-—")
    return title, name


def infer_type(filename, title):
    low = (filename + " " + title).lower()
    for kw, t in TYPE_RULES:
        if kw in low:
            return t
    return "课程总结"


def parse_sections(lines):
    regions = {"overview": [], "body": [], "actions": []}
    cur = None
    for ln in lines:
        m = TOP_LEVEL_RE.match(ln)
        if m:
            tag = m.group(1)
            if "核心速览" in tag:
                cur = "overview"
            elif "核心内容" in tag or "主体内容" in tag or tag in ("常见问题", "模块", "附录"):
                cur = "body"
            elif "学员复习" in tag or "行动" in tag:
                cur = "actions"
            continue
        if re.match(r"^\s*学员复习与行动", ln):
            cur = "actions"
            continue
        if cur:
            regions[cur].append(ln)
    if not regions["body"] and not regions["overview"]:
        regions["body"] = lines
    return regions


def to_items(lines, min_len=6):
    items, buf = [], ""
    for ln in lines:
        s = ln.strip()
        if not s:
            if buf:
                items.append(buf); buf = ""
            continue
        numbered = re.match(r"^(\d+[\.、．]|[（(]\d+[）)])\s*(.+)", s)
        if numbered:
            if buf:
                items.append(buf); buf = ""
            items.append(numbered.group(2).strip())
        else:
            buf = (buf + s) if buf else s
    if buf:
        items.append(buf)
    return [x for x in items if len(x) >= min_len]


def join_wrapped(lines):
    paras, buf = [], ""
    end_punct = "。！？!?）」』；;"
    for ln in lines:
        s = ln.strip()
        if not s:
            if buf:
                paras.append(buf); buf = ""
            continue
        numbered = re.match(r"^(\d{1,2}[\.、．]|[（(]\d+[）)]|主题[一二三四五六七八九十]|第[一二三四五六七八九十\d]+[讲部分步骤模块])", s)
        if numbered and buf:
            paras.append(buf); buf = ""
        buf = (buf + s) if buf else s
        if buf and buf[-1:] in end_punct and len(buf) >= 18:
            paras.append(buf); buf = ""
    if buf:
        paras.append(buf)
    return [p for p in paras if len(p) >= 4]


def to_sections(lines):
    paras = join_wrapped(lines)
    sections = []
    head_re = re.compile(r"^(\d{1,2}[\.、．]\s*|主题[一二三四五六七八九十]+[：:]?\s*|第[一二三四五六七八九十\d]+[讲部分步骤模块章节][：: ]\s*)")
    for p in paras:
        m = head_re.match(p)
        if m:
            heading = p[:m.end()].strip(" ：:、.．")
            rest = p[m.end():].strip()
            sections.append({"heading": heading, "text": rest})
        elif p.startswith("关键原话") or p.startswith("「"):
            if sections:
                sections[-1]["text"] += " " + p
            else:
                sections.append({"heading": "", "text": p})
        else:
            sections.append({"heading": "", "text": p})
    merged = []
    for s in sections:
        if not s["heading"] and merged:
            merged[-1]["text"] = (merged[-1]["text"] + " " + s["text"]).strip()
        else:
            merged.append(s)
    return [s for s in merged if s["heading"] or s["text"]]


def extract_quotes(text):
    quotes = re.findall(r"「([^」]{6,120})」", text)
    out = []
    for q in quotes:
        q = re.sub(r"\s+", "", q)
        if q not in out:
            out.append(q)
    return out[:18]


# ---- 结构化研习梳理：把正文提炼成「脉络 + 要点 + 工具 + 结论」----
TOOL_VOCAB = [
    "Claude Code", "Claude", "Codex", "CodeX", "GPT", "Gemini", "Opus", "Sonnet",
    "WorkBuddy", "WorkBody", "CodeBuddy", "DeepSeek", "Kimi", "GLM", "智谱",
    "MiniMax", "可灵", "Suno", "Grok Bot", "Nano Banana", "H", "Cursor", "Plaud",
    "混元", "豆包", "千问", "盘古", "Midjourney", "OpenAI", "Anthropic", "技能舟", "鹅圈子",
]
SENT_SPLIT = re.compile(r"(?<=[。！？!?])|\n")
STOP_LEAD = ("他", "她", "这", "那", "其", "一舟", "主讲", "学员", "同时", "另外", "而且", "但是", "所以", "然后")


def _tidy(s, maxlen=150):
    s = re.sub(r"\s+", "", s or "").strip(" ：:、，,。")
    return s[:maxlen]


def split_sentences(text):
    parts = [p.strip() for p in SENT_SPLIT.split(text or "") if p and p.strip()]
    return parts


def build_highlights(raw_lines):
    """核心速览：编号条目按编号拆；无编号的按句末标点拆（PDF 每条约 2 行）。"""
    lines = [l.strip() for l in (raw_lines or []) if l and l.strip()]
    if not lines:
        return []
    numbered = any(re.match(r"^\d{1,2}[\.、．]", l) for l in lines)
    if numbered:
        return to_items(lines, 8)
    text = "".join(lines)
    parts = split_sentences(text)
    out = []
    for p in parts:
        clean = _tidy(p, 130)
        if len(clean) >= 12 and clean not in out:
            out.append(clean)
    return out[:10]


HEAD_TAIL = "。！？，、；：,.!?;:）」』】"


def split_long(text, size=95):
    """录音稿常无句末标点，按中文标点切成可读短句，尽量不切断语义。"""
    if len(text) <= size:
        return [text]
    parts, cur = [], ""
    for seg in re.split(r"(?<=[，、；;。！？!?：:])", text):
        if not seg:
            continue
        if cur and len(cur) + len(seg) > size:
            parts.append(cur)
            cur = seg
        else:
            cur += seg
    if cur:
        parts.append(cur)
    return parts


def build_detail(sents, max_chars=1200, max_paras=5):
    """逐段精讲素材：把该板块的原文拼成若干短段，保留讲者的完整阐述。"""
    paras, buf, used = [], "", 0
    for s in sents:
        c = _tidy(s, 400)
        if not c or c in buf:
            continue
        for ch in split_long(c):
            ch = ch.strip(" ，,；;")
            if len(ch) < 4:
                continue
            if buf and len(buf) + len(ch) > 120:
                paras.append(buf)
                buf = ch
            else:
                buf = (buf + ch) if buf else ch
            used += len(ch)
            if len(paras) >= max_paras or used >= max_chars:
                break
        if len(paras) >= max_paras or used >= max_chars:
            break
    if buf and len(paras) < max_paras:
        paras.append(buf)
    return paras


def build_points(sents, limit=4):
    """板块内的可操作提示：含判断/步骤/警告意味的句子。"""
    out = []
    cue = ("关键", "核心", "本质", "必须", "不要", "应当", "建议", "第一", "第二",
           "原则", "先", "再", "记住", "注意", "别", "警惕", "意味着", "只有")
    for s in sents:
        c = _tidy(s, 130)
        if len(c) < 12 or c in out:
            continue
        if any(k in c for k in cue):
            out.append(c)
        if len(out) >= limit:
            break
    return out


def to_outline(raw_lines):
    """从正文原始行识别小标题（短行、无句末标点），聚成 {title,brief,detail,points}。"""
    lines = [l.strip() for l in (raw_lines or []) if l and l.strip()]
    items = []
    cur_title, cur_body = "", []

    def flush():
        if cur_title or cur_body:
            body = "".join(cur_body)
            sents = split_sentences(body)
            brief = _tidy("".join(sents[:2]), 160) if sents else _tidy(body, 160)
            items.append({
                "title": _tidy(cur_title, 40),
                "brief": brief,
                "detail": build_detail(sents),
                "points": build_points(sents),
            })

    for ln in lines:
        s = ln.strip()
        num = re.match(r"^\d{1,2}[\.、．]\s*(.+)$", s)
        cand = num.group(1).strip() if num else s
        is_head = False
        if num and len(cand) <= 26:
            is_head = True
        elif len(cand) <= 24 and not cand[-1:] in HEAD_TAIL and not cand.startswith(("「", "“", '"', "（", "(")):
            han = len(re.findall(r"[\u4e00-\u9fff]", cand))
            if han >= 2 or re.match(r"^(AI|Claude|GPT|Work)", cand, flags=re.I):
                is_head = True
        # 跳过标题行/元信息行（无「一、核心速览」标记的文档会把开头几行并进正文）
        if re.match(r"^(场景|日期|类型|参与者|时长|主讲|日期)[：:]", s) or re.match(r"^20\d{2}-\d{2}-\d{2}", s):
            continue
        if is_head:
            flush()
            cur_title, cur_body = cand, []
        else:
            cur_body.append(s)
    flush()
    out = []
    for x in items:
        t = x["title"]
        # 去掉残片标题：以分号/逗号结尾、或纯日期尾巴、或与上一条重复的短片段
        if t and t[-1:] in "；;，,":
            # 作为上一条的补充并入
            if out:
                out[-1]["brief"] = _tidy(out[-1]["brief"] + " " + t + " " + x["brief"], 200)
            continue
        if t in ("与工具链", "与实操", "流程", "上", "下") or len(t) <= 1:
            continue
        if not t and not x["brief"]:
            continue
        out.append(x)
    return out


def find_tools(text, limit=12):
    low = text or ""
    found, seen = [], set()
    for t in TOOL_VOCAB:
        key = t.lower()
        if key in seen:
            continue
        if re.search(r"(?<![A-Za-z0-9])" + re.escape(t) + r"(?![A-Za-z0-9])", low, flags=re.I):
            found.append(t)
            seen.add(key)
        if len(found) >= limit:
            break
    return found


def short_phrase(s, limit=90):
    """归纳卡用短句：在合适的标点处收住，避免整段原文挤进卡片。"""
    s = re.sub(r"\s+", "", s or "").strip()
    if len(s) <= limit:
        return s
    cut = s[:limit]
    pos = max(cut.rfind("；"), cut.rfind("。"), cut.rfind("，"), cut.rfind("、"))
    if pos >= int(limit * 0.6):
        cut = cut[:pos]
    return cut.rstrip(" ，,；;") + "…"


def action_steps(items, limit=4, size=100):
    """把课后行动拆成可照做的短步骤。"""
    out = []
    for a in items or []:
        for seg in re.split(r"(?<=[。；;])", str(a)):
            seg = short_phrase(seg, size)
            if len(seg) >= 10 and seg.rstrip("…") not in [x.rstrip("…") for x in out]:
                out.append(seg)
            if len(out) >= limit:
                break
        if len(out) >= limit:
            break
    return out


def build_digest(text, lines, highlights, sections, actions, quotes, tags, regions=None):
    """产出研习梳理：gist / keyPoints / outline / toolbox / conclusions。
    全部基于正文自动提炼，不改写观点，只做结构化。"""
    regions = regions or {}
    raw_body = regions.get("body", [])
    raw_overview = regions.get("overview", [])
    # 核心速览用原始行重拆，避免被合并成一整段
    if raw_overview:
        highlights = build_highlights(raw_overview) or highlights
    full = text or ""
    # PDF 硬换行会把句子切断，句子级提炼改用已合并好的连贯文本
    narrative = "\n".join(join_wrapped(lines)) if lines else full
    # 课程脉络：用正文里的小标题/编号标题做骨架，每段取前两句做提要
    outline = to_outline(raw_body) if raw_body else []
    if not outline:
        for sec in sections:
            heading = _tidy(sec.get("heading", ""), 40)
            body = sec.get("text", "") or ""
            sents = split_sentences(body)
            brief = _tidy("".join(sents[:2]), 160) if sents else ""
            if not heading and not brief:
                continue
            outline.append({
                "title": heading, "brief": brief,
                "detail": build_detail(sents), "points": build_points(sents),
            })
            if len(outline) >= 14:
                break

    # 工具箱：正文里出现的工具/模型/平台
    toolbox = find_tools(full, 14)

    # 关键结论：从正文里挑判断句（含 核心/关键/本质/不是…而是/判断/趋势/应当/必须/最好/最重要 等）
    concl = []
    cue = ["核心", "关键", "本质", "判断", "趋势", "最重要", "最重要", "不是", "而是", "应当", "必须", "最好", "真正", "记住", "原则", "结论", "意味着"]
    meta_pat = re.compile(r"(一、核心速览|二、核心内容|三、学员复习|场景[：:]|参与者[：:]|时长[：:]|^\d{2}-\d{2}课程|每周课程总结|直播课[：:])")
    for s in split_sentences(narrative):
        clean = _tidy(s, 240)
        if len(clean) < 20 or clean in concl or meta_pat.search(clean):
            continue
        if any(k in clean for k in cue):
            concl.append(clean)
        if len(concl) >= 8:
            break

    # 行动清单：用学员复习与行动；不足则补正文里的「建议/练习/第一步」句
    todo = [_tidy(a, 240) for a in (actions or []) if _tidy(a, 240)]
    if len(todo) < 3:
        for s in split_sentences(narrative):
            clean = _tidy(s, 240)
            if len(clean) < 20 or clean in todo:
                continue
            if any(k in clean for k in ["建议", "练习", "第一步", "先", "你可以", "去做", "动手"]):
                todo.append(clean)
            if len(todo) >= 6:
                break

    # 核心要点：核心速览逐条压成短句
    key_points = []
    title_pat = re.compile(r"(每周课程总结|一舟一课\d|直播课[:：]|课程[:：]|总结[:：]|学员从这里开始|适用Windows|面向付费学员|面向.*学员的线上直播课)")
    for h in highlights:
        sents = split_sentences(h)
        if not sents:
            continue
        line = _tidy(sents[0], 120)
        if len(line) >= 12 and line not in key_points and not title_pat.search(line[:40]):
            key_points.append(line)
        if len(key_points) >= 8:
            break
    # 无核心速览的文档：用各脉络段的提要 / 关键结论兜底，保证每节都有可梳理要点
    if len(key_points) < 2:
        for x in outline:
            b = x.get("brief", "")
            if len(b) >= 12 and b not in key_points:
                key_points.append(b)
            if len(key_points) >= 6:
                break
    if len(key_points) < 2:
        for c in concl:
            if c not in key_points:
                key_points.append(c)
            if len(key_points) >= 6:
                break

    # 一句话概括：优先核心速览第一句；否则用第一个要点，剔除纯标题句
    gist = ""
    def title_like(s):
        return bool(re.search(r"(直播课[:：]|课程总结|每周课程总结|学员从这里开始|适用Windows|面向.{0,12}学员的线上直播课|^\d{2}-\d{2}|^20\d{2}-\d{2}-\d{2})", s))
    for h in highlights:
        cand = _tidy(split_sentences(h)[0], 130) if h else ""
        if len(cand) >= 12 and not title_like(cand):
            gist = cand
            break
    if not gist:
        for kp in key_points:
            if len(kp) >= 12 and not title_like(kp):
                gist = kp
                break
    # 仍没有：取第一条脉络的提要（纯正文，不含标题）
    if not gist:
        for x in outline:
            b = _tidy(x.get("brief", ""), 130)
            if len(b) >= 14 and not title_like(b):
                gist = b
                break
    # 概括过短时补上相邻要点与核心判断，避免只剩半句
    if 0 < len(gist) < 24:
        extra = [x for x in key_points
                 if x and x != gist and len(x) < 60 and not title_like(x)][:2]
        if concl:
            extra.append(short_phrase(concl[0], 70))
        if extra:
            gist = short_phrase(
                gist.rstrip("；;。 ") + "；" + "；".join(x.rstrip("；;。 ") for x in extra) + "。",
                150)

    outline = outline[:14]
    # 归纳：把散落的要点收拢成「一句话 + 讲解路径 + 为什么重要 + 怎么做」
    steps = action_steps(todo, 4)
    # PDF 常把小标题和正文粘在一句里，归纳卡里去掉标题前缀
    titles = [x.get("title", "") for x in outline if x.get("title")]
    tightened = []
    for c in concl:
        for t in titles:
            if t and c.startswith(t) and len(c) > len(t) + 5:
                c = c[len(t):].strip("：:，, ")
                break
        tightened.append(c)
    recap = {
        "oneLine": gist,
        "path": titles[:8],
        "why": [short_phrase(x, 90) for x in tightened[:3]],
        "how": steps or [short_phrase(x, 90) for x in concl[:3]],
    }
    # 一页纸总结：适合快速回看
    summary = {
        "oneLine": gist,
        "core": [short_phrase(x, 90) for x in key_points[:5] if x != gist][:5],
        "toolkit": toolbox[:8],
        "actions": steps,
    }
    return {
        "gist": gist,
        "keyPoints": key_points[:8],
        "outline": outline,
        "toolbox": toolbox,
        "conclusions": concl[:8],
        "todo": todo[:8],
        "quotes": (quotes or [])[:10],
        "recap": recap,
        "summary": summary,
    }


def score_themes(title, text):
    hay = (title + " " + text[:6000]).lower()
    scored = []
    for t in THEMES:
        n = sum(hay.count(k) for k in t["kw"])
        if n:
            scored.append((n, t["id"]))
    scored.sort(reverse=True)
    ids = [tid for _, tid in scored[:3]]
    return ids or ["frontier"]


def auto_tags(title, text, limit=8):
    freq = {}
    for kw in ["CodeX", "WorkBuddy", "CodeBuddy", "Claude", "OpenAI", "DeepSeek", "智谱", "GLM", "Kimi",
               "Gemini", "Agent", "AI Agent", "知识库", "GEO", "文案", "爆款", "选题", "视频", "剪辑",
               "一人公司", "创业", "获客", "资本", "算力", "芯片", "skill", "技能包", "提示词", "提词器"]:
        c = (title + " " + text[:5000]).lower().count(kw.lower())
        if c:
            freq[kw] = c
    return [k for k, _ in sorted(freq.items(), key=lambda x: -x[1])[:limit]]


def date_from_name(folder, filename):
    m = re.search(r"(20\d{2})[-_]?(\d{2})[-_]?(\d{2})", filename)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = re.search(r"(\d{2})[-_]?(\d{2})", filename)
    if m:
        return f"2026-{m.group(1)}-{m.group(2)}"
    for part in reversed(folder.split(os.sep)):
        if re.match(r"^\d{4}$", part):
            return f"2026-{part[:2]}-{part[2:]}"
    return "2026-12-01"


def read_pdf_text(path):
    if not fitz:
        return ""
    try:
        doc = fitz.open(path)
        txt = "\n".join(page.get_text("text") for page in doc)
        doc.close()
        return txt
    except Exception as e:
        print("  ! PDF 读取失败:", e)
        return ""


def read_docx_text(path):
    if not docx:
        return ""
    try:
        d = docx.Document(path)
        parts = [p.text for p in d.paragraphs]
        for tbl in d.tables:
            for row in tbl.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        return "\n".join(parts)
    except Exception as e:
        print("  ! DOCX 读取失败:", e)
        return ""


def file_role(filename, text_len):
    """打分：越高越像主讲正文。"""
    name = filename.lower()
    score = 2 if any(k in name for k in ["总结", "summary"]) else 0
    score += 1 if any(k in name for k in TRANSCRIPT_HINT) else 0
    score += min(2, text_len / 6000.0)
    return score


def render_cover(group, lesson_id, out_dir):
    """给每次课配一张真实课件预览图：优先取课件类 PDF 的首页，退化到任意 PDF。
    图片只作图文混排的视觉入口，讲解主体仍是结构化梳理，不是原文截图。"""
    url = "/img/course/" + lesson_id + ".jpg"
    dest = os.path.join(out_dir, lesson_id + ".jpg")
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return {"cover": url, "coverTitle": "", "coverSource": "课件首页"}
    if not fitz or not Image:
        return {"cover": "", "coverTitle": "", "coverSource": ""}
    pdfs = [f for f in group if f["ext"] == "pdf"]
    if not pdfs:
        return {"cover": "", "coverTitle": "", "coverSource": ""}
    slides = [f for f in pdfs if not any(k in f["filename"].lower() for k in ("总结", "summary", "note"))]
    picked = slides[0] if slides else pdfs[0]
    try:
        doc = fitz.open(picked["path"])
        page = doc[0]
        pix = page.get_pixmap(matrix=fitz.Matrix(1.4, 1.4), alpha=False)
        doc.close()
        im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        im.thumbnail((960, 960), Image.LANCZOS)
        os.makedirs(out_dir, exist_ok=True)
        im.save(dest, "JPEG", quality=74, optimize=True, progressive=True)
        return {"cover": url, "coverTitle": picked["filename"], "coverSource": "课件首页"}
    except Exception as e:
        print("  ! 课件预览图生成失败:", picked["filename"], e)
        return {"cover": "", "coverTitle": "", "coverSource": ""}


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SRC
    out = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_OUT
    overrides = {}
    if os.path.exists(OVERRIDES):
        try:
            overrides = json.load(open(OVERRIDES, encoding="utf-8"))
        except Exception as e:
            print("! overrides 读取失败:", e)

    files = []
    for ext in ("*.pdf", "*.docx"):
        files.extend(glob.glob(os.path.join(src, "**", ext), recursive=True))
    files.sort()

    # ---- 先逐文件抽文本，按「所在目录」分组（一个目录 = 一次课）----
    groups = {}
    for path in files:
        rel = os.path.relpath(path, src).replace("/", "\\")
        folder = os.path.dirname(rel)
        filename = os.path.basename(path)
        ext = os.path.splitext(filename)[1].lower()
        text = read_pdf_text(path) if ext == ".pdf" else read_docx_text(path)
        groups.setdefault(folder, []).append({
            "rel": rel, "folder": folder, "filename": filename, "ext": ext.lstrip("."),
            "path": path, "text": text, "sizeKB": round(os.path.getsize(path) / 1024),
        })

    lessons = []
    seq = 0
    for folder in sorted(groups.keys()):
        group = groups[folder]
        # 选正文：优先像总结的文件；其余作为该课配套资料
        primary = max(group, key=lambda f: file_role(f["filename"], len(f["text"].strip())))
        text = primary["text"]
        lines = clean_lines(text)
        title, base_name = infer_title(primary["filename"], lines)
        ltype = infer_type(primary["filename"], title)
        meta = grab_meta(text)
        regions = parse_sections(lines)
        highlights = to_items(regions["overview"])
        actions = to_items(regions["actions"])
        sections = to_sections(regions["body"])
        quotes = extract_quotes(text)
        if not highlights and sections:
            highlights = [s["text"] for s in sections[:4] if s["text"]]
        full_text = "\n".join(join_wrapped(lines))
        has_content = len(text.strip()) > 120

        date = date_from_name(folder, primary["filename"])
        seq += 1
        lesson_id = re.sub(r"[^0-9]", "", date) or f"D{seq:02d}"

        highlights = build_highlights(regions["overview"]) or highlights
        digest = build_digest(text, lines, highlights, sections, actions, quotes, auto_tags(title, text), regions)

        # 该课全部文件：正文标 role=main，其余 role=material
        all_files = []
        for f in sorted(group, key=lambda x: (x is primary, x["filename"]), reverse=False):
            all_files.append({
                "name": f["filename"],
                "relPath": f["rel"],
                "ext": f["ext"],
                "sizeKB": f["sizeKB"],
                "role": "main" if f is primary else "material",
                "isPrimary": f is primary,
            })
        # 正文排最前
        all_files.sort(key=lambda x: (x["role"] != "main", x["name"]))

        lesson = {
            "id": lesson_id,
            "seq": seq,
            "date": date,
            "folder": folder,
            "title": title,
            "origTitle": base_name,
            "type": ltype,
            "duration": meta["duration"],
            "participants": meta["participants"],
            "themes": score_themes(title, text),
            "tags": auto_tags(title, text),
            "summary": (highlights[0][:120] if highlights else ""),
            "highlights": highlights,
            "sections": sections,
            "actions": actions,
            "quotes": quotes,
            "digest": digest,
            "fullText": full_text,
            "files": all_files,
            "mainFile": primary["filename"],
            "hasContent": has_content,
            "visual": render_cover(group, lesson_id, os.path.join(ROOT, "public", "img", "course")),
        }
        ov = overrides.get(primary["rel"]) or overrides.get(lesson_id) or {}
        lesson.update(ov)
        lessons.append(lesson)
        extra = [f for f in all_files if f["role"] == "material"]
        print(f"[{seq:02d}] {date}  {ltype:6s}  {title[:38]}  "
              f"(要点{len(highlights)}/段{len(sections)}/资料{len(extra)})")

    lessons.sort(key=lambda x: (x["date"], x["seq"]))
    # 配套资料扁平清单（供课程页侧栏展示），聚合所有非正文文件
    material_flat = []
    for l in lessons:
        for f in l["files"]:
            if f["role"] == "material":
                material_flat.append({
                    "title": l["title"], "type": l["type"], "date": l["date"], "lessonId": l["id"],
                    "name": f["name"], "ext": f["ext"], "sizeKB": f["sizeKB"], "relPath": f["relPath"]
                })
    total_files = sum(len(l["files"]) for l in lessons)
    data = {
        "course": {
            "id": "yizhou-ai-course",
            "name": "一舟一课",
            "subtitle": "AI 前沿技术与商业实战系统课",
            "teacher": "李一舟（一舟）",
            "tagline": "最新技术 · 真实实操 · 趋势展望",
            "intro": "「一舟一课」是一套持续更新的 AI 实战课程，由李一舟主讲。每周一课，紧跟大模型与智能体的最新进展，把一线工具用法、真实业务改造与对未来格局的判断讲透。寰宇新闻网 AI 瞭望台将其作为支撑内容之一，与每日自动采集的前沿资讯双线并行：资讯负责「快」，课程负责「深」，两者兼顾。",
            "sourceNote": "课程内容根据学员提供的录音总结、课件与资料整理，仅供学习研究；涉及资本市场的内容均不构成投资建议。每个日期目录为一次课，目录内其余文件为该课配套资料。",
            "period": "2026-06 — 持续更新",
            "updatedAt": datetime.datetime.now().strftime("%Y-%m-%d"),
            "supportFor": "ai",
        },
        "themes": THEMES,
        "stats": {
            "lessons": len(lessons),
            "materials": len(material_flat),
            "files": total_files,
            "themes": len(THEMES),
            "firstDate": lessons[0]["date"] if lessons else "",
            "lastDate": lessons[-1]["date"] if lessons else "",
        },
        "lessons": lessons,
        "materials": material_flat,
    }
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"\n已写出 {out}")
    print(f"共 {len(lessons)} 次课（每个日期目录一次），配套资料 {len(material_flat)} 份，文件合计 {total_files} 个。")


if __name__ == "__main__":
    main()
