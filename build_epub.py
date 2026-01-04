import os
from bs4 import BeautifulSoup
from ebooklib import epub
import urllib.parse
import re

RAW_DIR = "raw_content"
OUTPUT_FILENAME = "See_How_It_Flies.epub"
BASE_URL = "https://www.av8n.com/how/"


def get_chapter_list():
    index_path = os.path.join(RAW_DIR, "index.html")
    if not os.path.exists(index_path):
        print("Index file not found.")
        return []

    with open(index_path, "r", encoding="utf-8", errors="ignore") as f:
        soup = BeautifulSoup(f, "html.parser")

    chapters = []
    seen = set()

    for a in soup.find_all("a", href=True):
        href = a["href"]
        # Normalize href
        # It might be absolute or relative
        full_url = urllib.parse.urljoin(BASE_URL, href)

        # We only want htm/*.html
        if "/how/htm/" in full_url:
            # Extract filename
            path = urllib.parse.urlparse(full_url).path
            filename = os.path.basename(path)

            # Filter unwanted
            if filename in [
                "xref.html",
                "bibl.html",
                "about.html",
                "author.html",
                "title.html",
            ]:
                continue

            if filename not in seen:
                seen.add(filename)
                # Store tuple (title, filename)
                title = a.get_text(strip=True)
                chapters.append((title, filename))

    return chapters


def clean_soup(soup):
    # Remove scripts
    for s in soup.find_all("script"):
        s.decompose()

    # Remove forms (search)
    for f in soup.find_all("form"):
        f.decompose()

    # Remove navigation divs
    # They usually contain [Contents], [Next], etc.
    # Strategy: Find links with specific text and remove their container if it looks like a nav bar
    # Or just remove the links themselves.

    nav_texts = [
        "[Contents]",
        "[Next]",
        "[Prev]",
        "[Previous]",
        "Search",
        "[Index]",
        "Previous",
        "Next",
        "Contents",
    ]

    for a in soup.find_all("a"):
        if a.get_text().strip() in nav_texts:
            # Check parent
            # If parent is a div with text-align:right or similar, maybe remove parent?
            # But sometimes they are just loose.
            # Let's just remove the link for now.
            a.decompose()

    # Also remove the "Navigation" text that might be left over like "[]"
    # This is hard to do perfectly without regex on text nodes.

    # Remove specific divs if we can identify them
    # In intro.html: <div style="text-align:right"> ... </div>
    for div in soup.find_all("div", style=True):
        if "text-align:right" in div["style"]:
            # Check if it contains nav links
            if div.find("a", string=re.compile(r"Contents|Next|Previous")):
                div.decompose()

    return soup


def process_images(soup, book, image_cache):
    for img in soup.find_all("img"):
        src = img.get("src")
        if not src:
            continue

        # Determine local path of the image
        # The HTML files are in raw_content/htm/
        # The src might be relative "../img48/foo.png" or absolute "//www.av8n.com/how/img48/foo.png"

        filename = os.path.basename(urllib.parse.urlparse(src).path)

        # Skip motifs/icons if desired
        if "motif" in filename:
            img.decompose()
            continue

        # Try to find the file in raw_content/img48/ or raw_content/htm/
        # We downloaded images to raw_content/img48/ mostly.

        possible_paths = [
            os.path.join(RAW_DIR, "img48", filename),
            os.path.join(RAW_DIR, "htm", filename),  # Sometimes images are in htm?
        ]

        local_img_path = None
        for p in possible_paths:
            if os.path.exists(p):
                local_img_path = p
                break

        if not local_img_path:
            print(f"  Warning: Image not found locally: {src} -> {filename}")
            continue

        # Add to EPUB
        if filename in image_cache:
            epub_path = image_cache[filename]
        else:
            epub_path = f"images/{filename}"
            try:
                with open(local_img_path, "rb") as f:
                    content = f.read()

                epub_img = epub.EpubImage()
                epub_img.uid = f"img_{len(image_cache)}"
                epub_img.file_name = epub_path
                epub_img.content = content
                # Guess mime type
                if filename.lower().endswith(".png"):
                    epub_img.media_type = "image/png"
                elif filename.lower().endswith(".jpg") or filename.lower().endswith(
                    ".jpeg"
                ):
                    epub_img.media_type = "image/jpeg"
                elif filename.lower().endswith(".svg"):
                    epub_img.media_type = "image/svg+xml"

                book.add_item(epub_img)
                image_cache[filename] = epub_path
            except Exception as e:
                print(f"  Error adding image {filename}: {e}")
                continue

        # Update src
        img["src"] = epub_path

    return soup


def main():
    book = epub.EpubBook()
    book.set_identifier("av8n-see-how-it-flies")
    book.set_title("See How It Flies")
    book.set_language("en")
    book.add_author("John S. Denker")

    chapters_list = get_chapter_list()
    print(f"Found {len(chapters_list)} chapters to process.")

    spine = ["nav"]
    toc_items = []
    image_cache = {}

    for title, filename in chapters_list:
        local_path = os.path.join(RAW_DIR, "htm", filename)
        if not os.path.exists(local_path):
            print(f"Chapter file missing: {local_path}")
            continue

        print(f"Processing {filename}...")

        with open(local_path, "r", encoding="utf-8", errors="ignore") as f:
            soup = BeautifulSoup(f, "html.parser")

        soup = clean_soup(soup)
        soup = process_images(soup, book, image_cache)

        # Get better title from h1 if available
        h1 = soup.find("h1")
        if h1:
            title = h1.get_text(strip=True)
        elif soup.title:
            title = soup.title.get_text(strip=True)

        c = epub.EpubHtml(title=title, file_name=filename, lang="en")

        # Extract body content
        body = soup.body
        if body:
            # We want the content inside body, not the body tag itself usually,
            # but ebooklib wraps content in body anyway?
            # Actually EpubHtml.content expects the full HTML or just body content.
            # Let's give it the body content.
            c.content = "".join([str(tag) for tag in body.contents])
        else:
            c.content = str(soup)

        book.add_item(c)
        spine.append(c)
        toc_items.append(c)

    book.toc = toc_items
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())

    style = "body { font-family: serif; } img { max-width: 100%; }"
    nav_css = epub.EpubItem(
        uid="style_nav", file_name="style/nav.css", media_type="text/css", content=style
    )
    book.add_item(nav_css)

    book.spine = spine

    print(f"Writing {OUTPUT_FILENAME}...")
    epub.write_epub(OUTPUT_FILENAME, book, {})
    print("Done.")


if __name__ == "__main__":
    main()
