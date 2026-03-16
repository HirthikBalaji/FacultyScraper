"""
Amrita Vishwa Vidyapeetham - Full Faculty Scraper
---------------------------------------------------
Step 1: Scrapes all faculty listing pages (1–8) for Chennai campus (cmp=45)
Step 2: For each faculty, visits their profile URL and scrapes deep details:
        - Bio, Qualification, Email, Scopus ID, Research Interests
        - Publications (Journal Articles, Conference Proceedings, Books)
        - Experience, Achievements, Text Books, Conferences Organized

Output: amrita_faculty_full.csv        — flat summary (one row per faculty)
        amrita_faculty_full.json       — full nested data with all publications
        faculty_profiles/<slug>.txt    — one richly-formatted text file per faculty
"""

import os
import re
import csv
import json
import time
import requests
from bs4 import BeautifulSoup

# ── Config ───────────────────────────────────────────────────────────────────
FACULTY_URL   = "https://www.amrita.edu/faculty/"
CAMPUS_PARAM  = "?cmp=45"
TOTAL_PAGES   = 8
DELAY_LISTING = 1.0   # seconds between listing page requests
DELAY_PROFILE = 1.5   # seconds between individual profile requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}


# ── Helpers ──────────────────────────────────────────────────────────────────
def get_listing_url(page: int) -> str:
    if page == 1:
        return f"{FACULTY_URL}{CAMPUS_PARAM}"
    return f"{FACULTY_URL}page/{page}/{CAMPUS_PARAM}"


def fetch(session: requests.Session, url: str):
    try:
        r = session.get(url, timeout=20)
        r.raise_for_status()
        return BeautifulSoup(r.text, "html.parser")
    except requests.RequestException as e:
        print(f"    [ERROR] {url} — {e}")
        return None


# ── Listing page parser ───────────────────────────────────────────────────────
def parse_listing_page(soup: BeautifulSoup, page_num: int) -> list:
    stubs = []
    name_tags = soup.select("h6 a[href*='/faculty/']")

    for tag in name_tags:
        name        = tag.get_text(strip=True)
        profile_url = tag["href"]

        # Designation: text after the h6 inside the card container
        card = tag.find_parent(
            lambda t: t.name in ["div", "article", "li"] and t.find("img")
        )
        designation = ""
        if card:
            h6 = card.find("h6")
            if h6:
                parts = [
                    sib.get_text(strip=True)
                    for sib in h6.next_siblings
                    if hasattr(sib, "get_text") and sib.get_text(strip=True)
                ]
                designation = " | ".join(parts)

        img_url = ""
        if card:
            img = card.find("img")
            if img:
                img_url = img.get("src") or img.get("data-src", "")

        stubs.append({
            "name":        name,
            "profile_url": profile_url,
            "designation": designation,
            "image_url":   img_url,
            "page":        page_num,
        })
    return stubs


# ── Profile page parser ───────────────────────────────────────────────────────
def parse_profile_page(soup: BeautifulSoup) -> dict:
    data = {}
    full_text = soup.get_text()

    # Email
    email_tag = soup.find("a", href=re.compile(r"^mailto:"))
    data["email"] = email_tag["href"].replace("mailto:", "").strip() if email_tag else ""

    # Scopus profile URL
    scopus_tag = soup.find("a", href=re.compile(r"scopus\.com"))
    data["scopus_url"] = scopus_tag["href"].strip() if scopus_tag else ""

    # Qualification
    qual_match = re.search(r"Qualification[:\s]+([^\n<\|]+)", full_text)
    data["qualification"] = qual_match.group(1).strip() if qual_match else ""

    # Research Interests
    ri_match = re.search(r"Research Interest[s]?[:\s]+([^\n]+)", full_text)
    data["research_interests"] = ri_match.group(1).strip() if ri_match else ""

    # Bio (tab-fac0)
    bio_div = soup.find("div", id="tab-fac0")
    data["bio"] = bio_div.get_text(separator=" ", strip=True) if bio_div else ""

    # Publications: Journal Articles (tab sub-section)
    data["journal_articles"]      = _parse_pub_section(soup, "journal-article")
    data["conference_proceedings"] = _parse_pub_section(soup, "conference-proceedings")
    data["books"]                  = _parse_pub_section(soup, "book")

    # Qualifications detail (tab-fac2)
    qual_div = soup.find("div", id="tab-fac2")
    data["qualifications_detail"] = qual_div.get_text(separator="\n", strip=True) if qual_div else ""

    # Experience (tab-fac3)
    exp_div = soup.find("div", id="tab-fac3")
    data["experience"] = exp_div.get_text(separator="\n", strip=True) if exp_div else ""

    # Text Books (tab-fac4)
    tb_div = soup.find("div", id="tab-fac4")
    data["text_books"] = tb_div.get_text(separator="\n", strip=True) if tb_div else ""

    # Achievements (tab-fac5)
    ach_div = soup.find("div", id="tab-fac5")
    data["achievements"] = ach_div.get_text(separator="\n", strip=True) if ach_div else ""

    # Conferences Organized (tab-fac6)
    conf_div = soup.find("div", id="tab-fac6")
    data["conferences_organized"] = conf_div.get_text(separator="\n", strip=True) if conf_div else ""

    return data


