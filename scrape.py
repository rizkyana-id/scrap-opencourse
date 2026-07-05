#!/usr/bin/env python3
"""
OpenCourse Quiz Scraper
=======================
Scrape soal quiz dari OpenCourse ITTS (Moodle) dan export ke CSV.

Usage:
    python scrape.py --cookie "YOUR_MOODLE_SESSION" --attempt 66580 --cmid 12154
    python scrape.py  # (pakai .env file)

Output: questions.csv
"""

import argparse
import csv
import os
import re
import sys
import time

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

from config import (
    BASE_URL,
    QUESTIONS_CSV,
    QUESTION_HEADERS,
    QUIZ_ATTEMPT_URL,
    REQUEST_DELAY,
    REQUEST_HEADERS,
    SEL_ANSWER_LABEL,
    SEL_ANSWER_NUMBER,
    SEL_ANSWER_ROW,
    SEL_QUESTION_CONTAINER,
    SEL_QUESTION_NUMBER,
    SEL_QUESTION_TEXT,
    SEL_RADIO_INPUT,
)

load_dotenv()


def create_session(cookie: str) -> requests.Session:
    """Buat HTTP session dengan MoodleSession cookie."""
    session = requests.Session()
    session.headers.update(REQUEST_HEADERS)
    session.cookies.set("MoodleSession", cookie, domain="opencourse.itts.ac.id")
    return session


def detect_total_pages(soup: BeautifulSoup) -> int:
    """Auto-detect total halaman dari page title.
    
    Format title: "UAS (page X of Y) | ITTS Open Course"
    atau "Quiz Name (page X of Y) | ITTS Open Course"
    """
    title = soup.find("title")
    if title:
        match = re.search(r"page \d+ of (\d+)", title.get_text())
        if match:
            return int(match.group(1))
    
    # Fallback: cek quiz navigation panel
    nav_buttons = soup.select(".qn_buttons .qnbutton")
    if nav_buttons:
        return len(nav_buttons)
    
    return 0


