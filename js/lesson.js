/* 一舟一课 · 单节课时独立页面（图文精讲版） */
(function () {
  'use strict';

  const THEME_NAME = { frontier: '前沿技术', outlook: '趋势展望', practice: '实操落地', business: '商业变现', content: '内容创作', knowledge: '知识库与沉淀' };
  const TYPE_COLOR = {
    '课程总结': '#7e22ce', '答疑专题': '#0b6f68', '创业分享': '#b3165a', '双周观察': '#0b4f9e',
    '直播课': '#d97706', '实战手册': '#4338ca', '实战案例': '#07734a', '课程课件': '#0891b2', '工具清单': '#4f46e5', '课程笔记': '#0e7490'
  };
  const id = HY.qs('id', '');
  const esc = (s) => HY.escapeHtml(String(s == null ? '' : s));

  async function boot() {
    const site = await HY.api('./api/v1/site');
    HY.renderHeader(site, 'ai');
    HY.renderFooter(site);
    if (!id) {
      document.getElementById('lesson-page').innerHTML = '<div class="empty">缺少课时参数，请从<a href="./course.html">课程专题页</a>进入。</div>';
      return;
    }
    await load();
  }

  async function load() {
    const host = document.getElementById('lesson-page');
    host.innerHTML = '<div class="skeleton" style="height:320px"></div>';
    try {
      const res = await HY.api('./api/v1/course/' + encodeURIComponent(id));
      render(res.lesson, res);
      window.scrollTo({ top: 0 });
    } catch (e) {
      host.innerHTML = `<div class="empty">课时加载失败：${esc(e.message)}。请返回<a href="./course.html">课程专题页</a>。</div>`;
    }
  }

  function render(l, res) {
    const host = document.getElementById('lesson-page');
    document.title = `${l.title} - 一舟一课 · 寰宇新闻网`;
    document.getElementById('lesson-crumb').textContent = l.date + ' 课时';
    const themes = (l.themes || []).map((t) => THEME_NAME[t] || t);
    const d = l.digest || {};
    const g = d.gist || l.summary || '';
    const outline = d.outline || [];
    const visual = l.visual || {};
    const recap = d.recap || {};
    const summary = d.summary || {};

    host.innerHTML = `
      <article class="lp-article">
        <header class="lp-head">
          <div class="lp-head-top">
            <a class="lp-back" href="./course.html">‹ 返回课程专题</a>
            <span class="lesson-type" style="--tc:${TYPE_COLOR[l.type] || '#5f6875'}">${esc(l.type)}</span>
            <span class="lp-date">${esc(l.date)}</span>
            ${l.duration ? `<span class="lp-dur">${esc(l.duration)}</span>` : ''}
          </div>
          <div class="lp-head-grid">
            <div class="lp-head-text">
              <h1>${esc(l.title)}</h1>
              <div class="lp-meta">
                <span>主讲 · 李一舟</span>
                ${themes.length ? `<span>主题 · ${esc(themes.join(' / '))}</span>` : ''}
                ${l.participants ? `<span>${esc(l.participants)}</span>` : ''}
              </div>
              ${g ? `<p class="lp-lead">${esc(g)}</p>` : ''}
            </div>
            ${visual.cover ? `<figure class="lp-cover">
              <a href="${esc(visual.cover)}" target="_blank" rel="noopener" title="查看课件大图">
                <img src="${esc(visual.cover)}" alt="${esc(visual.coverTitle || '本课课件首页预览')}" loading="lazy">
                <span class="lp-cover-zoom">点击看大图 ⤢</span>
              </a>
              <figcaption>📎 ${esc(visual.coverTitle || '课件首页')}</figcaption>
            </figure>` : ''}
          </div>
        </header>

        <div class="lp-body-wrap">
          <div class="lp-main">
            <!-- 一图看懂：课程地图 -->
            <section class="lp-visual-card">
              <div class="lp-digest-head"><h2>一图看懂本课</h2><span>沿讲解顺序先看框架，再读下面的逐段精讲</span></div>
              ${pathGraph(outline, d)}
              ${g ? `<div class="lp-oneline"><span>一句话概括</span><p>${esc(g)}</p></div>` : ''}
            </section>

            <!-- 逐段精讲 -->
            ${outline.length ? `
              <div class="lp-section-title">
                <h2>逐段精讲</h2>
                <span>按课程讲解顺序展开 · 共 ${outline.length} 个板块 · 含讲者原话与关键提示</span>
              </div>
              ${outline.map(walkCard).join('')}` : ''}

            <!-- 归纳与总结 -->
            ${recap.path || recap.why || recap.how || summary.core ? `
              <section class="lp-visual-card lp-recap">
                <div class="lp-digest-head"><h2>归纳与总结</h2><span>把整节课收拢成三问 + 一页纸速记</span></div>
                ${recapBlock(recap)}
                ${summaryCard(summary)}
              </section>` : ''}

            <!-- 其他梳理 -->
            ${(d.quotes || []).length ? digestCard('金句摘录', `
              <div class="lp-quotes">${d.quotes.map((q) => `<blockquote>“ ${esc(q)} ”</blockquote>`).join('')}</div>
            `, '来自课程的关键原话') : ''}

            ${(l.files || []).length ? digestCard('本次课资料', `
              <ul class="lp-files-inline">
                ${l.files.map((f) => `<li class="${f.role === 'main' ? 'is-main' : ''}">
                  <span class="lp-file-ico">${f.ext === 'docx' ? '📄' : '📕'}</span>
                  <div><b>${esc(f.name)}</b><span>${f.role === 'main' ? '主讲总结' : '配套资料'} · ${f.sizeKB} KB · ${esc(f.ext.toUpperCase())}</span></div>
                </li>`).join('')}
              </ul>
            `, '每个日期目录为一次课，以下文件同属本次课') : ''}

            ${(l.sections || []).length ? `
              <details class="lp-appendix">
                <summary>展开完整课程要点（原始整理，共 ${l.sections.length} 段） <span>▾</span></summary>
                <div class="lp-appendix-body">
                  ${l.sections.map((s) => `
                    <div class="lp-block">
                      ${s.heading ? `<h3>${esc(s.heading)}</h3>` : ''}
                      ${s.text ? `<p>${esc(s.text)}</p>` : ''}
                    </div>`).join('')}
                </div>
              </details>` : ''}

            ${(l.tags || []).length ? `<div class="lp-tags">${l.tags.map((t) =>
              `<a href="./search.html?q=${encodeURIComponent(t)}"># ${esc(t)}</a>`).join('')}</div>` : ''}

            <nav class="lp-nav">
              ${res.prev ? `<a class="lp-nav-item prev" href="./lesson.html?id=${encodeURIComponent(res.prev.id)}">
                <span>‹ 上一节</span><b>${esc(res.prev.title)}</b><em>${esc(res.prev.date)}</em></a>` : '<span></span>'}
              ${res.next ? `<a class="lp-nav-item next" href="./lesson.html?id=${encodeURIComponent(res.next.id)}">
                <span>下一节 ›</span><b>${esc(res.next.title)}</b><em>${esc(res.next.date)}</em></a>` : '<span></span>'}
            </nav>
          </div>

          <aside class="lp-side">
            <div class="lp-side-card lp-side-course">
              <div class="lp-side-title">关于本课讲解</div>
              <p>本页在录音总结基础上做了图文化整理：先用课程地图给出全局，再逐板块展开讲者原话与关键提示，最后归纳成三问和一页纸速记；原始整理放在折叠区便于查证。</p>
              <p class="lp-disclaimer">${esc((res.course && res.course.sourceNote) || '')}</p>
              <a class="lp-side-cta" href="./course.html">查看全部 ${esc(String((res.stats && res.stats.lessons) || ''))} 节课 →</a>
            </div>
            <div class="lp-side-card">
              <div class="lp-side-title">本栏目双线内容</div>
              <p style="font-size:12.5px;color:var(--text-2);line-height:1.8;margin:0 0 10px;">
                <b>资讯线 · 快</b>：AI 瞭望台每日采集四条赛道最新动态。<br>
                <b>课程线 · 深</b>：一舟一课系统拆解技术、实操与商业落地。
              </p>
              <a class="lp-side-link" href="./ai.html">前往 AI 瞭望台看最新速递 →</a>
            </div>
          </aside>
        </div>
      </article>`;

    host.querySelectorAll('.lp-appendix summary').forEach((s) => {
      s.addEventListener('click', () => {
        setTimeout(() => { const p = s.parentElement; if (p.open) p.querySelector('.lp-appendix-body').scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }, 60);
      });
    });
  }

  /** 课程地图：把讲解板块画成可扫读的路径图 */
  function pathGraph(outline, d) {
    if (!outline.length) return '';
    const items = outline.slice(0, 10);
    return `<div class="lp-map">
      <div class="lp-map-track">
        ${items.map((o, i) => `
          <div class="lp-map-node">
            <span class="lp-map-seq">${i + 1}</span>
            <b>${esc(o.title || ('第 ' + (i + 1) + ' 部分'))}</b>
          </div>${i < items.length - 1 ? '<span class="lp-map-arrow" aria-hidden="true">›</span>' : ''}`).join('')}
      </div>
      <div class="lp-map-foot">
        <span class="lp-map-stat"><b>${items.length}</b> 个讲解板块</span>
        <span class="lp-map-stat t2"><b>${(d.toolbox || []).length}</b> 个工具关键词</span>
        <span class="lp-map-stat t3"><b>${(d.todo || []).length}</b> 条课后行动</span>
        ${items.length < outline.length ? `<span class="lp-map-more">另有 ${outline.length - items.length} 个板块见下方精讲</span>` : ''}
      </div>
    </div>`;
  }

  /** 单个板块的逐段精讲卡 */
  function walkCard(o, i) {
    const detail = (o.detail || []).map((p) => `<p>${esc(p)}</p>`).join('');
    const points = (o.points || []).map((p) => `<li>${esc(p)}</li>`).join('');
    return `<section class="lp-walk">
      <div class="lp-walk-head">
        <span class="lp-walk-seq">${String(i + 1).padStart(2, '0')}</span>
        <div>
          <h3>${esc(o.title || ('第 ' + (i + 1) + ' 部分'))}</h3>
          ${o.brief ? `<p class="lp-walk-lead">${esc(o.brief)}</p>` : ''}
        </div>
      </div>
      <div class="lp-walk-body">
        <div class="lp-walk-text">${detail || (o.brief ? `<p>${esc(o.brief)}</p>` : '')}</div>
        ${points ? `<div class="lp-walk-notes"><div class="lp-walk-notes-t">🔑 关键提示</div><ul>${points}</ul></div>` : ''}
      </div>
    </section>`;
  }

  /** 三问归纳：讲了什么 / 为什么重要 / 怎么做 */
  function recapBlock(recap) {
    return `<div class="lp-recap-grid">
      <section class="lp-recap-card what">
        <h3>① 讲了什么</h3>
        ${(recap.path || []).length ? `<ol>${recap.path.map((p) => `<li>${esc(p)}</li>`).join('')}</ol>` : '<p>见上方课程地图与逐段精讲。</p>'}
      </section>
      <section class="lp-recap-card why">
        <h3>② 为什么重要</h3>
        ${(recap.why || []).length ? `<ul>${recap.why.map((p) => `<li>${esc(p)}</li>`).join('')}</ul>` : '<p>本课以实操方法为主。</p>'}
      </section>
      <section class="lp-recap-card how">
        <h3>③ 怎么做</h3>
        ${(recap.how || []).length ? `<ul>${recap.how.map((p) => `<li>${esc(p)}</li>`).join('')}</ul>` : '<p>按逐段精讲中的步骤执行。</p>'}
      </section>
    </div>`;
  }

  /** 一页纸速记 */
  function summaryCard(s) {
    const core = s.core || [];
    const toolkit = s.toolkit || [];
    const actions = s.actions || [];
    if (!core.length && !toolkit.length && !actions.length) return '';
    return `<div class="lp-onesheet">
      <div class="lp-onesheet-head">📌 一页纸速记 <span>看完这一块，就能复述本课</span></div>
      ${s.oneLine ? `<p class="lp-onesheet-lead">${esc(s.oneLine)}</p>` : ''}
      <div class="lp-onesheet-grid">
        <div><h4>核心结论</h4><ul>${core.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>
        <div><h4>工具与关键词</h4><div class="lp-onesheet-tools">${toolkit.map((x) => `<span>${esc(x)}</span>`).join('')}</div>
          <h4 class="lp-onesheet-sub">课后行动</h4><ul>${actions.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>
      </div>
    </div>`;
  }

  function digestCard(title, inner, hint) {
    return `<section class="lp-digest-card">
      <div class="lp-digest-head"><h2>${title}</h2>${hint ? `<span>${hint}</span>` : ''}</div>
      <div class="lp-digest-body">${inner}</div>
    </section>`;
  }

  boot();
})();
