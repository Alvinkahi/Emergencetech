#!/usr/bin/env python3


import argparse
import csv
import json
import sys
import time
from pathlib import Path

import requests

# --------------------------------------------------------------------------
# Sources: (id, publisher, title, url)
# --------------------------------------------------------------------------
SOURCES = [
    ("knbs_economic_survey_2026", "KNBS", "Economic Survey 2026",
     "https://www.knbs.or.ke/wp-content/uploads/2026/04/2026-Economic-Survey.pdf"),
    ("treasury_public_debt_report_2025_26", "National Treasury", "Annual Public Debt Management Report 2025/26",
     "https://www.treasury.go.ke/sites/default/files/Annual%20Debt%20Management%20Reports%202025-2026.pdf"),
    ("cma_quarterly_bulletin_q3_2026", "CMA", "Quarterly Statistical Bulletin Q3 2026",
     "https://www.cma.or.ke/download/85/2026/6890/capital-markets-authority-cma-quarterly-statistical-bulletin-q3-2026.pdf"),
    ("knbs_facts_and_figures_2026", "KNBS", "Facts and Figures 2026",
     "https://www.knbs.or.ke/wp-content/uploads/2026/04/2026-Facts-and-Figures.pdf"),
    ("treasury_qebr_q4_fy2025_26", "National Treasury", "Quarterly Economic and Budgetary Review Q4 FY2025/26",
     "https://treasury.go.ke/sites/default/files/QEBRs/4th%20QEBR%20Report%202025-2026.pdf"),
    ("treasury_bps_2026", "National Treasury", "Budget Policy Statement 2026",
     "https://www.treasury.go.ke/sites/default/files/BPS/2026%20Budget%20Policy%20Statement...pdf"),
    ("treasury_mwananchi_guide_2026_27", "National Treasury", "Mwananchi Guide FY2026/27",
     "https://treasury.go.ke/sites/default/files/Latest%20updates/Budget%20Highlights-The%20Mwananchi%20Guide%20for%20the%20FY-2026-27%20Budget.pdf"),
    ("treasury_borrowing_plan_2026_27", "National Treasury", "Annual Borrowing Plan FY2026/27",
     "https://www.treasury.go.ke/sites/default/files/Annual%20borrowing/Annual%20Borrowing%20Plan%20FY%202026-2027.pdf"),
    ("treasury_mtds_2026_29", "National Treasury", "Medium Term Debt Management Strategy 2026/27-2028/29",
     "https://www.treasury.go.ke/sites/default/files/2026%20MTDS%20FINAL.pdf"),
    ("cbk_monetary_policy_statement_2026_06", "CBK", "Monetary Policy Statement June 2026",
     "https://www.centralbank.go.ke/uploads/monetary_policy_statements/366885193_58th%20Monetary%20Policy%20Statement,%20June%202026.pdf"),
    ("cbk_mpc_report_2026_04", "CBK", "Monetary Policy Committee Report April 2026",
     "https://www.centralbank.go.ke/uploads/monetary_policy_reports/131378250_36th%20Monetary%20Policy%20Committee%20Report,%20April%202026.pdf"),
    ("cbk_weekly_bulletin_2026_10_09", "CBK", "Weekly CBK Bulletin 9 Oct 2026",
     "https://www.centralbank.go.ke/uploads/weekly_bulletin/321370149_Weekly%20CBK%20Bulletin,%20October%209,%202026.pdf"),
    ("cbk_annual_report_2025_26", "CBK", "Annual Report FY2025/26",
     "https://www.centralbank.go.ke/uploads/cbk_annual_reports/1569079848_2026%20Annual%20Report.pdf"),
    ("cbk_financial_stability_report_2025", "CBK", "Kenya Financial Sector Stability Report 2025",
     "https://www.centralbank.go.ke/uploads/financial_sector_stability/819597526_Kenya%20FInancial%20%20Sector%20Stability%20Report%202025.pdf"),
    ("cbk_bank_supervision_report_2025", "CBK", "Bank Supervision Annual Report 2025",
     "https://www.centralbank.go.ke/uploads/banking_sector_annual_reports/1241268828_ANNUAL%20REPORT%202025.pdf"),
    ("cma_annual_report_2024_25", "CMA", "Annual Report 2024/25",
     "https://www.cma.or.ke/download/11/annual-reports/6117/annual-report-2024-25.pdf"),
    ("rba_industry_brief_2024_12", "RBA", "Industry Brief December 2024",
     "https://www.rba.go.ke/wp-content/uploads/2025/04/RBA-Industry-Brief-as-at-December-2024.pdf"),
    ("ira_industry_report_2024", "IRA", "Insurance Industry Annual Report 2024",
     "https://www.ira.go.ke/assets/file/insurance-industry-annual-report-2024.pdf"),
    ("ira_industry_release_q2_2026", "IRA", "Insurance Industry Release Q2 2026",
     "https://www.ira.go.ke/assets/file/8ab3b76e-quarter-2-2026-industry-release.pdf"),
    ("cbk_mpc_press_release_2026_02_10", "CBK", "MPC Press Release 10 Feb 2026",
     "https://www.centralbank.go.ke/uploads/mpc_press_release/2101347475_MPC%20Press%20Release%20-%20Meeting%20of%20February%2010%202026.pdf"),
    ("cbk_weekly_bulletin_2026_02_13", "CBK", "Weekly CBK Bulletin 13 Feb 2026",
     "https://www.centralbank.go.ke/uploads/weekly_bulletin/902816253_Weekly%20CBK%20Bulletin%20Feb%2013%202026.pdf"),
    ("cbk_weekly_bulletin_2026_04_10", "CBK", "Weekly CBK Bulletin 10 Apr 2026",
     "https://www.centralbank.go.ke/uploads/weekly_bulletin/436925986_Weekly%20CBK%20Bulletin,%20April%2010,%202026.pdf"),
    ("cbk_weekly_bulletin_2026_06_12", "CBK", "Weekly CBK Bulletin 12 Jun 2026",
     "https://www.centralbank.go.ke/uploads/weekly_bulletin/1037762684_Weekly%20CBK%20Bulletin%20June%2012,%202026%20Final.pdf"),
    ("cbk_weekly_bulletin_2026_08_14", "CBK", "Weekly CBK Bulletin 14 Aug 2026",
     "https://www.centralbank.go.ke/uploads/weekly_bulletin/1929631423_Weekly%20CBK%20Bulletin,%20August%2014,%202026.pdf"),
    ("safaricom_annual_report_fy2025", "Safaricom", "Annual Report FY2025",
     "https://www.safaricom.co.ke/annualreport_2025/wp-content/uploads/2025/08/safaricom-annual-report.pdf"),
]

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; KenyaFinAssistant/1.0; research use)"}


