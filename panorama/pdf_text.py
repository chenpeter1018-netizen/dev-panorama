"""Optional PDF text in a short-lived helper. Missing readers leave a name-only entry."""

import io
import sys


def main():
    source = sys.stdin.buffer.read(5 * 1024 * 1024 + 1)
    try:
        from pypdf import PdfReader
    except ImportError:
        import pymupdf

        doc = pymupdf.open(stream=source, filetype='pdf')
        pages = (doc[i].get_text() for i in range(min(40, len(doc))))
    else:
        doc = PdfReader(io.BytesIO(source))
        pages = (doc.pages[i].extract_text() for i in range(min(40, len(doc.pages))))
    budget = 180000
    for page in pages:
        snippet = (page + '\n')[:budget]
        sys.stdout.buffer.write(snippet.encode('utf8', 'replace'))
        budget -= len(snippet)
        if budget <= 0:
            break


if __name__ == '__main__':
    main()
