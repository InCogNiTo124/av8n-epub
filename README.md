# See How It Flies - EPUB & PDF Generator

A set of tools to download, clean, and convert John S. Denker's classic flight
physics book, [See How It Flies](https://www.av8n.com/how/), into modern EPUB
and PDF formats.

> ✨ **Vibecoded with Gemini 3**

## Features

- **Automated Download**: Fetches the latest content directly from av8n.com.
- **Smart Cleaning**: Removes navigation bars, marketing text, and fixes HTML
  formatting issues.
- **EPUB Generation**: Creates a properly structured EPUB with a clean Table of
  Contents and internal linking.
- **PDF Conversion**: Converts the EPUB into a polished PDF with working
  internal links and preserved copyright notices.

## Prerequisites

- Python 3.12+
- [uv](https://github.com/astral-sh/uv) (recommended for fast dependency
  management)

## Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/yourusername/av8n-epub.git
   cd av8n-epub
   ```

2. Install dependencies:
   ```bash
   uv sync
   ```

## Usage

The process is split into three steps:

### 1. Download Content

Fetch the raw HTML and images from the website.

```bash
uv run download.py
```

**Expectation**: You will see a progress bar or logs indicating files being
downloaded. A `raw_content` directory will be created.

### 2. Build EPUB

Process the raw content, clean up the HTML, and generate the EPUB file.

```bash
uv run build_epub.py
```

**Expectation**: The script parses chapters, cleans HTML tags, and assembles the
book. It outputs `See_How_It_Flies.epub`.

### 3. Convert to PDF

Convert the generated EPUB into a PDF document.

```bash
uv run convert_to_pdf.py
```

**Expectation**: The script extracts the EPUB, renders the HTML with CSS for
print, and outputs `See_How_It_Flies.pdf`.

## Architecture & Workflow

The project is designed as a pipeline where each step prepares data for the
next.

### 1. The Scraper (`download.py`)

This script mirrors the structure of the original website. It starts at the
index page and follows links to chapters and images.

- **Output**: A `raw_content/` directory that looks like this:
  ```
  raw_content/
  ├── index.html       # The main entry point
  ├── htm/             # Chapter HTML files (e.g., intro.html, energy.html)
  └── img48/           # Images used in the book
  ```

### 2. The Builder (`build_epub.py`)

This is the core logic. It uses `BeautifulSoup` to parse the raw HTML and
`EbookLib` to construct the EPUB.

- **Cleaning**: It strips out website-specific elements like navigation bars
  ("Next", "Previous"), search forms, and marketing banners.
- **Formatting**: It fixes spacing in headers (e.g., converting "1.2Energy" to
  "1.2 Energy") using regex.
- **Link Rewriting**: It converts absolute web links (e.g.,
  `av8n.com/how/htm/intro.html`) into relative internal links so the book works
  offline.
- **Assembly**: It creates a "Spine" (reading order) and a "Table of Contents"
  (navigation) for the EPUB container.

### 3. The Converter (`convert_to_pdf.py`)

This script bridges the gap between digital book and print document.

- **Extraction**: Since an EPUB is essentially a ZIP file of HTMLs, it extracts
  the content to a temporary directory.
- **Concatenation**: It stitches all chapter HTML files into a single massive
  HTML document.
- **Link Fixes**: It injects anchor tags (e.g., `<a id="intro.html"></a>`) so
  that internal links work within the single PDF file.
- **Rendering**: It uses `WeasyPrint` to render the HTML/CSS into a PDF,
  handling page breaks and layout.

## Under the Hood: EPUB vs. PDF

**What is an EPUB?** Think of an EPUB as a mini-website wrapped in a ZIP file.
It contains HTML files for text, CSS for styling, and images. It is
"reflowable," meaning the text adjusts to fit your screen size (like a phone or
e-reader). Our `build_epub.py` ensures that this internal website is clean and
navigable.

**What is a PDF?** A PDF is a "fixed-layout" format. It simulates a printed
piece of paper. To create it, we take the reflowable HTML from the EPUB and
"print" it virtually. We use specific CSS rules (like
`page-break-before: always`) to ensure chapters start on new pages and images
don't get cut off awkwardly.

## Credits

- **Content**: [John S. Denker](https://www.av8n.com/how/) - All rights to the
  original text and images belong to the author.
- **Development**: Built with the assistance of Gemini 3 Pro.
