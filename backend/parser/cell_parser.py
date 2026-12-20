import re
from dataclasses import dataclass

from backend.parser.models import WeekParity

LESSON_TYPE_NAMES = (
    r'Лекции|Лекция|Лек\.?'
    r'|Практ\.?\s*раб\.?|Практика|Практ\.?'
    r'|Лаб\.?\s*раб\.?|Лабораторная|Лаб\.?'
    r'|Семинар|Сем\.?'
    r'|Консультация|Конс\.?'
    r'|Зачет|Зачёт|Диф\.?\s*зачет|Диф\.?\s*зачёт'
    r'|Экзамен|Экз\.?'
    r'|Курс\.?\s*раб\.?|Курс\.?\s*проект'
    r'|Индивидуальные\s*занятия|Групповые\s*занятия'
)

LESSON_TYPE_PATTERN = re.compile(
    rf'\(({LESSON_TYPE_NAMES})\)\s*\*?',
    re.IGNORECASE,
)

HORIZONTAL_DIVIDER_PATTERN = re.compile(r'^\s*[_\-—─=]{3,}\s*$')
SUBGROUP_MARKER_PATTERN = re.compile(
    r'(?:\b\d+\s*(?:п/г|подгр\.?|подгруппа)\b|\b(?:п/г|подгр\.?|подгруппа)\s*\d+\b)',
    re.IGNORECASE,
)
LEVEL_SUBGROUP_CODE_PATTERN = re.compile(
    r'\b((?:[А-ЯЁ]{2,4}\s+\d{2}-\d{2})(?:\s*,\s*[А-ЯЁ]{2,4}\s+\d{2}-\d{2})*)\b'
)
TEACHER_PREFIX_PATTERN = re.compile(
    r'^(?:Доцент|Профессор|Преподаватель|Старший\s+преподаватель|'
    r'Ассистент|Зав\.\s*кафедрой|Заведующий|Декан|к\.\s*[а-яё]+\.\s*н\.|'
    r'д\.\s*[а-яё]+\.\s*н\.|к\.н\.|д\.н\.)',
    re.IGNORECASE,
)
TEACHER_INITIALS_PATTERN = re.compile(r'[А-ЯЁ][а-яё\-]+\s+[А-ЯЁ]\.\s*[А-ЯЁ]\.')
EMPTY_HALF_TOKENS = frozenset({'', '-', '–', '—', 'нет', 'пусто'})
PLACEHOLDER_SUBGROUP_SLASH = re.compile(r'\bп/г\b', re.IGNORECASE)
SAFE_DATE_PATTERN = re.compile(r'\b\d{2}\.\d{2}\.\d{4}\b')
SAFE_GROUP_CODE_PATTERN = re.compile(r'\b\d{4}/\d{4}\b')
CONTROL_CHAR_PATTERN = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffd]')
INLINE_SLASH_IN_WORD_PATTERN = re.compile(r'[A-Za-zА-Яа-яЁё0-9]/[A-Za-zА-Яа-яЁё0-9]')


@dataclass(frozen=True)
class ParsedCellEntry:
    week_parity: WeekParity
    subject: str
    lesson_type: str | None
    teacher: str | None
    subgroup: str | None
    raw_text: str


@dataclass(frozen=True)
class CellParseOutcome:
    entries: list[ParsedCellEntry]
    defer_reason: str | None = None
    defer_details: str | None = None


def _normalize_spaces(value: str) -> str:
    return ' '.join(value.split())


def _clean_teacher(value: str) -> str | None:
    cleaned = _normalize_spaces(value)
    cleaned = re.sub(r'^[\s,;\-–—]+', '', cleaned)
    cleaned = re.sub(r'[\s,;]+$', '', cleaned)
    cleaned = re.sub(r'(?:^|;\s*)[,;\s]+', lambda m: '; ' if ';' in m.group(0) else '', cleaned)
    cleaned = cleaned.strip(' ,;-–—')
    if not cleaned:
        return None
    if not any(ch.isalpha() for ch in cleaned):
        return None
    return cleaned


def _is_unreadable_text(text: str) -> bool:
    if CONTROL_CHAR_PATTERN.search(text):
        return True
    letters = [ch for ch in text if ch.isalpha()]
    if len(letters) < 2:
        return True
    non_space = [ch for ch in text if not ch.isspace()]
    if not non_space:
        return True
    garbage_chars = sum(1 for ch in non_space if ch in '?#$%^&*~`|\\')
    if garbage_chars / len(non_space) > 0.35:
        return True
    return False


