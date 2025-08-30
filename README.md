# URL Text Scraper

A small CLI tool to read URLs from a CSV, fetch pages, render JavaScript, parse HTML with BeautifulSoup, and write extracted text to an output CSV. This script includes features to simulate bot traffic for testing anti-bot measures.

## Usage

CLI:

```
python scrape_text.py <input_csv> <output_csv> [--html-dir <dir>] [--timeout 30] [--render-delay 1] [--min-delay 2] [--max-delay 7] [--proxy-file proxies.txt] [--no-js]
```

- Input CSV: must contain a column named `url` or have URLs in the first column.
- Output CSV columns: `url, status_code, text, error, html_file`.
- `--html-dir`: optional path to a directory to save raw HTML output.
- `--timeout`: per-request and rendering timeout in seconds (default 30).
- `--render-delay`: seconds to wait for JS to render after page load (default 1).
- `--min-delay`, `--max-delay`: random delay range between requests in seconds.
- `--proxy-file`: path to a file with a list of proxies (one per line). Proxies will be rotated every 5 requests.
- `--no-js`: disable JavaScript rendering.

## Install

This script uses `requests-html` which relies on Pyppeteer (a Python port of Puppeteer) to render JavaScript in a headless Chromium instance. The first time you run the script, it may need to download Chromium.

```
pip install -r requirements.txt
```

## Example

Given `sample_input.csv`:

```
url
https://example.com
https://httpbin.org/html
```

And `proxies.txt`:
```
http://proxy1.com:8080
http://user:pass@proxy2.com:8080
```

Run to save HTML files to a directory named `html_output`:

```
python scrape_text.py sample_input.csv output.csv --proxy-file proxies.txt --html-dir html_output

```
or a simple run with 


```
python scrape_text.py sample_input.csv output.csv

```
Output `output.csv` will include one row per URL with extracted text, an error message, and the path to the saved HTML file.
