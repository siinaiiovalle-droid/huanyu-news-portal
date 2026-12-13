/* 一舟一课 · 课程专题页逻辑（AI 瞭望台支撑内容） */
(function () {
  'use strict';

  let state = { theme: '', q: '' };
  const THEME_ICON = { frontier: '🧠', outlook: '🔭', practice: '🛠️', business: '💼', content: '✍️', knowledge: '📚' };
  const THEME_NAME = { frontier: '前沿技术', outlook: '趋势展望', practice: '实操落地', business: '商业变现', content: '内容创作', knowledge: '知识库与沉淀' };
  const TYPE_COLOR = {
    '课程总结': '#7e22ce', '答疑专题': '#0b6f68', '创业分享': '#b3165a', '双周观察': '#0b4f9e',
    '直播课': '#d97706', '实战手册': '#4338ca', '实战案例': '#07734a', '课程课件': '#0891b2', '工具清单': '#4f46e5'
  };

  async function boot() {
    const site = await HY.api('./api/v1/site');
    HY.renderHeader(site, 'ai');
    HY.renderFooter(site);
    bindUI();
    await loadView();
  }

  function bindUI() {
    document.getElementById('course-q-btn').addEventListener('click', () => {
      state.q = document.getElementById('course-q').value.trim();
      loadView();
    });
    document.getElementById('course-q').addEventListener('keydown', (e) => {
      if (e.key === 'Enter') { state.q = e.currentTarget.value.trim(); loadView(); }
    });
  }

  function renderHeader(res) {
    const c = res.course || {};
    document.title = `${c.name || '一舟一课'} · AI 前沿技术与商业实战 - 寰宇新闻网`;
    document.getElementById('course-name').textContent = c.name || '一舟一课';
    document.getElementById('course-subtitle').textContent = c.subtitle || '';
    document.getElementById('course-tagline').textContent = c.tagline || '';
    document.getElementById('course-teacher').textContent = c.teacher || '';
    document.getElementById('course-period').textContent = c.period || '';
    document.getElementById('course-intro').textContent = c.intro || '';
    document.getElementById('course-note').textContent = c.sourceNote || '';

    const s = res.stats || {};
    document.getElementById('course-stats').innerHTML = [
      `<span><b>${s.lessons || 0}</b> 节课时</span>`,
      `<span><b>${s.materials || 0}</b> 份资料</span>`,
      `<span><b>${s.themes || 0}</b> 大主题</span>`,
      `<span>${HY.escapeHtml(s.firstDate || '')} 起</span>`
    ].join('');

    const tags = ['CodeX', 'AI Agent', '知识库', '爆款文案', '一人公司', 'GEO', '大模型', '实操工作流'];
    document.getElementById('course-quick-tags').innerHTML = tags.map((t) =>
      `<a href="./search.html?q=${encodeURIComponent(t)}"># ${HY.escapeHtml(t)}</a>`).join('');

    renderMaterials(res.materials || []);
  }

  function renderThemes(themes, total) {
    const host = document.getElementById('course-themes');
    const all = `<button class="chip ${!state.theme ? 'on' : ''}" data-theme="">全部 <em>${total || 0}</em></button>`;
    host.innerHTML = all + themes.map((t) => `
      <button class="chip ${state.theme === t.id ? 'on' : ''}" data-theme="${t.id}" title="${HY.escapeHtml(t.desc || '')}">
        ${THEME_ICON[t.id] || '•'} ${HY.escapeHtml(t.name)} <em>${t.count}</em>
      </button>`).join('');
    host.querySelectorAll('.chip').forEach((btn) => {
      btn.addEventListener('click', () => { state.theme = btn.dataset.theme; loadView(); });
    });
  }

  function themeName(id, themes) {
    const t = (themes || []).find((x) => x.id === id);
    return t ? t.name : (THEME_NAME[id] || id);
  }

  function typeColor(type) { return TYPE_COLOR[type] || '#5f6875'; }

  function renderLessons(res) {
    const host = document.getElementById('lesson-list');
    const list = res.lessons || [];
    document.getElementById('course-count').textContent = `共 ${list.length} 节${state.q ? ` · 搜索「${HY.escapeHtml(state.q)}」` : ''}`;
    if (!list.length) {
      host.innerHTML = '<div class="empty" style="padding:40px 0">没有匹配的课时，换个关键词或主题试试</div>';
      return;
    }
    host.innerHTML = list.map((l) => {
      const th = (l.themes || []).slice(0, 3).map((t) => themeName(t, res.themes)).join(' · ');
      const files = l.files || [];
      const matCount = files.filter((f) => f.role === 'material').length;
      return `
      <a class="lesson-card" href="./lesson.html?id=${encodeURIComponent(l.id)}">
        <div class="lesson-seq">${String(l.seq).padStart(2, '0')}</div>
        <div class="lesson-body">
          <div class="lesson-top">
            <span class="lesson-type" style="--tc:${typeColor(l.type)}">${HY.escapeHtml(l.type)}</span>
            <span class="lesson-date">${HY.escapeHtml(l.date)}</span>
            ${l.duration ? `<span class="lesson-dur">${HY.escapeHtml(l.duration)}</span>` : ''}
            ${matCount ? `<span class="lesson-mat">📎 ${matCount} 份资料</span>` : ''}
          </div>
          <h3 class="lesson-title">${HY.escapeHtml(l.title)}</h3>
          <p class="lesson-summary">${HY.escapeHtml(l.summary || '')}</p>
          <div class="lesson-tags">
            ${th ? `<span class="lesson-themes">${HY.escapeHtml(th)}</span>` : ''}
            ${(l.tags || []).slice(0, 5).map((t) => `<span class="ltag">${HY.escapeHtml(t)}</span>`).join('')}
          </div>
        </div>
        <div class="lesson-go">进入课时 ›</div>
      </a>`;
    }).join('');
  }

  function renderLatest(brief) {
    const host = document.getElementById('course-latest');
    const items = (brief && brief.latest) || [];
    if (!items.length) { host.innerHTML = '<div class="empty" style="padding:16px 0">暂无</div>'; return; }
    const groups = {};
    items.forEach((l) => { (groups[l.date] = groups[l.date] || []).push(l); });
    host.innerHTML = Object.keys(groups).map((date) => `
      <div class="tl-group">
        <div class="tl-date">${HY.escapeHtml(date)}</div>
        <ul>${groups[date].map((l) => `<li><a href="./lesson.html?id=${encodeURIComponent(l.id)}">${HY.escapeHtml(l.title)}</a></li>`).join('')}</ul>
      </div>`).join('');
  }

  function renderMaterials(list) {
    const host = document.getElementById('course-materials');
    if (!list.length) { host.innerHTML = '<li class="empty" style="padding:12px 0">暂无</li>'; return; }
    host.innerHTML = list.map((m) => {
      const icon = m.ext === 'docx' ? '📄' : (m.type === '实战案例' ? '📊' : '📕');
      return `<li><span class="mat-ico">${icon}</span><div><b>${HY.escapeHtml(m.title || m.type)}</b><span>${HY.escapeHtml(m.material ? m.material.name : '')} · ${m.material ? m.material.sizeKB : 0} KB</span></div></li>`;
    }).join('');
  }

  async function loadView() {
    const host = document.getElementById('lesson-list');
    host.innerHTML = '<div class="skeleton" style="height:300px"></div>';
    try {
      const params = [];
      if (state.theme) params.push('theme=' + encodeURIComponent(state.theme));
      if (state.q) params.push('q=' + encodeURIComponent(state.q));
      const url = './api/v1/course' + (params.length ? '?' + params.join('&') : '');
      const res = await HY.api(url);
      renderHeader(res);
      renderThemes(res.themes || [], (res.stats || {}).lessons);
      renderLessons(res);
      const brief = await HY.api('./api/v1/course/brief');
      renderLatest(brief);
    } catch (e) {
      host.innerHTML = `<div class="empty">加载失败：${HY.escapeHtml(e.message)}</div>`;
    }
  }

  boot();
})();
