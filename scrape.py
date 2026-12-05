"""
scrape.py - collect every Bellhaven community from the public website.

Why it is not just "read the directory":
  * The directory's page count is not trustworthy: page 4+ quietly repeats page 3.
    We follow the "Next" links and stop when there is no Next link, deduping by slug.
  * One community (Bellhaven Meadows of Findlay) is linked ONLY from the homepage
    "New this year" notice, so homepage links are collected too.

Output: data/website.json  {scraped_at, homepage_count, directory_count, locations: [...]}
Each location: slug, url, name, street, city, state, zip, offerings, administrator, phone, found_on

Run on its own:  python scrape.py
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

import rules

DETAIL_PREFIX = "/communities/"


def fetch(session, path):
    response = session.get(urljoin(rules.WEBSITE_URL, path), timeout=30)
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


def community_links(soup):
    """All /communities/<slug> links on a page -> {slug: path}"""
    links = {}
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.startswith(DETAIL_PREFIX) and len(href) > len(DETAIL_PREFIX):
            links[href[len(DETAIL_PREFIX):].strip("/")] = href
    return links


def parse_detail(soup, slug):
    """Detail page: <h1>name</h1> and a <dl> with Address / Care Offerings / Administrator / Phone."""
    fields = {}
    for dt in soup.select("dl.detail dt"):
        fields[dt.get_text(strip=True).lower()] = dt.find_next_sibling("dd")

    # Address is "street<br>City, ST 12345" (zip may be ZIP+4)
    address_lines = list(fields["address"].stripped_strings)
    street = address_lines[0]
    m = re.match(r"^(.*),\s*([A-Z]{2})\s+(\d{5}(?:-\d{4})?)$", address_lines[-1])
    if not m:
        raise ValueError(f"Unexpected address format on {slug}: {address_lines}")
    city, state, zip_code = m.groups()

    offerings = [b.get_text(strip=True) for b in fields["care offerings"].select(".badge")] if "care offerings" in fields else []
    text = lambda key: fields[key].get_text(strip=True) if key in fields else ""
    return {
        "slug": slug,
        "url": urljoin(rules.WEBSITE_URL, DETAIL_PREFIX + slug),
        "name": soup.h1.get_text(strip=True),
        "street": street, "city": city, "state": state, "zip": zip_code,
        "offerings": offerings,
        "administrator": text("administrator"),
        "phone": text("phone"),
    }


def scrape():
    session = requests.Session()
    found_on = {}  # slug -> where we first saw it

    # 1. Homepage: claimed community count + any featured community links
    home = fetch(session, "/")
    m = re.search(r"serve\s+(\d+)\s+communities", home.get_text(" "))
    homepage_count = int(m.group(1)) if m else None
    for slug in community_links(home):
        found_on.setdefault(slug, "homepage")

    # 2. Directory: follow Next links until there are none (never trust the page count)
    directory_count, path, visited = None, "/communities", set()
    while path and path not in visited:
        visited.add(path)
        page = fetch(session, path)
        m = re.search(r"(\d+)\s+communities listed", page.get_text(" "))
        directory_count = directory_count or (int(m.group(1)) if m else None)
        for slug in community_links(page):
            if found_on.get(slug) == "homepage":
                found_on[slug] = "directory + homepage"
            else:
                found_on.setdefault(slug, "directory")
        nxt = next((a["href"] for a in page.select(".pager a") if "Next" in a.get_text()), None)
        path = nxt

    # 3. /about is checked too (only for links; acquisitions are recorded in rules.ACQUISITIONS)
    for slug in community_links(fetch(session, "/about")):
        found_on.setdefault(slug, "about")

    # 4. Every detail page
    locations = []
    for slug in sorted(found_on):
        loc = parse_detail(fetch(session, DETAIL_PREFIX + slug), slug)
        loc["found_on"] = found_on[slug]
        locations.append(loc)

    return {
        "scraped_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "homepage_count": homepage_count,
        "directory_count": directory_count,
        "locations": locations,
    }


def save(data, path="data/website.json"):
    Path(path).parent.mkdir(exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    result = scrape()
    save(result)
    print(f"Scraped {len(result['locations'])} locations (homepage says {result['homepage_count']}, "
          f"directory says {result['directory_count']}) -> data/website.json")
