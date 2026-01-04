import os
import re
import urllib.parse
from bs4 import BeautifulSoup
from ebooklib import epub

RAW_DIR = "raw_content"
OUTPUT_FILENAME = "See_How_It_Flies.epub"
BASE_URL = "https://www.av8n.com/how/"

# Regex Patterns
RE_MARKETING = re.compile(r"Marketing Needed -- Can You Help\?")
RE_NAV_LINKS = re.compile(r"Contents|Next|Previous|Up")
RE_BRACKETS = re.compile(r"\[\s*\]")
RE_SECTION_NUM = re.compile(r"(\b\d+(?:\.\d+)*\.?)([A-Z])")
RE_ASTERISK_NUM = re.compile(r"(\*)([A-Z])")
RE_TITLE_SPACING = re.compile(r"(\d)([A-Z])")

NAV_TEXTS = {
    "[Contents]",
    "[Next]",
    "[Prev]",
    "[Previous]",
    "Search",
    "[Index]",
    "Previous",
    "Next",
    "Contents",
    "Up",
    "[Up]",
}

TAGS_TO_FIX = ["h1", "h2", "h3", "h4", "h5", "h6", "a"]


def get_chapter_list():
    index_path = os.path.join(RAW_DIR, "index.html")
    if not os.path.exists(index_path):
        return []

    with open(index_path, "r", encoding="utf-8", errors="ignore") as f:
        soup = BeautifulSoup(f, "html.parser")

    chapters = [("Title Page", "index.html")]
    seen = {"index.html"}

    for a in soup.find_all("a", href=True):
        full_url = urllib.parse.urljoin(BASE_URL, a["href"])
        if "/how/htm/" not in full_url:
            continue

        filename = os.path.basename(urllib.parse.urlparse(full_url).path)
        if filename == "title.html" or filename in seen:
            continue

        seen.add(filename)
        title = a.get_text(strip=True).replace("\xa0", " ")
        title = RE_SECTION_NUM.sub(r"\1 \2", title)
        title = RE_ASTERISK_NUM.sub(r"\1 \2", title)
        chapters.append((title, filename))

    return chapters


def clean_soup(soup):
    # Remove unwanted tags
    for tag in soup.find_all(["script", "form"]):
        tag.decompose()

    # Remove marketing spam
    for element in soup.find_all(string=RE_MARKETING):
        if element.parent:
            element.parent.decompose()

    # Remove navigation divs
    for div in soup.find_all("div", style=True):
        if div.attrs is None:
            continue
        if "text-align:right" in div.get("style", ""):
            if div.find("a", string=RE_NAV_LINKS):
                # Check for copyright and preserve it
                copyright_node = div.find(string=re.compile("Copyright"))
                if copyright_node:
                    copyright_parent = copyright_node.parent
                    if copyright_parent.name == "div" and copyright_parent != div:
                        div.insert_after(copyright_parent)

                div.decompose()

    # Remove navigation links
    for a in soup.find_all("a"):
        if a.get_text().strip() in NAV_TEXTS:
            a.decompose()

    # Remove non-footnote hrs
    for hr in soup.find_all("hr"):
        if "footnoterule" not in hr.get("class", []):
            hr.decompose()

    # Clean text nodes (brackets and spacing)
    for text_node in soup.find_all(string=True):
        if not isinstance(text_node, str):
            continue

        cleaned = RE_BRACKETS.sub("", text_node).strip()
        if not cleaned and text_node.strip():
            text_node.replace_with("")
        elif cleaned != text_node:
            text_node.replace_with(RE_BRACKETS.sub("", text_node))

    # Fix spacing in headers and links
    for element in soup.find_all(TAGS_TO_FIX):
        # Internal spacing
        for text_node in element.find_all(string=True):
            if isinstance(text_node, str):
                text_val = text_node.replace("\xa0", " ")
                new_text = RE_SECTION_NUM.sub(r"\1 \2", text_val)
                new_text = RE_ASTERISK_NUM.sub(r"\1 \2", new_text)
                if new_text != text_node:
                    text_node.replace_with(new_text)

        # Boundary spacing
        text_nodes = list(element.find_all(string=True))
        for i in range(1, len(text_nodes)):
            prev, curr = text_nodes[i - 1], text_nodes[i]
            prev_str = str(prev).replace("\xa0", " ").strip()
            curr_str = str(curr).replace("\xa0", " ").strip()

            if not prev_str or not curr_str:
                continue

            is_number_end = (
                prev_str[-1].isdigit()
                or prev_str[-1] == "*"
                or (
                    prev_str.endswith(".")
                    and len(prev_str) > 1
                    and prev_str[-2].isdigit()
                )
            )

            if is_number_end and curr_str[0].isupper():
                curr.replace_with(" " + str(curr))

    return soup


def get_local_image_path(filename):
    possible_paths = [
        os.path.join(RAW_DIR, "img48", filename),
        os.path.join(RAW_DIR, "htm", filename),
        os.path.join(RAW_DIR, filename),
    ]
    for p in possible_paths:
        if os.path.exists(p):
            return p
    return None


