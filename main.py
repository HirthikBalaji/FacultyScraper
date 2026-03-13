"""
Amrita Vishwa Vidyapeetham - Faculty Scraper
Scrapes all faculty data from pages 1-8 for Chennai campus (cmp=45)
"""

import requests
from bs4 import BeautifulSoup
import csv
import json
import time

BASE_URL = "https://www.amrita.edu"
FACULTY_URL = "https://www.amrita.edu/faculty/"
CAMPUS_PARAM = "?cmp=45"
TOTAL_PAGES = 8

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}


def get_page_url(page_num: int) -> str:
    """Build the URL for a given page number."""
    if page_num == 1:
        return f"{FACULTY_URL}{CAMPUS_PARAM}"
    return f"{FACULTY_URL}page/{page_num}/{CAMPUS_PARAM}"


def parse_faculty_cards(soup: BeautifulSoup) -> list[dict]:
    """Extract all faculty cards from a parsed page."""
    faculty_list = []

    # Faculty cards are <article> or wrapped in anchor tags pointing to /faculty/<slug>/
    # Each card has: image, name (h6 > a), designation (p or span)
    cards = soup.select("article") or soup.select(".faculty-card")

    # Fallback: find all h6 tags that contain faculty profile links
    if not cards:
        # The page uses h6 > a structure for names
        name_tags = soup.select("h6 a[href*='/faculty/']")
        for tag in name_tags:
            name = tag.get_text(strip=True)
            profile_url = tag["href"]

            # Get designation — it's in the next sibling or parent's next sibling
            parent = tag.find_parent()
            designation = ""

            # Walk up to find the card container and get designation text
            card_container = tag.find_parent(
                lambda t: t.name in ["div", "article", "li"]
                and t.find("img")
            )
            if card_container:
                # Designation is all text after the h6
                h6 = card_container.find("h6")
                if h6:
                    # Collect text nodes after h6
                    siblings = []
                    for sib in h6.next_siblings:
                        text = sib.get_text(strip=True) if hasattr(sib, "get_text") else str(sib).strip()
                        if text:
                            siblings.append(text)
                    designation = " | ".join(siblings)

            # Get image URL
            img_tag = None
            if card_container:
                img_tag = card_container.find("img")
            image_url = ""
            if img_tag:
                image_url = img_tag.get("src") or img_tag.get("data-src", "")

            faculty_list.append(
                {
                    "name": name,
                    "profile_url": profile_url,
                    "designation": designation,
                    "image_url": image_url,
                }
            )
        return faculty_list

    # If article/card elements found, parse them directly
    for card in cards:
        name_tag = card.select_one("h6 a") or card.select_one("h5 a") or card.select_one("a")
        if not name_tag:
            continue

        name = name_tag.get_text(strip=True)
        profile_url = name_tag.get("href", "")

        h6 = card.find("h6")
        designation = ""
        if h6:
            siblings = []
            for sib in h6.next_siblings:
                text = sib.get_text(strip=True) if hasattr(sib, "get_text") else str(sib).strip()
                if text:
                    siblings.append(text)
            designation = " | ".join(siblings)

        img_tag = card.find("img")
        image_url = ""
        if img_tag:
            image_url = img_tag.get("src") or img_tag.get("data-src", "")

        faculty_list.append(
            {
                "name": name,
                "profile_url": profile_url,
                "designation": designation,
                "image_url": image_url,
            }
        )

    return faculty_list


def scrape_all_pages() -> list[dict]:
    """Scrape faculty data from all 8 pages."""
    all_faculty = []
    session = requests.Session()
    session.headers.update(HEADERS)

    for page in range(1, TOTAL_PAGES + 1):
        url = get_page_url(page)
        print(f"Scraping page {page}/{TOTAL_PAGES}: {url}")

        try:
            response = session.get(url, timeout=15)
            response.raise_for_status()
        except requests.RequestException as e:
            print(f"  ERROR fetching page {page}: {e}")
            continue

        soup = BeautifulSoup(response.text, "html.parser")
        faculty_on_page = parse_faculty_cards(soup)

        print(f"  Found {len(faculty_on_page)} faculty members on page {page}")
        for f in faculty_on_page:
            f["page"] = page  # track source page
        all_faculty.extend(faculty_on_page)

        # Be polite — small delay between requests
        if page < TOTAL_PAGES:
            time.sleep(1.0)

    return all_faculty


def save_to_csv(faculty_data: list[dict], filename: str = "amrita_faculty.csv"):
    """Save faculty data to a CSV file."""
    if not faculty_data:
        print("No data to save.")
        return

    fieldnames = ["name", "designation", "profile_url", "image_url", "page"]
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(faculty_data)
    print(f"Saved {len(faculty_data)} records to {filename}")


def save_to_json(faculty_data: list[dict], filename: str = "amrita_faculty.json"):
    """Save faculty data to a JSON file."""
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(faculty_data, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(faculty_data)} records to {filename}")


def main():
    print("=" * 60)
    print("Amrita Vishwa Vidyapeetham - Faculty Scraper")
    print(f"Campus: Chennai (cmp=45) | Pages: 1 to {TOTAL_PAGES}")
    print("=" * 60)

    faculty_data = scrape_all_pages()

    print(f"\nTotal faculty scraped: {len(faculty_data)}")
    print("\nSample entries:")
    for entry in faculty_data[:3]:
        print(f"  Name       : {entry['name']}")
        print(f"  Designation: {entry['designation']}")
        print(f"  Profile URL: {entry['profile_url']}")
        print()

    save_to_csv(faculty_data, "amrita_faculty.csv")
    save_to_json(faculty_data, "amrita_faculty.json")

    print("\nDone!")


if __name__ == "__main__":
    main()