"""Re-score only printed OUT/REF pairs in the dub.py translation log.

python3 tests/uz_scores.py < job.log  (sacrebleu 2.5.1)
This diagnostic never rewrites subtitles or prints source sentences.
"""

import re
import sys
import unicodedata


LATIN = dict(zip(
    "абвгдеёжзийклмнопрстуфхцчшщъыьэюяўқғҳ",
    "a b v g d e yo j z i y k l m n o p r s t u f x ts ch sh sh ' i _ e yu ya o' q g' h".split(),
    strict=True,
))
LATIN["ь"] = ""


def clean(text):
    return re.sub("[‘’ʻʼ`´']", "'", unicodedata.normalize("NFC", text).casefold())


def latin(text):
    """Approximate Uzbek spelling for comparisons, not a translation."""
    text = re.sub(r"(?<![а-яёғқҳў])е|(?<=[аеёиоуэюяўъь])е", "ye", clean(text))
    return "".join(LATIN.get(ch, ch) for ch in text)


def samples(lines):
    directions = {"en-uz": [], "ru-uz": []}
    current = pending = None
    for line in lines:
        line = re.sub(r"^\d{4}-\d\d-\d\dT\S+\s+", "", line).strip()
        group = re.match(r"== (\w+-\w+):", line)
        if group:
            if pending is not None:
                raise ValueError("Missing reference before next direction")
            current = directions.get(group[1])
        elif current is not None and line.startswith("OUT "):
            if pending is not None:
                raise ValueError("Output without a matching reference")
            pending = line[4:]
        elif current is not None and line.startswith("REF "):
            if pending is None:
                raise ValueError("Reference without a matching output")
            current.append((pending, line[4:]))
            pending = None
    if pending is not None or not all(directions.values()):
        raise ValueError("Missing translation samples")
    return directions


def main():
    from sacrebleu.metrics import CHRF

    metric = CHRF(word_order=2)
    for language, pairs in samples(sys.stdin).items():
        out, ref = zip(*pairs)
        scores = []
        for convert in (clean, latin):
            scores.append(metric.corpus_score(list(map(convert, out)), [list(map(convert, ref))]).score)
        print(f"{language}: n={len(pairs)}, chrF++ same case {scores[0]:.2f}, Latin {scores[1]:.2f}")


if __name__ == "__main__":
    main()
