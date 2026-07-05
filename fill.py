#!/usr/bin/env python3
"""
OpenCourse Quiz Auto-Fill
=========================
Import jawaban dari CSV dan otomatis isi jawaban di quiz OpenCourse.
HANYA save jawaban, TIDAK submit quiz.

Usage:
    python fill.py --cookie "YOUR_MOODLE_SESSION" --attempt 66580 --cmid 12154
    python fill.py  # (pakai .env file)

Input: answers.csv (format: no,answer)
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
    ANSWERS_CSV,
    LETTER_TO_INDEX,
    QUESTIONS_CSV,
    QUIZ_ATTEMPT_URL,
    QUIZ_PROCESS_URL,
    REQUEST_DELAY,
    REQUEST_HEADERS,
    SEL_ANSWER_ROW,
    SEL_ATTEMPT_INPUT,
    SEL_QUESTION_CONTAINER,
    SEL_RADIO_INPUT,
    SEL_SESSKEY,
    SEL_SLOTS,
)

load_dotenv()


def create_session(cookie: str) -> requests.Session:
    """Buat HTTP session dengan MoodleSession cookie."""
    session = requests.Session()
    session.headers.update(REQUEST_HEADERS)
    session.cookies.set("MoodleSession", cookie, domain="opencourse.itts.ac.id")
    return session


def load_answers(answers_file: str) -> dict:
    """Load jawaban dari CSV.
    
    Returns: dict mapping question_no (str) -> answer_letter (str)
    Example: {"1": "a", "2": "c", "3": "b"}
    """
    answers = {}
    with open(answers_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            no = row["no"].strip()
            # Untuk soal pilihan ganda, biasanya a-h (lowercase).
            # Tapi untuk isian singkat, jawabannya bebas (string).
            # Jadi kita terima semua jawaban.
            answers[no] = row["answer"].strip()
    return answers


def load_questions_map(questions_file: str) -> dict:
    """Load mapping soal dari questions.csv.
    
    Returns: dict mapping question_no (str) -> {input_name, page, values}
    """
    qmap = {}
    with open(questions_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            no = row["no"].strip()
            qmap[no] = {
                "input_name": row["input_name"],
                "page": int(row["page"]),
                "values": {
                    "a": row.get("value_a", "0"),
                    "b": row.get("value_b", "1"),
                    "c": row.get("value_c", "2"),
                    "d": row.get("value_d", "3"),
                    "e": row.get("value_e", "4"),
                    "f": row.get("value_f", "5"),
                    "g": row.get("value_g", "6"),
                    "h": row.get("value_h", "7"),
                },
            }
    return qmap


def get_form_data(soup: BeautifulSoup) -> dict:
    """Extract hidden form fields dari halaman quiz (sesskey, attempt, slots, dll)."""
    form_data = {}
    
    # sesskey
    sesskey = soup.select_one(SEL_SESSKEY)
    if sesskey:
        form_data["sesskey"] = sesskey.get("value", "")
    
    # attempt
    attempt_input = soup.select_one(SEL_ATTEMPT_INPUT)
    if attempt_input:
        form_data["attempt"] = attempt_input.get("value", "")
    
    # slots
    slots = soup.select_one(SEL_SLOTS)
    if slots:
        form_data["slots"] = slots.get("value", "")
    
    # All hidden inputs in the quiz form
    form = soup.select_one("form.questionflagsaveform") or soup.select_one("form[action*='processattempt']")
    if not form:
        # Try finding any form with quiz data
        forms = soup.select("form")
        for f in forms:
            if f.select_one("input[name='sesskey']"):
                form = f
                break
    
    if form:
        for hidden in form.select("input[type='hidden']"):
            name = hidden.get("name", "")
            value = hidden.get("value", "")
            if name and name not in form_data:
                form_data[name] = value
    
    return form_data


def save_answers_on_page(session: requests.Session, attempt_id: str, cmid: str,
                         page: int, answers_list: list) -> bool:
    """Save beberapa jawaban untuk satu halaman quiz.
    
    Cara kerja:
    1. GET halaman quiz untuk ambil form data (sesskey, slots, dll)
    2. POST form data + daftar jawaban ke processattempt.php
    3. Moodle akan save jawaban tanpa submit
    
    Returns: True jika berhasil
    """
    # Step 1: GET the page to extract form data
    url = f"{QUIZ_ATTEMPT_URL}?attempt={attempt_id}&cmid={cmid}&page={page}"
    resp = session.get(url)
    
    if resp.status_code != 200:
        return False
    
    soup = BeautifulSoup(resp.text, "lxml")
    
    # Check if redirected to login
    if "/login/" in resp.url:
        print("❌ Cookie expired! Refresh cookie dan coba lagi.")
        sys.exit(1)
    
    # Step 2: Build POST data
    # Find the main quiz form
    form = soup.select_one("form[method='post']")
    if not form:
        return False
    
    post_data = {}
    
    # Collect ALL hidden inputs from the form
    for inp in form.select("input[type='hidden']"):
        name = inp.get("name", "")
        value = inp.get("value", "")
        if name:
            post_data[name] = value
    
    # Set the answers
    for input_name, answer_value in answers_list:
        post_data[input_name] = answer_value
        
        # Check if there's a sequencecheck field for this question
        # Moodle uses these to prevent stale submissions
        # Format: q{questionid}:{slot}_:sequencecheck
        seq_prefix = input_name.rsplit("_", 1)[0]  # e.g., "q67007:1"
        seq_key = f"{seq_prefix}_:sequencecheck"
        seq_input = form.select_one(f"input[name='{seq_key}']")
        if seq_input:
            post_data[seq_key] = seq_input.get("value", "")
    
    # Navigate to next page (this triggers save in Moodle)
    # "thispage" tells Moodle which page we're on
    # "nextpage" tells Moodle where to go (same page = just save)
    post_data["thispage"] = str(page)
    post_data["nextpage"] = str(page)  # Stay on same page = save only
    
    # Get form action URL
    action_url = form.get("action", QUIZ_PROCESS_URL)
    if not action_url.startswith("http"):
        action_url = f"https://opencourse.itts.ac.id{action_url}"
    
    # Step 3: POST to save
    resp = session.post(action_url, data=post_data, allow_redirects=True)
    
    return resp.status_code == 200


def fill_answers(session: requests.Session, attempt_id: str, cmid: str,
                 answers_file: str = ANSWERS_CSV, questions_file: str = QUESTIONS_CSV):
    """Fill semua jawaban dari CSV ke quiz.
    
    Args:
        session: HTTP session dengan cookie
        attempt_id: Quiz attempt ID
        cmid: Course module ID
        answers_file: Path ke answers CSV
        questions_file: Path ke questions CSV (untuk mapping)
    """
    print(f"📝 Auto-fill quiz: attempt={attempt_id}, cmid={cmid}")
    print(f"📄 Answers file: {answers_file}")
    print(f"📄 Questions file: {questions_file}")
    print()

    # Load data
    if not os.path.exists(answers_file):
        print(f"❌ File {answers_file} tidak ditemukan!")
        print(f"   Buat file CSV dengan format:")
        print(f"   no,answer")
        print(f"   1,a")
        print(f"   2,b")
        print(f"   ...")
        sys.exit(1)

    if not os.path.exists(questions_file):
        print(f"❌ File {questions_file} tidak ditemukan!")
        print(f"   Jalankan scrape.py dulu untuk generate {questions_file}")
        sys.exit(1)

    answers = load_answers(answers_file)
    qmap = load_questions_map(questions_file)

    print(f"  📊 Total jawaban: {len(answers)}")
    print(f"  📊 Total soal (dari questions.csv): {len(qmap)}")
    print()

    # Validate
    missing = []
    for no in answers:
        if no not in qmap:
            missing.append(no)
    
    if missing:
        print(f"  ⚠️  {len(missing)} jawaban tidak match dengan soal: {', '.join(missing[:10])}")
        print()

    # Group answers by page for efficiency
    page_answers = {}  # page -> [(input_name, value, question_no, letter)]
    for no, letter in answers.items():
        if no not in qmap:
            continue
        q = qmap[no]
        if letter in q["values"]:
            value = q["values"][letter]
        else:
            value = letter
        page = q["page"]
        
        if page not in page_answers:
            page_answers[page] = []
        page_answers[page].append((q["input_name"], value, no, letter))

    # Fill answers page by page
    success = 0
    failed = 0
    total = len(answers) - len(missing)
    
    print(f"  🚀 Mulai mengisi {total} jawaban...")
    print()

    for page in sorted(page_answers.keys()):
        time.sleep(REQUEST_DELAY)
        
        # Build answers for this page
        answers_for_page = [(inp, val) for inp, val, no, letter in page_answers[page]]
        ok = save_answers_on_page(session, attempt_id, cmid, page, answers_for_page)
        
        for input_name, value, no, letter in page_answers[page]:
            if ok:
                success += 1
                print(f"  ✅ Soal {no}: jawaban {letter.upper()} (page {page})")
            else:
                failed += 1
                print(f"  ❌ Soal {no}: gagal save (page {page})")

    print()
    print(f"📊 Hasil: {success} berhasil, {failed} gagal dari {total} soal")
    print()
    if success > 0:
        print(f"✅ Jawaban sudah di-SAVE (belum di-submit).")
        print(f"   Buka browser untuk review dan submit manual:")
        print(f"   {QUIZ_ATTEMPT_URL}?attempt={attempt_id}&cmid={cmid}")


def main():
    parser = argparse.ArgumentParser(
        description="Auto-fill jawaban quiz OpenCourse dari CSV (save only, no submit)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Contoh penggunaan:
  python fill.py --cookie "abc123xyz" --attempt 66580 --cmid 12154
  python fill.py --cookie "abc123xyz" --attempt 66580 --cmid 12154 --answers my_answers.csv
  python fill.py  # pakai .env file

Format answers.csv:
  no,answer
  1,a
  2,c
  3,b
  ...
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
    parser.add_argument("--answers", default=ANSWERS_CSV,
                        help=f"Input answers CSV (default: {ANSWERS_CSV})")
    parser.add_argument("--questions", default=QUESTIONS_CSV,
                        help=f"Input questions CSV (default: {QUESTIONS_CSV})")

    args = parser.parse_args()

    if not args.cookie:
        print("❌ Error: MoodleSession cookie diperlukan!")
        print()
        print("   python fill.py --cookie \"YOUR_COOKIE_HERE\"")
        print("   atau set MOODLE_SESSION di .env")
        sys.exit(1)

    session = create_session(args.cookie)
    fill_answers(session, args.attempt, args.cmid, args.answers, args.questions)


if __name__ == "__main__":
    main()
