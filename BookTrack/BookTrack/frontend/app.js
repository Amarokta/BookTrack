'use strict';

/* BookTrack — клиентская часть (одностраничное приложение на чистом JavaScript). */

const GENRE_COLORS = {
  'Фантастика': '#1d5fa8',
  'Фэнтези': '#7a4bb8',
  'Детектив': '#374151',
  'Классика': '#8b5a2b',
  'Современная проза': '#c05621',
  'Приключения': '#0e7c6b',
  'Научпоп': '#577a14',
  'Антиутопия': '#a1306b',
  'Ужасы': '#7f1d1d',
};
const colorOf = (genre) => GENRE_COLORS[genre] || '#64748b';

const $app = document.getElementById('app');
let token = null;
try { token = localStorage.getItem('bt_token'); } catch (e) { /* хранилище недоступно */ }
let user = null;
let genres = [];
let authMode = 'login';
let recGenre = '';
const libState = { q: '', genre: '' };

/* ---------- вспомогательные функции ---------- */

const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
));
const truncate = (text, n) => (text.length > n ? text.slice(0, n).trimEnd() + '…' : text);

function toast(message, kind = '') {
  const el = document.createElement('div');
  el.className = 'toast ' + kind;
  el.textContent = message;
  document.getElementById('toasts').appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

function go(hash) {
  if (location.hash === hash) route(); else location.hash = hash;
}

function setSession(tok, u) {
  token = tok;
  user = u;
  try { localStorage.setItem('bt_token', tok); } catch (e) { /* не страшно */ }
}

function forgetSession() {
  token = null;
  user = null;
  try { localStorage.removeItem('bt_token'); } catch (e) { /* не страшно */ }
}

async function api(path, { method = 'GET', body } = {}) {
  const headers = {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = 'Bearer ' + token;
  let res;
  try {
    res = await fetch('/api' + path, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (e) {
    throw new Error('Нет связи с сервером. Проверьте, что приложение запущено.');
  }
  let data = null;
  try { data = await res.json(); } catch (e) { /* ответ без тела */ }
  if (!res.ok) {
    if (res.status === 401 && token && !path.startsWith('/auth/')) {
      forgetSession();
      history.replaceState(null, '', '#/login');
      route();
    }
    throw new Error((data && data.detail) || 'Не удалось выполнить запрос');
  }
  return data;
}

function showError(form, message) {
  const box = form.querySelector('.alert');
  box.textContent = message;
  box.hidden = false;
}

function genreOptions(selected, placeholder) {
  const first = `<option value="">${esc(placeholder)}</option>`;
  return first + genres.map((g) => (
    `<option value="${esc(g)}"${g === selected ? ' selected' : ''}>${esc(g)}</option>`
  )).join('');
}

function starsHtml(rating) {
  if (!rating) return '<span class="muted">Без оценки</span>';
  const on = '★'.repeat(rating);
  const off = '★'.repeat(5 - rating);
  return `<span class="stars" aria-label="Оценка ${rating} из 5">${on}<span class="off">${off}</span></span>`;
}

function bookCard(b) {
  const snippet = b.review ? `<p class="snippet">${esc(truncate(b.review, 140))}</p>` : '';
  return `<a class="book" href="#/book/${Number(b.id)}" style="--spine:${colorOf(b.genre)}">
    <h3>${esc(b.title)}</h3>
    <div class="author">${esc(b.author)}</div>
    ${snippet}
    <div class="row"><span class="badge">${esc(b.genre)}</span>${starsHtml(b.rating)}</div>
  </a>`;
}

/* Выбор оценки звёздами: возвращает функцию, которая отдаёт текущее значение. */
function ratingInput(host, initial) {
  let value = initial || null;
  host.innerHTML = [1, 2, 3, 4, 5].map((n) => (
    `<button type="button" class="star" data-v="${n}" aria-label="Оценка ${n} из 5">★</button>`
  )).join('') + '<button type="button" class="link" data-v="0">Убрать оценку</button>';
  const paint = () => host.querySelectorAll('.star').forEach((b) => {
    b.classList.toggle('on', Number(b.dataset.v) <= (value || 0));
  });
  host.addEventListener('click', (e) => {
    const btn = e.target.closest('button');
    if (!btn) return;
    const v = Number(btn.dataset.v);
    value = v === 0 ? null : v;
    paint();
  });
  paint();
  return () => value;
}

/* ---------- вход и регистрация ---------- */

function renderAuth() {
  const reg = authMode === 'register';
  $app.innerHTML = `
    <section class="panel auth">
      <div class="tabs" role="tablist">
        <button type="button" role="tab" id="tab-login" aria-selected="${!reg}">Вход</button>
        <button type="button" role="tab" id="tab-register" aria-selected="${reg}">Регистрация</button>
      </div>
      <h2>${reg ? 'Создайте личную библиотеку' : 'Войдите в свою библиотеку'}</h2>
      <p class="lead">${reg
        ? 'Понадобятся имя, email и пароль не короче 6 символов.'
        : 'Здесь хранятся ваши прочитанные книги, оценки и отзывы.'}</p>
      <form id="auth-form" novalidate>
        <p class="alert" role="alert" hidden></p>
        ${reg ? '<div class="field"><label for="f-name">Имя</label><input id="f-name" name="name" autocomplete="name"></div>' : ''}
        <div class="field"><label for="f-email">Email</label><input id="f-email" name="email" type="email" autocomplete="email"></div>
        <div class="field"><label for="f-pass">Пароль</label><input id="f-pass" name="password" type="password" autocomplete="${reg ? 'new-password' : 'current-password'}"></div>
        <button class="btn btn-primary" type="submit" style="width:100%">${reg ? 'Зарегистрироваться' : 'Войти'}</button>
      </form>
    </section>`;

  document.getElementById('tab-login').addEventListener('click', () => { authMode = 'login'; renderAuth(); });
  document.getElementById('tab-register').addEventListener('click', () => { authMode = 'register'; renderAuth(); });

  const form = document.getElementById('auth-form');
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    form.querySelector('.alert').hidden = true;
    const btn = form.querySelector('button[type="submit"]');
    btn.disabled = true;
    const fd = new FormData(form);
    const body = { email: fd.get('email'), password: fd.get('password') };
    if (reg) body.name = fd.get('name');
    try {
      const data = await api(reg ? '/auth/register' : '/auth/login', { method: 'POST', body });
      setSession(data.token, data.user);
      toast(reg ? data.message : 'Добро пожаловать, ' + data.user.name);
      go('#/library');
    } catch (err) {
      showError(form, err.message);
      btn.disabled = false;
    }
  });
}

/* ---------- моя библиотека ---------- */

async function renderLibrary() {
  $app.innerHTML = `
    <div class="page-head">
      <h1>Моя библиотека</h1>
      <a class="btn btn-primary" href="#/add">Добавить книгу</a>
    </div>
    <form id="filters" class="filters" role="search">
      <input type="search" id="q" placeholder="Название или автор" aria-label="Поиск по названию или автору" value="${esc(libState.q)}">
      <select id="g" aria-label="Жанр">${genreOptions(libState.genre, 'Все жанры')}</select>
      <button class="btn" type="submit">Найти</button>
      <button class="btn btn-ghost" type="button" id="reset">Сбросить</button>
    </form>
    <div id="list"></div>`;

  const list = document.getElementById('list');
  const load = async () => {
    const params = new URLSearchParams();
    if (libState.q) params.set('q', libState.q);
    if (libState.genre) params.set('genre', libState.genre);
    const qs = params.toString();
    const books = await api('/books' + (qs ? '?' + qs : ''));
    if (books.length) {
      list.innerHTML = `<div class="grid">${books.map(bookCard).join('')}</div>`;
    } else if (qs) {
      list.innerHTML = '<div class="empty"><h2>Ничего не найдено</h2><p>Измените запрос или сбросьте фильтры.</p></div>';
    } else {
      list.innerHTML = `<div class="empty"><h2>Список пуст</h2>
        <p>Добавьте первую прочитанную книгу — она появится здесь.</p>
        <a class="btn btn-primary" href="#/add">Добавить книгу</a></div>`;
    }
  };

  document.getElementById('filters').addEventListener('submit', (e) => {
    e.preventDefault();
    libState.q = document.getElementById('q').value.trim();
    libState.genre = document.getElementById('g').value;
    safe(load);
  });
  document.getElementById('reset').addEventListener('click', () => {
    libState.q = '';
    libState.genre = '';
    renderLibrary().catch(showFatal);
  });
  await load();
}

/* ---------- добавление книги ---------- */

function renderAdd() {
  $app.innerHTML = `
    <div class="narrow">
      <a href="#/library" class="muted">← К списку</a>
      <h1 style="margin:8px 0 18px">Добавить книгу</h1>
      <form id="add-form" class="panel" novalidate>
        <p class="alert" role="alert" hidden></p>
        <div class="field"><label for="a-title">Название</label><input id="a-title" name="title"></div>
        <div class="field"><label for="a-author">Автор</label><input id="a-author" name="author"></div>
        <div class="field"><label for="a-genre">Жанр</label><select id="a-genre" name="genre">${genreOptions('', 'Выберите жанр')}</select></div>
        <div class="field"><label for="a-desc">Описание (необязательно)</label><textarea id="a-desc" name="description"></textarea></div>
        <div class="field"><label>Оценка (необязательно)</label><div class="rating-input" id="a-rating"></div></div>
        <div class="field"><label for="a-review">Отзыв (необязательно)</label><textarea id="a-review" name="review"></textarea></div>
        <div class="actions">
          <button class="btn btn-primary" type="submit">Сохранить</button>
          <a class="btn" href="#/library">Отмена</a>
        </div>
      </form>
    </div>`;
  const getRating = ratingInput(document.getElementById('a-rating'), null);
  const form = document.getElementById('add-form');
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    form.querySelector('.alert').hidden = true;
    const btn = form.querySelector('button[type="submit"]');
    btn.disabled = true;
    const fd = new FormData(form);
    try {
      await api('/books', {
        method: 'POST',
        body: {
          title: fd.get('title'),
          author: fd.get('author'),
          genre: fd.get('genre'),
          description: fd.get('description'),
          rating: getRating(),
          review: fd.get('review'),
        },
      });
      toast('Книга сохранена');
      go('#/library');
    } catch (err) {
      showError(form, err.message);
      btn.disabled = false;
    }
  });
}

