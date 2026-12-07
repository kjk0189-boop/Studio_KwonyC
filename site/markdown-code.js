(() => {
  function keywords(words) {
    return new RegExp('(?<![\\p{L}\\p{N}_])(?:' + words.trim().split(/\s+/).join('|') + ')(?![\\p{L}\\p{N}_])', 'u');
  }

  function grammar(rules, flags) {
    return new RegExp(rules.map(([kind, pattern]) => '(?<' + kind + '>' + pattern.source + ')').join('|'), flags);
  }

  const python = grammar([
    ['comment', /#[^\n]*/],
    ['string', /(?:\b(?:[rR][bBfF]|[bBfF][rR]|[brufBRUF]))?(?:"""(?:[^"\\]|"(?!"")|\\[\s\S])*(?:"""|$)|'''(?:[^'\\]|'(?!'')|\\[\s\S])*(?:'''|$)|"(?:[^"\\\n]|\\[^\n])*(?:"|(?=\n|$))|'(?:[^'\\\n]|\\[^\n])*(?:'|(?=\n|$)))/],
    ['keyword', keywords(
      'False None True and as assert async await break case class continue def del elif else except finally for from '
      + 'global if import in is lambda match nonlocal not or pass raise return try while with yield',
    )],
    ['number', /(?<![\w.])(?:0(?:[xX][\da-fA-F_]+|[oO][0-7_]+|[bB][01_]+)|(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?\d[\d_]*)?)[jJ]?(?!\w)/],
    ['function', /(?<![\p{L}\p{N}_])[\p{L}_][\p{L}\p{N}_]*(?=[ \t]*\()/],
  ], 'gu');

  const sql = grammar([
    ['comment', /--[^\n]*|#[^\n]*|\/\*(?:[^*]|\*(?!\/))*(?:\*\/|$)/],
    ['string', /'(?:''|\\[\s\S]|[^'\\])*(?:'|$)|"(?:""|\\[\s\S]|[^"\\])*(?:"|$)|\x60(?:\x60\x60|[^\x60])*(?:\x60|$)/],
    ['keyword', keywords(
      'ADD ALL ALTER AND AS ASC BETWEEN BY CASE CHECK COLUMN COMMIT CONSTRAINT CREATE CROSS DATABASE DEFAULT DELETE '
      + 'DESC DISTINCT DROP ELSE END EXISTS FALSE FOREIGN FROM FULL GROUP HAVING IF IN INDEX INNER INSERT INTO IS JOIN '
      + 'KEY LEFT LIKE LIMIT NOT NULL OFFSET ON OR ORDER OUTER OVER PARTITION PRIMARY REFERENCES RIGHT ROLLBACK '
      + 'SELECT SET TABLE THEN TRUE TRUNCATE UNION UNIQUE UPDATE USE VALUES VIEW WHEN WHERE WITH',
    )],
    ['number', /(?<![\w.])(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?(?!\w)/],
    ['function', /(?<![\p{L}\p{N}_])[\p{L}_][\p{L}\p{N}_]*(?=[ \t]*\()/],
  ], 'giu');

  const languages = new Map([
    ['python', python], ['py', python], ['python3', python],
    ['sql', sql], ['mysql', sql], ['sqlite', sql],
  ]);
  const fenceLine = /^ {0,3}(\x60{3,}|~{3,})([^\n]*)$/gm;

  function decorate(source, pattern) {
    const result = document.createDocumentFragment();
    let offset = 0;
    for (const match of source.matchAll(pattern)) {
      const kind = Object.keys(match.groups).find(name => match.groups[name] !== undefined);
      const token = document.createElement('span');
      token.className = 'md-token-' + kind;
      token.textContent = match[0];
      result.append(source.slice(offset, match.index), token);
      offset = match.index + match[0].length;
    }
    result.append(source.slice(offset));
    return result;
  }

  function markdown(source) {
    const result = document.createDocumentFragment();
    let offset = 0;
    let fence = '';
    let pattern;
    const appendCode = end => {
      const code = source.slice(offset, end);
      result.append(pattern ? decorate(code, pattern) : code);
    };
    for (const match of source.matchAll(fenceLine)) {
      const [line, marker, info] = match;
      const end = match.index + line.length;
      if (!fence) {
        result.append(source.slice(offset, end));
        fence = marker;
        pattern = languages.get(info.trim().split(/\s+/, 1)[0].toLowerCase());
        offset = end;
      } else if (marker[0] === fence[0] && marker.length >= fence.length && /^[ \t]*$/.test(info)) {
        appendCode(match.index);
        result.append(line);
        offset = end;
        fence = '';
      }
    }
    if (fence) appendCode(source.length);
    else result.append(source.slice(offset));
    return result;
  }

  function highlightBlocks(root) {
    if (!root) return;
    for (const code of root.querySelectorAll('pre > code[data-language]')) {
      const pattern = languages.get(code.dataset.language);
      if (pattern) code.replaceChildren(decorate(code.textContent, pattern));
    }
  }

  window.KwonycMarkdownCode = { markdown, highlightBlocks };
  highlightBlocks(document.querySelector('.blog-article'));
})();
