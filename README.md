# 🎓 OpenCourse Quiz Scraper & Auto-Fill

Aplikasi Python untuk scraping soal quiz dari **OpenCourse ITTS** (Moodle) ke CSV, dan auto-fill jawaban dari CSV.

## 🚀 Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Dapatkan MoodleSession cookie

1. Buka browser → Login ke [OpenCourse](https://opencourse.itts.ac.id)
2. Buka DevTools (`F12`) → tab **Application** → **Cookies**
3. Copy value dari `MoodleSession`

### 3. Scrape soal ke CSV

```bash
# Pakai CLI argument
python scrape.py --cookie "YOUR_COOKIE" --attempt 66580 --cmid 12154

# Atau pakai .env file
cp .env.example .env
# Edit .env, isi MOODLE_SESSION=...
python scrape.py
```

Output: `questions.csv`

### 4. Dapatkan jawaban dari AI

Kirim `questions.csv` ke ChatGPT/Gemini/Claude dengan prompt seperti:

> Berikut soal-soal quiz dalam CSV. Berikan jawaban dalam format CSV dengan kolom: `no,answer` (jawaban berupa huruf a-h).

Save hasilnya ke `answers.csv`:

```csv
no,answer
1,a
2,c
3,b
```

### 5. Auto-fill jawaban

```bash
python fill.py --cookie "YOUR_COOKIE" --attempt 66580 --cmid 12154
```

Jawaban akan di-**save** otomatis (tidak di-submit). Buka browser untuk review dan submit manual.

## 📁 Struktur File

```
├── scrape.py          # Scraper: quiz → CSV
├── fill.py            # Auto-fill: CSV → quiz
├── config.py          # Konfigurasi & CSS selectors
├── requirements.txt   # Python dependencies
├── .env.example       # Template environment variables
├── .gitignore
├── questions.csv      # (generated) Soal-soal quiz
└── answers.csv        # (user input) Jawaban dari AI
```

## ⚙️ CLI Options

### scrape.py

| Flag | Default | Keterangan |
|------|---------|------------|
| `--cookie`, `-c` | `.env` | MoodleSession cookie |
| `--attempt`, `-a` | `66580` | Quiz attempt ID |
| `--cmid`, `-m` | `12154` | Course module ID |
| `--pages`, `-p` | auto | Total halaman (auto-detect) |
| `--output`, `-o` | `questions.csv` | Output file |

### fill.py

| Flag | Default | Keterangan |
|------|---------|------------|
| `--cookie`, `-c` | `.env` | MoodleSession cookie |
| `--attempt`, `-a` | `66580` | Quiz attempt ID |
| `--cmid`, `-m` | `12154` | Course module ID |
| `--answers` | `answers.csv` | Input jawaban |
| `--questions` | `questions.csv` | Input soal (untuk mapping) |

## ⚠️ Catatan

- Cookie `MoodleSession` punya **expiry time**. Jika expired, copy ulang dari browser.
- Quiz attempt harus masih **aktif/open**. Jika sudah di-submit, tidak bisa di-fill.
- `fill.py` hanya **save** jawaban, **TIDAK submit**. Submit manual di browser.
- Attempt ID dan CMID bisa dilihat di URL quiz: `attempt.php?attempt=XXXXX&cmid=XXXXX`