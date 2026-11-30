const status = document.querySelector('[role="status"]');
async function request(path, data) {
  const response = await fetch('/admin/api/' + path, data === undefined ? {} : {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Editor-Request': '1'},
    body: JSON.stringify(data),
  });
  const result = await response.json();
  if (!response.ok) throw Error(result.error || '요청을 처리하지 못했어요.');
  return result;
}
function handle(form, action) {
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const submit = form.querySelector('button[type="submit"]');
    submit.disabled = true;
    try { await action(Object.fromEntries(new FormData(form))); }
    catch (error) { status.textContent = error.message; }
    finally { submit.disabled = false; }
  });
}
const login = document.querySelector('#login-form');
const password = document.querySelector('#password-form');
const logout = document.querySelector('#logout');
if (login) handle(login, async data => {
  await request('login', data);
  location.assign('/blog/');
});
if (password) handle(password, async data => {
  if (data.new !== data.confirm) throw Error('새 비밀번호와 확인이 달라요.');
  await request('password', {current: data.current, new: data.new});
  password.reset();
  status.textContent = '비밀번호를 변경했어요. 다른 로그인 세션은 종료됐어요.';
});
if (logout) logout.addEventListener('click', async () => {
  try {
    await request('logout', {});
    location.assign('/blog/');
  } catch (error) { status.textContent = error.message; }
});
const traffic = document.querySelector('#traffic');
if (traffic) request('traffic').then(({days}) => {
  const nodes = Object.entries(days).map(([date, views]) => {
    const row = document.createElement('tr');
    for (const value of [date, Number(views).toLocaleString('ko-KR')]) {
      const cell = document.createElement('td');
      cell.textContent = value;
      row.append(cell);
    }
    return row;
  });
  traffic.replaceChildren(...nodes);
}).catch(error => { status.textContent = error.message; });