/* ---------- страница книги ---------- */

async function renderBook(id) {
  const book = await api('/books/' + encodeURIComponent(id));
  $app.innerHTML = `
    <div class="narrow">
      <a href="#/library" class="muted">← К списку</a>
      <div class="book-head" style="--spine:${colorOf(book.genre)};margin-top:12px">
        <h1>${esc(book.title)}</h1>
        <div class="author">${esc(book.author)}</div>
        <span class="badge" style="--spine:${colorOf(book.genre)}">${esc(book.genre)}</span>
      </div>
      ${book.description ? `<p>${esc(book.description)}</p>` : ''}
      <form id="book-form" class="panel" novalidate>
        <p class="alert" role="alert" hidden></p>
        <div class="field"><label>Ваша оценка</label><div class="rating-input" id="b-rating"></div></div>
        <div class="field"><label for="b-review">Ваш отзыв</label>
          <textarea id="b-review" name="review" placeholder="Что вам запомнилось в этой книге?">${esc(book.review)}</textarea></div>
        <div class="actions">
          <button class="btn btn-primary" type="submit">Сохранить</button>
          <button class="btn btn-danger" type="button" id="delete">Удалить книгу</button>
        </div>
      </form>
    </div>`;
  const getRating = ratingInput(document.getElementById('b-rating'), book.rating);
  const form = document.getElementById('book-form');
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    form.querySelector('.alert').hidden = true;
    try {
      await api('/books/' + book.id, {
        method: 'PATCH',
        body: { rating: getRating(), review: document.getElementById('b-review').value },
      });
      toast('Изменения сохранены');
    } catch (err) {
      showError(form, err.message);
    }
  });
  document.getElementById('delete').addEventListener('click', async () => {
    if (!confirm('Удалить книгу «' + book.title + '» из списка?')) return;
    try {
      await api('/books/' + book.id, { method: 'DELETE' });
      toast('Книга удалена');
      go('#/library');
    } catch (err) {
      showError(form, err.message);
    }
  });
}

