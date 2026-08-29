#!/usr/bin/env python3
"""Assemble and clean the Ukrainian OCR for "Доця"."""

import re
from pathlib import Path

ROOT = Path(__file__).parent
PAGES = ROOT / "ocr-pages"
OUTPUT = ROOT / "dotsia.txt"


def clean_page(text: str) -> str:
    lines = [line.strip() for line in text.replace("\f", "").splitlines()]
    cleaned = []
    for line in lines:
        if re.fullmatch(r"\d{1,3}", line):
            continue
        # Running heads combine a page number with the chapter name. The
        # display typeface makes OCR mangle both parts, so match chapter words
        # rather than one exact rendering.
        running_head_words = (
            "КРИШТАЛЬ|СМАЛЬТА|ПАТИНА|АНТРАЦИТ|ТИГРОВЕ|БУРШТИН|СРІБЛО|"
            "КОРАЛІ|СЕРДОЛІК|ОКАЛИНА|ЗОЛОТО|СЛЮД|ДЗЕРКАЛА|ОРГСКЛ|"
            "АКВАМАРИН|КВАМАРИН|РУБІН"
        )
        if re.search(running_head_words, line, re.I) and re.search(r"\d", line):
            continue
        if re.search(r"Гл.{0,3}в", line, re.I) and len(line) < 40:
            continue
        if re.fullmatch(r"[тТ]?\d+[Уу]?", line):
            continue
        letters = [char for char in line if char.isalpha()]
        if re.search(r"\d", line) and len(letters) > 15 and sum(char.isupper() for char in letters) / len(letters) > 0.7:
            continue
        cleaned.append(line)

    text = "\n".join(cleaned)
    text = text.replace("–", "--").replace("—", "--")
    text = text.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")
    text = re.sub(r"([А-Яа-яІіЇїЄєҐґ])[-¬]\s*\n\s*([а-яіїєґ])", r"\1\2", text)

    blocks = []
    for block in re.split(r"\n\s*\n", text):
        block = re.sub(r"\s*\n\s*", " ", block).strip()
        block = re.sub(r"[ \t]+", " ", block)
        if block:
            blocks.append(block)
    return "\n\n".join(blocks)


def main() -> None:
    paths = [path for path in sorted(PAGES.glob("page-*.txt")) if int(path.stem.rsplit("-", 1)[1]) <= 287]
    pages = [clean_page(path.read_text()) for path in paths]
    text = "\n\n".join(filter(None, pages))
    fixes = {
        "ІМТНО": "ІНТРО",
        "БІЛЕНАБІЛОМУ": "БІЛЕ НА БІЛОМУ",
        "ТАНГО «ДОНБАСс»": "ТАНГО «ДОНБАС»",
        "| ЇХ БЕЗЧЕСТІЄ, І ЗРАДА": "І ЇХ БЕЗЧЕСТІЄ, І ЗРАДА",
        "ЛЮБОВІГОЛУБЦІ": "ЛЮБОВ І ГОЛУБЦІ",
        "УКРОВІ МОЇЙ ТВОЇ КОЛЬОРИ": "У КРОВІ МОЇЙ ТВОЇ КОЛЬОРИ",
        "ЖЖ ж": "* * *",
        "ж ж ж": "* * *",
        "дежити": "лежати",
        "із хХхолодиЛлЬНнИКОМм": "із холодильником",
        "Ї, може,": "І, може,",
        "Іі то": "І то",
        "наш ходу": "на ходу",
        "промислом 1 довкола": "промислом і довкола",
        "мишi--": "миші --",
        "седнього віку": "середнього віку",
        "2вА": "284",
        "--терра": "-- терра",
        "залишитися,--то": "залишитися, -- то",
        "залишитися,--": "залишитися, --",
        "--1і": "-- і",
        ",1і": ", і",
        " 1ти ": " ти ",
        "1Зз ополченців": "із ополченців",
        "---1і": "-- і",
        "1 волів": "і волів",
        "1 Оксана": "і Оксана",
        "1із": "із",
        "1 нелогічне": "і нелогічне",
        "Отисх": "Отих",
        "Ірушників": "І рушників",
        "баба шило": "баба шила",
        "боса й голо": "боса й гола",
        "чи ток ії буде темно": "чи то ще буде темно",
        "мені нема лежати": "мені нема де лежати",
        "аяк же я": "а як же я",
        "дея житиму": "де я житиму",
        "в мене. є баба": "в мене є баба",
        "тишу за віком": "тишу за вікном",
        "бачила. біле": "бачила біле",
        "саміїли": "самі їли",
        "довівз": "довіз",
        "- 6 Як ти": "- Ну як ти",
        "наще поліське сонце": "наше поліське сонце",
        "Дивишеся": "Дивишся",
        "поціновувавчів": "поціновувачів",
        "Такі вийшло": "Так і вийшло",
        "іангелочки": "і ангелочки",
        "тілЬКИ СМИКалоОся": "тільки смикалося",
        "ЖОтілося": "Хотілося",
        "за. рекордних": "за рекордних",
        "--ТьІзнаєешь": "-- Ты знаешь",
        "Ті не поверишь": "Ты не поверишь",
        "пьІль": "пыль",
        "задьхаеєтся": "задыхается",
        "дьіхание": "дыхание",
        "делаеєт": "делает",
        "бистреє": "быстрее",
        "мьІ": "мы",
        "вьІЗОВв": "вызов",
        "4 запрещаю": "Я запрещаю",
        "9то невозможно": "Это невозможно",
        "3й ть": "Эй ты",
        "зЗИмля": "земля",
        "накостях": "на костях",
        "13 чого": "із чого",
        "огнНЕ": "огню",
        "водЕ": "води",
        "ізійшов": "зійшов",
        "і1 то": "і то",
        "--1м раптом": "-- і раптом",
        "лопату 1сапку": "лопату і сапку",
        "- - 2А хто": "- А хто",
        "«0О.1І.»": "«О.І.»",
        "1з чого": "із чого",
        " і1 ": " і ",
        " 1з автоматом": " із автоматом",
    }
    for wrong, right in fixes.items():
        text = text.replace(wrong, right)
    text = re.sub(r" {2,}", " ", text)
    OUTPUT.write_text(text.strip() + "\n")
    print(f"Wrote {OUTPUT} ({len(text.split()):,} words)")


if __name__ == "__main__":
    main()
