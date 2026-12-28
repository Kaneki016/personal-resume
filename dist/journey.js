/* Year/type filtering and accessible native dialog lightbox for /journey. */
(() => {
  const timeline = document.getElementById('journey-timeline');
  if (timeline) {
    const yearButtons = [...document.querySelectorAll('[data-filter-year]')];
    const kindButtons = [...document.querySelectorAll('[data-filter-kind]')];
    const yearBlocks = [...document.querySelectorAll('.journey-year')];
    const entries = [...document.querySelectorAll('.journey-entry')];
    const status = document.getElementById('journey-status');
    const empty = document.getElementById('journey-empty');

    const params = new URLSearchParams(location.search);
    const validYears = new Set(yearButtons.map(btn => btn.dataset.filterYear));
    const validKinds = new Set(kindButtons.map(btn => btn.dataset.filterKind));
    let activeYear = validYears.has(params.get('year')) ? params.get('year') : 'all';
    let activeKind = validKinds.has(params.get('kind')) ? params.get('kind') : 'all';

    function updateUrl() {
      const next = new URLSearchParams();
      if (activeYear !== 'all') next.set('year', activeYear);
      if (activeKind !== 'all') next.set('kind', activeKind);
      const query = next.toString();
      history.replaceState(null, '', location.pathname + (query ? '?' + query : ''));
    }

    function applyFilter() {
      yearButtons.forEach(btn => btn.setAttribute('aria-pressed', String(btn.dataset.filterYear === activeYear)));
      kindButtons.forEach(btn => btn.setAttribute('aria-pressed', String(btn.dataset.filterKind === activeKind)));

      let shownEntries = 0;
      let shownGoals = 0;
      let shownYears = 0;

      for (const entry of entries) {
        const matchYear = activeYear === 'all' || entry.dataset.year === activeYear;
        const matchKind = activeKind !== 'goals' && (activeKind === 'all' || entry.dataset.kind === activeKind);
        const visible = matchYear && matchKind;
        entry.hidden = !visible;
        if (visible) shownEntries += 1;
      }

      for (const block of yearBlocks) {
        const matchYear = activeYear === 'all' || block.dataset.year === activeYear;
        const visibleEntries = block.querySelectorAll('.journey-entry:not([hidden])').length;
        const hasOverview = Boolean(block.querySelector('.journey-overview'));
        const goalsSection = block.querySelector('.journey-goals');
        const goalCount = goalsSection ? goalsSection.querySelectorAll('.journey-goal-item').length : 0;
        const showGoals = matchYear && goalsSection && (activeKind === 'all' || activeKind === 'goals');
        if (goalsSection) goalsSection.hidden = !showGoals;
        if (showGoals) shownGoals += goalCount;

        const visible = matchYear && (
          activeKind === 'all'
            ? (hasOverview || visibleEntries > 0 || goalCount > 0)
            : activeKind === 'goals'
              ? goalCount > 0
              : visibleEntries > 0
        );
        block.hidden = !visible;
        if (visible) shownYears += 1;
      }

      if (empty) empty.hidden = shownYears > 0;
      if (status) {
        const yearWord = shownYears === 1 ? 'year' : 'years';
        if (!shownYears) {
          status.textContent = activeKind === 'goals'
            ? 'No public goals match this filter.'
            : 'No public entries match this filter.';
        } else if (activeKind === 'goals') {
          status.textContent = `Showing ${shownGoals} ${shownGoals === 1 ? 'goal' : 'goals'} across ${shownYears} ${yearWord}.`;
        } else if (shownGoals > 0) {
          status.textContent = `Showing ${shownEntries} ${shownEntries === 1 ? 'entry' : 'entries'} and ${shownGoals} ${shownGoals === 1 ? 'goal' : 'goals'} across ${shownYears} ${yearWord}.`;
        } else {
          status.textContent = `Showing ${shownEntries} ${shownEntries === 1 ? 'entry' : 'entries'} across ${shownYears} ${yearWord}.`;
        }
      }
      updateUrl();
    }

    yearButtons.forEach(btn => btn.addEventListener('click', () => {
      activeYear = btn.dataset.filterYear;
      applyFilter();
    }));
    kindButtons.forEach(btn => btn.addEventListener('click', () => {
      activeKind = btn.dataset.filterKind;
      applyFilter();
    }));

    applyFilter();
  }

  // Photo lightbox using native <dialog> matching existing .project-gallery styles.
  const photoGroups = document.querySelectorAll('.journey-photos');
  if (!photoGroups.length) return;

  const dialog = document.createElement('dialog');
  dialog.className = 'project-gallery';
  dialog.setAttribute('closedby', 'any');
  dialog.setAttribute('aria-labelledby', 'journey-gallery-title');
  dialog.innerHTML =
    '<div class="gallery-header">' +
    '<div><h2 id="journey-gallery-title">Photos</h2><p id="journey-gallery-count" aria-live="polite"></p></div>' +
    '<button type="button" class="gallery-close" aria-label="Close photos">Close ×</button>' +
    '</div>' +
    '<div class="gallery-stage"><img id="journey-gallery-image" alt=""></div>' +
    '<div class="gallery-controls">' +
    '<button type="button" id="journey-gallery-prev">← Previous</button>' +
    '<a id="journey-gallery-original" target="_blank" rel="noopener noreferrer">Open full image ↗</a>' +
    '<button type="button" id="journey-gallery-next">Next →</button>' +
    '</div>' +
    '<div class="gallery-thumbnails" aria-label="Choose a photo"></div>';
  document.body.append(dialog);

  let currentTitle = '';
  let currentImages = [];
  let currentIndex = 0;

  function showPhoto(index) {
    currentIndex = index;
    const img = dialog.querySelector('#journey-gallery-image');
    img.src = currentImages[index];
    img.alt = `${currentTitle} — photo ${index + 1}`;
    dialog.querySelector('#journey-gallery-count').textContent = `Photo ${index + 1} of ${currentImages.length}`;
    dialog.querySelector('#journey-gallery-original').href = currentImages[index];
    dialog.querySelector('#journey-gallery-prev').disabled = index === 0;
    dialog.querySelector('#journey-gallery-next').disabled = index === currentImages.length - 1;
    dialog.querySelectorAll('.gallery-thumbnails button').forEach((button, i) => {
      button.setAttribute('aria-pressed', String(i === index));
    });
  }

  function openLightbox(title, images, startIndex) {
    currentTitle = title;
    currentImages = images;
    dialog.querySelector('#journey-gallery-title').textContent = title;
    const thumbs = dialog.querySelector('.gallery-thumbnails');
    thumbs.replaceChildren();
    images.forEach((src, i) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.setAttribute('aria-label', `Show photo ${i + 1}`);
      const img = document.createElement('img');
      img.src = src;
      img.alt = '';
      img.loading = 'lazy';
      btn.append(img);
      btn.addEventListener('click', () => showPhoto(i));
      thumbs.append(btn);
    });
    showPhoto(startIndex);
    dialog.showModal();
  }

  dialog.querySelector('.gallery-close').addEventListener('click', () => dialog.close());
  dialog.querySelector('#journey-gallery-prev').addEventListener('click', () => showPhoto(currentIndex - 1));
  dialog.querySelector('#journey-gallery-next').addEventListener('click', () => showPhoto(currentIndex + 1));
  dialog.addEventListener('keydown', event => {
    if (event.key === 'ArrowLeft' && currentIndex > 0) {
      event.preventDefault();
      showPhoto(currentIndex - 1);
    }
    if (event.key === 'ArrowRight' && currentIndex < currentImages.length - 1) {
      event.preventDefault();
      showPhoto(currentIndex + 1);
    }
  });

  if (!('closedBy' in HTMLDialogElement.prototype)) {
    const outside = event => {
      const rect = dialog.getBoundingClientRect();
      return event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom;
    };
    let pressedOutside = false;
    dialog.addEventListener('pointerdown', event => { pressedOutside = outside(event); });
    dialog.addEventListener('pointerup', event => { if (pressedOutside && outside(event)) dialog.close(); });
  }

  photoGroups.forEach(group => {
    const title = group.dataset.galleryTitle || 'Photos';
    const buttons = [...group.querySelectorAll('.journey-photo-btn')];
    const images = buttons.map(btn => btn.dataset.photoSrc);
    buttons.forEach((btn, idx) => {
      btn.addEventListener('click', () => openLightbox(title, images, idx));
    });
  });
})();
