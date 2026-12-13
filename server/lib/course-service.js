/**
 * 「一舟一课」课程服务
 * 数据源：data/course.json（由 scripts/gen-course-data.py 从录音总结/课件生成）
 *
 * 课程是 AI 瞭望台的支撑内容之一：这里提供三种视图
 *   - getView()        课程主页：元信息 + 主题 + 统计 + 课时列表（轻量，不含全文）
 *   - getLesson(id)    单节详情：含要点/分节/原话/行动/全文
 *   - getBrief()       跨栏摘要：给 AI 瞭望台首页展示「最新课时 + 统计」
 */
const fs = require('fs');
const path = require('path');

const FILE = path.resolve(__dirname, '../../data/course.json');

let cache = null;
let cachedMtime = 0;

function load() {
  try {
    const stat = fs.statSync(FILE);
    if (cache && stat.mtimeMs === cachedMtime) return cache;
    cache = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    cachedMtime = stat.mtimeMs;
    return cache;
  } catch (err) {
    console.error('[course] 读取 data/course.json 失败：', err.message);
    return cache || { course: {}, themes: [], stats: {}, lessons: [], materials: [] };
  }
}

/** 列表项：去掉最占体积的 fullText / sections，保留卡片所需字段 */
function toListItem(lesson) {
  const { fullText, sections, ...rest } = lesson;
  return rest;
}

function getView({ theme = '', q = '' } = {}) {
  const data = load();
  let lessons = data.lessons || [];
  if (theme) lessons = lessons.filter((l) => (l.themes || []).includes(theme));
  if (q) {
    const kw = String(q).trim().toLowerCase();
    lessons = lessons.filter((l) => (
      String(l.title).toLowerCase().includes(kw) ||
      (l.tags || []).some((t) => String(t).toLowerCase().includes(kw)) ||
      String(l.summary || '').toLowerCase().includes(kw)
    ));
  }
  // 近期在前：数据文件按时间正序存储，展示时倒序（同日按 seq 倒序）
  lessons = lessons.slice().sort((a, b) =>
    String(b.date).localeCompare(String(a.date)) || (b.seq || 0) - (a.seq || 0));
  const themeCount = {};
  (data.lessons || []).forEach((l) => (l.themes || []).forEach((t) => { themeCount[t] = (themeCount[t] || 0) + 1; }));
  return {
    course: data.course || {},
    themes: (data.themes || []).map((t) => ({ ...t, count: themeCount[t.id] || 0 })),
    stats: data.stats || {},
    theme,
    q,
    lessons: lessons.map(toListItem),
    materials: (data.materials || []).slice().sort((a, b) =>
      String(b.date).localeCompare(String(a.date)) || (b.seq || 0) - (a.seq || 0))
  };
}

function getLesson(id) {
  const data = load();
  const lesson = (data.lessons || []).find((l) => l.id === id || l.seq === Number(id));
  if (!lesson) return null;
  const all = data.lessons || [];
  const idx = all.findIndex((l) => l.id === lesson.id);
  return {
    course: data.course || {},
    stats: data.stats || {},
    lesson,
    prev: idx > 0 ? toListItem(all[idx - 1]) : null,
    next: idx < all.length - 1 ? toListItem(all[idx + 1]) : null
  };
}

/** 供 AI 瞭望台首页「支撑内容」卡片使用：轻量、自包含 */
function getBrief() {
  const data = load();
  const lessons = data.lessons || [];
  return {
    course: data.course || {},
    stats: data.stats || {},
    themes: (data.themes || []).slice(0, 4),
    latest: lessons.slice(-4).reverse().map((l) => ({
      id: l.id, date: l.date, title: l.title, summary: l.summary,
      themes: l.themes, type: l.type
    }))
  };
}

module.exports = { getView, getLesson, getBrief, load };
