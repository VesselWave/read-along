#!/usr/bin/env python3
"""Extract the clean EPUB edition of "Дім над кручею" into chapter files."""

from pathlib import Path
import re
import shutil
import zipfile
from bs4 import BeautifulSoup

ROOT = Path(__file__).parent
EPUB = ROOT / "source.epub"
TEXT = ROOT / "book.txt"
CHAPTERS = ROOT / "chapters"

FIXES = {
    "книжох": "книжок",
    "лжеінформаторіз": "лжеінформаторів",
    "розбігтаючися": "розбігаючися",
    "взаталі": "взагалі",
    "зїжджалися": "з'їжджалися",
    "Видаю було": "Видно було",
    "великого notжару": "великого пожару",
    "страша сестра": "старша сестра",
    "невасмаглі": "незасмаглі",
    "заголовкам": "заголовком",
    "Hi, не батраки": "Ні, не батраки",
    "фон Тріїгпенбах": "фон Тріппенбах",
    "чойого": "чийого",
    "42-гого": "42-го",
    "браґадирами": "бриґадирами",
    "прагадувалось": "пригадувалось",
    "можливосте": "можливости",
    "не ні совєтської": "ні совєтської",
    "інстиктивно": "інстинктивно",
    "Coнін шеф": "Сонін шеф",
    "Повість мого теперішнього становища": "Новість мого теперішнього становища",
    "перемонтованих двадцять літ": "неремонтованих двадцять літ",
    "спинившися серед цього великого спокою": "опинившися серед цього великого спокою",
    "Староста Карло": "Староста Карпо",
    "шо я": "що я",
    "Корній Бувдур": "Корній Бовдур",
    "із станції, з Вохрою": "із станції, з Вохрого",
    "герр оберег барон": "герр оберст барон",
    "Так. в Н.": "Так, в Н.",
    "говорити з вами на ти .": "говорити з вами на \"ти\".",
    "приймуть інашкше": "приймуть інакше",
    "смаглява, горбоносенька. п'яна дівчинка": "смаглява, горбоносенька, п'яна дівчинка",
    "денеяким московським літератором": "деяким московським літератором",
    "подивилась на мане": "подивилась на мене",
    "мое донкіхотство": "моє донкіхотство",
    "химерна думка..": "химерна думка.",
    "до дійсносте": "до дійсности",
    "кіно I в театр": "кіно і в театр",
    "рудий франц": "рудий Франц",
    "тому, що я в і дійсності": "тому, що я в дійсності",
    "зідхнула": "зітхнула",
    "Кум-кум!.": "Кум-кум!",
    "не під дався": "не піддався",
    "гак і не побачивши": "як і не побачивши",
    "без господара": "без господаря",
    "Рогозу й Зелепуху": "Рогозу й Залепуху",
    "й не гасла, Я повертався": "й не гасла. Я повертався",
    "привели в собою": "привели з собою",
    "відбивалося в чорнозеленій вода": "відбивалося в чорнозеленій воді",
    "ліворуч Ґанцеґаль. праворуч я": "ліворуч Ґанцеґаль, праворуч я",
    "підскочила заду": "підскочила ззаду",
    "і в тут ж саму мить": "і в ту ж саму мить",
}


def clean(value: str) -> str:
    value = value.replace("\u00a0", " ").replace("’", "'").replace("«", '"').replace("»", '"')
    lines = [re.sub(r"\s+", " ", line).strip() for line in value.splitlines()]
    value = "\n".join(line for line in lines if line)
    value = re.sub(r"\s+([,.;:!?])", r"\1", value)
    for wrong, right in FIXES.items():
        value = value.replace(wrong, right)
    return value


def main() -> None:
    unpacked = ROOT / ".epub"
    if unpacked.exists():
        shutil.rmtree(unpacked)
    with zipfile.ZipFile(EPUB) as archive:
        archive.extractall(unpacked)

    paths = sorted((unpacked / "OEBPS" / "Text").glob("Section*.xhtml"))
    CHAPTERS.mkdir(exist_ok=True)
    for stale in CHAPTERS.glob("*.txt"):
        stale.unlink()

    book: list[str] = []
    for number, path in enumerate(paths, 1):
        soup = BeautifulSoup(path.read_text(), "html.parser")
        title_node = soup.find(["h1", "h2", "h3"])
        title = clean(title_node.get_text(" ", strip=True)) if title_node else f"Розділ {number}"
        paragraphs: list[str] = []
        # Verse and song quotations live in nested div.text-verse elements.
        # Walking all paragraph nodes keeps those blocks in document order.
        for node in soup.body.find_all(["p", "h4"]):
            # EPUB verse lines use br tags. Preserve those boundaries without
            # introducing spaces around ordinary inline emphasis tags.
            for br in node.find_all("br"):
                br.replace_with("\n")
            text = clean(node.get_text("", strip=False))
            if not text:
                continue
            if node.get("class") == ["center"] and re.fullmatch(r"\d+", text):
                paragraphs.append(f"Частина {text}")
            else:
                paragraphs.append(text)
        chapter = f"{title}\n\n" + "\n\n".join(paragraphs) + "\n"
        (CHAPTERS / f"{number:02d}-{re.sub(r'[^a-z0-9]+', '-', path.stem.lower()).strip('-')}.txt").write_text(chapter)
        book.append(chapter.strip())

    TEXT.write_text("\n\n".join(book) + "\n")
    shutil.rmtree(unpacked)
    print(f"Wrote {len(paths)} chapters, {len(TEXT.read_text().split()):,} words to {TEXT}")


if __name__ == "__main__":
    main()