/* ---------- рекомендации ---------- */

async function renderRecommend() {
  $app.innerHTML = `
    <div class="page-head"><h1>Рекомендации</h1></div>
    <p class="lead" id="rec-lead"></p>
    <div class="chips" id="chips"></div>
    <div id="rec-list"></div>`;

  const chips = document.getElementById('chips');
  const options = [['', 'Для меня'], ...genres.map((g) => [g, g])];
  chips.innerHTML = options.map(([value, label]) => (
    `<button type="button" class="chip" data-g="${esc(value)}" aria-pressed="${value === recGenre}">${esc(label)}</button>`
  )).join('');
  chips.addEventListener('click', (e) => {
    const chip = e.target.closest('.chip');
    if (!chip) return;
    recGenre = chip.dataset.g;
    renderRecommend().catch(showFatal);
  });

  const data = await api('/recommendations' + (recGenre ? '?genre=' + encodeURIComponent(recGenre) : ''));
  const lead = document.getElementById('rec-lead');
  if (data.mode === 'personal') {
    lead.textContent = 'Подобрано по вашим оценкам. Больше всего вам подходит: '
      + data.favorite_genres.slice(0, 3).join(', ') + '.';
  } else if (data.mode === 'genre') {
    lead.textContent = 'Книги жанра «' + recGenre + '», которые вы ещё не читали.';
  } else {
    lead.textContent = 'Вы пока не добавили книг, поэтому вот подборка из разных жанров. '
      + 'Оцените несколько прочитанных книг — и советы станут точнее.';
  }

  const box = document.getElementById('rec-list');
  if (!data.items.length) {
    box.innerHTML = '<div class="empty"><h2>Новых книг не нашлось</h2><p>Выберите другой жанр выше.</p></div>';
    return;
  }
  box.innerHTML = '<div class="grid">' + data.items.map((item, i) => `
    <article class="book" style="--spine:${colorOf(item.genre)}">
      <h3>${esc(item.title)}</h3>
      <div class="author">${esc(item.author)}</div>
      <p class="snippet">${esc(item.description)}</p>
      <p class="reason">${esc(item.reason)}</p>
      <div class="row">
        <span class="badge">${esc(item.genre)}</span>
        <button class="btn" type="button" data-i="${i}">Добавить в прочитанное</button>
      </div>
    </article>`).join('') + '</div>';

  box.addEventListener('click', async (e) => {
    const btn = e.target.closest('button[data-i]');
    if (!btn) return;
    const item = data.items[Number(btn.dataset.i)];
    btn.disabled = true;
    try {
      await api('/books', {
        method: 'POST',
        body: { title: item.title, author: item.author, genre: item.genre, description: item.description },
      });
      toast('«' + item.title + '» добавлена в ваш список');
      btn.closest('.book').remove();
    } catch (err) {
      toast(err.message, 'error');
      btn.disabled = false;
    }
  });
}

