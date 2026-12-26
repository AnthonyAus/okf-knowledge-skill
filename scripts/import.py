#!/usr/bin/env python3
"""Import documents and URLs into an OKF bundle as cited source concepts. Stdlib first.

Turns one input (a file path or an https URL) into OKF v0.3 knowledge, the
NotebookLM way: the original bytes land in the bundle as an asset under
references/sources/, and a concept cites them through sources[] with a footnote
whose label is the source id. The script converts mechanically; it never
authors knowledge, never fabricates verification, and always writes status:
draft until a human reviews.

Extractor tiers (cheapest that covers the input wins):

  Tier 0  stdlib only: .md/.txt passthrough; .html/.htm via html.parser;
          .docx/.xlsx/.pptx via zipfile + ElementTree (OOXML).
  Tier 1  pypdf (MIT, zero runtime deps on py>=3.11) for the PDF text layer.
          A PDF with no text layer is a loud error, never silent empty output.
  Tier 2  optional, used when importable: trafilatura for URLs and article
          bodies (boilerplate stripping); markitdown for extra formats.
  Tier 3  not here by design: docling, pymupdf4llm (AGPL), ocrmypdf. Run them
          as external pre-processors and import their markdown instead.

Behaviour borrowed from ecosystem prior art (see .scratch/okf-import/notes):
SHA-256 dedupe cache (re-import of unchanged bytes is a cache hit), a
{markdown, title, warnings} result contract, loud failure on unsupported
formats, input size and time caps, heading-aware splitting, and a deterministic
screen for hidden-text prompt injection before anything is written.

Usage:
    import.py INPUT [INPUT ...] --bundle BUNDLE_ROOT [options]

    INPUT              file path or https URL (repeatable)
    --bundle           bundle root (default: assets/knowledge, resolved from
                       $OKF_BUNDLE, the working directory, or its ancestors)
    --dir              concept directory relative to bundle root
                       (default: references)
    --title            override the concept title
    --by               generated.by actor (default: freehand/import.py)
    --session          x-mkp-session stamp
    --split            also emit heading-bounded chunks as <slug>-pN.md
    --split-words      chunk size in words (default: 800)
    --force            overwrite an existing concept/asset with new content
    --dry-run          print the plan, write nothing
    --json             machine-readable report
    --no-validate      skip the conformance gate after writing

Exit status: 0 all inputs imported (or cached) / 1 any input failed / 2 usage.
"""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

MAX_INPUT_BYTES = 64 * 1024 * 1024
URL_MAX_BYTES = 20 * 1024 * 1024
FETCH_TIMEOUT = 30
CONVERT_TIMEOUT = 120

# Characters that smuggle instructions or hide text from a human reader.
INVISIBLE = {
    0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x202A, 0x202B, 0x202C, 0x202D,
    0x202E, 0x2060, 0x2061, 0x2062, 0x2063, 0x2064, 0x2065, 0x2066, 0x2067,
    0x2068, 0x2069, 0x206A, 0x206B, 0x206C, 0x206D, 0x206E, 0x206F,
    0x00AD, 0xFEFF, 0x180E,
}
INVISIBLE_RE = re.compile("[" + "".join(re.escape(chr(c)) for c in sorted(INVISIBLE)) + "]")


class ImportError_(Exception):
    """A loud, classified failure. Message is safe to show the owner."""


# ---------------------------------------------------------------- formatting

def now_rfc3339() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def slugify(text: str) -> str:
    text = re.sub(r"\s*\(\d+\)\s*$", "", text.strip())  # "Nordmark (1)" -> "Nordmark"
    text = re.sub(r"\s+copy(\s+of)?\s*$", "", text, flags=re.I)
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "import"


def local_path_from_input(src: str) -> Path | None:
    """Accept plain paths and file:// URLs (percent-decoded)."""
    if src.startswith("file://"):
        parsed = urllib.parse.urlsplit(src)
        path = urllib.request.url2pathname(parsed.path)
        if parsed.netloc and parsed.netloc not in ("", "localhost"):
            path = "//" + parsed.netloc + path  # UNC-style, best effort
        return Path(path)
    return Path(src).expanduser()