# --------------------------------------------------------------------------
# Download
# --------------------------------------------------------------------------
def download(src_id, url, dest: Path, retries=3, timeout=60):
    """Stream a PDF to disk. Returns (status, bytes)."""
    if dest.exists() and dest.stat().st_size > 10_000:
        return "cached", dest.stat().st_size

    tmp = dest.with_suffix(".part")
    last_err = ""
    for attempt in range(1, retries + 1):
        try:
            with requests.get(url, headers=HEADERS, stream=True, timeout=timeout,
                              allow_redirects=True) as r:
                r.raise_for_status()
                size = 0
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1 << 20):
                        f.write(chunk)
                        size += len(chunk)
            with open(tmp, "rb") as f:
                if f.read(5) != b"%PDF-":
                    raise ValueError("response is not a PDF (site may have returned an HTML page)")
            tmp.replace(dest)
            return "ok", size
        except Exception as e:  # noqa: BLE001
            last_err = f"{type(e).__name__}: {e}"
            time.sleep(2 * attempt)
    if tmp.exists():
        tmp.unlink()
    return f"failed ({last_err})", 0


# --------------------------------------------------------------------------
# Table extraction
# --------------------------------------------------------------------------
def clean_cell(c):
    if c is None:
        return ""
    return " ".join(str(c).split())


def clean_table(table, min_rows=2, min_cols=2):
    rows = [[clean_cell(c) for c in row] for row in table]
    rows = [r for r in rows if any(r)]  # drop empty rows
    if len(rows) < min_rows:
        return None
    # drop fully empty columns
    ncols = max(len(r) for r in rows)
    rows = [r + [""] * (ncols - len(r)) for r in rows]
    keep = [i for i in range(ncols) if any(r[i] for r in rows)]
    rows = [[r[i] for i in keep] for r in rows]
    if len(keep) < min_cols:
        return None
    return rows


def smart_text(page):
    """Extract page text, reading two-column pages column by column.
    Detects a clear vertical gutter (almost no words crossing the page centre);
    otherwise falls back to normal extraction."""
    try:
        words = page.extract_words()
        if len(words) > 80:
            mid = page.width / 2
            cross = [w for w in words if w["x0"] < mid - 3 and w["x1"] > mid + 3]
            left = [w for w in words if w["x1"] <= mid + 3]
            right = [w for w in words if w["x0"] >= mid - 3]
            if (len(cross) / len(words) < 0.03
                    and len(left) > 0.3 * len(words) and len(right) > 0.3 * len(words)):
                top, bottom = 0, page.height
                l = page.crop((0, top, mid, bottom)).extract_text() or ""
                r = page.crop((mid, top, page.width, bottom)).extract_text() or ""
                return (l + "\n" + r).strip()
    except Exception:
        pass
    return page.extract_text() or ""