/* ---------- статистика ---------- */

async function renderStats() {
  const s = await api('/stats');
  if (!s.total) {
    $app.innerHTML = `<div class="page-head"><h1>Статистика чтения</h1></div>
      <div class="empty"><h2>Пока нечего считать</h2>
      <p>Добавьте прочитанные книги, и здесь появятся цифры и распределение по жанрам.</p>
      <a class="btn btn-primary" href="#/add">Добавить книгу</a></div>`;
    return;
  }
  const max = Math.max(...s.by_genre.map((x) => x.count));
  $app.innerHTML = `
    <div class="page-head"><h1>Статистика чтения</h1></div>
    <div class="stat-cards">
      <div class="stat-card"><div class="num">${s.total}</div><div class="muted">прочитано книг</div></div>
      <div class="stat-card"><div class="num">${s.average_rating ?? '—'}</div><div class="muted">средняя оценка</div></div>
      <div class="stat-card"><div class="num">${s.reviews}</div><div class="muted">книг с отзывом</div></div>
    </div>
    <section class="panel">
      <h2 style="margin-bottom:16px">Книги по жанрам</h2>
      <div class="bars">${s.by_genre.map((x) => `
        <div class="bar-row" style="--spine:${colorOf(x.genre)}">
          <span>${esc(x.genre)}</span>
          <div class="bar-track"><div class="bar-fill" style="width:${Math.round((x.count / max) * 100)}%"></div></div>
          <strong>${x.count}</strong>
        </div>`).join('')}</div>
    </section>`;
}

/* ---------- маршрутизация ---------- */

function showFatal(err) {
  $app.innerHTML = `<div class="empty"><h2>Что-то пошло не так</h2>
    <p>${esc(err.message)}</p><button class="btn" type="button" id="retry">Повторить</button></div>`;
  document.getElementById('retry').addEventListener('click', () => route());
}

function safe(fn) {
  return Promise.resolve().then(fn).catch(showFatal);
}

function updateChrome(name) {
  const logged = Boolean(user);
  document.getElementById('nav').hidden = !logged;
  document.getElementById('userbox').hidden = !logged;
  if (logged) document.getElementById('username').textContent = user.name;
  document.querySelectorAll('.nav a').forEach((a) => {
    const on = a.dataset.route === name || (name === 'book' && a.dataset.route === 'library')
      || (name === 'add' && a.dataset.route === 'library');
    a.classList.toggle('active', on);
    if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
}

async function route() {
  const parts = location.hash.replace(/^#\/?/, '').split('/');
  const name = parts[0] || 'library';
  updateChrome(name);
  window.scrollTo(0, 0);
  if (!user) return renderAuth();
  switch (name) {
    case 'library': return safe(renderLibrary);
    case 'add': return renderAdd();
    case 'book': return safe(() => renderBook(parts[1]));
    case 'recommend': return safe(renderRecommend);
    case 'stats': return safe(renderStats);
    default: return go('#/library');
  }
}

async function init() {
  try { genres = await api('/genres'); } catch (e) { genres = []; }
  if (token) {
    try { user = await api('/auth/me'); } catch (e) { forgetSession(); }
  }
  window.addEventListener('hashchange', route);
  document.getElementById('logout').addEventListener('click', async () => {
    try { await api('/auth/logout', { method: 'POST' }); } catch (e) { /* выходим в любом случае */ }
    forgetSession();
    go('#/login');
  });
  route();
}

init();