def process_images(soup, book, image_cache):
    for img in soup.find_all("img"):
        src = img.get("src")
        if not src:
            continue

        filename = os.path.basename(urllib.parse.urlparse(src).path)
        if "motif" in filename:
            img.decompose()
            continue

        local_path = get_local_image_path(filename)
        if not local_path:
            print(f"  Warning: Image not found: {filename}")
            continue

        if filename in image_cache:
            epub_path = image_cache[filename]
        else:
            epub_path = f"images/{filename}"
            try:
                with open(local_path, "rb") as f:
                    content = f.read()

                epub_img = epub.EpubImage()
                epub_img.uid = f"img_{len(image_cache)}"
                epub_img.file_name = epub_path
                epub_img.content = content

                ext = os.path.splitext(filename)[1].lower()
                if ext == ".png":
                    epub_img.media_type = "image/png"
                elif ext in [".jpg", ".jpeg"]:
                    epub_img.media_type = "image/jpeg"
                elif ext == ".svg":
                    epub_img.media_type = "image/svg+xml"

                book.add_item(epub_img)
                image_cache[filename] = epub_path
            except Exception as e:
                print(f"  Error adding image {filename}: {e}")
                continue

        img["src"] = epub_path
    return soup


def process_links(soup, known_files):
    for a in soup.find_all("a", href=True):
        href = a["href"]

        # Handle protocol-relative URLs
        if href.startswith("//"):
            href = "https:" + href

        try:
            parsed = urllib.parse.urlparse(href)
        except ValueError:
            continue

        # Check if it's an internal link to av8n.com/how/
        if parsed.netloc == "www.av8n.com" and parsed.path.startswith("/how/"):
            path = parsed.path
            fragment = parsed.fragment

            filename = os.path.basename(path)
            if not filename or path.endswith("/"):
                filename = "index.html"

            if filename in known_files:
                new_href = filename
                if fragment:
                    new_href += "#" + fragment
                a["href"] = new_href

    return soup


def get_sections(soup, filename):
    sections = []
    current_h2 = None
    h2_children = []
    header_count = 0

    for header in soup.find_all(["h2", "h3"]):
        text = " ".join(header.get_text(strip=False).split())
        if not text:
            continue

        anchor_id = header.get("id")
        if not anchor_id:
            prev = header.find_previous_sibling("a")
            if prev and prev.get("id"):
                anchor_id = prev.get("id")
            else:
                base = re.sub(r"[^a-zA-Z0-9]", "_", os.path.splitext(filename)[0])
                anchor_id = f"{base}_sec_{header_count}"
                header["id"] = anchor_id

        header_count += 1
        link = epub.Link(f"{filename}#{anchor_id}", text, anchor_id)

        if header.name == "h2":
            if current_h2:
                sections.append(
                    (current_h2, h2_children) if h2_children else current_h2
                )
            current_h2 = link
            h2_children = []
        else:
            if current_h2:
                h2_children.append(link)
            else:
                sections.append(link)

    if current_h2:
        sections.append((current_h2, h2_children) if h2_children else current_h2)

    return sections


def create_chapter(book, title, filename, soup):
    # Fix title spacing
    title = RE_TITLE_SPACING.sub(r"\1 \2", title)

    # Build TOC sections (modifies soup with IDs)
    sections = get_sections(soup, filename)

    c = epub.EpubHtml(title=title, file_name=filename, lang="en")
    c.content = (
        "".join(str(tag) for tag in soup.body.contents) if soup.body else str(soup)
    )

    book.add_item(c)
    return c, sections


def main():
    book = epub.EpubBook()
    book.set_identifier("av8n-see-how-it-flies")
    book.set_title("See How It Flies")
    book.set_language("en")
    book.add_author("John S. Denker")

    cover_path = os.path.join(RAW_DIR, "img48", "thumb0.png")
    if os.path.exists(cover_path):
        print("Setting cover image...")
        with open(cover_path, "rb") as f:
            book.set_cover("cover.png", f.read())

    chapters_list = get_chapter_list()
    print(f"Found {len(chapters_list)} chapters.")

    known_files = {filename for _, filename in chapters_list}

    spine = []
    toc_items = []
    image_cache = {}

    for title, filename in chapters_list:
        local_path = os.path.join(
            RAW_DIR, filename if filename == "index.html" else f"htm/{filename}"
        )
        if not os.path.exists(local_path):
            print(f"Missing: {local_path}")
            continue

        print(f"Processing {filename}...")
        with open(local_path, "r", encoding="utf-8", errors="ignore") as f:
            soup = BeautifulSoup(f, "html.parser")

        soup = clean_soup(soup)
        soup = process_images(soup, book, image_cache)
        soup = process_links(soup, known_files)

        # Update title from h1 if possible
        h1 = soup.find("h1")
        if h1:
            title = " ".join(h1.get_text(strip=False).split())
        elif soup.title:
            title = " ".join(soup.title.get_text(strip=False).split())

        chapter, sections = create_chapter(book, title, filename, soup)
        spine.append(chapter)

        link = epub.Link(filename, title, filename)
        toc_items.append((link, sections) if sections else link)

    book.toc = toc_items
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())

    # Add nav to spine at the end so it's not the first page
    spine.append("nav")

    style = "body { font-family: serif; } img { max-width: 100%; }"
    book.add_item(
        epub.EpubItem(
            uid="style_nav",
            file_name="style/nav.css",
            media_type="text/css",
            content=style,
        )
    )

    book.spine = spine

    print(f"Writing {OUTPUT_FILENAME}...")
    epub.write_epub(OUTPUT_FILENAME, book, {})
    print("Done.")


if __name__ == "__main__":
    main()
