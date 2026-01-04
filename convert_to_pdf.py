import os
import zipfile
import tempfile
from bs4 import BeautifulSoup
from weasyprint import HTML


def convert_epub_to_pdf(epub_path, output_path):
    print(f"Converting {epub_path} to {output_path}...")

    with tempfile.TemporaryDirectory() as temp_dir:
        # Extract EPUB
        with zipfile.ZipFile(epub_path, "r") as zip_ref:
            zip_ref.extractall(temp_dir)

        # Find OPF file
        opf_path = None
        for root, dirs, files in os.walk(temp_dir):
            for file in files:
                if file.endswith(".opf"):
                    opf_path = os.path.join(root, file)
                    break
            if opf_path:
                break

        if not opf_path:
            print("Error: Could not find OPF file in EPUB.")
            return

        # Parse OPF to get spine
        base_dir = os.path.dirname(opf_path)
        with open(opf_path, "r", encoding="utf-8") as f:
            soup = BeautifulSoup(f, "xml")

        # Map manifest items
        manifest = {}
        for item in soup.find_all("item"):
            manifest[item["id"]] = item["href"]

        # Get spine order and filenames
        spine_files = []
        spine_filenames = set()
        for itemref in soup.find_all("itemref"):
            item_id = itemref["idref"]
            if item_id in manifest:
                href = manifest[item_id]
                spine_files.append(os.path.join(base_dir, href))
                spine_filenames.add(os.path.basename(href))

        # Concatenate HTML content
        full_html = []

        # Add some basic CSS for PDF
        full_html.append("""
        <html>
        <head>
            <style>
                body { font-family: serif; line-height: 1.5; }
                img { max-width: 100%; height: auto; }
                h1, h2, h3 { page-break-after: avoid; }
                table { page-break-inside: avoid; }
                .page-break { page-break-before: always; }
            </style>
        </head>
        <body>
        """)

        for file_path in spine_files:
            if not os.path.exists(file_path):
                continue

            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                chapter_soup = BeautifulSoup(f, "html.parser")

            # Extract body content
            if chapter_soup.body:
                # Inject anchor for file-level linking
                basename = os.path.basename(file_path)
                anchor = chapter_soup.new_tag("a", id=basename)
                chapter_soup.body.insert(0, anchor)

                # Rewrite links
                for a in chapter_soup.find_all("a", href=True):
                    href = a["href"]
                    if "://" in href:
                        continue

                    if "#" in href:
                        path, fragment = href.split("#", 1)
                    else:
                        path, fragment = href, ""

                    target_filename = os.path.basename(path)

                    # If the link points to one of our spine files
                    if target_filename in spine_filenames:
                        if fragment:
                            new_href = f"#{fragment}"
                        else:
                            new_href = f"#{target_filename}"
                        a["href"] = new_href

                # Fix image paths to be absolute or relative to base_dir
                for img in chapter_soup.find_all("img"):
                    src = img.get("src")
                    if src:
                        # WeasyPrint handles relative paths if base_url is set correctly
                        pass

                # Add a page break before each chapter (except the first one ideally, but this is simple)
                full_html.append('<div class="page-break"></div>')
                full_html.append(str(chapter_soup.body.decode_contents()))

        full_html.append("</body></html>")

        # Generate PDF
        print("Rendering PDF...")
        HTML(string="".join(full_html), base_url=base_dir).write_pdf(output_path)
        print("Done.")


if __name__ == "__main__":
    epub_file = "See_How_It_Flies.epub"
    pdf_file = "See_How_It_Flies.pdf"

    if not os.path.exists(epub_file):
        print(f"File {epub_file} not found.")
    else:
        convert_epub_to_pdf(epub_file, pdf_file)