def parse_questions(soup: BeautifulSoup, page: int) -> list:
    """Parse soal dari halaman quiz.
    
    Returns list of dict dengan keys sesuai QUESTION_HEADERS.
    Untuk soal matching, mengembalikan beberapa dict (satu per sub-soal).
    """
    question_div = soup.select_one(SEL_QUESTION_CONTAINER)
    if not question_div:
        return []

    # Nomor soal
    no_elem = question_div.select_one(SEL_QUESTION_NUMBER)
    question_no = ""
    if no_elem:
        # Format: "Question 1" -> extract number
        no_text = no_elem.get_text(strip=True)
        match = re.search(r"(\d+)", no_text)
        question_no = match.group(1) if match else no_text

    # Teks soal
    qtext_elem = question_div.select_one(SEL_QUESTION_TEXT)
    question_text = ""
    if qtext_elem:
        question_text = qtext_elem.get_text(strip=True)

    # 1. Matching (Dropdown)
    match_table = question_div.select_one("table.answer")
    if match_table and "match" in (question_div.get("class") or []):
        rows = []
        for tr in match_table.select("tr"):
            text_td = tr.select_one("td.text")
            control_td = tr.select_one("td.control select")
            if text_td and control_td:
                sub_question = text_td.get_text(strip=True)
                input_name = control_td.get("name", "")
                
                options = []
                for opt in control_td.select("option"):
                    val = opt.get("value")
                    if val != "0": # Skip "Choose..."
                        options.append((opt.get_text(strip=True), val))
                
                sub_no = input_name.split("_")[-1] if "_" in input_name else input_name
                row_data = {
                    "no": f"{question_no}_{sub_no}",
                    "question": f"{question_text} - {sub_question}",
                    "input_name": input_name,
                    "page": page,
                }
                letters = "abcdefgh"
                for i in range(8):
                    if i < len(options):
                        row_data[f"option_{letters[i]}"] = options[i][0]
                        row_data[f"value_{letters[i]}"] = options[i][1]
                    else:
                        row_data[f"option_{letters[i]}"] = ""
                        row_data[f"value_{letters[i]}"] = ""
                rows.append(row_data)
        return rows

    # 2. Short Answer (Fill in the blank)
    short_answer_input = question_div.select_one("span.answer input[type='text']")
    if short_answer_input:
        input_name = short_answer_input.get("name", "")
        row_data = {
            "no": question_no,
            "question": question_text,
            "input_name": input_name,
            "page": page,
        }
        letters = "abcdefgh"
        for i in range(8):
            row_data[f"option_{letters[i]}"] = ""
            row_data[f"value_{letters[i]}"] = ""
        return [row_data]

    # 3. Multiple Choice / True False
    options = []  # list of (label_text, input_value)
    answer_rows = question_div.select(SEL_ANSWER_ROW)
    
    input_name = ""
    for row in answer_rows:
        # Radio input
        radio = row.select_one(SEL_RADIO_INPUT)
        if radio:
            input_name = radio.get("name", "")
            value = radio.get("value", "")
        else:
            value = ""

        # Label text (tanpa answer number prefix)
        label_text = ""
        label = row.select_one("label")
        if label:
            answer_num = label.select_one(SEL_ANSWER_NUMBER)
            if answer_num:
                answer_num.decompose()
            label_text = label.get_text(strip=True)
        else:
            # Try new Moodle multichoice layout
            region = row.select_one("div[data-region='answer-label']")
            if region:
                answer_num = region.select_one(SEL_ANSWER_NUMBER)
                if answer_num:
                    answer_num.decompose()
                label_text = region.get_text(strip=True)

        options.append((label_text, value))

    # Build row dict
    row_data = {
        "no": question_no,
        "question": question_text,
        "input_name": input_name,
        "page": page,
    }

    # Fill options a-h
    letters = "abcdefgh"
    for i in range(8):
        if i < len(options):
            row_data[f"option_{letters[i]}"] = options[i][0]
            row_data[f"value_{letters[i]}"] = options[i][1]
        else:
            row_data[f"option_{letters[i]}"] = ""
            row_data[f"value_{letters[i]}"] = ""

    return [row_data]