def extract_pdf(src_id, pdf_path: Path, tables_dir: Path, text_dir, max_pages, index_writer):
    import pdfplumber

    out_dir = tables_dir / src_id
    out_dir.mkdir(parents=True, exist_ok=True)
    n_tables = 0
    text_fh = None
    if text_dir is not None:
        text_dir.mkdir(parents=True, exist_ok=True)
        text_fh = open(text_dir / f"{src_id}.jsonl", "w", encoding="utf-8")

    try:
        with pdfplumber.open(pdf_path) as pdf:
            total = len(pdf.pages)
            limit = min(total, max_pages) if max_pages else total
            for i in range(limit):
                page = pdf.pages[i]
                try:
                    tables = page.extract_tables()
                    if text_fh is not None:
                        text_fh.write(json.dumps(
                            {"doc": src_id, "page": i + 1, "text": smart_text(page)},
                            ensure_ascii=False) + "\n")
                    for t_idx, table in enumerate(tables, start=1):
                        cleaned = clean_table(table)
                        if not cleaned:
                            continue
                        path = out_dir / f"p{i + 1:04d}_t{t_idx}.csv"
                        with open(path, "w", newline="", encoding="utf-8-sig") as f:
                            csv.writer(f).writerows(cleaned)
                        index_writer.writerow([src_id, i + 1, t_idx, len(cleaned),
                                               len(cleaned[0]), str(path)])
                        n_tables += 1
                except Exception as e:  # noqa: BLE001
                    print(f"    page {i + 1}: skipped ({type(e).__name__}: {e})")
                finally:
                    page.flush_cache()  # keeps memory flat on 300-page reports
            return total, limit, n_tables
    finally:
        if text_fh:
            text_fh.close()


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="data", help="output root folder (default: data)")
    ap.add_argument("--only", nargs="*", help="process only these source ids")
    ap.add_argument("--download-only", action="store_true")
    ap.add_argument("--extract-only", action="store_true")
    ap.add_argument("--text", action="store_true", help="also write per-page text JSONL for RAG")
    ap.add_argument("--max-pages", type=int, default=0, help="cap pages per PDF (0 = all)")
    args = ap.parse_args()

    root = Path(args.out)
    pdf_dir, tables_dir = root / "pdfs", root / "tables"
    text_dir = root / "text" if args.text else None
    pdf_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)

    sources = [s for s in SOURCES if not args.only or s[0] in args.only]
    if not sources:
        sys.exit("No matching source ids. Check --only values.")

    # ---- download ----
    manifest_path = root / "manifest.csv"
    status = {}
    if not args.extract_only:
        print(f"Downloading {len(sources)} PDFs...")
        for src_id, pub, title, url in sources:
            dest = pdf_dir / f"{src_id}.pdf"
            st, size = download(src_id, url, dest)
            status[src_id] = (st, size)
            print(f"  [{st:>7}] {src_id}  ({size / 1e6:.1f} MB)")
        with open(manifest_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["id", "publisher", "title", "url", "status", "bytes"])
            for src_id, pub, title, url in sources:
                st, size = status.get(src_id, ("", 0))
                w.writerow([src_id, pub, title, url, st, size])
        print(f"Manifest written: {manifest_path}")

    if args.download_only:
        return

    # ---- extract ----
    try:
        import pdfplumber  # noqa: F401
    except ImportError:
        sys.exit("pdfplumber is required: pip install pdfplumber")

    index_path = root / "tables_index.csv"
    # append mode when using --only so earlier results are kept
    mode = "a" if (args.only and index_path.exists()) else "w"
    with open(index_path, mode, newline="", encoding="utf-8") as idx_f:
        idx = csv.writer(idx_f)
        if mode == "w":
            idx.writerow(["doc", "page", "table_no", "rows", "cols", "csv_path"])
        print("Extracting tables...")
        for src_id, pub, title, url in sources:
            pdf_path = pdf_dir / f"{src_id}.pdf"
            if not pdf_path.exists():
                print(f"  [missing] {src_id}: no PDF on disk, skipping")
                continue
            t0 = time.time()
            try:
                total, done, n = extract_pdf(src_id, pdf_path, tables_dir, text_dir,
                                             args.max_pages, idx)
                print(f"  [done] {src_id}: {n} tables from {done}/{total} pages "
                      f"({time.time() - t0:.0f}s)")
                if done and n == 0:
                    print("         no tables found: the PDF may be scanned or use "
                          "borderless layouts (see notes in README / script footer)")
            except Exception as e:  # noqa: BLE001
                print(f"  [error] {src_id}: {type(e).__name__}: {e}")
    print(f"Table index: {index_path}")


if __name__ == "__main__":
    main()