def _parse_pub_section(soup: BeautifulSoup, section_id: str) -> list:
    """Parse publications list from a tab sub-section."""
    pubs = []
    section = soup.find("div", id=section_id)
    if not section:
        return pubs

    current_year = ""
    for elem in section.find_all(["h3", "h4", "strong"]):
        # Year heading detection
        txt = elem.get_text(strip=True)
        if re.fullmatch(r"\d{4}", txt):
            current_year = txt
            continue

        if elem.name == "h3":
            pub = {"year": current_year, "title": txt, "url": "", "citation": "", "publisher": ""}
            link = elem.find("a")
            if link:
                pub["url"] = link.get("href", "")

            # Gather sibling text until next h3
            meta_parts = []
            for sib in elem.next_siblings:
                if sib.name == "h3":
                    break
                if hasattr(sib, "get_text"):
                    t = sib.get_text(strip=True)
                    if t:
                        meta_parts.append(t)

            combined = " ".join(meta_parts)
            cite_m = re.search(
                r"Cite this Research Publication\s*:\s*(.+?)(?=Publisher\s*:|$)",
                combined, re.S
            )
            pub_m = re.search(r"Publisher\s*:\s*(.+?)(?=Year\s*:|$)", combined, re.S)

            pub["citation"]  = cite_m.group(1).strip() if cite_m else combined.strip()
            pub["publisher"] = pub_m.group(1).strip()  if pub_m  else ""
            pubs.append(pub)

    return pubs


# ── Main scrape orchestrator ──────────────────────────────────────────────────
def scrape_all(deep: bool = True) -> list:
    session = requests.Session()
    session.headers.update(HEADERS)

    # Phase 1 — listing pages
    all_stubs = []
    for page in range(1, TOTAL_PAGES + 1):
        url = get_listing_url(page)
        print(f"[Listing] Page {page}/{TOTAL_PAGES}: {url}")
        soup = fetch(session, url)
        if soup:
            stubs = parse_listing_page(soup, page)
            print(f"           → {len(stubs)} faculty found")
            all_stubs.extend(stubs)
        if page < TOTAL_PAGES:
            time.sleep(DELAY_LISTING)

    print(f"\nTotal stubs collected: {len(all_stubs)}")

    if not deep:
        return all_stubs

    # Phase 2 — individual profile pages
    print("\n[Profiles] Deep-scraping each profile page...\n")
    for i, stub in enumerate(all_stubs, 1):
        url = stub.get("profile_url", "")
        if not url:
            continue
        print(f"  [{i:>3}/{len(all_stubs)}] {stub['name']}")
        soup = fetch(session, url)
        if soup:
            stub.update(parse_profile_page(soup))
        time.sleep(DELAY_PROFILE)

    return all_stubs


# ── Output writers ────────────────────────────────────────────────────────────
CSV_FIELDS = [
    "name", "designation", "email", "qualification", "research_interests",
    "scopus_url", "profile_url", "image_url", "page",
    "bio",
    "journal_article_count", "conference_count", "book_count",
    "qualifications_detail", "experience", "text_books",
    "achievements", "conferences_organized",
]