def scrape_quiz(session: requests.Session, attempt_id: str, cmid: str, 
                total_pages: int | None = None, output_file: str = QUESTIONS_CSV):
    """Scrape semua halaman quiz dan save ke CSV.
    
    Args:
        session: HTTP session dengan cookie
        attempt_id: Quiz attempt ID
        cmid: Course module ID
        total_pages: Jumlah halaman (auto-detect jika None)
        output_file: Path output CSV
    """
    print(f"🔍 Scraping quiz: attempt={attempt_id}, cmid={cmid}")
    print(f"📄 Output: {output_file}")
    print()

    # Fetch first page to detect total pages
    url = f"{QUIZ_ATTEMPT_URL}?attempt={attempt_id}&cmid={cmid}&page=0"
    print(f"  Fetching page 0 to detect quiz info...")
    resp = session.get(url)
    
    if resp.status_code != 200:
        print(f"❌ Error: HTTP {resp.status_code}")
        print(f"   Pastikan cookie MoodleSession masih valid!")
        sys.exit(1)

    soup = BeautifulSoup(resp.text, "lxml")
    
    # Check if we're redirected to login
    if "/login/" in resp.url:
        print("❌ Error: Redirected to login page!")
        print("   Cookie MoodleSession sudah expired. Copy ulang dari browser.")
        sys.exit(1)

    # Auto-detect total pages
    if total_pages is None:
        total_pages = detect_total_pages(soup)
        if total_pages == 0:
            print("❌ Error: Tidak bisa detect jumlah halaman!")
            print("   Coba specify manual: --pages 100")
            sys.exit(1)
    
    print(f"  📊 Total soal terdeteksi: {total_pages}")
    print()

    # Parse first page
    questions = []
    qs = parse_questions(soup, 0)
    if qs:
        questions.extend(qs)
        print(f"  ✅ Soal {qs[0]['no']}: {qs[0]['question'][:60]}...")
    else:
        print(f"  ⚠️  Halaman 0: tidak ditemukan soal")

    # Scrape remaining pages
    for page in range(1, total_pages):
        time.sleep(REQUEST_DELAY)
        
        url = f"{QUIZ_ATTEMPT_URL}?attempt={attempt_id}&cmid={cmid}&page={page}"
        try:
            resp = session.get(url)
            if resp.status_code != 200:
                print(f"  ⚠️  Halaman {page}: HTTP {resp.status_code}")
                continue

            soup = BeautifulSoup(resp.text, "lxml")
            # Parse questions
            qs = parse_questions(soup, page)
            if qs:
                questions.extend(qs)
                print(f"  ✅ Soal {qs[0]['no']}: {qs[0]['question'][:60]}...")
            else:
                print(f"  ⚠️  Halaman {page}: tidak ditemukan soal")
                
        except requests.RequestException as e:
            print(f"  ❌ Halaman {page}: {e}")
            continue

    # Write CSV
    print()
    print(f"📝 Writing {len(questions)} soal ke {output_file}...")
    
    with open(output_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=QUESTION_HEADERS)
        writer.writeheader()
        writer.writerows(questions)

    print(f"✅ Done! {len(questions)}/{total_pages} soal berhasil di-scrape.")
    print()
    print(f"📋 Next steps:")
    print(f"   1. Buka {output_file}")
    print(f"   2. Kirim ke AI untuk mendapat jawaban")
    print(f"   3. Save jawaban AI ke {output_file.replace('questions', 'answers')}")
    print(f"   4. Jalankan: python fill.py --cookie YOUR_COOKIE --attempt {attempt_id} --cmid {cmid}")


def main():
    parser = argparse.ArgumentParser(
        description="Scrape soal quiz OpenCourse ITTS ke CSV",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Contoh penggunaan:
  python scrape.py --cookie "abc123xyz" --attempt 66580 --cmid 12154
  python scrape.py --cookie "abc123xyz" --attempt 66580 --cmid 12154 --pages 10
  python scrape.py  # pakai .env file
        """
    )
    parser.add_argument("--cookie", "-c", 
                        default=os.getenv("MOODLE_SESSION"),
                        help="MoodleSession cookie (atau set MOODLE_SESSION di .env)")
    parser.add_argument("--attempt", "-a",
                        default=os.getenv("ATTEMPT_ID", "66580"),
                        help="Quiz attempt ID (default: 66580)")
    parser.add_argument("--cmid", "-m",
                        default=os.getenv("CMID", "12154"),
                        help="Course module ID (default: 12154)")
    parser.add_argument("--pages", "-p", type=int, default=None,
                        help="Total halaman (auto-detect jika tidak diisi)")
    parser.add_argument("--output", "-o", default=QUESTIONS_CSV,
                        help=f"Output CSV file (default: {QUESTIONS_CSV})")

    args = parser.parse_args()

    if not args.cookie:
        print("❌ Error: MoodleSession cookie diperlukan!")
        print()
        print("   Cara mendapatkan cookie:")
        print("   1. Buka browser > Login ke OpenCourse")
        print("   2. Buka DevTools (F12) > tab Application > Cookies")
        print("   3. Copy value dari 'MoodleSession'")
        print()
        print("   Lalu jalankan:")
        print('   python scrape.py --cookie "YOUR_COOKIE_HERE"')
        print()
        print("   Atau buat file .env:")
        print("   MOODLE_SESSION=YOUR_COOKIE_HERE")
        sys.exit(1)

    session = create_session(args.cookie)
    scrape_quiz(session, args.attempt, args.cmid, args.pages, args.output)


if __name__ == "__main__":
    main()
