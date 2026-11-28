"""Lay out the public Tanzil edition using its own text and page boundaries."""
from itertools import groupby
from unicodedata import category

from import_layout import create_layout_tables


def visible_width(word):
    return max(1, sum(not category(c).startswith("M") for c in word))


def reading_words(text):
    words = []
    for token in text.split():
        if words and not any(c.isalpha() and c != "ـ" for c in token):
            words[-1] += " " + token
        else:
            words.append(token)
    return words


def wrap(words, line_count):
    widths = [visible_width(word) + 1 for _, word in words]
    remaining = sum(widths)
    start = 0
    for lines_left in range(min(line_count, len(words)), 0, -1):
        target = remaining / lines_left
        end = start + 1
        used = widths[start]
        while end <= len(words) - lines_left:
            if abs(used - target) < abs(used + widths[end] - target):
                break
            used += widths[end]
            end += 1
        yield words[start:end]
        start = end
        remaining -= used
    assert start == len(words)


def import_plain_layout(db):
    create_layout_tables(db)
    word_count = span_count = 0
    rows = db.execute("SELECT page, surah, id, number, text, basmalah_prefix FROM ayahs ORDER BY id")
    for page, verses in groupby(rows, key=lambda v: v[0]):
        sections = []
        for surah, section in groupby(verses, key=lambda v: v[1]):
            verses_in_surah = list(section)
            first = verses_in_surah[0]
            words = []
            for _, _, ayah_id, number, text, prefix in verses_in_surah:
                words.extend((ayah_id, token) for token in reading_words(text[len(prefix):]))
                digits = str(number).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
                words.append((ayah_id, "﴿" + digits + "﴾"))
            sections.append((surah, first[3] == 1, bool(first[5]), words))
        lines = [1] * len(sections)
        headings = sum(int(title) + int(prefix) for _, title, prefix, _ in sections)
        weights = [sum(visible_width(w) + 1 for _, w in words) for _, _, _, words in sections]
        target = (8 if page <= 2 else 15) - headings
        while sum(lines) < target:
            choices = [i for i, s in enumerate(sections) if lines[i] < len(s[3])]
            if not choices:
                break
            i = max(choices, key=lambda i: weights[i] / lines[i])
            lines[i] += 1
        line = 0
        for (surah, title, prefix, words), count in zip(sections, lines):
            for kind, present in (("surah_name", title), ("basmallah", prefix)):
                if present:
                    line += 1
                    db.execute("INSERT INTO mushaf_lines VALUES (?,?,?,?,?)", (page, line, kind, 1, surah))
            for row in wrap(words, count):
                line += 1
                db.execute("INSERT INTO mushaf_lines VALUES (?,?,?,?,?)", (page, line, "ayah", page <= 2, None))
                ids = sorted({ayah for ayah, _ in row})
                db.executemany("INSERT INTO ayah_lines VALUES (?,?,?)", [(ayah, page, line) for ayah in ids])
                db.executemany("INSERT INTO mushaf_words(ayah_id,page,line,glyph) VALUES (?,?,?,?)",
                               [(ayah, page, line, word) for ayah, word in row])
                word_count += len(row)
                span_count += len(ids)
    db.execute("INSERT INTO metadata VALUES ('layout_id', 'tanzil-plain')")
    return word_count, span_count