def _mask_safe_slashes(text: str) -> str:
    masked = PLACEHOLDER_SUBGROUP_SLASH.sub('п_г', text)
    masked = SAFE_GROUP_CODE_PATTERN.sub('0000_0000', masked)
    return masked


def _has_subgroup_marker(text: str) -> bool:
    return bool(SUBGROUP_MARKER_PATTERN.search(text))


def _extract_explicit_subgroup(text: str) -> tuple[str | None, str]:
    sub_match = SUBGROUP_MARKER_PATTERN.search(text)
    if sub_match:
        label = _normalize_spaces(sub_match.group(0))
        cleaned = _normalize_spaces(text[: sub_match.start()] + ' ' + text[sub_match.end() :])
        return label, cleaned.strip(' ,;-')
    level_match = LEVEL_SUBGROUP_CODE_PATTERN.search(text)
    if level_match:
        label = _normalize_spaces(level_match.group(1))
        cleaned = _normalize_spaces(
            text[: level_match.start()] + ' ' + text[level_match.end() :]
        )
        return label, cleaned.strip(' ,;-')
    return None, text


def parse_single_lesson_text(
    text: str,
    week_parity: WeekParity,
    default_subgroup: str | None = None,
) -> tuple[ParsedCellEntry | None, str | None, str | None]:
    raw_cleaned = text.strip()
    if not raw_cleaned:
        return None, None, None
    if _is_unreadable_text(raw_cleaned):
        return None, 'unreadable_text', 'нечитаемый текст ячейки'

    masked = _mask_safe_slashes(raw_cleaned)
    if '/' in masked:
        return None, 'slash_in_subject', 'обнаружен слэш внутри названия или текста занятия'

    matches = list(LESSON_TYPE_PATTERN.finditer(raw_cleaned))
    if matches:
        last_match = matches[-1]
        before = _normalize_spaces(raw_cleaned[: last_match.start()])
        lesson_type = _normalize_spaces(last_match.group(1))
        after = raw_cleaned[last_match.end() :].strip()
        after = re.sub(r'^\s*[-–—]\s*', '', after)
        explicit_subgroup, subject = _extract_explicit_subgroup(before)
        subject = subject.strip(' ,;-')
        if not subject or len([ch for ch in subject if ch.isalpha()]) < 2:
            return None, 'unreadable_text', 'не удалось выделить название предмета'
        teacher = _clean_teacher(after)
        return (
            ParsedCellEntry(
                week_parity=week_parity,
                subject=subject,
                lesson_type=lesson_type,
                teacher=teacher,
                subgroup=explicit_subgroup or default_subgroup,
                raw_text=raw_cleaned,
            ),
            None,
            None,
        )

    lines = [line.strip() for line in raw_cleaned.splitlines() if line.strip()]
    if not lines:
        return None, None, None

    if len(lines) == 1 and TEACHER_PREFIX_PATTERN.match(lines[0]):
        return None, 'unreadable_text', 'указан преподаватель без названия предмета'

    subject_lines: list[str] = []
    teacher_lines: list[str] = []
    in_teacher = False
    for line in lines:
        if not in_teacher and subject_lines and (
            TEACHER_PREFIX_PATTERN.match(line) or TEACHER_INITIALS_PATTERN.search(line)
        ):
            in_teacher = True
        if in_teacher:
            teacher_lines.append(line)
        else:
            subject_lines.append(line)

    raw_subject = _normalize_spaces(' '.join(subject_lines))
    explicit_subgroup, subject = _extract_explicit_subgroup(raw_subject)
    subject = subject.strip(' ,;-')
    if not subject or len([ch for ch in subject if ch.isalpha()]) < 2:
        return None, 'unreadable_text', 'не удалось выделить название предмета'
    teacher = _clean_teacher(' '.join(teacher_lines))
    return (
        ParsedCellEntry(
            week_parity=week_parity,
            subject=subject,
            lesson_type=None,
            teacher=teacher,
            subgroup=explicit_subgroup or default_subgroup,
            raw_text=raw_cleaned,
        ),
        None,
        None,
    )


def _split_by_horizontal_divider(text: str) -> tuple[list[str] | None, int]:
    lines = text.splitlines()
    divider_indices = [
        idx for idx, line in enumerate(lines) if HORIZONTAL_DIVIDER_PATTERN.match(line)
    ]
    if not divider_indices:
        return None, 0
    if len(divider_indices) > 1:
        return None, len(divider_indices)
    split_at = divider_indices[0]
    top = '\n'.join(lines[:split_at]).strip()
    bottom = '\n'.join(lines[split_at + 1 :]).strip()
    return [top, bottom], 1


def _is_half_empty(part: str) -> bool:
    return _normalize_spaces(part).lower() in EMPTY_HALF_TOKENS


