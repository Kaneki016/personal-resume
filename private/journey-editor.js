/* Owner manager for Yearly Journey overviews and hybrid Public/Private entries. */
window.JourneyEditor = (() => {
  const KINDS = [
    ['learned', 'Learned'],
    ['done', 'Built & Done'],
    ['reflection', 'Reflection'],
  ];
  const KIND_LABELS = Object.fromEntries(KINDS);

  const dialog = document.createElement('dialog');
  dialog.id = 'journey-dialog';
  dialog.addEventListener('cancel', event => { if (busy) event.preventDefault(); });
  dialog.addEventListener('close', clearPendingImages);
  document.body.append(dialog);

  let data = { years: [], stats: {} };
  let selectedYear = Number($('year').value) || new Date().getFullYear();
  let kindFilter = 'all';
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
    };
  }

  async function open() {
    $('content').innerHTML =
      heading(
        'Yearly journey',
        'Record what you learned, built, and reflected on every year. Private entries stay owner-only.',
        '<div class="actions"><a href="/journey" target="_blank" rel="noopener">View public timeline ↗</a><button class="primary" type="button" id="journey-add-btn">+ Add entry</button></div>'
      ) +
      '<div class="panel"><p>Loading your yearly journey…</p></div>';
    try {
      data = await api('/api/journey');
      if (view !== 'journey') return;
      const topbarYear = Number($('year').value);
      if (topbarYear >= 1990 && topbarYear <= 2100) selectedYear = topbarYear;
      render();
    } catch (error) {
      if (view !== 'journey') return;
      $('content').innerHTML =
        heading('Yearly journey', 'Record what you learned, built, and reflected on every year.') +
        `<div class="panel"><p class="error">${esc(error.message)}</p><button type="button" id="journey-retry">Try again</button></div>`;
      $('journey-retry')?.addEventListener('click', open);
    }
  }

  function selectYear(year) {
    if (year >= 1990 && year <= 2100) {
      selectedYear = year;
      $('year').value = String(year);
    }
    if (view === 'journey') render();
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
        <span><strong>${stats.private_count || 0}</strong> private</span>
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
      `<div class="journey-admin-filters" role="group" aria-label="Filter entries">
        ${[['all', 'All'], ...KINDS, ['private', 'Private only']].map(([key, label]) => `<button type="button" class="filter-pill ${kindFilter === key ? 'active' : ''}" data-journey-filter="${key}" aria-pressed="${kindFilter === key}">${esc(label)}</button>`).join('')}
      </div>` +
      `<div class="journey-admin-list">${cardsHtml}</div>`;

    $('journey-add-btn')?.addEventListener('click', () => openEntryDialog());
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
      const encoded = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result.split(',')[1]);
        reader.onerror = () => reject(new Error('Could not read the image.'));
        reader.readAsDataURL(item.file);
      });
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

  return { open, selectYear };
})();
