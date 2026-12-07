const form = document.querySelector('#editor');
const title = document.querySelector('#post-title');
const category = document.querySelector('#post-category');
const body = document.querySelector('#post-body');
const sourceMirror = document.querySelector('.markdown-source');
const markdownCode = window.KwonycMarkdownCode;
const previewTitle = document.querySelector('#published-title');
const previewCategory = document.querySelector('#published-category');
const previewBody = document.querySelector('#published-body');
const status = document.querySelector('#draft-status');
const summary = document.querySelector('#post-summary');
const previewSummary = document.querySelector('#published-summary');
const images = {};
const address = document.querySelector('#post-address');
const categoryPaths = {camp: 'ai-camp', life: 'life'};

const previewStatus = document.querySelector('#preview-status');
let previewTimer;
let previewRevision = 0;
let coloredSource;

function alignSourceMirror() {
  sourceMirror.style.width = body.clientWidth + 'px';
  sourceMirror.style.height = body.clientHeight + 'px';
  sourceMirror.scrollTop = body.scrollTop;
  sourceMirror.scrollLeft = body.scrollLeft;
}

function refreshSourceHighlight() {
  if (!markdownCode || coloredSource === body.value) return;
  coloredSource = body.value;
  sourceMirror.replaceChildren(markdownCode.markdown(coloredSource));
  if (coloredSource.endsWith('\n')) sourceMirror.append('\u200b');
  alignSourceMirror();
}

if (markdownCode) {
  sourceMirror.hidden = false;
  body.addEventListener('scroll', alignSourceMirror);
  body.addEventListener('compositionstart', () => { sourceMirror.hidden = true; });
  body.addEventListener('compositionend', () => {
    sourceMirror.hidden = false;
    refreshSourceHighlight();
    alignSourceMirror();
  });
  if (typeof ResizeObserver === 'function') new ResizeObserver(alignSourceMirror).observe(body);
  else window.addEventListener('resize', alignSourceMirror);
}

function schedulePreview() {
  const revision = ++previewRevision;
  clearTimeout(previewTimer);
  if (!body.value.trim()) {
    previewBody.textContent = '본문을 작성하면 여기에 표시됩니다.';
    previewStatus.textContent = '';
    return;
  }
  previewTimer = setTimeout(async () => {
    try {
      const result = await request('preview', {body: body.value, images: Object.keys(images)});
      if (revision !== previewRevision) return;
      // The server escapes raw HTML and renders both preview and public articles.
      previewBody.innerHTML = result.html;
      markdownCode?.highlightBlocks(previewBody);
      for (const image of previewBody.querySelectorAll('img[data-attachment]')) {
        image.src = images[image.dataset.attachment];
      }
      previewStatus.textContent = '';
    } catch (error) {
      if (revision === previewRevision) previewStatus.textContent = error.message;
    }
  }, 350);
}

let openedSlug = '';
let publishedAddress = '';

function refresh() {
  const expected = title.value.normalize('NFKC').toLowerCase().match(/[\p{L}\p{N}]+/gu)?.join('-').slice(0, 70).replace(/-+$/, '') || 'post';
  const slug = openedSlug || expected;
  const week = category.value === 'camp' && /^sk-네트웍스-family-ai-캠프-39기-([1-9][0-9]*)주차-회고$/.exec(slug)?.[1];
  const path = '/blog/' + categoryPaths[category.value] + '/' + (week ? 'SKN39_' + week : slug) + '/';
  address.textContent = publishedAddress ? decodeURI(publishedAddress) : path + ' (예상)';
  previewTitle.textContent = title.value || '제목 미리보기';
  previewCategory.textContent = category.selectedOptions[0].textContent;
  previewSummary.textContent = summary.value;
  refreshSourceHighlight();
  schedulePreview();
}

form.addEventListener('input', refresh);