def frontmatter_split(text: str) -> tuple[dict, str]:
    """Split a leading YAML block off a document that is already markdown.

    Markdown inputs arrive carrying their own frontmatter. That block is
    metadata for the concept — title, summary — never body text, and reading
    its `---` delimiter as the first paragraph is how a concept ends up with
    `description: "---"`."""
    m = re.match(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*\r?\n?", text, re.S)
    if not m:
        return {}, text
    meta: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if line[:1] in (" ", "\t", "-") or ":" not in line:
            continue
        key, _, value = line.partition(":")
        meta[key.strip().lower()] = value.strip().strip("\"'")
    return meta, text[m.end():]


def title_override(args) -> str | None:
    """Per-input title (`INPUT::Title`) wins over the run-wide --title."""
    return getattr(args, "title_override", None) or args.title


def rel_link(from_concept: str, to_concept: str) -> str:
    """Path from one concept to another, both bundle-relative posix strings."""
    a, b = from_concept.split("/")[:-1], to_concept.split("/")
    i = 0
    while i < len(a) and i < len(b) - 1 and a[i] == b[i]:
        i += 1
    return "/".join([".."] * (len(a) - i) + b[i:])


def quote(value: str) -> str:
    """Quote a YAML scalar safely (colons and friends inside)."""
    return json.dumps(value, ensure_ascii=False)


# ------------------------------------------------------------- tier 0: html

SKIP_TAGS = {"script", "style", "noscript", "nav", "footer", "header",
             "aside", "form", "svg", "iframe", "button"}
HEADINGS = {"h1": "# ", "h2": "## ", "h3": "### ", "h4": "#### ",
            "h5": "##### ", "h6": "###### "}
BLOCK_TAGS = {"p", "div", "section", "article", "blockquote", "pre",
              "table", "figure", "figcaption", "main", "header", "footer"}


class _HtmlToMd(HTMLParser):
    """html.parser -> GitHub-flavoured markdown. Structure, not prose polish."""

    QUOTE_OPEN = "\x00Q>"
    QUOTE_CLOSE = "\x00Q<"

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0
        self.list_stack: list[str] = []
        self.cell: list[str] | None = None
        self.row: list[str] = []
        self.row_has_th = False
        self.quote_depth = 0
        self.link: list[str] | None = None
        self.href: str | None = None
        self.title_chunks: list[str] = []
        self.in_title = False
        self.hidden_hint = False

    def _emit(self, text: str) -> None:
        if self.cell is not None:
            self.cell.append(text)
        elif self.link is not None:
            self.link.append(text)
        elif self.in_title:
            self.title_chunks.append(text)
        else:
            self.out.append(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_d = {k.lower(): (v or "") for k, v in attrs}
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        if self.skip:
            return
        style = attrs_d.get("style", "").lower()
        if "display:none" in style or "visibility:hidden" in style:
            self.hidden_hint = True
        if tag == "title":
            self.in_title = True
        elif tag in HEADINGS:
            self._gap()
            self.out.append(HEADINGS[tag])
        elif tag == "blockquote":
            self.quote_depth += 1
            if self.quote_depth == 1:
                self._gap()
                self.out.append(self.QUOTE_OPEN + "\n")
        elif tag in BLOCK_TAGS:
            self._gap()
            self.out.append("")
        elif tag == "li":
            indent = "  " * max(0, len(self.list_stack) - 1)
            bullet = "-" if (self.list_stack and self.list_stack[-1] == "ol") else "*"
            self.out.append(f"\n{indent}{bullet} ")
        elif tag in ("ul", "ol"):
            self.list_stack.append(tag)
            self.out.append("\n")
        elif tag == "tr":
            self.row = []
            self.row_has_th = False
        elif tag in ("td", "th"):
            self.cell = []
            if tag == "th":
                self.row_has_th = True
        elif tag == "br":
            self.out.append("\n")
        elif tag == "hr":
            self._gap()
            self.out.append("---\n")
        elif tag == "a":
            self.link = []
            self.href = attrs_d.get("href")
        elif tag in ("strong", "b"):
            self._emit("**")
        elif tag in ("em", "i"):
            self._emit("*")
        elif tag == "code":
            self._emit("`")

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP_TAGS:
            if self.skip:
                self.skip -= 1
            return
        if self.skip:
            return
        if tag == "title":
            self.in_title = False
        elif tag in HEADINGS:
            self.out.append("\n")
        elif tag == "blockquote":
            if self.quote_depth:
                self.quote_depth -= 1
                if self.quote_depth == 0:
                    self.out.append("\n" + self.QUOTE_CLOSE + "\n")
        elif tag in BLOCK_TAGS:
            self.out.append("\n")
        elif tag in ("ul", "ol") and self.list_stack:
            self.list_stack.pop()
            self.out.append("\n")
        elif tag in ("td", "th") and self.cell is not None:
            text = " ".join("".join(self.cell).split())
            self.row.append(text)
            self.cell = None
        elif tag == "tr":
            if self.row:
                self.out.append("| " + " | ".join(self.row) + "|\n")
                if self.row_has_th:
                    cols = len(self.row)
                    self.out.append("|" + "|".join([" --- "] * cols) + "|\n")
        elif tag == "a":
            text = "".join(self.link or []).strip()
            href = (self.href or "").strip()
            if text and href:
                self._emit(f"[{text}]({href})")
            else:
                self._emit(text)
            self.link = None
            self.href = None
        elif tag in ("strong", "b"):
            self._emit("**")
        elif tag in ("em", "i"):
            self._emit("*")
        elif tag == "code":
            self._emit("`")

    def handle_data(self, data: str) -> None:
        if self.skip:
            return
        if self.cell is not None or self.link is not None or self.in_title:
            self._emit(data)
            return
        # Whitespace-only nodes between block elements carry no content; skip
        # them so they cannot leak stray spaces into table rows or paragraphs.
        if not data.strip():
            return
        self._emit(re.sub(r"\s+", " ", data))

    def _gap(self) -> None:
        """Ensure a blank line before the next block."""
        if self.out:
            last = self.out[-1]
            if not last.endswith("\n\n") and not last.endswith("\n"):
                self.out.append("\n\n")
            elif not last.endswith("\n\n"):
                self.out.append("\n")

    @property
    def title(self) -> str:
        return re.sub(r"\s+", " ", "".join(self.title_chunks)).strip()

    def markdown(self) -> str:
        text = "".join(self.out)
        # Turn quote-marked regions into "> "-prefixed lines.
        parts = text.split(self.QUOTE_OPEN)
        rebuilt: list[str] = []
        for i, part in enumerate(parts):
            if i == 0:
                rebuilt.append(part)
                continue
            body, sep, rest = part.partition(self.QUOTE_CLOSE)
            quoted = "\n".join(
                ("> " + ln if ln.strip() else ">") for ln in body.strip("\n").split("\n"))
            rebuilt.append(quoted)
            rebuilt.append(rest)
        text = "".join(rebuilt)
        text = re.sub(r"[ \t]+\n", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip() + "\n"



def html_to_markdown(html_text: str) -> tuple[str, str, bool]:
    """Returns (markdown, title, hidden_content_hint)."""
    parser = _HtmlToMd()
    parser.feed(html_text)
    parser.close()
    return parser.markdown(), parser.title, parser.hidden_hint


# ----------------------------------------------------- tier 0: OOXML (zip)

NS_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NS_S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
NS_P = "{http://schemas.openxmlformats.org/package/2006/relationships}"
NS_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _safe_open_zip(path: Path) -> zipfile.ZipFile:
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ImportError_(f"{path.name}: not a valid OOXML/zip file ({exc})") from exc
    # Guard against zip-slip style member escapes (we never extract to disk,
    # but keep the check cheap and explicit).
    for name in zf.namelist():
        if name.startswith("/") or ".." in name.split("/"):
            zf.close()
            raise ImportError_(f"{path.name}: unsafe zip member {name!r}")
    return zf


def docx_to_markdown(path: Path) -> tuple[str, str]:
    with _safe_open_zip(path) as zf:
        try:
            doc = ET.fromstring(zf.read("word/document.xml"))
        except KeyError as exc:
            raise ImportError_(f"{path.name}: not a docx (no word/document.xml)") from exc
    lines: list[str] = []
    title = ""
    for para in doc.iter(NS_W + "p"):
        style = ""
        pPr = para.find(NS_W + "pPr")
        if pPr is not None:
            st = pPr.find(NS_W + "pStyle")
            if st is not None:
                style = st.get(NS_W + "val", "")
        text = "".join(t.text or "" for t in para.iter(NS_W + "t")).strip()
        if not text:
            continue
        m = re.match(r"Heading(\d)", style)
        if m:
            level = min(int(m.group(1)), 6)
            if level == 1 and not title:
                title = text
            lines.append("\n" + "#" * level + " " + text + "\n")
        elif style.lower().startswith("listparagraph"):
            lines.append("* " + text)
        else:
            lines.append(text + "\n")
    # Tables: w:tbl -> rows of w:tc
    for tbl in doc.iter(NS_W + "tbl"):
        rows = []
        for tr in tbl.iter(NS_W + "tr"):
            cells = []
            for tc in tr.iter(NS_W + "tc"):
                cells.append(" ".join(
                    "".join(t.text or "" for t in tc.iter(NS_W + "t")).split()))
            rows.append(cells)
        if rows:
            lines.append("")
            lines.append("| " + " | ".join(rows[0]) + " |")
            lines.append("|" + "|".join([" --- "] * len(rows[0])) + "|")
            for r in rows[1:]:
                lines.append("| " + " | ".join(r) + " |")
            lines.append("")
    return "\n".join(lines).strip() + "\n", title


def _xlsx_sheet_names(zf: zipfile.ZipFile) -> list[tuple[str, str]]:
    """(sheet name, worksheet path) in workbook order."""
    try:
        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    except KeyError:
        raise ImportError_("not an xlsx (no xl/workbook.xml)")
    rid_to_target = {}
    for rel in rels.iter(NS_P + "Relationship"):
        rid_to_target[rel.get("Id", "")] = rel.get("Target", "")
    out = []
    for sheet in wb.iter(NS_S + "sheet"):
        name = sheet.get("name", "")
        rid = sheet.get(NS_R + "id", "")
        target = rid_to_target.get(rid, "")
        if target and not target.startswith("xl/"):
            target = "xl/" + target.lstrip("/")
        out.append((name, target))
    return out


def xlsx_to_markdown(path: Path) -> tuple[str, str]:
    with _safe_open_zip(path) as zf:
        shared: list[str] = []
        try:
            sst = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sst.iter(NS_S + "si"):
                shared.append("".join(t.text or "" for t in si.iter(NS_S + "t")))
        except KeyError:
            pass
        sheets = _xlsx_sheet_names(zf)
        blocks: list[str] = []
        for name, target in sheets:
            try:
                ws = ET.fromstring(zf.read(target))
            except KeyError:
                continue
            rows_out: list[str] = []
            for row in ws.iter(NS_S + "row"):
                cells: dict[int, str] = {}
                for c in row.iter(NS_S + "c"):
                    ref = c.get("r", "")
                    col = re.match(r"[A-Z]+", ref)
                    idx = 0
                    if col:
                        for ch in col.group(0):
                            idx = idx * 26 + (ord(ch) - 64)
                        idx -= 1
                    ctype = c.get("t", "")
                    val = ""
                    if ctype == "s":
                        v = c.find(NS_S + "v")
                        if v is not None and v.text is not None:
                            i = int(v.text)
                            val = shared[i] if i < len(shared) else ""
                    elif ctype == "inlineStr":
                        val = "".join(t.text or "" for t in c.iter(NS_S + "t"))
                    else:
                        v = c.find(NS_S + "v")
                        val = v.text if v is not None and v.text else ""
                    cells[idx] = val.strip()
                if cells:
                    width = max(cells) + 1
                    rows_out.append("| " + " | ".join(cells.get(i, "") for i in range(width)) + " |")
            if rows_out:
                cols = rows_out[0].count("|") - 1
                blocks.append(f"\n## {name}\n\n" + rows_out[0]
                              + "\n|" + "|".join([" --- "] * cols) + "|"
                              + "\n" + "\n".join(rows_out[1:]) + "\n")
    return "\n".join(blocks).strip() + "\n", ""


def pptx_to_markdown(path: Path) -> tuple[str, str]:
    with _safe_open_zip(path) as zf:
        slides = sorted(
            (n for n in zf.namelist()
             if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
            key=lambda n: int(re.search(r"(\d+)", n).group(1)),
        )
        blocks: list[str] = []
        title = ""
        for i, name in enumerate(slides, 1):
            root = ET.fromstring(zf.read(name))
            texts = []
            for para in root.iter(NS_A + "p"):
                t = "".join(run.text or "" for run in para.iter(NS_A + "t")).strip()
                if t:
                    texts.append(t)
            if not texts:
                continue
            if i == 1:
                title = texts[0]
            blocks.append(f"\n## Slide {i}\n\n" + "\n\n".join(texts) + "\n")
    return "\n".join(blocks).strip() + "\n", title


# --------------------------------------------------------------- tier 1: pdf

def pdf_to_markdown(path: Path) -> tuple[str, str]:
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError:
        raise ImportError_(
            f"{path.name}: PDF support needs pypdf (tier 1). "
            "Install it (e.g. `uv pip install pypdf`) or convert the PDF "
            "externally and import the markdown.")
    reader = PdfReader(str(path))
    if getattr(reader, "is_encrypted", False):
        try:
            if reader.is_encrypted and not reader.decrypt(""):
                raise ImportError_(f"{path.name}: PDF is password-protected")
        except ImportError_:
            raise
        except Exception:
            raise ImportError_(f"{path.name}: PDF is password-protected")
    pages = []
    for i, page in enumerate(reader.pages, 1):
        try:
            text = page.extract_text() or ""
        except Exception as exc:  # noqa: BLE001 - report, do not crash the run
            text = ""
            pages.append(f"<!-- page {i}: extraction failed: {exc} -->")
            continue
        text = re.sub(r"[ \t]{2,}", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        if text:
            pages.append(f"## Page {i}\n\n{text}")
    body = "\n\n".join(pages)
    if not body.strip():
        raise ImportError_(
            f"{path.name}: no text layer found — this looks like a scanned PDF. "
            "OCR it externally (tier 3, e.g. ocrmypdf) and import the result.")
    title = ""
    try:
        meta = reader.metadata
        if meta and meta.title:
            title = str(meta.title).strip()
    except Exception:
        pass
    return body + "\n", title


def audit_pdf(path: Path) -> dict:
    """Read-only per-page text-density audit of a PDF. Reports, never writes.

    Flags pages whose extracted text looks suspicious — empty, or thin relative
    to the document's median — as candidates for manual review. A thin page is
    a *signal*, not a verdict: title pages, art spreads, and fold-out charts are
    legitimately sparse, so this only tells you where to look, never what to fix.
    Structure lost in export (headings, fold-outs) is not recoverable this way and
    is not reported here; this answers one question — did text go missing?"""
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError:
        raise ImportError_(
            f"{path.name}: PDF audit needs pypdf (tier 1). "
            "Install it (e.g. `uv pip install pypdf`).")
    reader = PdfReader(str(path))
    if getattr(reader, "is_encrypted", False):
        try:
            if reader.is_encrypted and not reader.decrypt(""):
                raise ImportError_(f"{path.name}: PDF is password-protected")
        except ImportError_:
            raise
        except Exception:
            raise ImportError_(f"{path.name}: PDF is password-protected")

    lengths: list[int] = []
    per_page: list[dict] = []
    for i, page in enumerate(reader.pages, 1):
        try:
            text = page.extract_text() or ""
        except Exception:  # noqa: BLE001
            text = ""
        # Count distinct visible characters, ignoring whitespace, as a density proxy.
        density = len(re.sub(r"\s", "", text))
        lengths.append(density)
        try:
            n_images = len(page.images)
        except Exception:  # noqa: BLE001
            n_images = 0
        per_page.append({"page": i, "chars": density, "images": n_images})

    nonzero = [d for d in lengths if d > 0]
    if not nonzero:
        return {"path": str(path), "pages": len(per_page), "verdict": "no-text-layer",
                "detail": "every page extracted empty — this looks like a scanned PDF; "
                          "OCR it externally (tier 3) before importing.",
                "flagged": [], "per_page": per_page}

    # Median density of pages that have any text; a page below 15% of that, or
    # empty-but-not-full-page-art, is flagged for review.
    ordered = sorted(nonzero)
    n = len(ordered)
    median = ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) // 2
    threshold = max(20, int(median * 0.15))

    flagged = []
    for rec in per_page:
        d = rec["chars"]
        reason = None
        if d == 0:
            # Empty: distinguish likely full-page art (has an image) from a
            # genuine extraction miss (no image either).
            if rec["images"] >= 1:
                reason = "empty (likely full-page art — verify visually)"
            else:
                reason = "empty (no text and no image — possible extraction miss)"
        elif d < threshold:
            reason = f"thin ({d} chars vs median {median})"
        if reason:
            flagged.append({**rec, "reason": reason})

    return {"path": str(path), "pages": len(per_page), "verdict": "ok",
            "median_chars": median, "threshold": threshold,
            "flagged": flagged, "per_page": per_page}


# ------------------------------------------------------------- tier 2: urls

def _check_public_url(url: str) -> str:
    """SSRF guard borrowed from Knowledge Compiler: public HTTPS only."""
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https":
        raise ImportError_(f"refusing non-HTTPS URL: {url}")
    host = parsed.hostname
    if not host:
        raise ImportError_(f"URL has no host: {url}")
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise ImportError_(f"cannot resolve host {host}: {exc}") from exc
    for info in infos:
        addr = ipaddress.ip_address(info[4][0])
        if (addr.is_private or addr.is_loopback or addr.is_link_local
                or addr.is_reserved or addr.is_multicast or addr.is_unspecified):
            raise ImportError_(f"refusing URL that resolves to a non-public address: {url}")
    return url


class _NoFragmentRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        _check_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_url(url: str) -> tuple[bytes, str, str]:
    _check_public_url(url)
    opener = urllib.request.build_opener(_NoFragmentRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": "okf-import/1.0"})
    try:
        with opener.open(req, timeout=FETCH_TIMEOUT) as resp:
            ctype = resp.headers.get("Content-Type", "")
            data = resp.read(URL_MAX_BYTES + 1)
    except Exception as exc:  # noqa: BLE001
        raise ImportError_(f"fetch failed for {url}: {exc}") from exc
    if len(data) > URL_MAX_BYTES:
        raise ImportError_(f"{url}: response exceeds {URL_MAX_BYTES // (1024*1024)} MiB cap")
    charset = "utf-8"
    m = re.search(r"charset=([\w-]+)", ctype)
    if m:
        charset = m.group(1)
    return data, ctype.split(";")[0].strip(), charset


def url_to_markdown(url: str) -> tuple[str, str, list[str], str]:
    """Returns (markdown, title, warnings, raw_bytes)."""
    data, ctype, charset = fetch_url(url)
    warnings: list[str] = []
    text = data.decode(charset, errors="replace")
    try:
        import trafilatura  # type: ignore
        md = trafilatura.extract(text, output_format="markdown",
                                 include_tables=True, include_links=False,
                                 url=url)
        if md:
            title_m = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
            title = (title_m.group(1).strip() if title_m else "") or urllib.parse.urlsplit(url).path
            return md.strip() + "\n", title, warnings, data
        warnings.append("trafilatura returned nothing; falling back to stdlib conversion")
    except ImportError:
        warnings.append("trafilatura not installed; using stdlib HTML conversion "
                        "(page chrome may remain)")
    md, title, hidden = html_to_markdown(text)
    if hidden:
        warnings.append("hidden content detected in source HTML (display:none) — review before trusting")
    if not title:
        title = urllib.parse.urlsplit(url).netloc + urllib.parse.urlsplit(url).path
    return md, title, warnings, data


# --------------------------------------------------------------- dispatch

SUPPORTED = {
    ".md": "markdown", ".markdown": "markdown", ".txt": "text",
    ".html": "html", ".htm": "html", ".xhtml": "html",
    ".docx": "docx", ".xlsx": "xlsx", ".xlsm": "xlsx", ".pptx": "pptx",
    ".pdf": "pdf",
}


def convert_file(path: Path) -> tuple[str, str, list[str]]:
    """Returns (markdown, title, warnings) for a local file."""
    suffix = path.suffix.lower()
    kind = SUPPORTED.get(suffix)
    if kind is None:
        raise ImportError_(
            f"{path.name}: unsupported format {suffix or '(no extension)'}. "
            "Convert it externally (tier 2/3) and import the markdown.")
    warnings: list[str] = []
    if kind in ("markdown", "text"):
        try:
            body = path.read_text("utf-8", errors="replace")
        except OSError as exc:
            raise ImportError_(f"{path.name}: cannot read ({exc})") from exc
        title = ""
        m = re.match(r"^# +(.+)$", body, re.M)
        if m:
            title = m.group(1).strip()
        return body.strip() + "\n", title, warnings
    if kind == "html":
        try:
            html_text = path.read_text("utf-8", errors="replace")
        except OSError as exc:
            raise ImportError_(f"{path.name}: cannot read ({exc})") from exc
        md, title, hidden = html_to_markdown(html_text)
        if hidden:
            warnings.append("hidden content detected (display:none) — review before trusting")
        return md, title, warnings
    if kind == "docx":
        md, title = docx_to_markdown(path)
    elif kind == "xlsx":
        md, title = xlsx_to_markdown(path)
    elif kind == "pptx":
        md, title = pptx_to_markdown(path)
    elif kind == "pdf":
        md, title = pdf_to_markdown(path)
    else:  # pragma: no cover - dispatch keeps this unreachable
        raise ImportError_(f"{path.name}: unreachable converter")
    if not md.strip():
        raise ImportError_(f"{path.name}: converter produced no content")
    return md, title, warnings


# ------------------------------------------------------------------ screen

def screen(text: str) -> tuple[str, list[str]]:
    """Deterministic prompt-injection screen. Strips invisible characters,
    reports bidi/zero-width findings. Never blocks on judgement alone."""
    warnings: list[str] = []
    found = sorted(set(INVISIBLE_RE.findall(text)))
    if found:
        hints = []
        for ch in found:
            hints.append(f"U+{ord(ch):04X}")
        warnings.append(
            "stripped " + str(len(found)) + " invisible character(s): "
            + ", ".join(hints) + " — possible hidden-text injection")
        text = INVISIBLE_RE.sub("", text)
    return text, warnings


# ------------------------------------------------------------------ output

def build_concept(*, title: str, description: str, body: str, source_id: str,
                  source_resource: str, source_title: str, by: str,
                  session: str | None, sha: str, last_modified: str | None,
                  tags: list[str]) -> str:
    lines = ["---", "type: Reference",
             f"title: {quote(title)}",
             f"description: {quote(description)}",
             f"tags: [{', '.join(tags)}]",
             f"generated: {{by: {by}, at: \"{now_rfc3339()}\"}}"]
    if session:
        lines.append(f"x-mkp-session: {session}")
    lines.append(f"x-mkp-source-sha256: {sha}")
    lines.append("status: draft")
    src = [f"  - {{id: {source_id}, resource: {quote(source_resource)}, "
           f"title: {quote(source_title)}"]
    if last_modified:
        src[0] += f", last_modified: {quote(last_modified)}"
    src[0] += "}"
    lines.append("sources:")
    lines.append(src[0])
    lines.append("---")
    lines.append("")
    lines.append(f"# {title}")
    lines.append("")
    lines.append(f"Imported verbatim from the attached source[^{source_id}]. "
                 "Mechanical conversion; review before relying on it.")
    lines.append("")
    lines.append(body.strip())
    lines.append("")
    lines.append(f"[^{source_id}]: {source_title}")
    lines.append("")
    return "\n".join(lines)


def update_index(bundle: Path, concept_dir: Path, rel_dir: str,
                 slug: str, title: str, description: str) -> None:
    """Add/refresh one row in the directory index, keeping everything else
    (frontmatter, section headers, notes) exactly where it is. Rows are kept
    sorted by target path among the entry block."""
    index = concept_dir / "index.md"
    row = f"* [{title}]({slug}.md) - {description}"
    if index.exists():
        existing = index.read_text("utf-8")
    else:
        existing = f"# {concept_dir.name.rstrip('-').replace('-', ' ').title()}\n"
    lines = existing.splitlines()
    entry_re = re.compile(r"^\* \[.*\]\([^)]+\)")

    kept: list[str] = []
    dropped_stale = False
    for ln in lines:
        if entry_re.match(ln) and f"]({slug}.md)" in ln:
            dropped_stale = True  # replaced by the fresh row below
            continue
        kept.append(ln)

    first = next((i for i, ln in enumerate(kept) if entry_re.match(ln)), None)
    entries = [ln for ln in kept if entry_re.match(ln)]
    others_before = kept[:first] if first is not None else []
    others_after = [ln for ln in kept[first:] if not entry_re.match(ln)] if first is not None else kept

    def sort_key(ln: str) -> str:
        m = re.match(r"^\* \[.*\]\(([^)]+)\)", ln)
        return (m.group(1) if m else ln).lower()

    entries.append(row)
    entries.sort(key=sort_key)

    if first is None:
        out = kept + [""] + entries  # no entries yet: append the block
    else:
        out = others_before + entries + others_after
    text = "\n".join(out).rstrip() + "\n"
    index.write_text(text, "utf-8")


def append_log(bundle: Path, entry: str) -> None:
    log = bundle / "log.md"
    text = log.read_text("utf-8") if log.exists() else "# Update Log\n"
    heading = f"## {today()}"
    lines = text.splitlines()
    if heading in lines:
        idx = lines.index(heading)
        lines.insert(idx + 1, entry)
    else:
        # Newest first: insert a fresh heading right after the title line.
        title_idx = next((i for i, ln in enumerate(lines) if ln.startswith("# ")), 0)
        lines[title_idx + 1:title_idx + 1] = ["", heading, entry]
    log.write_text("\n".join(lines).rstrip() + "\n", "utf-8")


def load_cache(bundle: Path) -> dict:
    cache_file = bundle / ".import-cache.json"
    if cache_file.exists():
        try:
            return json.loads(cache_file.read_text("utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_cache(bundle: Path, cache: dict) -> None:
    (bundle / ".import-cache.json").write_text(
        json.dumps(cache, indent=2, sort_keys=True) + "\n", "utf-8")


# ------------------------------------------------------------------- main

SRC_MARKER = "{{id: {id}, resource: {resource}, title: {title}, last_modified: {mtime}}}"


def write_descriptor(*, bundle: Path, slug: str, title: str, asset_rel: str,
                     sha: str, source_id: str, mtime: str, args) -> Path | None:
    """Emit the rights descriptor beside an asset.

    The script cannot know what bytes permit — the terms come from a flag, set
    by a human who read the licence. What it can do is stop transcribing one
    publisher's licence into a dozen identical files."""
    path = bundle / "references" / "sources" / f"{slug}.source.md"
    if path.exists() and not args.force:
        return None
    statement = args.rights_statement or ""
    lines = ["---", "type: Reference",
             f"title: {quote(title + ' — source rights')}",
             f"description: {quote('The imported ' + slug + ' asset and the rights every concept citing it inherits.')}",
             f"resource: {quote(asset_rel)}",
             "tags: [source-rights, imported]",
             f"generated: {{by: {args.by}, at: \"{now_rfc3339()}\"}}"]
    if args.session:
        lines.append(f"x-mkp-session: {args.session}")
    lines += [f"x-mkp-asset-sha256: {sha}",
              f"x-mkp-rights: {args.rights}",
              f"x-mkp-export: {args.export}",
              f"x-mkp-export-basis: {quote(args.export_basis or '')}",
              f"x-mkp-rights-statement: {quote(statement)}",
              f"x-mkp-rights-location: {quote(args.rights_location or '')}",
              "sources:",
              "  - " + SRC_MARKER.format(
                    id=source_id, resource=quote(asset_rel), title=quote(title),
                    mtime=quote(mtime)),
              "status: draft", "---", "",
              f"# {title} — source rights", "",
              "One fact about the bytes beside it: what they may be used for. Concepts citing this",
              "asset inherit this declaration instead of restating it.", ""]
    if statement:
        lines += ["## What the source says", "", f"> {statement}", ""]
    lines += [f"[^{source_id}]: Read at {args.rights_location or 'an unstated location'}; asset "
              f"`{asset_rel}`, sha256 `{sha[:8]}\u2026`. `status: draft` until the owner reviews.", ""]
    path.write_text("\n".join(lines), "utf-8")
    return path


def run_log_entry(args, report: list) -> str:
    """One line for the run, not one per file: a dozen pages from one source is
    one import, and a dozen log lines for it is a dozen edits to undo."""
    done = [r for r in report if r.get("status") in ("imported", "cached")]
    if not done:
        return ""
    dirs = sorted({r["concept"].rsplit("/", 1)[0] for r in done if r.get("concept")})
    where = ", ".join(f"[{d}]({d}/index.md)" for d in dirs) or "the bundle"
    n = len(done)
    parts = [f"* **Import**: {n} concept{'s' if n != 1 else ''} into {where}"]
    if args.rights:
        parts.append(f"rights declared `{args.rights}`, export `{args.export}`")
    parts.append("assets pinned under `references/sources/` with sha256 in "
                 "`.import-cache.json`; status draft pending review.")
    return "; ".join(parts)


def retarget_run_links(bundle: Path, report: list) -> int:
    """Point links between this run's inputs at their new concept files.

    A document set links to itself by filename; after import those filenames no
    longer exist, and the gate reports six dead links that one pass can fix
    without judgement."""
    targets = {r["link_target"]: r["concept"] for r in report
               if r.get("status") == "imported" and r.get("link_target") and r.get("concept")}
    if not targets:
        return 0
    changed = 0
    for r in report:
        if r.get("status") != "imported" or not r.get("concept"):
            continue
        path = bundle / r["concept"]
        if not path.exists():
            continue
        text = original = path.read_text("utf-8")
        for old, target in targets.items():
            if target == r["concept"]:
                continue
            text = re.sub(rf"\]\((?:\./)?{re.escape(old)}\)",
                          f"]({rel_link(r['concept'], target)})", text)
        if text != original:
            path.write_text(text, "utf-8")
            changed += 1
    return changed


def import_one(src: str, args, bundle: Path, cache: dict, report: list) -> bool:
    result: dict = {"input": src}
    out = sys.stderr if args.json_out else sys.stdout
    try:
        # 1. Acquire bytes and metadata.
        doc_meta: dict[str, str] = {}
        if src.startswith(("https://", "http://")):
            if not src.startswith("https://"):
                raise ImportError_("only https URLs are accepted")
            md, title, warnings, raw_bytes = url_to_markdown(src)
            # The asset is the original fetched bytes, not the conversion.
            origin = src
            mtime = now_rfc3339()
            path_part = urllib.parse.urlsplit(src).path.rsplit("/", 1)[-1]
            ext = ".html"
            if "." in path_part:
                candidate = "." + path_part.rsplit(".", 1)[-1].lower()
                if candidate in SUPPORTED:
                    ext = candidate
            asset_label = path_part or (slugify(title) + ext)
        else:
            path = local_path_from_input(src)
            if not path.exists():
                raise ImportError_(f"{path}: no such file")
            size = path.stat().st_size
            if size > MAX_INPUT_BYTES:
                raise ImportError_(f"{path}: {size} bytes exceeds the "
                                   f"{MAX_INPUT_BYTES // (1024*1024)} MiB cap")
            md, title, warnings = convert_file(path)
            if path.suffix.lower() in (".md", ".markdown"):
                doc_meta, md = frontmatter_split(md)
                title = title or doc_meta.get("title", "")
            raw_bytes = path.read_bytes()
            origin = str(path)
            mtime = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)\
                .strftime("%Y-%m-%dT%H:%M:%SZ")
            ext = path.suffix.lower() or ".md"
            if ext in (".md", ".markdown"):
                # Inside a bundle .md means concept (SPEC 3.2), so an imported
                # markdown file wears .txt. The bytes are untouched.
                ext = ".txt"
            asset_label = path.name

        sha = hashlib.sha256(raw_bytes).hexdigest()
        if not title:
            # No internal title: prettify the filename stem, dropping download
            # duplicates like " (1)".
            title = re.sub(r"[-_]+", " ", Path(origin).stem).strip().title()
            title = re.sub(r"\s*\(\d+\)\s*$", "", title).strip()
        title = (title_override(args) or title).strip()
        # A filename-derived title keeps its download duplicate; strip it so
        # the concept reads cleanly.
        if not title_override(args):
            title = re.sub(r"\s*\(\d+\)\s*$", "", title).strip()
        # The converted body often opens with the document's own H1; the
        # concept already carries it as its title heading. Drop the duplicate.
        body_head = re.match(r"\s*# +(.+?)\s*\n", md)
        duplicates = {title.lower(), doc_meta.get("title", "").lower()}
        if body_head and body_head.group(1).strip().lower() in duplicates:
            md = md[body_head.end():]
        slug = slugify(title if title != Path(origin).stem else Path(origin).stem)
        if args.prefix:
            slug = f"{slugify(args.prefix)}-{slug}"
        if args.dir:
            concept_dir_rel = args.dir.strip("/")
        else:
            concept_dir_rel = "references"
        concept_dir = bundle / concept_dir_rel
        sources_dir = bundle / "references" / "sources"
        concept_path = concept_dir / f"{slug}.md"
        asset_path = sources_dir / f"{slug}{ext}"

        result.update({"title": title, "slug": slug, "sha256": sha[:12],
                       "concept": str(concept_path.relative_to(bundle)),
                       "asset": str(asset_path.relative_to(bundle))})

        # 2. Dedupe: same bytes already imported -> cache hit, no write.
        hit = cache.get(sha)
        if hit and not args.force:
            result.update({"status": "cached", "concept": hit.get("concept", "?")})
            report.append(result)
            out.write(f"[cache hit] {src} -> {hit.get('concept', '?')} (unchanged)\n")
            return True

        # 3. Refuse to clobber without --force.
        if concept_path.exists() and not args.force:
            raise ImportError_(
                f"{concept_path.relative_to(bundle)} already exists — re-run with "
                "--force to replace it, or pick another --title/--dir")
        if asset_path.exists() and not args.force and sha not in cache:
            raise ImportError_(
                f"{asset_path.relative_to(bundle)} already exists and this exact "
                "content was never imported — --force to overwrite, or rename the source")

        # 4. Screen and assemble.
        body, screen_warnings = screen(md)
        warnings.extend(screen_warnings)
        if not body.strip():
            raise ImportError_("conversion produced empty content after screening")

        description = doc_meta.get("summary") or doc_meta.get("description") or ""
        if not description:
            first_para = next((ln.strip() for ln in body.splitlines()
                               if ln.strip() and not ln.startswith(("#", "|", "*"))), "")
            if first_para and first_para != title:
                description = (first_para[:140].rstrip() + ("…" if len(first_para) > 140 else ""))
        description = description or title

        source_id = "src-" + sha[:8]
        source_resource = f"/references/sources/{slug}{ext}"
        source_title = title or asset_label
        tags = ["imported"]

        concept_md = build_concept(
            title=title, description=description, body=body, source_id=source_id,
            source_resource=source_resource, source_title=source_title,
            by=args.by, session=args.session, sha=sha, last_modified=mtime,
            tags=tags)

        if args.dry_run:
            result.update({"status": "planned", "warnings": warnings})
            report.append(result)
            out.write(f"[dry-run] would import {src} -> {result['concept']} "
                      f"(asset {result['asset']})\n")
            for w in warnings:
                out.write(f"  warning: {w}\n")
            return True

        # 5. Write: asset, concept, (optional split parts), index, log, cache.
        sources_dir.mkdir(parents=True, exist_ok=True)
        asset_path.write_bytes(raw_bytes)
        concept_dir.mkdir(parents=True, exist_ok=True)
        concept_path.write_text(concept_md, "utf-8")

        split_parts = 0
        if args.split:
            split_parts = write_split_parts(
                body=body, slug=slug, concept_dir=concept_dir,
                max_words=args.split_words, source_id=source_id,
                source_resource=source_resource, source_title=source_title,
                title=title, by=args.by, session=args.session, sha=sha,
                mtime=mtime, tags=tags, force=args.force)
        elif args.by_heading:
            split_parts = write_heading_parts(
                body=body, slug=slug, concept_dir=concept_dir,
                source_id=source_id, source_resource=source_resource,
                source_title=source_title, title=title, by=args.by,
                session=args.session, sha=sha, mtime=mtime, tags=tags,
                force=args.force)

        update_index(bundle, concept_dir, concept_dir_rel, slug, title, description)
        if args.rights:
            write_descriptor(bundle=bundle, slug=slug, title=title,
                             asset_rel=source_resource, sha=sha,
                             source_id=source_id, mtime=mtime, args=args)
        result["link_target"] = Path(urllib.parse.urlsplit(origin).path).name or Path(origin).name
        cache[sha] = {"concept": f"{concept_dir_rel}/{slug}.md",
                      "asset": f"references/sources/{slug}{ext}",
                      "imported_at": now_rfc3339()}
        save_cache(bundle, cache)

        result.update({"status": "imported", "warnings": warnings,
                       "split_parts": split_parts})
        report.append(result)
        out.write(f"[imported] {src} -> {result['concept']} "
                  f"(asset {result['asset']}, sha {sha[:12]})\n")
        for w in warnings:
            out.write(f"  warning: {w}\n")
        return True
    except ImportError_ as exc:
        result.update({"status": "failed", "error": str(exc)})
        report.append(result)
        print(f"[failed] {src}: {exc}", file=sys.stderr)
        return False
    except Exception as exc:  # noqa: BLE001 - never traceback at the owner
        result.update({"status": "failed", "error": f"unexpected: {exc}"})
        report.append(result)
        print(f"[failed] {src}: unexpected error: {exc}", file=sys.stderr)
        return False


def write_heading_parts(*, body: str, slug: str, concept_dir: Path,
                        source_id: str, source_resource: str, source_title: str,
                        title: str, by: str, session: str | None, sha: str,
                        mtime: str, tags: list[str], force: bool) -> int:
    """Split strictly at markdown headings: one concept per heading section,
    no word cap. Distinct from --split (word-bounded chunks for an embedding
    window): this is for documents whose headings *are* the natural units —
    a book's chapters, a spec's sections. Each part inherits its heading path
    and cites the same source. Sections with no heading stay in the base
    concept; a document with no headings at all yields zero parts (the caller
    should not reach here — headings are the whole point)."""
    # Split keeping the heading lines; blocks alternate [pre, heading, text, ...].
    blocks = re.split(r"(?m)^(#{1,6} .+)$", body)
    parts: list[tuple[str, str]] = []  # (heading_text, section_text)
    heading_path: list[str] = []
    pre = blocks[0].strip()
    # Everything before the first heading belongs to the base concept, not a part.
    i = 1
    while i < len(blocks):
        heading = blocks[i].strip().lstrip("#").strip()
        level = len(blocks[i]) - len(blocks[i].lstrip("#"))
        # Maintain a heading path by level for context.
        heading_path = heading_path[:level - 1] + [heading]
        text_blocks = blocks[i + 1] if i + 1 < len(blocks) else ""
        section = (blocks[i].rstrip() + "\n\n" + text_blocks).strip()
        if section:
            parts.append((" > ".join(heading_path), section))
        i += 2

    written = 0
    for n, (hpath, text) in enumerate(parts, start=1):
        part_slug = f"{slug}-{n:02d}-{slugify(hpath.split(' > ')[-1])}"[:80]
        part_path = concept_dir / f"{part_slug}.md"
        if part_path.exists() and not force:
            continue
        part_md = build_concept(
            title=f"{title}: {hpath}",
            description=f"Section \"{hpath}\" of the imported source {title}.",
            body=text,
            source_id=source_id, source_resource=source_resource,
            source_title=source_title, by=by, session=session, sha=sha,
            last_modified=mtime, tags=tags + ["heading-part"])
        part_path.write_text(part_md, "utf-8")
        written += 1
    return written


def write_split_parts(*, body: str, slug: str, concept_dir: Path, max_words: int,
                      source_id: str, source_resource: str, source_title: str,
                      title: str, by: str, session: str | None, sha: str,
                      mtime: str, tags: list[str], force: bool) -> int:
    """Heading-bounded chunking (superops-team/okf pattern): split on headings,
    flush when the accumulated words exceed the cap, carry the heading path."""
    blocks = re.split(r"(?m)^(#{1,6} .+)$", body)
    chunks: list[tuple[str, str]] = []  # (heading_path, text)
    heading_path = ""
    cur: list[str] = []
    cur_words = 0

    def flush() -> None:
        nonlocal cur, cur_words
        if cur:
            chunks.append((heading_path, "\n".join(cur).strip()))
            cur, cur_words = [], 0

    i = 0
    while i < len(blocks):
        block = blocks[i]
        if re.match(r"^#{1,6} ", block):
            flush()
            heading_path = " > ".join(
                (heading_path.split(" > ") + [block.lstrip("# ").strip()])[-3:])
            heading_path = " > ".join(p for p in heading_path.split(" > ") if p)
            cur.append(block)
            cur_words += len(block.split())
        else:
            words = len(block.split())
            if cur_words + words > max_words and cur:
                flush()
                heading_path = heading_path  # keep path across flushes
            cur.append(block)
            cur_words += words
        i += 1
    flush()

    written = 0
    for n, (hpath, text) in enumerate(chunks[1:], start=2):  # part 1 is the concept itself
        part_path = concept_dir / f"{slug}-p{n}.md"
        if part_path.exists() and not force:
            continue
        part_md = build_concept(
            title=f"{title} (part {n})",
            description=f"Chunk {n} of the imported source; heading context: {hpath or 'none'}.",
            body=(f"*Heading context:* {hpath or 'none'}\n\n" + text),
            source_id=source_id, source_resource=source_resource,
            source_title=source_title, by=by, session=session, sha=sha,
            last_modified=mtime, tags=tags + ["split-part"])
        part_path.write_text(part_md, "utf-8")
        written += 1
    return written


def resolve_bundle(args) -> Path:
    """One resolution rule, shared with every other script: see okf_paths."""
    import okf_paths
    if args.bundle:
        path = Path(args.bundle).expanduser()
        if not path.is_dir():
            raise ImportError_(f"'{args.bundle}' is not a directory")
        return path.resolve()
    found = okf_paths.find_bundle()
    if found is None:
        raise ImportError_(okf_paths.explain())
    return found


def style_pdf(path: Path) -> dict:
    """Read-only typeface and geometry report of a PDF. Reports, never decides.

    A flat conversion keeps the words and throws away the two things that give
    them structure: which typeface drew them, and where. This reports both, so
    the refine pass can map runs by their job — a bold run is a label, an italic
    run a gloss, a dingbat a box or a bullet — instead of guessing from line
    order. It never infers the mapping; that stays with the agent."""
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError:
        raise ImportError_(
            f"{path.name}: PDF style report needs pypdf (tier 1). "
            "Install it (e.g. `uv pip install pypdf`).")
    reader = PdfReader(str(path))
    fonts: dict[str, dict] = {}
    runs: list[dict] = []
    for pageno, page in enumerate(reader.pages, 1):
        def visit(text, cm, tm, font_dict, font_size, _p=pageno):
            if not text or not text.strip():
                return
            base = "?"
            if font_dict is not None:
                try:
                    base = str(font_dict.get("/BaseFont", "?"))
                except Exception:  # noqa: BLE001
                    base = "?"
            base = base.split("+")[-1] or "?"
            entry = fonts.setdefault(base, {"runs": 0, "examples": [], "x_min": 1e9, "x_max": -1e9})
            entry["runs"] += 1
            entry["x_min"] = min(entry["x_min"], round(float(tm[4]), 1))
            entry["x_max"] = max(entry["x_max"], round(float(tm[4]), 1))
            if len(entry["examples"]) < 3:
                entry["examples"].append(text.strip()[:40])
            runs.append({"page": _p, "y": round(float(tm[5]), 1), "x": round(float(tm[4]), 1),
                         "font": base, "size": round(float(font_size or 0), 1),
                         "text": text.strip()})
        try:
            page.extract_text(visitor_text=visit)
        except Exception:  # noqa: BLE001
            continue
    symbol = {k: v for k, v in fonts.items()
              if any(t in k for t in ("Webdings", "Wingdings", "Symbol", "Zapf", "Dingbat"))}
    return {"path": str(path), "pages": len(reader.pages), "fonts": fonts,
            "symbol_fonts": symbol, "runs": runs}


def run_audit(args, t0: float) -> int:
    """Standalone --audit mode: audit PDF inputs, report, write nothing."""
    report: list[dict] = []
    ok = True
    out = sys.stderr if args.json_out else sys.stdout
    for src in args.inputs:
        path = local_path_from_input(src)
        entry: dict = {"input": src}
        try:
            if not path.exists():
                raise ImportError_(f"{path}: no such file")
            if path.suffix.lower() != ".pdf":
                raise ImportError_(
                    f"{path.name}: --audit only applies to PDFs (got {path.suffix or 'no extension'})")
            result = audit_pdf(path)
            entry.update(result)
            if args.styles:
                entry["styles"] = style_pdf(path)
            report.append(entry)
            flagged = result.get("flagged", [])
            verdict = result.get("verdict")
            if verdict == "no-text-layer":
                out.write(f"[audit] {src}: {result.get('detail', 'no text layer')}\n")
                ok = False
            else:
                out.write(f"[audit] {src}: {result['pages']} pages, "
                          f"median {result['median_chars']} chars, "
                          f"{len(flagged)} flagged for review\n")
                for f in flagged:
                    out.write(f"  page {f['page']}: {f['reason']}\n")
            st = entry.get("styles")
            if args.styles and st:
                out.write(f"[styles] {src}: {st['pages']} pages, {len(st['fonts'])} typefaces\n")
                for name, info in sorted(st["fonts"].items(), key=lambda kv: -kv[1]["runs"]):
                    ex = " | ".join(f'"{e}"' for e in info["examples"][:2])
                    out.write(f"  {name:<28} {info['runs']:>5} runs  x {info['x_min']:.0f}-{info['x_max']:.0f}  {ex}\n")
                if st["symbol_fonts"]:
                    out.write("  symbol fonts carry boxes and bullets, not words: "
                              + ", ".join(f"{k} ({v['runs']})" for k, v in st["symbol_fonts"].items()) + "\n")
        except ImportError_ as exc:
            entry.update({"status": "failed", "error": str(exc)})
            report.append(entry)
            out.write(f"[audit failed] {src}: {exc}\n")
            ok = False
        except Exception as exc:  # noqa: BLE001
            entry.update({"status": "failed", "error": f"unexpected: {exc}"})
            report.append(entry)
            out.write(f"[audit failed] {src}: unexpected error: {exc}\n")
            ok = False

    if args.json_out:
        print(json.dumps({"results": report, "ok": ok,
                          "elapsed_s": round(time.perf_counter() - t0, 2)},
                         indent=2))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="import.py", description="Import documents/URLs into an OKF bundle.")
    parser.add_argument("inputs", nargs="+", metavar="INPUT",
                        help="file path(s) or https URL(s)")
    parser.add_argument("--bundle", help="bundle root (default: ./assets/knowledge)")
    parser.add_argument("--dir", help="concept directory relative to bundle root")
    parser.add_argument("--title", help="override concept title (single input only; "
                        "for a batch write INPUT::Title per input)")
    parser.add_argument("--prefix", help="prefix every concept and asset slug with this token")
    parser.add_argument("--rights", help="x-mkp-rights value for a descriptor beside each asset "
                        "(e.g. CC-BY-4.0); the terms stay a human's call, this only stamps them")
    parser.add_argument("--export", choices=["permitted", "withheld"], default="withheld",
                        help="x-mkp-export for those descriptors (default: withheld)")
    parser.add_argument("--rights-statement", help="the licence notice, quoted verbatim")
    parser.add_argument("--rights-location", help="where that notice was read")
    parser.add_argument("--export-basis", help="why this export decision was made")
    parser.add_argument("--by", default="freehand/import.py",
                        help="generated.by actor")
    parser.add_argument("--session", help="x-mkp-session stamp")
    parser.add_argument("--by-heading", action="store_true",
                        help="split strictly at markdown headings into one concept "
                             "per section (for books/specs); distinct from --split")
    parser.add_argument("--split", action="store_true",
                        help="also emit heading-bounded chunks as <slug>-pN.md")
    parser.add_argument("--split-words", type=int, default=800)
    parser.add_argument("--force", action="store_true",
                        help="overwrite an existing concept/asset")
    parser.add_argument("--audit", action="store_true",
                        help="read-only per-page text-density audit of PDF inputs; "
                             "reports suspicious pages, writes nothing (no bundle needed)")
    parser.add_argument("--styles", action="store_true",
                        help="with --audit: also report each PDF's typefaces, run counts and "
                             "x-extents, so runs can be mapped by job (bold = label, italic = "
                             "gloss, dingbat = box). Reports only; the mapping stays with the agent.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true", dest="json_out")
    parser.add_argument("--no-validate", action="store_true")
    args = parser.parse_args(argv)
    if args.split and args.by_heading:
        parser.error("--split and --by-heading are mutually exclusive")
    if args.title and len(args.inputs) > 1:
        parser.error("--title would name every input the same thing; "
                     "write INPUT::Title per input instead")
    if args.rights and not args.rights_statement:
        print("[warn] --rights without --rights-statement: the descriptor will quote "
              "nothing, and a licence nobody quoted is a licence nobody read",
              file=sys.stderr)

    t0 = time.perf_counter()

    if args.audit:
        return run_audit(args, t0)

    try:
        bundle = resolve_bundle(args)
    except ImportError_ as exc:
        print(f"[usage] {exc}", file=sys.stderr)
        return 2
    if not (bundle / "index.md").exists():
        print(f"[usage] {bundle} does not look like a bundle root "
              "(no index.md)", file=sys.stderr)
        return 2

    cache = load_cache(bundle)
    report: list[dict] = []
    ok = True
    for spec in args.inputs:
        src, sep, override = spec.rpartition("::")
        if not sep:
            src, override = spec, ""
        args.title_override = override
        if not import_one(src, args, bundle, cache, report):
            ok = False
    if ok and not args.dry_run:
        retarget_run_links(bundle, report)
        entry = run_log_entry(args, report)
        if entry:
            append_log(bundle, entry)

    if ok and not args.dry_run and not args.no_validate:
        validate = Path(__file__).resolve().parent / "validate.py"
        if validate.exists():
            try:
                proc = subprocess.run(
                    [sys.executable, str(validate), str(bundle)],
                    capture_output=True, text=True, timeout=CONVERT_TIMEOUT)
                tail = (proc.stdout or proc.stderr).strip().splitlines()
                sys.stdout.write("[validate] " + (tail[-1] if tail else "no output") + "\n")
                if proc.returncode != 0:
                    ok = False
                    print("\n".join(tail), file=sys.stderr)
            except Exception as exc:  # noqa: BLE001
                print(f"[validate] skipped: {exc}", file=sys.stderr)

    if args.json_out:
        print(json.dumps({"results": report, "ok": ok,
                          "elapsed_s": round(time.perf_counter() - t0, 2)},
                         indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
