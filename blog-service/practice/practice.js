(() => {
  const root = document.getElementById('kw-coding');
  const get = selector => root.querySelector(selector);
  const index = get('[data-coding-index]');
  const practice = get('[data-practice-preview]');
  const details = get('[data-problem-detail]');
  const records = get('[data-record-dialog]');
  const practiceShell = get('#kw-refined');
  const topicSearch = get('[data-topic-search]');
  const level = get('[data-topic-level]');
  const kind = get('[data-topic-kind]');
  const topics = get('[data-topics]');
  const list = get('[data-topic-results]');
  const back = get('[data-back-index]');
  const buttons = [...get('[data-topic-sort]').querySelectorAll('[data-sort-field]')];
  const pager = get('[data-topic-pager]');
  const pages = [...pager.querySelectorAll('[data-page-step]')];
  const collator = new Intl.Collator('ko', { numeric: true, sensitivity: 'base' });
  const perPage = 10;
  let data = [];
  let progress = {};
  let user = null;
  let activeTopic = '';
  let current = null;
  let trigger = null;
  let pending = null;
  let practiceRevision = 0;
  let page = 0;
  let sortField = '';
  let direction = 1;
  let busy = false;

  function element(tag, className, text) {
    const item = document.createElement(tag);
    if (className) item.className = className;
    if (text !== undefined) item.textContent = text;
    return item;
  }

  function rubric(problem) {
    if (problem.kind === '객관식' || problem.kind === '빈칸 채우기') return '정답 100점 · 오답 0점';
    return '일반 테스트 60점 · 경계값 25점 · 코드 정리 15점' +
      (problem.mandatory ? ' · 필수 조건 위반 시 최대 60점' : '');
  }

  function rank(problem) {
    const state = progress[problem.id];
    return !state ? 0 : state.complete ? 2 : 1;
  }

  function row(problem) {
    const button = element('button', 'problem-row');
    button.type = 'button';
    button.dataset.problemId = problem.id;
    const main = element('span');
    main.append(element('span', 'name', problem.title), element('span', 'topic-note', problem.topic));
    const rankValue = rank(problem);
    const state = progress[problem.id];
    const status = rankValue === 0 ? '미풀이' : rankValue === 1 ? '제출 · ' + state.last + '점' : '완료 · ' + state.best + '점';
    const statusCell = element('span', 'status', status);
    statusCell.dataset.progress = problem.id;
    statusCell.dataset.status = rankValue === 2 ? '완료' : rankValue === 1 ? '제출' : '미풀이';
    button.append(main, element('span', 'difficulty', problem.level), element('span', 'secondary', problem.kind), statusCell);
    button.addEventListener('click', () => openProblem(problem, button));
    return button;
  }

  function render() {
    const terms = topicSearch.value.normalize('NFKC').toLocaleLowerCase().split(/[\s·/]+/).filter(Boolean);
    const matches = data.filter(problem => {
      const values = (problem.title + ' ' + problem.topic + ' ' + problem.skills).normalize('NFKC').toLocaleLowerCase();
      return (!activeTopic || problem.topic === activeTopic) && (!level.value || level.value === problem.level) &&
        (!kind.value || kind.value === problem.kind) && terms.every(term => values.includes(term));
    });
    const comparison = {
      title: (a,b) => collator.compare(a.title,b.title),
      level: (a,b) => Number(a.level) - Number(b.level),
      kind: (a,b) => collator.compare(a.kind,b.kind),
      status: (a,b) => rank(a) - rank(b)
    };
    if (sortField) matches.sort((a,b) => direction * comparison[sortField](a,b));
    const count = Math.max(1,Math.ceil(matches.length / perPage));
    page = Math.min(page,count - 1);
    const visible = matches.slice(page * perPage,(page + 1) * perPage).map(row);
    if (!visible.length) visible.push(element('p','empty','조건에 맞는 문제가 없어요.'));
    list.replaceChildren(...visible);
    get('[data-page-count]').textContent = matches.length + '문제' + (count > 1 ? ' · ' + (page + 1) + ' / ' + count + ' 페이지' : '');
    pages.forEach((button,i) => {
      button.hidden = count === 1;
      button.disabled = i === 0 ? page === 0 : page >= count - 1;
    });
  }

  function renderTopics() {
    for (const topic of ['',...new Set(data.map(problem => problem.topic))]) {
      const title = topic || '전체 주제';
      const button = element('button','topic-button',title);
      button.type = 'button';
      button.dataset.topic = topic;
      button.setAttribute('aria-pressed', String(topic === activeTopic));
      button.append(element('span','count',String(data.filter(problem => !topic || problem.topic === topic).length)));
      button.addEventListener('click', () => {
        activeTopic = topic;
        get('[data-topic-title]').textContent = title;
        for (const control of topics.querySelectorAll('button')) {
          control.setAttribute('aria-pressed',String(control === button));
        }
        page = 0;
        render();
      });
      topics.append(button);
    }
    get('[data-topic-title]').textContent = '전체 주제';
  }

  function openProblem(problem, button) {
    current = problem;
    trigger = button;
    for (const [field,text] of Object.entries({
      title:problem.title, meta:problem.topic + ' · ' + problem.level + ' · ' + problem.kind,
      summary:problem.summary, skills:problem.skills, difficulty:problem.level + ' · ' + problem.difficulty,
      requirements:problem.requirements, scoring:rubric(problem), sample:problem.sample
    })) get('[data-problem-' + field + ']').textContent = text;
    const state = progress[problem.id];
    const history = get('[data-problem-history]');
    history.hidden = !state;
    history.textContent = state ? '내 기록 · ' + state.attempts + '회 · 최근 ' + state.last + '점 · 최고 ' + state.best + '점' : '';
    details.showModal();
  }

  function renderExamples(problem) {
    get('[data-score-example]').hidden = !problem.preview;
    get('[data-general-example]').hidden = problem.preview;
    get('[data-practice-example-title]').textContent = problem.choices ? '문제 예시' : '입출력 예';
    if (problem.preview) return;
    const lines = problem.sample.trim().split('\n').filter(Boolean);
    const pairs = lines.map(line => line.split(' → '));
    const hasPairs = pairs.length > 0 && pairs.every(parts => parts.length === 2 && parts[0] && parts[1]);
    get('[data-example-label]').textContent = hasPairs ? '입력' : '예시';
    get('[data-example-source]').textContent = hasPairs ? pairs.map(parts => parts[0]).join('\n') : problem.sample;
    get('[data-example-output-box]').hidden = !hasPairs;
    get('[data-example-output]').textContent = hasPairs ? pairs.map(parts => parts[1]).join('\n') : '';
  }

  function renderPractice(problem) {
    practiceRevision += 1;
    get('[data-practice-title]').replaceChildren(document.createTextNode(problem.title), element('span', '', '.'));
    get('[data-practice-topic]').textContent = problem.topic;
    const difficulty = get('[data-practice-level]');
    difficulty.textContent = problem.level;
    difficulty.setAttribute('aria-label','난이도 ' + problem.level);
    get('[data-practice-kind]').textContent = problem.kind;
    get('[data-practice-summary]').textContent = problem.summary;
    get('[data-practice-requirements]').textContent = problem.requirements;
    get('[data-practice-scoring]').textContent = rubric(problem);
    renderExamples(problem);
    get('[data-choice-panel]').hidden = !problem.choices;
    const blank = get('[data-blank]');
    blank.disabled = problem.kind !== '빈칸 채우기';
    blank.value = '';
    get('[data-blank-panel]').hidden = blank.disabled;
    code.disabled = !problem.starter;
    code.value = problem.starter || '';
    get('[data-code-panel]').hidden = code.disabled;
    get('[data-code-hint]').textContent = problem.preview ? '예제 코드의 >와 >= 조건을 바꿔 결과를 비교할 수 있어요.' :
      '이 버전에서는 등록된 풀이 형태로 시범 채점할 수 있어요.';
    get('[data-sample-tools]').hidden = !problem.preview;
    get('[data-run]').hidden = !problem.preview;
    const fields = get('[data-choice-options]');
    fields.replaceChildren();
    if (problem.choices) {
      for (const choice of problem.choices) {
        const label = element('label');
        const radio = element('input');
        radio.type = 'radio';
        radio.name = 'answer';
        radio.required = true;
        radio.value = choice;
        label.append(radio,' ' + choice);
        fields.append(label);
      }
    }
    gradeBox.hidden = true;
    retry.hidden = true;
    title.textContent = problem.preview ? '실행 결과' : '채점 결과';
    resultText.textContent = problem.preview ? '예제나 직접 입력한 값으로 코드를 실행해 보세요.' :
      '답안을 제출하면 채점 결과를 확인할 수 있어요.';
    repaint();
  }

  async function api(action, payload) {
    const request = payload === undefined ? {} : {
      method:'POST', headers:{'Content-Type':'application/json','X-Kwonyc-Coding':'1'}, body:JSON.stringify(payload)
    };
    const response = await fetch('/coding/api/' + action, request);
    const body = await response.json();
    if (body.code === 'admin_required') location.assign('/admin/login/');
    if (!response.ok) throw Object.assign(new Error(body.error || '다시 시도해 주세요.'),{status:response.status,code:body.code});
    return body;
  }

  function setSession(result) {
    user = result.user || null;
    progress = result.progress || {};
    get('[data-open-record]').textContent = user ? user + ' · 내 기록' : '내 기록';
    get('[data-close-record]').hidden = !user;
    render();
  }

  function openRecord() {
    get('[data-record-result]').textContent = user ? '열린 기록 ID · ' + user : '';
    if (!records.open) records.showModal();
  }

  async function submitAnswer(problem, answer, display) {
    if (!answer.trim() || busy) return;
    if (!user) {
      pending = { problem, answer, display };
      openRecord();
      return;
    }
    busy = true;
    try {
      const result = await api('grade',{ problem:problem.id, answer });
      progress = result.progress;
      display(result.grade);
    } catch (error) {
      if (error.status === 401 && error.code !== 'admin_required') {
        setSession({});
        pending = { problem, answer, display };
        openRecord();
      } else display(null,error.message);
    } finally {
      busy = false;
    }
  }

  get('[data-record-form]').addEventListener('submit', async event => {
    event.preventDefault();
    if (busy) return;
    const credentials = Object.fromEntries(new FormData(event.target));
    credentials.mode = event.submitter?.value || 'resume';
    const message = get('[data-record-result]');
    busy = true;
    let request = null;
    try {
      setSession(await api('auth',credentials));
      request = pending;
      pending = null;
      event.target.reset();
      records.close();
    } catch (error) {
      message.textContent = error.message;
    } finally {
      busy = false;
    }
    if (request) await submitAnswer(request.problem,request.answer,request.display);
  });
  get('[data-open-record]').addEventListener('click',openRecord);
  get('[data-record-cancel]').addEventListener('click',() => records.close());
  records.addEventListener('close',() => { pending = null; get('[data-record-form]').reset(); });
  get('[data-close-record]').addEventListener('click',async () => {
    try { await api('logout',{}); setSession({}); }
    catch(error) { get('[data-page-message]').textContent = error.message; }
  });

  const code = get('[data-code]');
  const highlight = get('[data-highlight]');
  const score = get('[data-score]');
  const gradeBox = get('[data-grade]');
  const resultText = get('[data-result]');
  const retry = get('[data-retry]');
  const title = get('[data-result-title]');
  const syntax = /#[^\n]*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\b(?:def|class|import|from|as|return|for|while|if|elif|else|in|not|and|or|is|try|except|with|pass|raise|True|False|None)\b|\b\d+(?:\.\d+)?\b|[+\-*/<>=!]+|[A-Za-z_]\w*(?=\s*\()/g;
  const keywords = new Set('def class import from as return for while if elif else in not and or is try except with pass raise True False None'.split(' '));

  function repaint() {
    let last = 0;
    const fragment = document.createDocumentFragment();
    for (const match of code.value.matchAll(syntax)) {
      if (match.index > last) fragment.append(code.value.slice(last,match.index));
      const token = match[0];
      const kind = token.startsWith('#') ? 'comment' : /^['"]/.test(token) ? 'string' :
        keywords.has(token) ? 'keyword' : /^\d/.test(token) ? 'number' :
        /^[+\-*/<>=!]/.test(token) ? 'operator' : 'function';
      fragment.append(element('span','token-' + kind,token));
      last = match.index + token.length;
    }
    fragment.append(code.value.slice(last) + '\n');
    highlight.replaceChildren(fragment);
    alignHighlight();
  }

  function alignHighlight() {
    highlight.scrollTop = code.scrollTop;
    highlight.scrollLeft = code.scrollLeft;
  }

  function formatGrade(grade) {
    return '시범 채점 · ' + grade.score + '점 · ' + (grade.complete ? '완료' : '제출') +
      (grade.cap === null ? '' : ' · 필수 조건 위반으로 최대 ' + grade.cap + '점');
  }

  get('[data-start-problem]').addEventListener('click', () => {
    details.close();
    index.hidden = true;
    practice.hidden = false;
    renderPractice(current);
    back.focus();
  });
  get('[data-close-detail]').addEventListener('click',() => details.close());
  back.addEventListener('click', () => {
    practice.hidden = true;
    index.hidden = false;
    render();
    (list.querySelector('[data-problem-id="' + trigger.dataset.problemId + '"]') || topicSearch).focus();
  });
  get('[data-practice-form]').addEventListener('submit',event => {
    event.preventDefault();
    const revision = practiceRevision;
    submitAnswer(current,String(new FormData(event.target).get('answer') || ''),(grade,error) => {
      if (practice.hidden || revision !== practiceRevision) return;
      title.textContent = '시범 채점 결과';
      resultText.textContent = grade ? formatGrade(grade) : error;
      gradeBox.hidden = !grade;
      if (!grade) return;
      score.textContent = grade.score + ' / 100점';
      get('[data-detail]').replaceChildren(...grade.parts.map(part => {
        const cell = element('div','score-item',part.label);
        cell.append(element('strong',null,part.earned + ' / ' + part.max + '점'));
        return cell;
      }));
      retry.hidden = false;
    });
  });
  get('[data-run]').addEventListener('click', () => {
    title.textContent = '실행 결과';
    gradeBox.hidden = true;
    const match = code.value.trim().match(/^def solution\(scores, cutoff\):\s*return (?:(sorted)\(\s*)?\[score for score in scores if score (>=|>) cutoff\](\s*\))?$/);
    if (!match || Boolean(match[1]) !== Boolean(match[3])) {
      resultText.textContent = '현재 예제 실행은 이 함수의 비교 연산자와 정렬 형태를 지원해요.';
      return;
    }
    try {
      const values = JSON.parse(get('[data-scores]').value);
      const minimum = Number(get('[data-cutoff]').value);
      if (!Array.isArray(values) || !values.every(Number.isInteger) || !get('[data-cutoff]').value || !Number.isInteger(minimum)) throw new Error();
      const found = values.filter(value => match[2] === '>=' ? value >= minimum : value > minimum);
      resultText.textContent = '반환값 ' + JSON.stringify(match[1] ? found.sort((a,b) => a-b) : found);
    } catch {
      resultText.textContent = '점수 목록은 [79, 81, 80]처럼 쓰고 기준 점수에는 정수를 입력해 주세요.';
    }
  });
  retry.addEventListener('click',() => {
    renderPractice(current);
    resultText.textContent = '새 풀이를 시작했어요.';
    (current.choices ? get('[data-choice-options] input') : code.disabled ? get('[data-blank]') : code).focus();
  });
  code.addEventListener('input',repaint);
  code.addEventListener('scroll',alignHighlight);
  get('.code-surface').classList.add('enhanced');

  const themes = [...practiceShell.querySelectorAll('input[name="kw-refined-theme"]')];
  const font = get('[data-font-size]');
  function preferences(save) {
    const theme = themes.find(radio => radio.checked).value;
    practiceShell.dataset.theme = theme;
    practiceShell.style.setProperty('--body-size',font.value + 'px');
    get('[data-font-value]').textContent = font.value + 'px';
    font.setAttribute('aria-valuetext',font.value + '픽셀');
    if (save) try { localStorage.setItem('kwonyc-editor',JSON.stringify({theme,size:font.value})); } catch {}
  }
  try {
    const saved = JSON.parse(localStorage.getItem('kwonyc-editor') || '{}');
    for (const theme of themes) if (theme.value === saved.theme) theme.checked = true;
    if (Number(saved.size) >= 13 && Number(saved.size) <= 22) font.value = saved.size;
  } catch {}
  preferences(false);
  themes.forEach(radio => radio.addEventListener('change',() => preferences(true)));
  font.addEventListener('input',() => preferences(true));

  for (const button of buttons) {
    const field = button.dataset.sortField;
    const label = button.childNodes[0].textContent.trim();
    button.dataset.label = label;
    button.addEventListener('click',() => {
      direction = sortField === field && direction === 1 ? -1 : 1;
      sortField = field;
      for (const control of buttons) {
        const glyph = control.querySelector('[data-sort-icon]');
        if (button === control) {
          control.dataset.direction = direction === 1 ? 'asc' : 'desc';
          glyph.textContent = direction === 1 ? '↑' : '↓';
          control.setAttribute('aria-label', label + (direction === 1 ? ' 오름차순 정렬 중' : ' 내림차순 정렬 중'));
        } else {
          delete control.dataset.direction;
          glyph.textContent = '↕';
          control.setAttribute('aria-label',control.dataset.label + ' 오름차순으로 정렬');
        }
      }
      page = 0;
      render();
    });
  }
  const resetPage = () => { page = 0; render(); };
  topicSearch.addEventListener('input',resetPage);
  [kind,level].forEach(field => field.addEventListener('change',resetPage));
  pages.forEach(button => button.addEventListener('click',() => {
    page += Number(button.dataset.pageStep);
    render();
    list.querySelector('button')?.focus();
  }));
  async function initialize() {
    const message = get('[data-page-message]');
    try {
      const response = await fetch('/coding/problems.json?v=20261203-admin');
      if (response.status === 401) {
        location.assign('/admin/login/');
        return;
      }
      if (!response.ok) throw new Error();
      data = await response.json();
      renderTopics();
      render();
      message.textContent = '';
    } catch {
      message.textContent = '문제를 불러오지 못했어요. 페이지를 새로고침해 주세요.';
      return;
    }
    try { setSession(await api('session')); }
    catch { message.textContent = '문제는 열 수 있어요. 풀이 기록은 잠시 후 다시 시도해 주세요.'; }
  }
  initialize();
})();
