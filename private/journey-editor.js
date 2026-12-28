/* Owner manager for Yearly Journey overviews and hybrid Public/Private entries. */
window.JourneyEditor = (() => {
  const KINDS = [
    ['learned', 'Learned'],
    ['done', 'Built & Done'],
    ['reflection', 'Reflection'],
  ];
  const KIND_LABELS = Object.fromEntries(KINDS);
  const GOAL_STATUSES = [
    ['planned', 'Planned'],
    ['in_progress', 'In progress'],
    ['achieved', 'Achieved'],
    ['partial', 'Partially achieved'],
    ['dropped', 'Dropped / pivoted'],
  ];
  const GOAL_STATUS_LABELS = Object.fromEntries(GOAL_STATUSES);

  const dialog = document.createElement('dialog');
  dialog.id = 'journey-dialog';
  dialog.addEventListener('cancel', event => { if (busy) event.preventDefault(); });
  dialog.addEventListener('close', clearPendingImages);
  document.body.append(dialog);

  let data = { years: [], stats: {} };
  let selectedYear = Number($('year').value) || new Date().getFullYear();
  let kindFilter = 'all';
  let goalFilter = 'all';
  let pendingImages = [];
  let busy = false;

  function clearPendingImages() {
    pendingImages.forEach(item => { if (item.preview) URL.revokeObjectURL(item.preview); });
    pendingImages = [];
  }

  function availableYears() {
    const set = new Set((data.years || []).map(item => Number(item.year)));
    const topbarYear = Number($('year').value);
    if (topbarYear >= 1990 && topbarYear <= 2100) set.add(topbarYear);
    if (selectedYear >= 1990 && selectedYear <= 2100) set.add(selectedYear);
    return [...set].sort((a, b) => b - a);
  }

  function currentYearRecord() {
    return (data.years || []).find(item => Number(item.year) === selectedYear) || {
      year: selectedYear,
      overview: null,
      entries: [],
      counts: { learned: 0, done: 0, reflection: 0, total: 0, private: 0 },
      goals: [],
      goal_summary: { total: 0, achieved: 0, partial: 0, in_progress: 0, planned: 0, dropped: 0, reviewed: 0, private: 0, avg_progress: 0, updates_count: 0 },
    };
  }

  function renderCurrentView() {
    if (view === 'goals') renderGoals();
    else if (view === 'journey') render();
  }

  async function loadView(targetView) {
    const isGoals = targetView === 'goals';
    $('content').innerHTML =
      heading(
        isGoals ? 'Year goals & progress' : 'Yearly journey',
        isGoals
          ? 'Check your goals and log what you learned as you make progress. Progress % and check-ins stay private in /admin.'
          : 'Record what you learned, built, and reflected on every year. Private entries stay owner-only.',
        isGoals
          ? '<div class="actions"><a href="/journey" target="_blank" rel="noopener">View public timeline ↗</a><button class="primary" type="button" id="journey-add-goal-top">+ Add goal</button></div>'
          : '<div class="actions"><a href="/journey" target="_blank" rel="noopener">View public timeline ↗</a><button class="primary" type="button" id="journey-add-btn">+ Add entry</button></div>'
      ) +
      '<div class="panel"><p>Loading…</p></div>';
    try {
      data = await api('/api/journey');
      if (view !== targetView) return;
      const topbarYear = Number($('year').value);
      if (topbarYear >= 1990 && topbarYear <= 2100) selectedYear = topbarYear;
      renderCurrentView();
    } catch (error) {
      if (view !== targetView) return;
      $('content').innerHTML =
        heading(isGoals ? 'Year goals & progress' : 'Yearly journey', 'Unable to load records right now.') +
        `<div class="panel"><p class="error">${esc(error.message)}</p><button type="button" id="journey-retry">Try again</button></div>`;
      $('journey-retry')?.addEventListener('click', () => loadView(targetView));
    }
  }

  function open() { return loadView('journey'); }
  function openGoals() { return loadView('goals'); }

  function selectYear(year) {
    if (year >= 1990 && year <= 2100) {
      selectedYear = year;
      $('year').value = String(year);
    }
    renderCurrentView();
  }

  function render() {
    const years = availableYears();
    if (!years.includes(selectedYear)) selectedYear = years[0] || new Date().getFullYear();
    const record = currentYearRecord();
    const overview = record.overview;
    const stats = data.stats || {};
    const filteredEntries = record.entries.filter(entry => {
      if (kindFilter === 'all') return true;
      if (kindFilter === 'private') return !entry.published;
      return entry.kind === kindFilter;
    });

    const overviewStatus = !overview
      ? badge('Not written yet', '')
      : overview.published
        ? badge('Public', 'published')
        : badge('Private', 'void');

    const overviewHtml = overview
      ? `${overview.theme ? `<p class="journey-overview-theme"><strong>${esc(overview.theme)}</strong></p>` : ''}
         ${overview.summary ? `<p class="content-lines">${esc(overview.summary)}</p>` : ''}
         ${overview.highlights ? `<p class="subtle">Highlights: ${overview.highlights.split(/\r?\n/).filter(x => x.trim()).map(esc).join(' · ')}</p>` : ''}
         ${overview.photos && overview.photos.length ? `<p class="subtle">${overview.photos.length} ${overview.photos.length === 1 ? 'photo' : 'photos'} attached</p>` : ''}`
      : `<p class="subtle">Add a theme, reflection summary, highlights, and photos for ${selectedYear}.</p>`;

    const cardsHtml = filteredEntries.length
      ? filteredEntries.map(entry => `
        <article class="journey-admin-card">
          <div class="journey-admin-card-top">
            <div class="journey-admin-badges">
              <span class="kind-pill kind-${esc(entry.kind)}">${esc(KIND_LABELS[entry.kind] || entry.kind)}</span>
              ${entry.entry_date ? `<span class="subtle">${esc(entry.entry_date)}</span>` : ''}
              ${badge(entry.published ? 'Public' : 'Private', entry.published ? 'published' : '')}
            </div>
            <div class="actions">
              <button type="button" class="mini-button" data-journey-edit="${entry.id}">Edit</button>
              <button type="button" class="mini-button danger-button" data-journey-delete="${entry.id}">Delete</button>
            </div>
          </div>
          <h3>${esc(entry.title)}</h3>
          <p>${esc(entry.summary)}</p>
          ${(entry.tag_list && entry.tag_list.length) || (entry.images && entry.images.length) ? `
          <div class="journey-admin-meta">
            ${entry.tag_list && entry.tag_list.length ? `<span>Tags: ${entry.tag_list.map(esc).join(', ')}</span>` : ''}
            ${entry.images && entry.images.length ? `<span>${entry.images.length} ${entry.images.length === 1 ? 'image' : 'images'}</span>` : ''}
          </div>` : ''}
        </article>
      `).join('')
      : empty(
          record.entries.length ? 'No entries match this filter' : `No entries for ${selectedYear} yet`,
          record.entries.length ? 'Switch filter pills to see other entries in this year.' : 'Log something you learned, built, or reflected on. New entries start Private by default.'
        );

    const goals = record.goals || [];
    const goalSummary = record.goal_summary || { total: 0, achieved: 0, in_progress: 0, reviewed: 0, private: 0, avg_progress: 0, updates_count: 0 };

    $('content').innerHTML =
      heading(
        'Yearly journey',
        'Record what you learned, built, and reflected on every year. Private entries stay owner-only.',
        '<div class="actions"><a href="/journey" target="_blank" rel="noopener">View public timeline ↗</a><button class="primary" type="button" id="journey-add-btn">+ Add entry</button></div>'
      ) +
      `<div class="journey-admin-stats">
        <span><strong>${stats.years_count || 0}</strong> years logged</span>
        <span><strong>${stats.learned_count || 0}</strong> learned</span>
        <span><strong>${stats.done_count || 0}</strong> built &amp; done</span>
        <span><strong>${stats.reflection_count || 0}</strong> reflections</span>
        <span><strong>${stats.goals_achieved || 0}/${stats.goals_total || 0}</strong> goals achieved</span>
        <span><strong>${(stats.private_count || 0) + (stats.goals_private || 0)}</strong> private</span>
      </div>` +
      `<div class="journey-admin-years" role="group" aria-label="Choose year">
        ${years.map(year => `<button type="button" class="filter-pill ${year === selectedYear ? 'active' : ''}" data-journey-year="${year}" aria-pressed="${year === selectedYear}">${year}</button>`).join('')}
      </div>` +
      `<section class="panel journey-admin-overview">
        <div class="page-heading" style="margin-bottom:14px">
          <div>
            <h2>${selectedYear} overview &amp; reflection</h2>
            ${overviewStatus}
          </div>
          <button type="button" id="journey-edit-overview">Edit ${selectedYear} overview</button>
        </div>
        ${overviewHtml}
      </section>` +
      `<section class="panel journey-goals-panel">
        <div class="page-heading" style="margin-bottom:0">
          <div>
            <h2>${selectedYear} goals</h2>
            <p class="subtle" style="margin:4px 0 0">${goalSummary.achieved}/${goalSummary.total} achieved · ${goalSummary.avg_progress || 0}% avg progress · ${goalSummary.updates_count || 0} learning ${goalSummary.updates_count === 1 ? 'update' : 'updates'}</p>
          </div>
          <div class="actions">
            <button type="button" id="journey-open-goals">Open Year goals →</button>
            <button type="button" class="primary" id="journey-add-goal">+ Add goal</button>
          </div>
        </div>
      </section>` +
      `<div class="journey-admin-filters" role="group" aria-label="Filter entries">
        ${[['all', 'All'], ...KINDS, ['private', 'Private only']].map(([key, label]) => `<button type="button" class="filter-pill ${kindFilter === key ? 'active' : ''}" data-journey-filter="${key}" aria-pressed="${kindFilter === key}">${esc(label)}</button>`).join('')}
      </div>` +
      `<div class="journey-admin-list">${cardsHtml}</div>`;

    $('journey-add-btn')?.addEventListener('click', () => openEntryDialog());
    $('journey-add-goal')?.addEventListener('click', () => openGoalDialog());
    $('journey-open-goals')?.addEventListener('click', () => window.switchAdminView?.('goals'));
    $('journey-edit-overview')?.addEventListener('click', () => openOverviewDialog(overview));
    $('content').querySelectorAll('[data-journey-year]').forEach(btn => {
      btn.addEventListener('click', () => selectYear(Number(btn.dataset.journeyYear)));
    });
    $('content').querySelectorAll('[data-journey-filter]').forEach(btn => {
      btn.addEventListener('click', () => {
        kindFilter = btn.dataset.journeyFilter;
        render();
      });
    });
    $('content').querySelectorAll('[data-journey-edit]').forEach(btn => {
      btn.addEventListener('click', () => {
        const entry = record.entries.find(e => e.id === Number(btn.dataset.journeyEdit));
        if (entry) openEntryDialog(entry);
      });
    });
    $('content').querySelectorAll('[data-journey-delete]').forEach(btn => {
      btn.addEventListener('click', () => removeEntry(Number(btn.dataset.journeyDelete), record.entries));
    });
  }

  function renderPendingImages(maxCount, label) {
    const container = dialog.querySelector('#j-images');
    if (!container) return;
    container.innerHTML = pendingImages.map((item, index) => `
      <div class="editor-image">
        <img src="${esc(item.preview || item.url)}" alt="${esc(label)} ${index + 1}">
        <span>${esc(label)} ${index + 1}</span>
        <div>
          <button type="button" data-j-up="${index}" aria-label="Move ${esc(label)} ${index + 1} earlier" ${index === 0 ? 'disabled' : ''}>↑</button>
          <button type="button" data-j-down="${index}" aria-label="Move ${esc(label)} ${index + 1} later" ${index === pendingImages.length - 1 ? 'disabled' : ''}>↓</button>
          <button type="button" data-j-remove="${index}" aria-label="Remove ${esc(label)} ${index + 1}">Remove</button>
        </div>
      </div>
    `).join('') || `<p class="help">No images attached yet (up to ${maxCount}).</p>`;

    container.querySelectorAll('[data-j-remove]').forEach(btn => btn.addEventListener('click', () => {
      const [item] = pendingImages.splice(Number(btn.dataset.jRemove), 1);
      if (item.preview) URL.revokeObjectURL(item.preview);
      renderPendingImages(maxCount, label);
    }));
    container.querySelectorAll('[data-j-up]').forEach(btn => btn.addEventListener('click', () => {
      const i = Number(btn.dataset.jUp);
      [pendingImages[i], pendingImages[i - 1]] = [pendingImages[i - 1], pendingImages[i]];
      renderPendingImages(maxCount, label);
    }));
    container.querySelectorAll('[data-j-down]').forEach(btn => btn.addEventListener('click', () => {
      const i = Number(btn.dataset.jDown);
      [pendingImages[i], pendingImages[i + 1]] = [pendingImages[i + 1], pendingImages[i]];
      renderPendingImages(maxCount, label);
    }));
  }

  function wireImageInput(maxCount, label) {
    const fileInput = dialog.querySelector('#j-file-input');
    const errorEl = dialog.querySelector('#j-error');
    renderPendingImages(maxCount, label);
    fileInput.addEventListener('change', event => {
      const files = [...event.target.files];
      errorEl.textContent = '';
      if (pendingImages.length + files.length > maxCount) {
        errorEl.textContent = `Use up to ${maxCount} images.`;
        event.target.value = '';
        return;
      }
      if (files.some(file => file.size > 3 * 1024 * 1024 || !['image/jpeg', 'image/png', 'image/webp'].includes(file.type))) {
        errorEl.textContent = 'Choose JPG, PNG or WebP images smaller than 3 MB each.';
        event.target.value = '';
        return;
      }
      files.forEach(file => pendingImages.push({ file, preview: URL.createObjectURL(file) }));
      event.target.value = '';
      renderPendingImages(maxCount, label);
    });
  }

  async function uploadPendingImages() {
    for (const item of pendingImages) {
      if (!item.file) continue;
      const encoded = await window.encodeUploadImage(item.file);
      const result = await api('/api/upload', { method: 'POST', body: JSON.stringify({ data: encoded }) });
      item.url = result.url;
      delete item.file;
    }
    return pendingImages.map(item => item.url);
  }

  function frameDialog(title, bodyHtml, submitLabel) {
    dialog.innerHTML =
      `<form id="journey-form">` +
      `<header class="dialog-header"><h2>${esc(title)}</h2><button type="button" data-j-close class="icon-button" aria-label="Close dialog">×</button></header>` +
      bodyHtml +
      `<p id="j-error" class="error" role="alert"></p>` +
      `<footer class="dialog-footer"><button type="button" data-j-close>Cancel</button><button class="primary" type="submit" id="j-submit">${esc(submitLabel)}</button></footer>` +
      `</form>`;
    dialog.querySelectorAll('[data-j-close]').forEach(btn => btn.addEventListener('click', () => {
      if (!busy) dialog.close();
    }));
    dialog.showModal();
  }

  function openOverviewDialog(overview) {
    clearPendingImages();
    pendingImages = ((overview && overview.photos) || []).map(url => ({ url }));
    frameDialog(
      `${selectedYear} overview & reflection`,
      `<div class="two-fields">
        <div class="field full">
          <label for="j-theme">Annual theme</label>
          <input id="j-theme" name="theme" type="text" maxlength="160" value="${esc(overview?.theme || '')}" placeholder="e.g. Building independently & shipping fast">
        </div>
        <div class="field full">
          <label for="j-summary">Year summary / reflection</label>
          <textarea id="j-summary" name="summary" maxlength="4000" placeholder="One paragraph per line…">${esc(overview?.summary || '')}</textarea>
        </div>
        <div class="field full">
          <label for="j-highlights">Key highlights (one per line)</label>
          <textarea id="j-highlights" name="highlights" maxlength="2000" placeholder="Shipped X&#10;Read Y">${esc(overview?.highlights || '')}</textarea>
        </div>
        <div class="field full field-image">
          <label for="j-file-input">Year photos (up to 12; JPG, PNG, WebP; 3 MB each)</label>
          <input id="j-file-input" type="file" accept="image/jpeg,image/png,image/webp" multiple>
          <div id="j-images" class="editor-images"></div>
        </div>
        <div class="field full">
          <div class="check">
            <input id="j-published" name="published" type="checkbox" ${overview?.published ? 'checked' : ''}>
            <label for="j-published">Show this year overview publicly on /journey</label>
          </div>
          <p class="help">Unchecked keeps this overview and its photos owner-only in /admin.</p>
        </div>
      </div>`,
      'Save overview'
    );
    wireImageInput(12, 'Photo');
    dialog.querySelector('#journey-form').addEventListener('submit', async event => {
      event.preventDefault();
      const errorEl = dialog.querySelector('#j-error');
      const submitBtn = dialog.querySelector('#j-submit');
      busy = true;
      submitBtn.disabled = true;
      errorEl.textContent = '';
      dialog.querySelectorAll('#j-images button,#j-file-input').forEach(el => { el.disabled = true; });
      try {
        const photos = await uploadPendingImages();
        const payload = {
          theme: dialog.querySelector('#j-theme').value,
          summary: dialog.querySelector('#j-summary').value,
          highlights: dialog.querySelector('#j-highlights').value,
          photos,
          published: dialog.querySelector('#j-published').checked ? 1 : 0,
        };
        await api(`/api/journey/years/${selectedYear}`, { method: 'PUT', body: JSON.stringify(payload) });
        dialog.close();
        notice(`${selectedYear} overview saved.`);
        data = await api('/api/journey');
        render();
      } catch (error) {
        errorEl.textContent = error.message;
        renderPendingImages(12, 'Photo');
        dialog.querySelector('#j-file-input').disabled = false;
      } finally {
        busy = false;
        submitBtn.disabled = false;
      }
    });
  }

  function openEntryDialog(entry) {
    clearPendingImages();
    pendingImages = ((entry && entry.images) || []).map(url => ({ url }));
    const activeKind = entry?.kind || 'learned';
    const yearValue = entry?.year || selectedYear;
    const isPublished = entry ? Boolean(entry.published) : false;

    frameDialog(
      entry ? 'Edit journey entry' : 'Add journey entry',
      `<div class="two-fields">
        <div class="field full">
          <fieldset class="kind-fieldset">
            <legend>Entry type *</legend>
            <div class="kind-radio-group">
              ${KINDS.map(([value, label]) => `
                <label class="kind-radio-option">
                  <input type="radio" name="kind" value="${esc(value)}" ${value === activeKind ? 'checked' : ''} required>
                  <span>${esc(label)}</span>
                </label>
              `).join('')}
            </div>
          </fieldset>
        </div>
        <div class="field">
          <label for="j-year">Year *</label>
          <input id="j-year" name="year" type="number" min="1990" max="2100" required value="${esc(yearValue)}">
        </div>
        <div class="field">
          <label for="j-date">Date (optional: YYYY-MM or YYYY-MM-DD)</label>
          <input id="j-date" name="entry_date" type="text" maxlength="10" placeholder="${esc(yearValue)}-06" value="${esc(entry?.entry_date || '')}">
        </div>
        <div class="field full">
          <label for="j-title">Title *</label>
          <input id="j-title" name="title" type="text" required maxlength="160" value="${esc(entry?.title || '')}">
        </div>
        <div class="field full">
          <label for="j-summary">Short summary *</label>
          <textarea id="j-summary" name="summary" required maxlength="700">${esc(entry?.summary || '')}</textarea>
        </div>
        <div class="field full">
          <label for="j-details">Notes / key takeaways (optional)</label>
          <textarea id="j-details" name="details" maxlength="6000">${esc(entry?.details || '')}</textarea>
        </div>
        <div class="field">
          <label for="j-tags">Tags (comma separated)</label>
          <input id="j-tags" name="tags" type="text" maxlength="300" value="${esc(entry?.tags || '')}" placeholder="python, books, career">
        </div>
        <div class="field">
          <label for="j-position">Display order</label>
          <input id="j-position" name="position" type="number" min="0" max="999" required value="${esc(entry?.position ?? 0)}">
        </div>
        <div class="field full">
          <label for="j-link">External link (optional https://)</label>
          <input id="j-link" name="link" type="url" maxlength="1000" placeholder="https://" value="${esc(entry?.link || '')}">
        </div>
        <div class="field full field-image">
          <label for="j-file-input">Images (up to 8; JPG, PNG, WebP; 3 MB each)</label>
          <input id="j-file-input" type="file" accept="image/jpeg,image/png,image/webp" multiple>
          <div id="j-images" class="editor-images"></div>
        </div>
        <div class="field full">
          <div class="check">
            <input id="j-published" name="published" type="checkbox" ${isPublished ? 'checked' : ''}>
            <label for="j-published">Show this entry publicly on /journey</label>
          </div>
          <p class="help">New entries default to Private. Unchecked entries and their images are never visible publicly.</p>
        </div>
      </div>`,
      entry ? 'Save changes' : 'Add entry'
    );

    wireImageInput(8, 'Image');
    dialog.querySelector('#journey-form').addEventListener('submit', async event => {
      event.preventDefault();
      const errorEl = dialog.querySelector('#j-error');
      const submitBtn = dialog.querySelector('#j-submit');
      busy = true;
      submitBtn.disabled = true;
      errorEl.textContent = '';
      dialog.querySelectorAll('#j-images button,#j-file-input').forEach(el => { el.disabled = true; });
      try {
        const images = await uploadPendingImages();
        const form = new FormData(event.target);
        const payload = {
          year: Number(form.get('year')),
          entry_date: String(form.get('entry_date') || '').trim(),
          kind: String(form.get('kind') || 'learned'),
          title: String(form.get('title') || ''),
          summary: String(form.get('summary') || ''),
          details: String(form.get('details') || ''),
          tags: String(form.get('tags') || ''),
          link: String(form.get('link') || ''),
          position: Number(form.get('position') || 0),
          images,
          published: dialog.querySelector('#j-published').checked ? 1 : 0,
        };
        const path = entry ? `/api/journey/entries/${entry.id}` : '/api/journey/entries';
        await api(path, { method: entry ? 'PUT' : 'POST', body: JSON.stringify(payload) });
        selectedYear = payload.year;
        $('year').value = String(selectedYear);
        dialog.close();
        notice(entry ? 'Journey entry updated.' : 'Journey entry added.');
        data = await api('/api/journey');
        render();
      } catch (error) {
        errorEl.textContent = error.message;
        renderPendingImages(8, 'Image');
        dialog.querySelector('#j-file-input').disabled = false;
      } finally {
        busy = false;
        submitBtn.disabled = false;
      }
    });
  }

  function renderUpdateItem(u) {
    return `<li class="goal-update-item">
      <div class="goal-update-meta">
        <span class="goal-update-pct">${Number(u.progress)}%</span>
        <time datetime="${esc(u.recorded_date)}">${esc(u.recorded_date)}</time>
        <button type="button" class="mini-button goal-update-delete" data-update-delete="${u.id}" aria-label="Delete progress update from ${esc(u.recorded_date)}">×</button>
      </div>
      <p>${esc(u.learned)}</p>
    </li>`;
  }

  function renderGoals() {
    const years = availableYears();
    if (!years.includes(selectedYear)) selectedYear = years[0] || new Date().getFullYear();
    const record = currentYearRecord();
    const goals = record.goals || [];
    const gs = record.goal_summary || { total: 0, achieved: 0, in_progress: 0, reviewed: 0, private: 0, avg_progress: 0, updates_count: 0 };
    const filtered = goals.filter(g => goalFilter === 'all' || g.status === goalFilter);

    const cardsHtml = filtered.length
      ? `<div class="journey-goal-admin-list">${filtered.map(goal => {
          const updates = goal.updates || [];
          const recent = updates.slice(0, 3);
          const older = updates.slice(3);
          const pct = Math.max(0, Math.min(100, Number(goal.progress || 0)));
          return `<article class="journey-goal-admin-card">
            <div class="journey-admin-card-top">
              <div class="journey-admin-badges">
                <span class="goal-status-pill goal-${esc(goal.status)}">${esc(GOAL_STATUS_LABELS[goal.status] || goal.status)}</span>
                ${goal.category ? `<span class="subtle">${esc(goal.category)}</span>` : ''}
                ${badge(goal.published ? 'Public' : 'Private', goal.published ? 'published' : '')}
              </div>
              <div class="actions">
                <button type="button" class="primary mini-button" data-goal-progress="${goal.id}">+ Update progress</button>
                <button type="button" class="mini-button" data-goal-edit="${goal.id}">Review / Edit</button>
                <button type="button" class="mini-button danger-button" data-goal-delete="${goal.id}">Delete</button>
              </div>
            </div>
            <h3>${esc(goal.title)}</h3>
            ${goal.target ? `<p>${esc(goal.target)}</p>` : ''}
            <div class="goal-progress-row">
              <progress class="goal-progress-bar" value="${pct}" max="100" aria-label="Progress for ${esc(goal.title)}">${pct}%</progress>
              <strong>${pct}%</strong>
              <span class="goal-private-note">Private</span>
            </div>
            ${updates.length ? `
            <div class="goal-updates-section">
              <h4>What I learned (${updates.length})</h4>
              <ul class="goal-updates-list">${recent.map(renderUpdateItem).join('')}</ul>
              ${older.length ? `<details class="goal-updates-more"><summary>Show ${older.length} older ${older.length === 1 ? 'update' : 'updates'}</summary><ul class="goal-updates-list">${older.map(renderUpdateItem).join('')}</ul></details>` : ''}
            </div>` : `<p class="subtle goal-updates-empty">No learning updates yet — click <strong>+ Update progress</strong> to log what you learned toward this goal.</p>`}
            ${goal.review
              ? `<div class="journey-goal-review-box"><strong>Year-end review:</strong> ${esc(goal.review)}</div>`
              : `<p class="subtle journey-goal-unreviewed">No year-end review yet — add one when reviewing ${selectedYear}.</p>`}
          </article>`;
        }).join('')}</div>`
      : empty(
          goals.length ? 'No goals match this status' : `No goals set for ${selectedYear} yet`,
          goals.length ? 'Pick another status filter above to see your other goals.' : 'Set your goals for the year, then log what you learn as you make progress. Progress % and check-ins stay strictly private.'
        );

    $('content').innerHTML =
      heading(
        'Year goals & progress',
        'Check your goals and log what you learned as you make progress. Progress % and check-ins stay private in /admin.',
        '<div class="actions"><a href="/journey" target="_blank" rel="noopener">View public timeline ↗</a><button class="primary" type="button" id="journey-add-goal-top">+ Add goal</button></div>'
      ) +
      `<div class="journey-admin-years" role="group" aria-label="Choose year">
        ${years.map(year => `<button type="button" class="filter-pill ${year === selectedYear ? 'active' : ''}" data-journey-year="${year}" aria-pressed="${year === selectedYear}">${year}</button>`).join('')}
      </div>` +
      `<section class="panel goal-summary-banner">
        <div class="goal-summary-top">
          <div>
            <h2>${selectedYear} progress</h2>
            <p class="subtle" style="margin:2px 0 0">${gs.achieved}/${gs.total} achieved · ${gs.in_progress} in progress · ${gs.updates_count || 0} learning ${gs.updates_count === 1 ? 'update' : 'updates'} · ${gs.reviewed} reviewed</p>
          </div>
          <strong class="goal-summary-pct">${gs.avg_progress || 0}%</strong>
        </div>
        <progress class="goal-progress-bar goal-summary-bar" value="${gs.avg_progress || 0}" max="100" aria-label="Average progress for ${selectedYear}">${gs.avg_progress || 0}%</progress>
        <p class="subtle" style="margin:8px 0 0">Progress bars and learning check-ins stay private in /admin. Only published goals’ titles, targets, statuses, and year-end reviews appear on /journey.</p>
      </section>` +
      `<div class="journey-admin-filters" role="group" aria-label="Filter goals by status">
        ${[['all', 'All'], ['in_progress', 'In progress'], ['planned', 'Planned'], ['achieved', 'Achieved'], ['partial', 'Partially achieved'], ['dropped', 'Dropped / pivoted']].map(([key, label]) => `<button type="button" class="filter-pill ${goalFilter === key ? 'active' : ''}" data-goal-filter="${key}" aria-pressed="${goalFilter === key}">${esc(label)}</button>`).join('')}
      </div>` +
      cardsHtml;

    $('journey-add-goal-top')?.addEventListener('click', () => openGoalDialog());
    $('content').querySelectorAll('[data-journey-year]').forEach(btn => {
      btn.addEventListener('click', () => selectYear(Number(btn.dataset.journeyYear)));
    });
    $('content').querySelectorAll('[data-goal-filter]').forEach(btn => {
      btn.addEventListener('click', () => { goalFilter = btn.dataset.goalFilter; renderGoals(); });
    });
    $('content').querySelectorAll('[data-goal-progress]').forEach(btn => {
      btn.addEventListener('click', () => {
        const goal = goals.find(g => g.id === Number(btn.dataset.goalProgress));
        if (goal) openProgressDialog(goal);
      });
    });
    $('content').querySelectorAll('[data-goal-edit]').forEach(btn => {
      btn.addEventListener('click', () => {
        const goal = goals.find(g => g.id === Number(btn.dataset.goalEdit));
        if (goal) openGoalDialog(goal);
      });
    });
    $('content').querySelectorAll('[data-goal-delete]').forEach(btn => {
      btn.addEventListener('click', () => removeGoal(Number(btn.dataset.goalDelete), goals));
    });
    $('content').querySelectorAll('[data-update-delete]').forEach(btn => {
      btn.addEventListener('click', () => removeGoalUpdate(Number(btn.dataset.updateDelete)));
    });
  }

  function openProgressDialog(goal) {
    clearPendingImages();
    const initialPct = Math.max(0, Math.min(100, Number(goal.progress || 0)));
    frameDialog(
      `Update progress — ${goal.title}`,
      `<div class="two-fields">
        <div class="field full">
          <p class="help" style="margin:0 0 8px">Current: <strong>${initialPct}%</strong> · ${esc(GOAL_STATUS_LABELS[goal.status] || goal.status)}</p>
          <label for="j-prog-num">Progress (%) *</label>
          <div class="progress-range-wrap">
            <input id="j-prog-range" type="range" min="0" max="100" step="5" value="${initialPct}" aria-label="Progress slider">
            <input id="j-prog-num" name="progress" type="number" min="0" max="100" step="1" required value="${initialPct}">
          </div>
          <div class="progress-presets">
            ${[25, 50, 75, 100].map(pct => `<button type="button" class="mini-button" data-preset="${pct}">${pct}%</button>`).join('')}
          </div>
        </div>
        <div class="field full">
          <fieldset class="kind-fieldset">
            <legend>Status *</legend>
            <div class="kind-radio-group">
              ${GOAL_STATUSES.map(([value, label]) => `
                <label class="kind-radio-option">
                  <input type="radio" name="status" value="${esc(value)}" ${value === goal.status ? 'checked' : ''} required>
                  <span>${esc(label)}</span>
                </label>
              `).join('')}
            </div>
          </fieldset>
        </div>
        <div class="field">
          <label for="j-prog-date">Date *</label>
          <input id="j-prog-date" name="recorded_date" type="date" required value="${today()}">
        </div>
        <div class="field full">
          <label for="j-prog-learned">What did you learn or accomplish toward this goal? *</label>
          <textarea id="j-prog-learned" name="learned" required maxlength="2000" placeholder="Key lessons, breakthroughs, challenges, or skills practiced…"></textarea>
        </div>
        <div class="field full">
          <div class="check">
            <input id="j-prog-log" name="log_to_journey" type="checkbox">
            <label for="j-prog-log">Also log as a Private 'Learned' entry in Yearly journey</label>
          </div>
          <p class="help">Progress % and learning check-ins stay private in /admin and are never shown on /journey.</p>
        </div>
      </div>`,
      'Save progress update'
    );

    const range = dialog.querySelector('#j-prog-range');
    const num = dialog.querySelector('#j-prog-num');
    function syncProgress(val, updateStatus) {
      const clamped = Math.max(0, Math.min(100, Number(val) || 0));
      range.value = String(clamped);
      num.value = String(clamped);
      if (updateStatus) {
        if (clamped === 100) {
          const r = dialog.querySelector('input[name="status"][value="achieved"]');
          if (r) r.checked = true;
        } else if (clamped > 0 && dialog.querySelector('input[name="status"]:checked')?.value === 'planned') {
          const r = dialog.querySelector('input[name="status"][value="in_progress"]');
          if (r) r.checked = true;
        }
      }
    }
    range.addEventListener('input', () => syncProgress(range.value, true));
    num.addEventListener('input', () => syncProgress(num.value, true));
    dialog.querySelectorAll('[data-preset]').forEach(btn => {
      btn.addEventListener('click', () => syncProgress(btn.dataset.preset, true));
    });

    dialog.querySelector('#journey-form').addEventListener('submit', async event => {
      event.preventDefault();
      const errorEl = dialog.querySelector('#j-error');
      const submitBtn = dialog.querySelector('#j-submit');
      busy = true;
      submitBtn.disabled = true;
      errorEl.textContent = '';
      try {
        const form = new FormData(event.target);
        const payload = {
          recorded_date: String(form.get('recorded_date') || today()),
          progress: Number(form.get('progress')),
          status: String(form.get('status') || goal.status),
          learned: String(form.get('learned') || ''),
          log_to_journey: dialog.querySelector('#j-prog-log').checked ? 1 : 0,
        };
        const res = await api(`/api/journey/goals/${goal.id}/updates`, { method: 'POST', body: JSON.stringify(payload) });
        dialog.close();
        notice(res.journey_entry_id ? 'Progress updated and logged as a Private entry in Yearly journey.' : 'Progress update saved.');
        data = await api('/api/journey');
        renderCurrentView();
      } catch (error) {
        errorEl.textContent = error.message;
      } finally {
        busy = false;
        submitBtn.disabled = false;
      }
    });
  }

  async function removeGoalUpdate(updateId) {
    if (!confirm('Delete this learning update? The goal’s current progress % will not be changed.')) return;
    try {
      await api(`/api/journey/goal-updates/${updateId}`, { method: 'DELETE' });
      notice('Progress update deleted.');
      data = await api('/api/journey');
      renderCurrentView();
    } catch (error) {
      notice(error.message);
    }
  }

  function openGoalDialog(goal) {
    clearPendingImages();
    const yearValue = goal?.year || selectedYear;
    const activeStatus = goal?.status || 'planned';
    const progressValue = goal?.progress ?? (activeStatus === 'achieved' ? 100 : 0);
    const isPublished = goal ? Boolean(goal.published) : false;

    frameDialog(
      goal ? 'Review / edit year goal' : 'Add year goal',
      `<div class="two-fields">
        <div class="field full">
          <label for="j-goal-title">Goal title *</label>
          <input id="j-goal-title" name="title" type="text" required maxlength="160" value="${esc(goal?.title || '')}" placeholder="e.g. Ship 2 open-source tools">
        </div>
        <div class="field">
          <label for="j-goal-year">Year *</label>
          <input id="j-goal-year" name="year" type="number" min="1990" max="2100" required value="${esc(yearValue)}">
        </div>
        <div class="field">
          <label for="j-goal-category">Category (optional)</label>
          <input id="j-goal-category" name="category" type="text" maxlength="60" value="${esc(goal?.category || '')}" placeholder="Career, Learning, Health…">
        </div>
        <div class="field full">
          <label for="j-goal-target">Target / success criteria (optional)</label>
          <textarea id="j-goal-target" name="target" maxlength="1000" placeholder="How will you know at year end that this goal succeeded?">${esc(goal?.target || '')}</textarea>
        </div>
        <div class="field full">
          <fieldset class="kind-fieldset">
            <legend>Status *</legend>
            <div class="kind-radio-group">
              ${GOAL_STATUSES.map(([value, label]) => `
                <label class="kind-radio-option">
                  <input type="radio" name="status" value="${esc(value)}" ${value === activeStatus ? 'checked' : ''} required>
                  <span>${esc(label)}</span>
                </label>
              `).join('')}
            </div>
          </fieldset>
        </div>
        <div class="field">
          <label for="j-goal-progress">Progress (0–100%, private)</label>
          <input id="j-goal-progress" name="progress" type="number" min="0" max="100" step="1" value="${esc(progressValue)}">
        </div>
        <div class="field">
          <label for="j-goal-position">Display order</label>
          <input id="j-goal-position" name="position" type="number" min="0" max="999" required value="${esc(goal?.position ?? 0)}">
        </div>
        <div class="field full">
          <label for="j-goal-review">Year-end review note (optional)</label>
          <textarea id="j-goal-review" name="review" maxlength="3000" placeholder="What happened, what helped, and what would you do differently?">${esc(goal?.review || '')}</textarea>
        </div>
        <div class="field full">
          <div class="check">
            <input id="j-goal-published" name="published" type="checkbox" ${isPublished ? 'checked' : ''}>
            <label for="j-goal-published">Show this goal publicly on /journey</label>
          </div>
          <p class="help">New goals default to Private. Progress % and learning check-ins always stay private in /admin.</p>
        </div>
      </div>`,
      goal ? 'Save goal' : 'Add goal'
    );

    dialog.querySelector('#journey-form').addEventListener('submit', async event => {
      event.preventDefault();
      const errorEl = dialog.querySelector('#j-error');
      const submitBtn = dialog.querySelector('#j-submit');
      busy = true;
      submitBtn.disabled = true;
      errorEl.textContent = '';
      try {
        const form = new FormData(event.target);
        const payload = {
          year: Number(form.get('year')),
          title: String(form.get('title') || ''),
          category: String(form.get('category') || ''),
          target: String(form.get('target') || ''),
          status: String(form.get('status') || 'planned'),
          progress: form.get('progress') === '' ? 0 : Number(form.get('progress')),
          review: String(form.get('review') || ''),
          position: Number(form.get('position') || 0),
          published: dialog.querySelector('#j-goal-published').checked ? 1 : 0,
        };
        const path = goal ? `/api/journey/goals/${goal.id}` : '/api/journey/goals';
        await api(path, { method: goal ? 'PUT' : 'POST', body: JSON.stringify(payload) });
        selectedYear = payload.year;
        $('year').value = String(selectedYear);
        dialog.close();
        notice(goal ? 'Year goal updated.' : 'Year goal added.');
        data = await api('/api/journey');
        renderCurrentView();
      } catch (error) {
        errorEl.textContent = error.message;
      } finally {
        busy = false;
        submitBtn.disabled = false;
      }
    });
  }

  async function removeGoal(id, goals) {
    const goal = goals.find(item => item.id === id);
    if (!goal) return;
    if (!confirm(`Delete goal "${goal.title}" and its learning updates? This cannot be undone.`)) return;
    try {
      await api(`/api/journey/goals/${id}`, { method: 'DELETE' });
      notice('Year goal deleted.');
      data = await api('/api/journey');
      renderCurrentView();
    } catch (error) {
      notice(error.message);
    }
  }

  async function removeEntry(id, entries) {
    const entry = entries.find(item => item.id === id);
    if (!entry) return;
    if (!confirm(`Delete "${entry.title}"? This cannot be undone.`)) return;
    try {
      await api(`/api/journey/entries/${id}`, { method: 'DELETE' });
      notice('Journey entry deleted.');
      data = await api('/api/journey');
      render();
    } catch (error) {
      notice(error.message);
    }
  }

  return { open, openGoals, selectYear };
})();
