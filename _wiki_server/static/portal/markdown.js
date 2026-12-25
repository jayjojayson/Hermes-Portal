/* Markdown für Chat und Kanban (v1.5.4, vorher Teil von chat.html).
 *
 *   hpMarkdown(text, {path: fn, image: fn})  → HTML, alles von außen ist maskiert
 *   hpWireCopy(element)                      → Kopierknöpfe der Codeblöcke verdrahten
 *   hpPlain(text)                            → eine Zeile ohne Markdown-Zeichen
 *
 * path(absoluterPfad)  liefert den Pfad im Arbeitsordner oder null (dann kein Datei-Link)
 * image(relPfad)       liefert die Adresse, unter der das Portal das Bild ausgibt
 */
function escapeHtml(str) {
    if (str === null || str === undefined) return '';
    return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}
function escapeAttr(str) { return escapeHtml(str).replace(/\n/g, '&#10;'); }

// Für Titel und Vorschauen: Text ohne Markdown-Zeichen, in einer Zeile
function hpPlain(text) {
    return String(text || '').replace(/^\s*(#{1,6}|[-*+]|>)\s+/gm, '').replace(/[*`]|~~/g, '').replace(/\s+/g, ' ').trim();
}

function copyText(text) {
    function legacy() {     // ohne HTTPS gibt es navigator.clipboard nicht
        var ta = document.createElement('textarea');
        ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
        document.body.appendChild(ta); ta.select();
        try { document.execCommand('copy'); } catch (e) { /* ignore */ }
        document.body.removeChild(ta);
    }
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).catch(legacy);
    else legacy();
}

function hpWireCopy(root) {
    root.querySelectorAll('.copy-btn[data-copy-text]').forEach(function (btn) {
        btn.onclick = function (ev) {
            ev.stopPropagation();
            copyText(btn.getAttribute('data-copy-text'));
            btn.textContent = '✓';
            setTimeout(function () { btn.textContent = '⧉'; }, 1200);
        };
    });
}

(function () {
    var WORDS = new RegExp('^(?:' + ('and as async await bool boolean break case catch class const continue def default delete do done ' +
        'elif else elseif end enum esac except export extends extern false False fi final finally float fn for foreach from func function global go if ' +
        'implements import in int interface is lambda let local match mod mut namespace new nil None not null or package pass private protected ' +
        'public pub raise return self static string struct super switch template then this throw true True try type typeof undefined union use ' +
        'using var virtual void while with yield SELECT FROM WHERE INSERT INTO UPDATE DELETE CREATE TABLE JOIN LEFT ON GROUP ORDER BY LIMIT AND OR NOT NULL AS SET VALUES')
        .split(' ').join('|') + ')$');
    var HASH = /^(py|python|sh|bash|shell|zsh|console|yaml|yml|toml|ini|conf|ruby|rb|perl|r|make|makefile|dockerfile|docker|ps1|powershell|nginx|)$/i;
    var PLAIN = /^(text|txt|plain|output|log|md|markdown|csv)$/i;

    // Bewusst klein: Kommentare, Zeichenketten, Zahlen, Schlüsselwörter
    function highlight(code, lang) {
        if (PLAIN.test(lang) || !lang || code.length > 40000) return escapeHtml(code);
        if (/^diff|patch$/i.test(lang)) {
            return code.split('\n').map(function (l) {
                var c = /^\+/.test(l) ? 'add' : /^-/.test(l) ? 'del' : /^@@/.test(l) ? 'com' : '';
                return c ? '<span class="hl-' + c + '">' + escapeHtml(l) + '</span>' : escapeHtml(l);
            }).join('\n');
        }
        var com = HASH.test(lang) ? '#[^\\n]*' : /^(sql|lua|hs|haskell)$/i.test(lang) ? '--[^\\n]*' :
            /^(html|xml|svg|vue)$/i.test(lang) ? '<!--[\\s\\S]*?-->' : '\\/\\/[^\\n]*|\\/\\*[\\s\\S]*?\\*\\/';
        var re = new RegExp('(' + com + ')|("""[\\s\\S]*?"""|"(?:\\\\.|[^"\\\\\\n])*"|\'(?:\\\\.|[^\'\\\\\\n])*\'|`(?:\\\\.|[^`\\\\])*`)' +
            '|\\b(\\d[\\w.]*)\\b|([A-Za-z_]\\w*)', 'g');
        var out = '', last = 0, m;
        while ((m = re.exec(code))) {
            // „#“ mitten im Wort (Farbe, Anker, $#) ist kein Kommentar
            if (m[1] && m[1].charAt(0) === '#' && m.index && !/\s/.test(code.charAt(m.index - 1))) {
                re.lastIndex = m.index + 1;
                continue;
            }
            var cls = m[1] ? 'com' : m[2] ? 'str' : m[3] ? 'num' : WORDS.test(m[4]) ? 'key' : '';
            out += escapeHtml(code.slice(last, m.index)) + (cls ? '<span class="hl-' + cls + '">' + escapeHtml(m[0]) + '</span>' : escapeHtml(m[0]));
            last = m.index + m[0].length;
        }
        return out + escapeHtml(code.slice(last));
    }

    window.hpMarkdown = function (src, opts) {
        opts = opts || {};
        var toRel = opts.path || function () { return null; };
        var blocks = [];

        function inline(text) {
            var kept = [];
            function keep(html) { kept.push(html); return '\u0001' + (kept.length - 1) + '\u0001'; }
            function plain(s) { var d = { '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'", '&amp;': '&' }; return s.replace(/&(?:lt|gt|quot|#39|amp);/g, function (e) { return d[e]; }); }
            function fileLink(path, html) {
                var rel = toRel(plain(path));
                return rel ? keep('<a class="file-link" data-path="' + escapeAttr(rel) + '">' + html + '</a>') : null;
            }
            function link(url, html) { return keep('<a href="' + url + '" target="_blank" rel="noopener">') + html + keep('</a>'); }
            var s = escapeHtml(String(text).replace(/\u0001/g, ''));
            s = s.replace(/(`+)(.+?)\1(?!`)/g, function (_, t, c) {
                c = c.replace(/^ (.*) $/, '$1');
                return fileLink(c, '<code>' + c + '</code>') || keep('<code>' + c + '</code>');
            });
            // Bilder aus dem Arbeitsordner direkt zeigen, fremde Adressen nur verlinken
            s = s.replace(/!\[([^\]]*)\]\(([^\s)]+)\)/g, function (m, alt, url) {
                if (/^https?:/.test(url)) return link(url, '🖼 ' + (alt || url));
                var rel = toRel(plain(url));
                return rel && opts.image ? keep('<a class="file-link" data-path="' + escapeAttr(rel) + '"><img class="md-img" loading="lazy" src="' +
                    escapeAttr(opts.image(rel)) + '" alt="' + alt + '"></a>') : m;
            });
            s = s.replace(/\[([^\]]+)\]\((https?:\/\/(?:[^\s()]|\([^\s()]*\))+)\)/g, function (_, t, url) { return link(url, t); });
            s = s.replace(/\[([^\]]+)\]\((\/[^\s)]+)\)/g, function (m, t, path) { return fileLink(path, t) || m; });
            s = s.replace(/(^|[\s(])(https?:\/\/[^\s<)\u0001]+)/g, function (_, pre, url) {
                var tail = (url.match(/(?:[.,;:!?]|&quot;|&#39;|&gt;)+$/) || [''])[0];
                url = url.slice(0, url.length - tail.length);
                return pre + link(url, url) + tail;
            });
            s = s.replace(/(^|[\s(])(\/[^\s<>"'`()\u0001]+)/g, function (m, pre, path) {
                var tail = (path.match(/[.,:;!?]+$/) || [''])[0], p = path.slice(0, path.length - tail.length);
                var a = fileLink(p, p);
                return a ? pre + a + tail : m;
            });
            s = s.replace(/\*\*\*([^*]+)\*\*\*/g, '<strong><em>$1</em></strong>');
            s = s.replace(/\*\*(?=\S)(.+?)\*\*/g, '<strong>$1</strong>');
            s = s.replace(/(^|[^\w])__(?=\S)([^_]+)__(?![\w.])/g, '$1<strong>$2</strong>');
            s = s.replace(/(^|[^*\w])\*(?=\S)([^*\n]+)\*(?!\w)/g, '$1<em>$2</em>');
            s = s.replace(/(^|[^\w])_(?=\S)([^_\n]+)_(?!\w)/g, '$1<em>$2</em>');
            s = s.replace(/~~([^~]+)~~/g, '<del>$1</del>');
            while (/\u0001\d+\u0001/.test(s)) s = s.replace(/\u0001(\d+)\u0001/g, function (_, n) { return kept[+n]; });
            return s;
        }

        src = String(src === null || src === undefined ? '' : src).replace(/\r\n?/g, '\n').replace(/\u0002/g, '');
        src = src.replace(/^([ \t]*)(`{3,}|~{3,})([^\n`]*)\n([\s\S]*?)(?:^[ \t]*\2[`~]*[ \t]*$|(?![\s\S]))/gm, function (_, pad, fence, info, code) {
            code = code.replace(/\n$/, '');
            if (pad) code = code.replace(new RegExp('^[ \\t]{1,' + pad.length + '}', 'gm'), '');
            blocks.push({ lang: info.trim().split(/\s+/)[0].replace(/[^\w.+#-]/g, ''), code: code });
            return pad + '\u0002' + (blocks.length - 1) + '\u0002';
        });

        var out = [], para = [], quote = [], stack = [], inTable = false, lines = src.split('\n');

        function closePara() { if (para.length) { out.push('<p>' + para.map(inline).join('<br>') + '</p>'); para = []; } }
        function popList() { out.push('</li></' + stack.pop().type + '>'); }
        function closeLists() { while (stack.length) popList(); }
        function closeTable() { if (inTable) { out.push('</tbody></table>'); inTable = false; } }
        function closeQuote() { if (quote.length) { out.push('<blockquote>' + window.hpMarkdown(quote.join('\n'), opts) + '</blockquote>'); quote = []; } }
        function closeAll() { closePara(); closeLists(); closeTable(); closeQuote(); }
        function cells(row) {
            return row.trim().replace(/^\|/, '').replace(/\|$/, '').replace(/\\\|/g, '\u0003').split('|').map(function (c) {
                return inline(c.trim().replace(/\u0003/g, '|'));
            });
        }
        function indent(line) { return line.match(/^[ \t]*/)[0].replace(/\t/g, '    ').length; }

        for (var i = 0; i < lines.length; i++) {
            var line = lines[i], pad = indent(line);
            if (/^\s*$/.test(line)) {
                closePara(); closeTable(); closeQuote();
                // Eine Liste geht nach einer Leerzeile weiter, wenn danach ein Punkt oder Eingerücktes kommt
                var n = i + 1;
                while (n < lines.length && /^\s*$/.test(lines[n])) n++;
                if (stack.length && !(n < lines.length && (/^\s*([-*+]|\d+[.)])\s+\S/.test(lines[n]) || indent(lines[n]) >= 2))) closeLists();
                continue;
            }
            if (stack.length && pad < 2 && !/^\s*([-*+]|\d+[.)])\s+/.test(line)) closeLists();
            var cm = line.match(/^\s*\u0002(\d+)\u0002\s*$/);
            if (cm) {
                closePara(); closeTable(); closeQuote();
                var b = blocks[+cm[1]];
                out.push('<div class="code-wrap">' + (b.lang ? '<span class="code-lang">' + escapeHtml(b.lang) + '</span>' : '') +
                    '<button type="button" class="copy-btn" data-copy-text="' + escapeAttr(b.code) + '">⧉</button><pre><code>' + highlight(b.code, b.lang) + '</code></pre></div>');
                continue;
            }
            var h = line.match(/^\s{0,3}(#{1,6})\s+(.*?)\s*#*$/);
            if (h) { closeAll(); var lvl = Math.min(4, h[1].length); out.push('<h' + lvl + '>' + inline(h[2]) + '</h' + lvl + '>'); continue; }
            if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { closeAll(); out.push('<hr>'); continue; }
            if (inTable && line.indexOf('|') >= 0) { out.push('<tr><td>' + cells(line).join('</td><td>') + '</td></tr>'); continue; }
            if (!inTable && line.indexOf('|') >= 0 && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(lines[i + 1]) && lines[i + 1].indexOf('|') >= 0) {
                closeAll();
                out.push('<table><thead><tr><th>' + cells(line).join('</th><th>') + '</th></tr></thead><tbody>');
                inTable = true; i++;
                continue;
            }
            closeTable();
            var q = line.match(/^\s*>\s?(.*)$/);
            if (q) { closePara(); closeLists(); quote.push(q[1]); continue; }
            closeQuote();
            var li = line.match(/^\s*([-*+]|\d+[.)])\s+(.*)$/);
            if (li) {
                closePara();
                while (stack.length && pad < stack[stack.length - 1].pad) popList();
                var type = /\d/.test(li[1]) ? 'ol' : 'ul', top = stack[stack.length - 1];
                if (top && pad < top.pad + 2 && top.type !== type) { popList(); top = stack[stack.length - 1]; if (top && pad < top.pad + 2) top = null; else top = { pad: -9 }; }
                if (!top || pad >= top.pad + 2) {
                    var start = type === 'ol' ? parseInt(li[1], 10) : 1;
                    out.push('<' + type + (start !== 1 ? ' start="' + start + '"' : '') + '><li>');
                    stack.push({ type: type, pad: pad });
                } else out.push('</li><li>');
                var task = li[2].match(/^\[([ xX])\]\s+(.*)$/);
                out.push(task ? (task[1] === ' ' ? '☐ ' : '☑ ') + inline(task[2]) : inline(li[2]));
                continue;
            }
            if (stack.length) { out.push('<br>' + inline(line.trim())); continue; }
            para.push(line);
        }
        closeAll();
        return out.join('');
    };
})();