def _looks_like_clean_fraction_halves(left: str, right: str) -> bool:
    left_empty = _is_half_empty(left)
    right_empty = _is_half_empty(right)
    if left_empty and right_empty:
        return False
    if left_empty or right_empty:
        non_empty = right if left_empty else left
        return bool(LESSON_TYPE_PATTERN.search(non_empty)) or '\n' in non_empty
    left_has_type = bool(LESSON_TYPE_PATTERN.search(left))
    right_has_type = bool(LESSON_TYPE_PATTERN.search(right))
    if left_has_type and right_has_type:
        return True
    if not left_has_type and right_has_type:
        return False
    if left_has_type and not right_has_type:
        return False
    return '\n' in left and '\n' in right


def parse_cell_content(
    raw_text: str,
    default_parity: WeekParity = 'both',
    default_subgroup: str | None = None,
) -> CellParseOutcome:
    cleaned = raw_text.strip()
    if not cleaned:
        return CellParseOutcome(entries=[])

    if _is_unreadable_text(cleaned):
        return CellParseOutcome(
            entries=[],
            defer_reason='unreadable_text',
            defer_details='ячейка содержит нечитаемые символы или пустой текст',
        )

    halves, divider_count = _split_by_horizontal_divider(cleaned)
    masked = _mask_safe_slashes(cleaned)
    slash_count = masked.count('/')

    if divider_count > 1:
        return CellParseOutcome(
            entries=[],
            defer_reason='two_fractions',
            defer_details='в ячейке найдено более одной разделительной черты',
        )

    if divider_count == 1 and slash_count > 0:
        return CellParseOutcome(
            entries=[],
            defer_reason='two_fractions',
            defer_details='в ячейке одновременно присутствуют черта и слэш',
        )

    if divider_count == 1 and halves is not None:
        if _has_subgroup_marker(cleaned):
            return CellParseOutcome(
                entries=[],
                defer_reason='subgroup_mixed_with_fraction',
                defer_details='подгруппа смешана с дробью по чётности недели',
            )
        return _parse_fraction_pair(halves[0], halves[1], default_subgroup)

    if slash_count > 1:
        if INLINE_SLASH_IN_WORD_PATTERN.search(masked):
            return CellParseOutcome(
                entries=[],
                defer_reason='two_fractions',
                defer_details='в ячейке найдено несколько слэшей',
            )
        return CellParseOutcome(
            entries=[],
            defer_reason='two_fractions',
            defer_details='в ячейке найдено более одной дроби',
        )

    if slash_count == 1:
        if _has_subgroup_marker(cleaned):
            return CellParseOutcome(
                entries=[],
                defer_reason='subgroup_mixed_with_fraction',
                defer_details='подгруппа смешана с дробью через слэш',
            )
        if INLINE_SLASH_IN_WORD_PATTERN.search(masked):
            return CellParseOutcome(
                entries=[],
                defer_reason='slash_in_subject',
                defer_details='слэш находится внутри названия предмета',
            )
        slash_pos = masked.index('/')
        left_part = cleaned[:slash_pos].strip()
        right_part = cleaned[slash_pos + 1 :].strip()
        if not _looks_like_clean_fraction_halves(left_part, right_part):
            return CellParseOutcome(
                entries=[],
                defer_reason='slash_in_subject',
                defer_details='неоднозначный слэш внутри текста занятия',
            )
        return _parse_fraction_pair(left_part, right_part, default_subgroup)

    entry, err_reason, err_details = parse_single_lesson_text(
        cleaned,
        week_parity=default_parity,
        default_subgroup=default_subgroup,
    )
    if err_reason is not None:
        return CellParseOutcome(entries=[], defer_reason=err_reason, defer_details=err_details)
    return CellParseOutcome(entries=[entry] if entry is not None else [])


def _parse_fraction_pair(
    top_text: str,
    bottom_text: str,
    default_subgroup: str | None,
) -> CellParseOutcome:
    entries: list[ParsedCellEntry] = []
    for half_text, parity in ((top_text, 'odd'), (bottom_text, 'even')):
        if _is_half_empty(half_text):
            continue
        typed_parity: WeekParity = 'odd' if parity == 'odd' else 'even'
        entry, err_reason, err_details = parse_single_lesson_text(
            half_text,
            week_parity=typed_parity,
            default_subgroup=default_subgroup,
        )
        if err_reason is not None:
            return CellParseOutcome(entries=[], defer_reason=err_reason, defer_details=err_details)
        if entry is not None:
            entries.append(entry)
    return CellParseOutcome(entries=entries)
