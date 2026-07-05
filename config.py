# ===========================================
# OpenCourse Quiz Scraper - Configuration
# ===========================================

# Base URL OpenCourse
BASE_URL = "https://opencourse.itts.ac.id"

# Endpoints
LOGIN_URL = f"{BASE_URL}/login/index.php"
QUIZ_ATTEMPT_URL = f"{BASE_URL}/mod/quiz/attempt.php"
QUIZ_PROCESS_URL = f"{BASE_URL}/mod/quiz/processattempt.php"

# ===========================================
# Moodle CSS Selectors
# ===========================================

# Question container
SEL_QUESTION_CONTAINER = "div.que"

# Question info
SEL_QUESTION_NUMBER = ".info .no"
SEL_QUESTION_STATE = ".info .state"

# Question content
SEL_QUESTION_TEXT = ".qtext"
SEL_ANSWER_BLOCK = ".answer"
SEL_ANSWER_ROW = ".answer div[class^='r']"
SEL_RADIO_INPUT = "input[type='radio']"
SEL_ANSWER_LABEL = "label"
SEL_ANSWER_NUMBER = ".answernumber"

# Form fields (for auto-fill)
SEL_SESSKEY = "input[name='sesskey']"
SEL_ATTEMPT_INPUT = "input[name='attempt']"
SEL_SLOTS = "input[name='slots']"

# ===========================================
# CSV Configuration
# ===========================================

QUESTIONS_CSV = "questions.csv"
ANSWERS_CSV = "answers.csv"

# CSV Headers for questions export
QUESTION_HEADERS = [
    "no", "question",
    "option_a", "option_b", "option_c", "option_d",
    "option_e", "option_f", "option_g", "option_h",
    "input_name",
    "value_a", "value_b", "value_c", "value_d",
    "value_e", "value_f", "value_g", "value_h",
    "page"
]

# Answer CSV headers
ANSWER_HEADERS = ["no", "answer"]

# Letter to index mapping
LETTER_TO_INDEX = {
    "a": 0, "b": 1, "c": 2, "d": 3,
    "e": 4, "f": 5, "g": 6, "h": 7,
}

INDEX_TO_LETTER = {v: k for k, v in LETTER_TO_INDEX.items()}

# ===========================================
# HTTP Settings
# ===========================================

REQUEST_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}

# Delay between requests (seconds)
REQUEST_DELAY = 0.3