function insertMarkdown(text) {
  const start = body.selectionStart;
  const end = body.selectionEnd;
  const before = start && body.value[start - 1] !== '\n' ? '\n' : '';
  body.setRangeText(before + text, start, end, 'end');
  body.focus();
  refresh();
}
const formats = {heading: '## 소제목\n', quote: '> 인용문\n', code: '```python\n# 코드\n```\n'};
for (const button of document.querySelectorAll('[data-format]')) {
  button.addEventListener('click', () => insertMarkdown(formats[button.dataset.format]));
}
const mdFile = document.querySelector('#md-file');
document.querySelector('#md-import').addEventListener('click', () => mdFile.click());
mdFile.addEventListener('change', async () => {
  const file = mdFile.files[0];
  if (!file) return;
  try {
    const content = await file.text();
    if (body.value && !window.confirm('현재 본문을 불러온 원고로 바꿀까요?')) return;
    body.value = content;
    if (!title.value) title.value = content.match(/^#\s+(.+)$/m)?.[1] || file.name.replace(/\.[^.]+$/, '');
    status.textContent = 'Markdown 원고를 불러왔어요.';
    refresh();
  } catch {
    status.textContent = '원고를 읽지 못했어요.';
  } finally {
    mdFile.value = '';
  }
});
const imageFile = document.querySelector('#image-file');
document.querySelector('#add-image').addEventListener('click', () => imageFile.click());
imageFile.addEventListener('change', () => {
  const file = imageFile.files[0];
  imageFile.value = '';
  if (!file) return;
  if (!['image/png','image/jpeg','image/webp','image/gif'].includes(file.type) || file.size > 1024 * 1024) {
    status.textContent = '1MB 이하 PNG, JPG, WebP, GIF를 사용할 수 있어요.';
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    const key = 'attachment-' + Date.now() + '-' + Math.random().toString(36).slice(2, 8);
    images[key] = reader.result;
    insertMarkdown('![' + file.name.replace(/[\[\]]/g, '') + '](' + key + ')\n');
    status.textContent = '사진을 본문에 추가했어요.';
  };
  reader.onerror = () => { status.textContent = '사진을 읽지 못했어요.'; };
  reader.readAsDataURL(file);
});


const savedPosts = document.querySelector('#saved-posts');
const publicLink = document.querySelector('#open-public');
const unpublish = document.querySelector('#unpublish');

async function request(path, data) {
  const options = data === undefined ? {} : {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Editor-Request': '1'},
    body: JSON.stringify(data),
  };
  const response = await fetch('/admin/api/' + path, options);
  if (response.status === 401) throw Error('관리자 로그인이 필요해요.');
  const result = await response.json();
  if (!response.ok) throw Error(result.error || '요청을 처리하지 못했어요.');
  return result;
}
function showPublic(url) {
  publicLink.hidden = !url;
  unpublish.hidden = !url;
  if (url) publicLink.href = url;
  publishedAddress = url || '';
  refresh();
}
async function loadList() {
  const posts = await request('posts');
  savedPosts.replaceChildren(new Option('새 글', ''), ...posts.map(post =>
    new Option((post.published ? '발행 · ' : '초안 · ') + post.title, post.slug)));
  savedPosts.value = openedSlug;
  return posts;
}
const controls = [...document.querySelectorAll('button')];
function operate(action) {
  return async () => {
    for (const control of controls) control.disabled = true;
    try { await action(); }
    catch (error) { status.textContent = error.message; }
    finally { for (const control of controls) control.disabled = false; }
  };
}
async function openPost(selected, confirmDiscard) {
  if (confirmDiscard && !window.confirm('현재 입력 내용을 선택한 원고로 바꿀까요?')) return;
  const saved = selected ? await request('posts/' + encodeURIComponent(selected)) : {};
  openedSlug = selected;
  title.value = saved.title || '';
  summary.value = saved.summary || '';
  category.value = saved.category || 'camp';
  body.value = saved.body || '';
  for (const name of Object.keys(images)) delete images[name];
  Object.assign(images, saved.images || {});
  const posts = await loadList();
  showPublic(posts.find(post => post.slug === openedSlug)?.url || null);
  status.textContent = openedSlug ? '저장한 원고를 열었어요.' : '새 글을 작성할 수 있어요.';
  refresh();
}
document.querySelector('#open-post').addEventListener('click', operate(() => openPost(savedPosts.value, true)));
async function save(action) {
  if (!form.reportValidity()) return;
  const usedImages = Object.fromEntries(Object.entries(images).filter(([key]) => body.value.includes('](' + key + ')')));
  const result = await request(action, {
    originalSlug: openedSlug, title: title.value, summary: summary.value,
    category: category.value, body: body.value, images: usedImages,
  });
  openedSlug = result.slug;
  showPublic(result.url);
  status.textContent = action === 'publish' ? 'Blog에 발행했어요.' : '초안을 서버에 저장했어요.';
  await loadList();
}
form.addEventListener('submit', (event) => {
  event.preventDefault();
  operate(() => save('save'))();
});
document.querySelector('#publish').addEventListener('click', operate(async () => {
  if (window.confirm('이 원고를 공개 Blog에 발행할까요?')) await save('publish');
}));
unpublish.addEventListener('click', operate(async () => {
  if (!window.confirm('블로그에서 글을 내릴까요? 저장한 초안은 남아요.')) return;
  await request('unpublish', {slug: openedSlug});
  showPublic(null);
  status.textContent = '공개 글을 내렸어요.';
  await loadList();
}));
const editPost = new URLSearchParams(location.search).get('post');
operate(() => editPost ? openPost(editPost, false) : loadList())();
refresh();

function exportMarkdown() {
  const postTitle = title.value.trim().replace(/[\r\n]+/g, ' ');
  const source = body.value;
  if (!source.trim()) {
    status.textContent = '내려받을 본문을 먼저 입력해 주세요.';
    return;
  }
  const hasTitle = /^\uFEFF?\s*#\s+\S/.test(source);
  const markdown = postTitle && !hasTitle ? '# ' + postTitle + '\n\n' + source : source;
  const filename = (postTitle.replace(/[<>:"/\\|?*\u0000-\u001f]/g, '-').replace(/[. ]+$/g, '').slice(0, 90) || 'blog-draft') + '.md';
  const url = URL.createObjectURL(new Blob([markdown], {type: 'text/markdown;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  status.textContent = 'Markdown 원고를 내려받았어요.';
}
document.querySelector('#md-export').addEventListener('click', exportMarkdown);
