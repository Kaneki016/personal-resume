/* Progressive enhancement for server-rendered projects: accessible screenshot lightbox and image fallback. */
(() => {
  const buttons = [...document.querySelectorAll('.screenshots-button[data-project-images]')];

  document.querySelectorAll('.project-visual img').forEach(img => {
    img.addEventListener('error', () => {
      const visual = img.closest('.project-visual');
      if (!visual) return;
      const category = document.createElement('span');
      category.textContent = `${visual.dataset.projectIndex || '01'} / ${visual.dataset.projectCategory || 'Project'}`;
      const title = document.createElement('strong');
      title.textContent = visual.dataset.projectTitle || img.alt;
      visual.classList.add('project-type-cover');
      visual.replaceChildren(category, title);
    });
  });

  if (!buttons.length) return;

  const gallery = document.createElement('dialog');
  gallery.className = 'project-gallery';
  gallery.setAttribute('closedby', 'any');
  gallery.setAttribute('aria-labelledby', 'gallery-title');
  gallery.innerHTML =
    '<div class="gallery-header">' +
    '<div><h2 id="gallery-title">Project screenshots</h2><p id="gallery-count" aria-live="polite"></p></div>' +
    '<button type="button" class="gallery-close" aria-label="Close screenshots">Close ×</button>' +
    '</div>' +
    '<div class="gallery-stage"><img id="gallery-image" alt=""></div>' +
    '<div class="gallery-controls">' +
    '<button type="button" id="gallery-prev">← Previous</button>' +
    '<a id="gallery-original" target="_blank" rel="noopener noreferrer">Open full image ↗</a>' +
    '<button type="button" id="gallery-next">Next →</button>' +
    '</div>' +
    '<div class="gallery-thumbnails" aria-label="Choose a screenshot"></div>';
  document.body.append(gallery);

  let galleryTitle = 'Project screenshots';
  let galleryImages = [];
  let galleryIndex = 0;

  function showScreenshot(index) {
    galleryIndex = index;
    const img = gallery.querySelector('#gallery-image');
    img.src = galleryImages[index];
    img.alt = `${galleryTitle} — screenshot ${index + 1}`;
    gallery.querySelector('#gallery-count').textContent = `Screenshot ${index + 1} of ${galleryImages.length}`;
    gallery.querySelector('#gallery-original').href = galleryImages[index];
    gallery.querySelector('#gallery-prev').disabled = index === 0;
    gallery.querySelector('#gallery-next').disabled = index === galleryImages.length - 1;
    gallery.querySelectorAll('.gallery-thumbnails button').forEach((button, i) => {
      button.setAttribute('aria-pressed', String(i === index));
    });
  }

  function openGallery(title, images) {
    galleryTitle = title || 'Project screenshots';
    galleryImages = images;
    gallery.querySelector('#gallery-title').textContent = galleryTitle;
    const thumbnails = gallery.querySelector('.gallery-thumbnails');
    thumbnails.replaceChildren();
    images.forEach((src, index) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.setAttribute('aria-label', `Show screenshot ${index + 1}`);
      const img = document.createElement('img');
      img.src = src;
      img.alt = '';
      img.loading = 'lazy';
      button.append(img);
      button.addEventListener('click', () => showScreenshot(index));
      thumbnails.append(button);
    });
    showScreenshot(0);
    gallery.showModal();
  }

  gallery.querySelector('.gallery-close').addEventListener('click', () => gallery.close());
  gallery.querySelector('#gallery-prev').addEventListener('click', () => showScreenshot(galleryIndex - 1));
  gallery.querySelector('#gallery-next').addEventListener('click', () => showScreenshot(galleryIndex + 1));
  gallery.addEventListener('keydown', event => {
    if (event.key === 'ArrowLeft' && galleryIndex > 0) {
      event.preventDefault();
      showScreenshot(galleryIndex - 1);
    }
    if (event.key === 'ArrowRight' && galleryIndex < galleryImages.length - 1) {
      event.preventDefault();
      showScreenshot(galleryIndex + 1);
    }
  });

  if (!('closedBy' in HTMLDialogElement.prototype)) {
    const outside = event => {
      const rect = gallery.getBoundingClientRect();
      return event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom;
    };
    let pressedOutside = false;
    gallery.addEventListener('pointerdown', event => { pressedOutside = outside(event); });
    gallery.addEventListener('pointerup', event => { if (pressedOutside && outside(event)) gallery.close(); });
  }

  buttons.forEach(button => {
    button.addEventListener('click', () => {
      let images = [];
      try { images = JSON.parse(button.dataset.projectImages || '[]'); } catch { images = []; }
      if (images.length) openGallery(button.dataset.projectTitle, images);
    });
  });
})();
