import requests
from bs4 import BeautifulSoup
import os
import urllib.parse
import concurrent.futures

BASE_URL = "https://www.av8n.com/how/"
OUTPUT_DIR = "raw_content"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
}


def save_file(url, content):
    # Determine local path
    parsed = urllib.parse.urlparse(url)
    path = parsed.path

    # Remove leading slash
    if path.startswith("/"):
        path = path[1:]

    # If path starts with 'how/', remove it to make 'how' the root or just inside raw_content
    # The base url is av8n.com/how/.
    # If we get av8n.com/how/htm/intro.html, we want raw_content/htm/intro.html

    if path.startswith("how/"):
        path = path[4:]

    if not path or path.endswith("/"):
        path = os.path.join(path, "index.html")

    local_path = os.path.join(OUTPUT_DIR, path)

    # Create directories
    os.makedirs(os.path.dirname(local_path), exist_ok=True)

    with open(local_path, "wb") as f:
        f.write(content)

    return local_path


def download_resource(url, session=None):
    if session is None:
        session = requests.Session()

    try:
        # Check if already downloaded? (Maybe skip for now to ensure freshness or check existence)
        # Let's check existence to speed up re-runs
        parsed = urllib.parse.urlparse(url)
        path = parsed.path
        if path.startswith("/"):
            path = path[1:]
        if path.startswith("how/"):
            path = path[4:]

        if not path or path.endswith("/"):
            path = os.path.join(path, "index.html")

        local_path = os.path.join(OUTPUT_DIR, path)

        if os.path.exists(local_path):
            # print(f"Skipping {url} (already exists)")
            return local_path, True  # True = cached

        print(f"Downloading {url}...")
        resp = session.get(url, headers=HEADERS)
        resp.raise_for_status()
        save_file(url, resp.content)
        # time.sleep(0.1)  # Be nice - removed for parallel
        return local_path, False
    except Exception as e:
        print(f"Failed to download {url}: {e}")
        return None, False


def process_chapter(chapter_url):
    session = requests.Session()
    local_chap_path, cached = download_resource(chapter_url, session)
    if not local_chap_path:
        return

    # Parse chapter to find images
    # We read the file we just saved (or cached)
    try:
        with open(local_chap_path, "r", encoding="utf-8", errors="ignore") as f:
            chap_soup = BeautifulSoup(f, "html.parser")

        # Find images
        images = []
        for img in chap_soup.find_all("img"):
            src = img.get("src")
            if src:
                img_full_url = urllib.parse.urljoin(chapter_url, src)
                images.append(img_full_url)

        # Download images
        # We can do this sequentially within the thread, or submit them too.
        # Sequential per chapter is probably fine.
        for img_url in images:
            download_resource(img_url, session)
    except Exception as e:
        print(f"Error processing chapter {chapter_url}: {e}")


def main():
    session = requests.Session()

    # 1. Fetch Main Page (TOC)
    print("Fetching TOC...")
    toc_path, _ = download_resource(BASE_URL, session)
    if not toc_path:
        print("Could not fetch TOC. Exiting.")
        return

    # Read TOC to find chapters
    # We need to read the local file now? Or just re-parse the content we just downloaded?
    # Let's read the local file.
    # Note: BASE_URL might map to index.html or similar.
    # If BASE_URL is .../how/, it usually serves index.html.
    # Let's see what save_file did.
    # If path ends in /, save_file might fail or create a directory.
    # Let's fix save_file logic for directory paths.

    # Actually, let's just re-fetch TOC in memory for parsing to be safe,
    # or handle the filename explicitly.
    resp = session.get(BASE_URL, headers=HEADERS)
    soup = BeautifulSoup(resp.content, "html.parser")

    # Save the main page as index.html if it wasn't saved correctly
    # (The previous download_resource might have tried to save to 'raw_content/' which is a dir)
    with open(os.path.join(OUTPUT_DIR, "index.html"), "wb") as f:
        f.write(resp.content)

    # Download images from the main page (TOC)
    print("Downloading images from TOC...")
    toc_images = []
    for img in soup.find_all("img"):
        src = img.get("src")
        if src:
            img_full_url = urllib.parse.urljoin(BASE_URL, src)
            toc_images.append(img_full_url)

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        executor.map(download_resource, toc_images)

    chapters = []
    seen_urls = set()

    # Find all links in TOC
    for a in soup.find_all("a", href=True):
        href = a["href"]
        full_url = urllib.parse.urljoin(BASE_URL, href)
        url_no_frag = full_url.split("#")[0]

        # We are interested in html files in /how/htm/
        if "/how/htm/" in url_no_frag and url_no_frag not in seen_urls:
            # Filter out non-content pages if needed
            # User requested to include bibliography, about, author, index etc.
            if "title.html" in url_no_frag:
                continue

            seen_urls.add(url_no_frag)
            chapters.append(url_no_frag)

    print(f"Found {len(chapters)} chapters.")

    # 2. Download Chapters and their Images in Parallel
    print("Downloading chapters in parallel...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        executor.map(process_chapter, chapters)

    print("Download complete.")


if __name__ == "__main__":
    main()
