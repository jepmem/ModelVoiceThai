"""Reproducible Thai ASR-assisted WER/CER; no model or GPU imports here."""
import re
import unicodedata

NORMALIZER = 'thai-nfc-numbers-maiyamok-spacing-v3'
TOKENIZER = 'pythainlp/newmm'


def normalize_text(text):
    from speech_tools import prepare_text
    text = unicodedata.normalize('NFC', text).lower().replace('เเ', 'แ').replace('ํา', 'ำ')
    # Apply the same number reading to both sides. Dates, abbreviations, and
    # homophones can still differ; do not silently equate different Thai words.
    text, _ = prepare_text(text, dict(normalize_numbers=True, split_sentences=False))
    text = ''.join(c if unicodedata.category(c)[0] in 'LMN' else ' ' for c in text)
    # Thai spaces mark phrase breaks, not reliable word boundaries. Let the same
    # tokenizer segment both sides, including ASR that inserts spaces inside a word.
    # Preserve boundaries involving Latin letters/digits and never rewrite words.
    text = re.sub(r'(?<=[\u0e00-\u0e7f])\s+(?=[\u0e00-\u0e7f])', '', text)
    return re.sub(r'\s+', ' ', text).strip()


def align_tokens(reference, hypothesis, include_alignment=True):
    """Unit-cost Levenshtein alignment: deterministic replace/delete/insert ties.

    WER is (S+D+I)/N, and is intentionally not capped at 100%.
    Two cost rows + one byte per traceback cell avoid a matrix of Python ints.
    """
    n, m = len(reference), len(hypothesis)
    previous = list(range(m + 1))
    trace = [bytearray([2] * (m + 1))]
    for i, left in enumerate(reference, 1):
        row = [i]
        directions = bytearray(m + 1)
        directions[0] = 1
        for j, right in enumerate(hypothesis, 1):
            costs = (previous[j-1] + (left != right), previous[j] + 1, row[-1] + 1)
            direction = min(range(3), key=costs.__getitem__)
            directions[j] = direction
            row.append(costs[direction])
        trace.append(directions)
        previous = row
    i, j = n, m
    operations = []
    counts = dict(substitutions=0, deletions=0, insertions=0, hits=0)
    while i or j:
        direction = trace[i][j] if i and j else (1 if i else 2)
        if direction == 0:
            i -= 1; j -= 1
            kind = 'equal' if reference[i] == hypothesis[j] else 'substitute'
            counts['hits' if kind == 'equal' else 'substitutions'] += 1
            ref, hyp = reference[i], hypothesis[j]
        elif direction == 1:
            i -= 1
            kind, ref, hyp = 'delete', reference[i], ''
            counts['deletions'] += 1
        else:
            j -= 1
            kind, ref, hyp = 'insert', '', hypothesis[j]
            counts['insertions'] += 1
        if include_alignment:
            operations.append(dict(type=kind, expected=ref, heard=hyp))
    errors = sum(counts[k] for k in ('substitutions', 'deletions', 'insertions'))
    return dict(rate=errors / n if n else None, reference_count=n,
                hypothesis_count=m, **counts,
                **(dict(alignment=list(reversed(operations))) if include_alignment else {}))


def compare_transcript(expected, transcript):
    from pythainlp.tokenize import word_tokenize
    import pythainlp
    left, right = normalize_text(expected), normalize_text(transcript)
    if not left:
        raise ValueError('บทพูดหลังปรับรูปแบบไม่มีคำสำหรับตรวจ')
    # Bound untrusted/hallucinated ASR output before quadratic alignment.
    if max(len(left), len(right)) > 10000:
        raise ValueError('ข้อความถอดเสียงยาวเกิน 10,000 ตัวอักษร กรุณาตรวจไฟล์ที่สั้นลง')
    words = lambda text: [w for w in word_tokenize(text, engine='newmm', keep_whitespace=False) if w.strip()]
    word = align_tokens(words(left), words(right))
    # CER: Unicode code points including Thai vowel/tone marks, without spaces.
    char = align_tokens(list(''.join(left.split())), list(''.join(right.split())), False)
    return dict(wer=word.pop('rate'), cer=char.pop('rate'), word=word, character=char,
                normalized_expected=left, normalized_transcript=right,
                tokenizer=TOKENIZER, tokenizer_version=pythainlp.__version__, normalizer=NORMALIZER)
