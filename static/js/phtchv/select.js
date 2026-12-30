// Select photos in an album's grid and tag them all at once.
// Indentation: 2 spaces. Docs in English.
//
// templates/album/select_bar.html: [data-ph-select-toggle] switches select
// mode. In it, a click on a grid item ([data-photo-token]) selects it
// instead of opening the photo; shift-click selects the range from the
// last click. The bar's picker forms (cmnsd.js pickers, action tag_photos)
// get the selected tokens in their [data-ph-select-photos] just before
// they're sent. Esc leaves select mode. The selection stays after tagging:
// add an artist and a tag to the same set.

const root = document.querySelector('[data-ph-select]');

if (root) {
  const bar = root.querySelector('[data-ph-select-bar]');
  const start = root.querySelector('.ph-select__start');
  const counter = root.querySelector('[data-ph-select-count]');
  const items = () => [...document.querySelectorAll('.ph-photo-grid [data-photo-token]')];
  let selecting = false;
  let last = null;

  const selected = () => items().filter((item) => item.classList.contains('is-selected'));

  function update() {
    counter.textContent = selected().length;
  }

  function setMode(on) {
    selecting = on;
    document.body.classList.toggle('ph-selecting', on);
    bar.hidden = !on;
    start.hidden = on;
    if (!on) {
      items().forEach((item) => item.classList.remove('is-selected'));
      last = null;
    }
    update();
  }

  function mark(item, on) {
    item.classList.toggle('is-selected', on);
    item.setAttribute('aria-pressed', on ? 'true' : 'false');
  }

  root.addEventListener('click', (event) => {
    if (event.target.closest('[data-ph-select-toggle]')) setMode(!selecting);
    else if (event.target.closest('[data-ph-select-all]')) { items().forEach((item) => mark(item, true)); update(); }
    else if (event.target.closest('[data-ph-select-none]')) { items().forEach((item) => mark(item, false)); update(); }
  });

  document.addEventListener('click', (event) => {
    if (!selecting) return;
    const item = event.target.closest('.ph-photo-grid [data-photo-token]');
    if (!item) return;
    event.preventDefault();
    const all = items();
    if (event.shiftKey && last && last !== item) {
      const [from, to] = [all.indexOf(last), all.indexOf(item)].sort((a, b) => a - b);
      const on = last.classList.contains('is-selected');
      all.slice(from, to + 1).forEach((each) => mark(each, on));
    } else {
      mark(item, !item.classList.contains('is-selected'));
    }
    last = item;
    update();
  });

  // Before cmnsd.js sends a bar form (its submit listener bubbles), put the
  // selection in it.
  document.addEventListener('submit', (event) => {
    const field = event.target.querySelector && event.target.querySelector('[data-ph-select-photos]');
    if (field) field.value = selected().map((item) => item.dataset.photoToken).join(',');
  }, true);

  document.addEventListener('keydown', (event) => {
    if (selecting && event.key === 'Escape' && !/input|textarea|select/i.test(event.target.tagName)) setMode(false);
  });
}
