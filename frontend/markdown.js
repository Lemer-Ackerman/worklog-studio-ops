/* Worklog Studio — XSS-Safe Markdown Renderer & Formatting Utilities
 * Zero external CDN dependencies. Escapes all raw HTML before applying formatting.
 */
(function (global) {
  'use strict';

  function escapeHtml(str) {
    if (str === null || str === undefined) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function sanitizeUrl(url) {
    const trimmed = String(url || '').trim();
    if (!trimmed) return '#';
    if (/^(https?:\/\/|mailto:|\/|#)/i.test(trimmed)) {
      return trimmed.replace(/"/g, '&quot;');
    }
    return '#';
  }

  function renderInline(rawText) {
    // rawText is ALREADY HTML-escaped
    const codeSpans = [];
    let text = rawText.replace(/`([^`\n]+)`/g, function (_, code) {
      const idx = codeSpans.length;
      codeSpans.push('<code class="md-inline-code">' + code + '</code>');
      return '\x00CODE' + idx + '\x00';
    });

    // Links [label](url)
    text = text.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, function (_, label, url) {
      const safe = sanitizeUrl(url.replace(/&amp;/g, '&'));
      const external = /^https?:\/\//i.test(safe);
      return (
        '<a href="' +
        safe +
        '"' +
        (external ? ' target="_blank" rel="noopener noreferrer"' : '') +
        '>' +
        label +
        '</a>'
      );
    });

    // Bold + Italic ***text***
    text = text.replace(/\*\*\*([^*]+)\*\*\*/g, '<strong><em>$1</em></strong>');
    // Bold **text** or __text__
    text = text.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
    text = text.replace(/__([^_\n]+)__/g, '<strong>$1</strong>');
    // Italic *text*
    text = text.replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, '$1<em>$2</em>');
    // Strikethrough ~~text~~
    text = text.replace(/~~([^~\n]+)~~/g, '<del>$1</del>');

    // Restore inline code spans
    text = text.replace(/\x00CODE(\d+)\x00/g, function (_, idx) {
      return codeSpans[Number(idx)] || '';
    });

    return text;
  }

  function parseTableRow(line) {
    let trimmed = line.trim();
    if (trimmed.startsWith('|')) trimmed = trimmed.slice(1);
    if (trimmed.endsWith('|')) trimmed = trimmed.slice(0, -1);
    return trimmed.split('|').map(function (c) {
      return c.trim();
    });
  }

  function isTableSeparator(line) {
    const trimmed = line.trim();
    if (!trimmed.includes('|') && !trimmed.includes('-')) return false;
    const cells = parseTableRow(trimmed);
    if (cells.length === 0) return false;
    return cells.every(function (cell) {
      return /^:?-{3,}:?$/.test(cell);
    });
  }

  function getColumnAlignments(line) {
    return parseTableRow(line).map(function (cell) {
      const left = cell.startsWith(':');
      const right = cell.endsWith(':');
      if (left && right) return 'center';
      if (right) return 'right';
      return 'left';
    });
  }

  function renderMarkdown(source) {
    if (!source || !String(source).trim()) return '';
    const normalized = String(source).replace(/\r\n?/g, '\n');

    // Step 1: Extract fenced code blocks before escaping so we can track them safely
    const codeBlocks = [];
    const withPlaceholders = normalized.replace(
      /^```([a-zA-Z0-9_+-]*)[ \t]*\n([\s\S]*?)^```[ \t]*$/gm,
      function (_, lang, code) {
        const idx = codeBlocks.length;
        codeBlocks.push({
          lang: (lang || 'text').trim(),
          code: code.replace(/\n$/, ''),
        });
        return '\x00FENCE_' + idx + '\x00';
      }
    );

    const lines = withPlaceholders.split('\n');
    const out = [];
    let i = 0;

    function flushParagraph(buf) {
      if (!buf.length) return;
      const html = buf
        .map(function (l) {
          return renderInline(escapeHtml(l));
        })
        .join('<br>');
      out.push('<p>' + html + '</p>');
      buf.length = 0;
    }

    const paraBuf = [];

    while (i < lines.length) {
      const line = lines[i];
      const trimmed = line.trim();

      // Fenced code placeholder
      const fenceMatch = trimmed.match(/^\x00FENCE_(\d+)\x00$/);
      if (fenceMatch) {
        flushParagraph(paraBuf);
        const block = codeBlocks[Number(fenceMatch[1])];
        if (block) {
          const safeLang = escapeHtml(block.lang || 'code');
          const safeCode = escapeHtml(block.code);
          out.push(
            '<div class="md-code-block">' +
              '<div class="md-code-head">' +
              '<span class="md-code-lang">' +
              safeLang +
              '</span>' +
              '<button type="button" class="md-code-copy" data-action="copy-code">复制代码</button>' +
              '</div>' +
              '<pre><code>' +
              safeCode +
              '</code></pre>' +
              '</div>'
          );
        }
        i += 1;
        continue;
      }

      // Blank line
      if (!trimmed) {
        flushParagraph(paraBuf);
        i += 1;
        continue;
      }

      // Horizontal rule
      if (/^([-*_])(\s*\1){2,}$/.test(trimmed)) {
        flushParagraph(paraBuf);
        out.push('<hr>');
        i += 1;
        continue;
      }

      // Headings # to ####
      const headingMatch = line.match(/^(#{1,4})\s+(.+?)\s*#*$/);
      if (headingMatch) {
        flushParagraph(paraBuf);
        const level = headingMatch[1].length;
        out.push(
          '<h' +
            level +
            '>' +
            renderInline(escapeHtml(headingMatch[2])) +
            '</h' +
            level +
            '>'
        );
        i += 1;
        continue;
      }

      // Blockquote
      if (/^\s*>\s?/.test(line)) {
        flushParagraph(paraBuf);
        const qLines = [];
        while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
          qLines.push(lines[i].replace(/^\s*>\s?/, ''));
          i += 1;
        }
        out.push(
          '<blockquote>' +
            qLines
              .map(function (ql) {
                return renderInline(escapeHtml(ql));
              })
              .join('<br>') +
            '</blockquote>'
        );
        continue;
      }

      // Table (header line + separator line)
      if (
        line.includes('|') &&
        i + 1 < lines.length &&
        isTableSeparator(lines[i + 1])
      ) {
        flushParagraph(paraBuf);
        const headers = parseTableRow(line);
        const aligns = getColumnAlignments(lines[i + 1]);
        i += 2;
        const rows = [];
        while (
          i < lines.length &&
          lines[i].trim() &&
          lines[i].includes('|') &&
          !/^\x00FENCE_\d+\x00$/.test(lines[i].trim())
        ) {
          rows.push(parseTableRow(lines[i]));
          i += 1;
        }
        let tbl = '<div class="md-table-wrap"><table class="md-table"><thead><tr>';
        headers.forEach(function (h, idx) {
          const align = aligns[idx] || 'left';
          tbl +=
            '<th style="text-align:' +
            align +
            '">' +
            renderInline(escapeHtml(h)) +
            '</th>';
        });
        tbl += '</tr></thead><tbody>';
        rows.forEach(function (row) {
          tbl += '<tr>';
          headers.forEach(function (_, idx) {
            const align = aligns[idx] || 'left';
            const cell = row[idx] !== undefined ? row[idx] : '';
            tbl +=
              '<td style="text-align:' +
              align +
              '">' +
              renderInline(escapeHtml(cell)) +
              '</td>';
          });
          tbl += '</tr>';
        });
        tbl += '</tbody></table></div>';
        out.push(tbl);
        continue;
      }

      // Unordered / Checklist list
      if (/^\s*[-*+]\s+/.test(line)) {
        flushParagraph(paraBuf);
        const items = [];
        let isChecklist = false;
        while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
          const indent = (lines[i].match(/^(\s*)/) || ['', ''])[1].length;
          const body = lines[i].replace(/^\s*[-*+]\s+/, '');
          const checkMatch = body.match(/^\[(x|X| )\]\s+(.*)$/);
          if (checkMatch) {
            isChecklist = true;
            const checked = checkMatch[1].toLowerCase() === 'x';
            items.push(
              '<li class="md-task-item' +
                (checked ? ' is-checked' : '') +
                (indent >= 2 ? ' is-nested' : '') +
                '">' +
                '<span class="md-check">' +
                (checked ? '✓' : '') +
                '</span>' +
                '<span>' +
                renderInline(escapeHtml(checkMatch[2])) +
                '</span></li>'
            );
          } else {
            items.push(
              '<li' +
                (indent >= 2 ? ' class="is-nested"' : '') +
                '>' +
                renderInline(escapeHtml(body)) +
                '</li>'
            );
          }
          i += 1;
        }
        out.push(
          '<ul' +
            (isChecklist ? ' class="md-checklist"' : '') +
            '>' +
            items.join('') +
            '</ul>'
        );
        continue;
      }

      // Ordered list
      if (/^\s*\d+\.\s+/.test(line)) {
        flushParagraph(paraBuf);
        const items = [];
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
          const indent = (lines[i].match(/^(\s*)/) || ['', ''])[1].length;
          const body = lines[i].replace(/^\s*\d+\.\s+/, '');
          items.push(
            '<li' +
              (indent >= 2 ? ' class="is-nested"' : '') +
              '>' +
              renderInline(escapeHtml(body)) +
              '</li>'
          );
          i += 1;
        }
        out.push('<ol>' + items.join('') + '</ol>');
        continue;
      }

      // Regular paragraph line
      paraBuf.push(line);
      i += 1;
    }

    flushParagraph(paraBuf);
    return out.join('\n');
  }

  function estimateTokens(text) {
    if (!text) return 0;
    const str = String(text);
    const cjk = (str.match(/[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]/g) || []).length;
    const other = Math.max(0, str.length - cjk);
    return Math.ceil(cjk * 1.5 + other / 4);
  }

  function formatDuration(minutes) {
    const mins = Math.max(0, Math.round(Number(minutes) || 0));
    if (mins === 0) return '0m';
    const h = Math.floor(mins / 60);
    const m = mins % 60;
    if (h === 0) return m + 'm';
    if (m === 0) return h + 'h';
    return h + 'h ' + m + 'm';
  }

  function formatHoursCompact(minutes) {
    const mins = Math.max(0, Number(minutes) || 0);
    if (mins === 0) return '0h';
    if (mins < 60) return Math.round(mins) + 'm';
    return (mins / 60).toFixed(1).replace(/\.0$/, '') + 'h';
  }

  function formatBytes(bytes) {
    const n = Number(bytes) || 0;
    if (n < 1024) return n + ' B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
    if (n < 1024 * 1024 * 1024) return (n / (1024 * 1024)).toFixed(2) + ' MB';
    return (n / (1024 * 1024 * 1024)).toFixed(2) + ' GB';
  }

  function formatChars(count) {
    const n = Number(count) || 0;
    if (n >= 10000) return (n / 1000).toFixed(1) + 'k 字';
    if (n >= 1000) return (n / 1000).toFixed(1) + 'k 字';
    return n + ' 字';
  }

  function copyToClipboard(text) {
    const str = String(text || '');
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(str).catch(function () {
        return fallbackCopy(str);
      });
    }
    return Promise.resolve(fallbackCopy(str));
  }

  function fallbackCopy(str) {
    const ta = document.createElement('textarea');
    ta.value = str;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    ta.style.left = '-9999px';
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try {
      ok = document.execCommand('copy');
    } catch (_) {
      ok = false;
    }
    document.body.removeChild(ta);
    return ok;
  }

  function downloadFile(filename, content, mimeType) {
    const blob = new Blob([content || ''], {
      type: mimeType || 'text/plain;charset=utf-8',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename || 'export.txt';
    document.body.appendChild(a);
    a.click();
    setTimeout(function () {
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    }, 100);
  }

  global.WorklogUtils = {
    escapeHtml: escapeHtml,
    renderMarkdown: renderMarkdown,
    estimateTokens: estimateTokens,
    formatDuration: formatDuration,
    formatHoursCompact: formatHoursCompact,
    formatBytes: formatBytes,
    formatChars: formatChars,
    copyToClipboard: copyToClipboard,
    downloadFile: downloadFile,
  };
})(window);