def save_csv(data: list, filename: str = "amrita_faculty_full.csv"):
    rows = []
    for f in data:
        row = {k: f.get(k, "") for k in CSV_FIELDS
               if k not in ("journal_article_count", "conference_count", "book_count")}
        row["journal_article_count"] = len(f.get("journal_articles", []))
        row["conference_count"]      = len(f.get("conference_proceedings", []))
        row["book_count"]            = len(f.get("books", []))
        rows.append(row)

    with open(filename, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {len(rows)} records → {filename}")


def save_json(data: list, filename: str = "amrita_faculty_full.json"):
    with open(filename, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    print(f"Saved {len(data)} records → {filename}")


def _slug(name: str) -> str:
    """Convert a faculty name to a safe filename slug."""
    slug = name.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s]+", "_", slug)
    slug = re.sub(r"-+", "_", slug)
    return slug[:80]  # cap length


def _section(title: str, content: str, width: int = 70) -> str:
    """Return a formatted section block for the text file."""
    if not content or not content.strip():
        return ""
    bar = "─" * width
    return f"\n{bar}\n  {title.upper()}\n{bar}\n{content.strip()}\n"


def _pub_block(pubs: list, kind: str) -> str:
    """Format a list of publications into a readable block."""
    if not pubs:
        return ""
    lines = []
    current_year = None
    for i, p in enumerate(pubs, 1):
        if p.get("year") and p["year"] != current_year:
            current_year = p["year"]
            lines.append(f"\n  ── {current_year} ──")
        lines.append(f"\n  [{i}] {p.get('title', 'Untitled')}")
        if p.get("citation"):
            lines.append(f"      Citation  : {p['citation']}")
        if p.get("publisher"):
            lines.append(f"      Publisher : {p['publisher']}")
        if p.get("url"):
            lines.append(f"      URL       : {p['url']}")
    return "\n".join(lines)


def faculty_to_text(f: dict) -> str:
    """Render a single faculty dict as a formatted plain-text string."""
    WIDTH = 70
    DOUBLE = "═" * WIDTH

    lines = []

    # ── Header ──
    lines.append(DOUBLE)
    lines.append(f"  {f.get('name', 'Unknown').upper()}")
    lines.append(DOUBLE)
    lines.append(f"  {f.get('designation', '')}")
    lines.append("")

    # ── Contact & Links ──
    if f.get("email"):
        lines.append(f"  Email      : {f['email']}")
    if f.get("profile_url"):
        lines.append(f"  Profile    : {f['profile_url']}")
    if f.get("scopus_url"):
        lines.append(f"  Scopus     : {f['scopus_url']}")
    if f.get("image_url"):
        lines.append(f"  Photo      : {f['image_url']}")
    lines.append("")

    # ── Core info ──
    if f.get("qualification"):
        lines.append(f"  Qualification     : {f['qualification']}")
    if f.get("research_interests"):
        lines.append(f"  Research Interests: {f['research_interests']}")
    lines.append("")

    # ── Bio ──
    lines.append(_section("Biography", f.get("bio", ""), WIDTH))

    # ── Qualifications detail ──
    lines.append(_section("Qualifications", f.get("qualifications_detail", ""), WIDTH))

    # ── Experience ──
    lines.append(_section("Experience", f.get("experience", ""), WIDTH))

    # ── Journal Articles ──
    ja = _pub_block(f.get("journal_articles", []), "Journal Article")
    if ja:
        bar = "─" * WIDTH
        lines.append(f"\n{bar}\n  JOURNAL ARTICLES  ({len(f.get('journal_articles', []))} total)\n{bar}")
        lines.append(ja)

    # ── Conference Proceedings ──
    cp = _pub_block(f.get("conference_proceedings", []), "Conference")
    if cp:
        bar = "─" * WIDTH
        lines.append(f"\n{bar}\n  CONFERENCE PROCEEDINGS  ({len(f.get('conference_proceedings', []))} total)\n{bar}")
        lines.append(cp)

    # ── Books ──
    bk = _pub_block(f.get("books", []), "Book")
    if bk:
        bar = "─" * WIDTH
        lines.append(f"\n{bar}\n  BOOKS  ({len(f.get('books', []))} total)\n{bar}")
        lines.append(bk)

    # ── Text Books authored ──
    lines.append(_section("Text Books Authored", f.get("text_books", ""), WIDTH))

    # ── Achievements ──
    lines.append(_section("Achievements & Awards", f.get("achievements", ""), WIDTH))

    # ── Conferences Organized ──
    lines.append(_section("Conferences Organized", f.get("conferences_organized", ""), WIDTH))

    # ── Footer ──
    lines.append("\n" + DOUBLE + "\n")

    return "\n".join(filter(lambda x: x is not None, lines))


def save_text_files(data: list, folder: str = "faculty_profiles"):
    """Save one .txt file per faculty into `folder`."""
    os.makedirs(folder, exist_ok=True)
    saved = 0
    for f in data:
        name = f.get("name", "unknown")
        slug = _slug(name)
        if not slug:
            slug = f"faculty_{saved+1}"
        filepath = os.path.join(folder, f"{slug}.txt")
        try:
            with open(filepath, "w", encoding="utf-8") as fh:
                fh.write(faculty_to_text(f))
            saved += 1
        except OSError as e:
            print(f"    [ERROR] Could not write {filepath}: {e}")
    print(f"Saved {saved} text files → {folder}/")


# ── Entry point ───────────────────────────────────────────────────────────────
def main():
    print("=" * 65)
    print("  Amrita Vishwa Vidyapeetham — Full Faculty Scraper")
    print(f"  Campus: Chennai (cmp=45)  |  Pages: 1 to {TOTAL_PAGES}")
    print("=" * 65)

    faculty_data = scrape_all(deep=True)

    print(f"\n✓ Total faculty scraped: {len(faculty_data)}")

    if faculty_data:
        s = faculty_data[0]
        print(f"\nSample — {s.get('name')}:")
        print(f"  Email            : {s.get('email', 'N/A')}")
        print(f"  Qualification    : {s.get('qualification', 'N/A')}")
        print(f"  Research Interests: {s.get('research_interests', 'N/A')[:70]}...")
        print(f"  Journal Articles : {len(s.get('journal_articles', []))}")
        print(f"  Conf. Proceedings: {len(s.get('conference_proceedings', []))}")
        print(f"  Books            : {len(s.get('books', []))}")

    save_csv(faculty_data,  "amrita_faculty_full.csv")
    save_json(faculty_data, "amrita_faculty_full.json")
    save_text_files(faculty_data, "faculty_profiles")

    print("\n✓ Done!")
    print("   amrita_faculty_full.csv     — flat summary (one row per faculty)")
    print("   amrita_faculty_full.json    — full nested data with all publications")
    print("   faculty_profiles/<name>.txt — one detailed text file per faculty")


if __name__ == "__main__":
    main()