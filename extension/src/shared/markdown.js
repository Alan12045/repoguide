// A small, safe markdown renderer for LLM output: headings, bold, code, lists, links.
// Everything is HTML-escaped first, then a fixed set of patterns is applied, so model
// output can never inject markup.
RepoGuide.markdown = (() => {
  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function inline(s) {
    return s
      .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/__([^_]+)__/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
  }

  // Markdown text -> HTML string. Blocks: ### headings, ``` fences, - / * bullets,
  // 1. numbered lists, blank-line-separated paragraphs.
  function render(md) {
    const lines = escapeHtml(md).replace(/\r/g, "").split("\n");
    const out = [];
    let list = null; // "ul" | "ol"
    let para = [];
    let code = null;

    const flushPara = () => {
      if (para.length) {
        out.push(`<p>${inline(para.join(" "))}</p>`);
        para = [];
      }
    };
    const flushList = () => {
      if (list) {
        out.push(`</${list}>`);
        list = null;
      }
    };

    for (const line of lines) {
      const fence = line.match(/^\s*```/);
      if (fence) {
        if (code === null) {
          flushPara();
          flushList();
          code = [];
        } else {
          out.push(`<pre><code>${code.join("\n")}</code></pre>`);
          code = null;
        }
        continue;
      }
      if (code !== null) {
        code.push(line);
        continue;
      }
      const heading = line.match(/^\s*(#{1,4})\s+(.*)$/);
      if (heading) {
        flushPara();
        flushList();
        out.push(`<h4>${inline(heading[2])}</h4>`);
        continue;
      }
      const bullet = line.match(/^\s*[-*]\s+(.*)$/);
      const numbered = line.match(/^\s*\d+[.)]\s+(.*)$/);
      if (bullet || numbered) {
        flushPara();
        const want = bullet ? "ul" : "ol";
        if (list !== want) {
          flushList();
          out.push(`<${want}>`);
          list = want;
        }
        out.push(`<li>${inline((bullet || numbered)[1])}</li>`);
        continue;
      }
      if (!line.trim()) {
        flushPara();
        flushList();
        continue;
      }
      flushList();
      para.push(line.trim());
    }
    if (code !== null) out.push(`<pre><code>${code.join("\n")}</code></pre>`);
    flushPara();
    flushList();
    return out.join("");
  }

  return { render, escapeHtml };
})();
