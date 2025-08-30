from __future__ import annotations
#!/usr/bin/env python3

"""
CLI: python scrape_text.py <input_csv> <output_csv>

- Reads URLs from the input CSV (either a header named "url" or the first column).
- Fetches each URL with requests-html, rendering JavaScript.
- Saves the raw HTML to the output CSV.
- Optionally saves the full HTML of each page to a specified directory.
- Writes results to output CSV with columns: url, status_code, html, error, [html_file].
"""

import argparse
import csv
import os
import sys
import time
import random
from typing import List, Tuple, Optional
from urllib.parse import urlparse

from requests_html import HTMLSession, MaxRetries
from bs4 import BeautifulSoup
from fake_useragent import UserAgent


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch URLs from a CSV and extract page text into an output CSV."
    )
    parser.add_argument("input_csv", help="Path to input CSV containing URLs.")
    parser.add_argument("output_csv", help="Path to output CSV to write results.")
    parser.add_argument(
        "--html-dir",
        help="Optional path to a directory to save raw HTML output.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="Request timeout in seconds (default: 30)",
    )
    parser.add_argument(
        "--render-delay",
        type=float,
        default=1.0,
        help="Delay after page load to allow JS rendering (default: 1.0)",
    )
    parser.add_argument(
        "--min-delay",
        type=float,
        default=2.0,
        help="Minimum delay (seconds) between requests (default: 2.0)",
    )
    parser.add_argument(
        "--max-delay",
        type=float,
        default=7.0,
        help="Maximum delay (seconds) between requests (default: 7.0)",
    )
    parser.add_argument(
        "--proxy-file",
        help="Path to a file containing a list of proxies (one per line).",
    )
    parser.add_argument(
        "--no-js",
        action="store_true",
        help="Disable JavaScript rendering.",
    )
    return parser.parse_args()


def _read_urls_from_csv(path: str) -> List[str]:
    """Read URLs from a CSV.

    Rules:
    - If a header row exists and has a column named 'url', use it.
    - Otherwise, use the first column; if the very first cell looks like a URL
      (starts with 'http'), treat file as headerless; otherwise, skip first row as header.
    """
    urls: List[str] = []

    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        rows = [row for row in reader if row]

    if not rows:
        return urls

    # Try to detect a header with 'url' first
    header = [c.strip().lower() for c in rows[0]]
    if any(h == "url" for h in header):
        url_idx = header.index("url")
        for row in rows[1:]:
            if len(row) > url_idx and row[url_idx].strip():
                urls.append(row[url_idx].strip())
        return urls

    # Fallback: use first column; detect whether first cell is URL-like
    first_col = [r[0].strip() for r in rows if r]
    if not first_col:
        return urls

    looks_like_url = first_col[0].startswith("http://") or first_col[0].startswith("https://")
    start_idx = 0 if looks_like_url else 1
    for cell in first_col[start_idx:]:
        if cell:
            urls.append(cell)

    return urls


def _read_proxies_from_file(path: str) -> List[str]:
    """Read proxies from a file, one per line."""
    if not path:
        return []
    try:
        with open(path, "r") as f:
            return [line.strip() for line in f if line.strip()]
    except FileNotFoundError:
        print(f"Proxy file not found: {path}", file=sys.stderr)
        return []


def fetch_html(
    session: HTMLSession,
    url: str,
    user_agent: str,
    proxy: Optional[str],
    render_js: bool,
    render_delay: float,
    timeout: float = 30.0,
    html_dir: Optional[str] = None,
) -> Tuple[Optional[int], str, Optional[str], Optional[str]]:
    """Fetch URL, render JS, and return (status_code, html, error, html_filepath)."""
    headers = {
        "User-Agent": user_agent,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Accept-Encoding": "gzip, deflate, br",
        "Referer": f"https://{urlparse(url).netloc}/",
        "DNT": "1",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    }
    session.headers.update(headers)
    if proxy:
        session.proxies.update({"http": proxy, "https": proxy})

    html_filepath = None
    try:
        r = session.get(url, timeout=timeout)
        r.raise_for_status()

        if render_js:
            try:
                r.html.render(sleep=render_delay, timeout=timeout)
            except Exception as e:
                return r.status_code, "", f"JavaScript rendering failed: {e}", None

        status = r.status_code
        html = r.html.html

        if html_dir:
            parsed_url = urlparse(url)
            filename = f"{parsed_url.netloc}{parsed_url.path}".replace('/', '_').replace('.', '_')
            filename = "".join(c for c in filename if c.isalnum() or c in ('-', '_')).rstrip()
            if not filename:
                filename = f"scraped_{int(time.time())}_{random.randint(1000,9999)}"
            
            html_filepath = os.path.join(html_dir, f"{filename}.html")
            try:
                with open(html_filepath, "w", encoding="utf-8") as f:
                    f.write(html)
            except IOError as e:
                error_message = f"Failed to write HTML file: {e}"
                print(error_message, file=sys.stderr)
                html_filepath = None # Don't record a path that failed

        return status, html, None, html_filepath
    except MaxRetries as e:
        return None, "", f"Max retries exceeded: {e}", None
    except Exception as e:
        return None, "", str(e), None


def main() -> int:
    args = parse_args()

    if args.html_dir:
        os.makedirs(args.html_dir, exist_ok=True)

    urls = _read_urls_from_csv(args.input_csv)
    if not urls:
        print("No URLs found in input CSV.", file=sys.stderr)
        with open(args.output_csv, "w", encoding="utf-8", newline="") as out_f:
            fieldnames = ["url", "status_code", "html", "error"]
            if args.html_dir:
                fieldnames.append("html_file")
            writer = csv.DictWriter(out_f, fieldnames=fieldnames)
            writer.writeheader()
        return 0

    proxies = _read_proxies_from_file(args.proxy_file)
    ua = UserAgent()
    proxy_index = 0
    session = HTMLSession()

    fieldnames = ["url", "status_code", "html", "error"]
    if args.html_dir:
        fieldnames.append("html_file")

    with open(args.output_csv, "w", encoding="utf-8", newline="") as out_f:
        writer = csv.DictWriter(out_f, fieldnames=fieldnames)
        writer.writeheader()

        for i, url in enumerate(urls, 1):
            current_proxy = None
            if proxies:
                if i > 0 and i % 5 == 0:
                    proxy_index = (proxy_index + 1) % len(proxies)
                current_proxy = proxies[proxy_index]

            user_agent = ua.random
            
            status, html, error, html_filepath = fetch_html(
                session,
                url,
                user_agent,
                current_proxy,
                not args.no_js,
                args.render_delay,
                timeout=args.timeout,
                html_dir=args.html_dir,
            )
            
            row_data = {
                "url": url,
                "status_code": status if status is not None else "",
                "html": html,
                "error": error if error else "",
            }
            if args.html_dir:
                row_data["html_file"] = html_filepath if html_filepath else ""
            
            writer.writerow(row_data)
            
            delay = random.uniform(args.min_delay, args.max_delay)
            time.sleep(delay)

            progress_proxy = f" (proxy: {current_proxy})" if current_proxy else ""
            print(f"[{i}/{len(urls)}] {url} -> {status if status is not None else 'ERR'}{progress_proxy}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
