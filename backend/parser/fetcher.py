import hashlib
import logging
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

from backend.parser.models import FileStatus, RejectedFileRecord, SourceFileMeta
from backend.parser.pdf_backend import open_pdf

INSTITUTE_SCHEDULE_ROOT_URL = (
    'https://www.tsutmb.ru/institutes/culture/obuchenie/raspisanie/raspisanie-uchebnyix-zanyatij/'
)
USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/131.0.0.0 Safari/537.36'
)
IGNORED_PDF_SUBSTRINGS = ('korpor_standart', 'politika_konfid')
GROUP_CODE_PATTERN = re.compile(r'\d{4}\s*/\s*\d{4}')
FILENAME_GROUP_PATTERN = re.compile(r'(\d{4})[-_](\d{4})')

BytesFetcher = Callable[[str], bytes]
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FacultyPageLink:
    name: str
    slug: str
    url: str


@dataclass(frozen=True)
class DiscoveredPdfLink:
    faculty: str
    faculty_slug: str
    education_level: str
    group_code: str
    source_url: str


def default_fetch_bytes(url: str, timeout: float = 30.0) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            'User-Agent': USER_AGENT,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,'
            'application/pdf,*/*;q=0.8',
            'Accept-Language': 'ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7',
            'Accept-Encoding': 'identity',
            'Connection': 'keep-alive',
            'Referer': 'https://www.tsutmb.ru/',
        },
    )
    started_at = time.monotonic()
    logger.info('Загрузка источника: %s', url)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read()
            content = data if isinstance(data, bytes) else bytes(data)
        logger.info(
            'Источник загружен: %s, байт=%d, секунд=%.1f',
            url,
            len(content),
            time.monotonic() - started_at,
        )
        return content
    except urllib.error.HTTPError as exc:
        # HTTPError carries the exact blocked URL and response metadata. Keep this
        # as a single searchable log line so deployment logs reveal which source
        # rejected the request (for example, HTTP 403) without a full traceback.
        try:
            response_body = exc.read(500).decode('utf-8', errors='replace').strip()
        except Exception:
            response_body = ''
        logger.error(
            'Источник отклонил запрос: url=%s, http_status=%s, reason=%s, '
            'server=%s, response_body=%r, секунд=%.1f',
            exc.url,
            exc.code,
            exc.reason,
            exc.headers.get('Server', 'unknown') if exc.headers else 'unknown',
            response_body[:300],
            time.monotonic() - started_at,
        )
        raise
    except Exception:
        logger.exception(
            'Ошибка загрузки источника: %s, секунд=%.1f',
            url,
            time.monotonic() - started_at,
        )
        raise


def default_fetch_html(url: str, fetcher: BytesFetcher | None = None) -> str:
    loader = fetcher or default_fetch_bytes
    return loader(url).decode('utf-8', errors='replace')


def _normalize_whitespace(value: str) -> str:
    return ' '.join(value.split())


def _is_full_time_heading(heading: str) -> bool:
    lowered = heading.lower()
    if 'заоч' in lowered:
        return False
    return 'очн' in lowered


def _is_non_full_time_heading(heading: str) -> bool:
    lowered = heading.lower()
    return 'заоч' in lowered or 'вечерн' in lowered or 'экстерн' in lowered


def _slug_from_url(url: str) -> str:
    parts = [part for part in urlparse(url).path.strip('/').split('/') if part]
    if not parts:
        return 'faculty'
    return parts[-1]


def _extract_group_code(link_text: str, pdf_url: str) -> str:
    match = GROUP_CODE_PATTERN.search(link_text)
    if match:
        return re.sub(r'\s+', '', match.group(0))
    filename = Path(unquote(urlparse(pdf_url).path)).stem
    file_match = FILENAME_GROUP_PATTERN.search(filename)
    if file_match:
        return f'{file_match.group(1)}/{file_match.group(2)}'
    cleaned = _normalize_whitespace(link_text).strip(',;() ')
    if cleaned:
        return cleaned
    return filename


class _FacultyLinksParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__()
        self._base_url = base_url
        self._prefix = base_url.rstrip('/') + '/'
        self._current_href: str | None = None
        self._text_parts: list[str] = []
        self.links: list[FacultyPageLink] = []
        self._seen_urls: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != 'a':
            return
        attr_map = dict(attrs)
        self._current_href = attr_map.get('href')
        self._text_parts = []

    def handle_endtag(self, tag: str) -> None:
        if tag != 'a' or self._current_href is None:
            return
        full_url = urljoin(self._base_url, self._current_href)
        text = _normalize_whitespace(''.join(self._text_parts))
        self._current_href = None
        self._text_parts = []
        if not full_url.startswith(self._prefix) or full_url == self._prefix:
            return
        if '?' in full_url or '#' in full_url or full_url.lower().endswith('.pdf'):
            return
        if full_url in self._seen_urls:
            return
        self._seen_urls.add(full_url)
        slug = _slug_from_url(full_url)
        self.links.append(FacultyPageLink(name=text or slug, slug=slug, url=full_url))

    def handle_data(self, data: str) -> None:
        if self._current_href is not None:
            self._text_parts.append(data)


class _FacultyPdfParser(HTMLParser):
    def __init__(self, base_url: str, faculty: str, faculty_slug: str) -> None:
        super().__init__()
        self._base_url = base_url
        self._faculty = faculty
        self._faculty_slug = faculty_slug
        self._in_h1 = False
        self._in_h3 = False
        self._in_h4 = False
        self._h1_buf: list[str] = []
        self._h3_buf: list[str] = []
        self._h4_buf: list[str] = []
        self._in_full_time = False
        self._saw_form_heading = False
        self._current_level = ''
        self._a_stack: list[str] = []
        self._a_text_stack: list[list[str]] = []
        self._by_url: dict[str, DiscoveredPdfLink] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if tag == 'h1':
            self._in_h1 = True
            self._h1_buf = []
        elif tag == 'h3':
            self._in_h3 = True
            self._h3_buf = []
        elif tag == 'h4':
            self._in_h4 = True
            self._h4_buf = []
        elif tag == 'a':
            href = attr_map.get('href') or ''
            self._a_stack.append(href)
            self._a_text_stack.append([])

    def handle_endtag(self, tag: str) -> None:
        if tag == 'h1' and self._in_h1:
            heading = _normalize_whitespace(''.join(self._h1_buf))
            if heading:
                self._faculty = heading
            self._in_h1 = False
        elif tag == 'h3' and self._in_h3:
            heading = _normalize_whitespace(''.join(self._h3_buf))
            self._in_h3 = False
            if _is_full_time_heading(heading):
                self._in_full_time = True
                self._saw_form_heading = True
            elif _is_non_full_time_heading(heading):
                self._in_full_time = False
                self._saw_form_heading = True
        elif tag == 'h4' and self._in_h4:
            self._current_level = _normalize_whitespace(''.join(self._h4_buf))
            self._in_h4 = False
        elif tag == 'a' and self._a_stack:
            href = self._a_stack.pop()
            raw_text = _normalize_whitespace(''.join(self._a_text_stack.pop()))
            if not self._in_full_time:
                return
            full_url = urljoin(self._base_url, href)
            lowered_url = full_url.lower()
            if '.pdf' not in lowered_url:
                return
            if any(ignored in lowered_url for ignored in IGNORED_PDF_SUBSTRINGS):
                return
            group_code = _extract_group_code(raw_text, full_url)
            existing = self._by_url.get(full_url)
            if existing is None or (
                not GROUP_CODE_PATTERN.search(existing.group_code)
                and GROUP_CODE_PATTERN.search(group_code)
            ):
                self._by_url[full_url] = DiscoveredPdfLink(
                    faculty=self._faculty,
                    faculty_slug=self._faculty_slug,
                    education_level=self._current_level,
                    group_code=group_code,
                    source_url=full_url,
                )

    def handle_data(self, data: str) -> None:
        if self._in_h1:
            self._h1_buf.append(data)
        if self._in_h3:
            self._h3_buf.append(data)
        if self._in_h4:
            self._h4_buf.append(data)
        for buf in self._a_text_stack:
            buf.append(data)

    @property
    def links(self) -> list[DiscoveredPdfLink]:
        return list(self._by_url.values())


def discover_faculty_pages(
    html: str,
    base_url: str = INSTITUTE_SCHEDULE_ROOT_URL,
) -> list[FacultyPageLink]:
    parser = _FacultyLinksParser(base_url)
    parser.feed(html)
    return parser.links


def extract_full_time_pdf_links(
    html: str,
    base_url: str,
    faculty: str,
    faculty_slug: str,
) -> list[DiscoveredPdfLink]:
    parser = _FacultyPdfParser(base_url=base_url, faculty=faculty, faculty_slug=faculty_slug)
    parser.feed(html)
    return parser.links


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def inspect_pdf_file(pdf_path: Path) -> tuple[FileStatus, str | None, int | None]:
    raw_bytes = pdf_path.read_bytes()
    if not raw_bytes:
        return 'corrupted', 'файл пустой', None
    if not raw_bytes.lstrip().startswith(b'%PDF-'):
        return 'corrupted', 'файл не имеет заголовка pdf', None
    try:
        document = open_pdf(pdf_path)
    except Exception as exc:
        return 'open_error', f'не удалось открыть pdf: {exc}', None
    try:
        page_count = len(document)
        if page_count == 0:
            return 'corrupted', 'в pdf нет страниц', 0
        has_text = False
        for page_index in range(page_count):
            page = document.load_page(page_index)
            extracted = page.get_text('text')
            if isinstance(extracted, str) and extracted.strip():
                has_text = True
                break
        if not has_text:
            return 'no_text_layer', 'pdf не содержит текстового слоя', page_count
        return 'ok', None, page_count
    except Exception as exc:
        return 'corrupted', f'ошибка чтения страниц pdf: {exc}', None
    finally:
        document.close()


def _make_local_filename(link: DiscoveredPdfLink) -> str:
    remote_name = Path(unquote(urlparse(link.source_url).path)).name
    safe_name = re.sub(r'[^A-Za-z0-9._-]+', '_', remote_name)
    if not safe_name.lower().endswith('.pdf'):
        safe_name = f'{safe_name}.pdf'
    short_slug = re.sub(r'[^A-Za-z0-9_-]+', '_', link.faculty_slug)[:24].strip('_') or 'faculty'
    return f'{short_slug}__{safe_name}'


def _make_file_id(link: DiscoveredPdfLink) -> str:
    stem = Path(unquote(urlparse(link.source_url).path)).stem
    safe_stem = re.sub(r'[^A-Za-z0-9_-]+', '_', stem)
    short_slug = re.sub(r'[^A-Za-z0-9_-]+', '_', link.faculty_slug)[:16].strip('_') or 'faculty'
    return f'{short_slug}_{safe_stem}'


def download_and_validate_pdfs(
    links: list[DiscoveredPdfLink],
    pdf_dir: Path,
    fetcher: BytesFetcher | None = None,
    force_download: bool = False,
    collected_at: datetime | None = None,
) -> list[SourceFileMeta]:
    pdf_dir.mkdir(parents=True, exist_ok=True)
    loader = fetcher or default_fetch_bytes
    timestamp = collected_at or datetime.now(timezone.utc)
    results: list[SourceFileMeta] = []
    for link in links:
        file_id = _make_file_id(link)
        local_name = _make_local_filename(link)
        local_path = pdf_dir / local_name
        raw_bytes: bytes | None = None
        if local_path.exists() and not force_download:
            raw_bytes = local_path.read_bytes()
        else:
            try:
                raw_bytes = loader(link.source_url)
                local_path.write_bytes(raw_bytes)
            except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as exc:
                results.append(
                    SourceFileMeta(
                        file_id=file_id,
                        faculty=link.faculty,
                        faculty_slug=link.faculty_slug,
                        education_level=link.education_level,
                        group_code=link.group_code,
                        source_url=link.source_url,
                        local_filename=None,
                        collected_at=timestamp,
                        status='download_error',
                        error_reason=f'ошибка загрузки pdf: {exc}',
                        sha256=None,
                        file_size_bytes=None,
                        page_count=None,
                    )
                )
                continue
        checksum = compute_sha256(raw_bytes)
        status, error_reason, page_count = inspect_pdf_file(local_path)
        results.append(
            SourceFileMeta(
                file_id=file_id,
                faculty=link.faculty,
                faculty_slug=link.faculty_slug,
                education_level=link.education_level,
                group_code=link.group_code,
                source_url=link.source_url,
                local_filename=local_name,
                collected_at=timestamp,
                status=status,
                error_reason=error_reason,
                sha256=checksum,
                file_size_bytes=len(raw_bytes),
                page_count=page_count,
            )
        )
    return results


def build_rejected_files(source_files: list[SourceFileMeta]) -> list[RejectedFileRecord]:
    rejected: list[RejectedFileRecord] = []
    for item in source_files:
        if item.status == 'ok':
            continue
        rejected.append(
            RejectedFileRecord(
                file_id=item.file_id,
                faculty=item.faculty,
                group_code=item.group_code,
                source_url=item.source_url,
                local_filename=item.local_filename,
                collected_at=item.collected_at,
                status=item.status,
                reason=item.error_reason or item.status,
                sha256=item.sha256,
            )
        )
    return rejected


def collect_local_pdfs(
    pdf_dir: Path,
    collected_at: datetime | None = None,
) -> list[SourceFileMeta]:
    timestamp = collected_at or datetime.now(timezone.utc)
    source_files: list[SourceFileMeta] = []
    for pdf_path in sorted(pdf_dir.glob('*.pdf')):
        stem = pdf_path.stem
        group_match = FILENAME_GROUP_PATTERN.search(stem)
        group_code = (
            f'{group_match.group(1)}/{group_match.group(2)}'
            if group_match
            else _normalize_whitespace(stem)
        )
        file_id = f'local_{re.sub(r"[^A-Za-z0-9_-]+", "_", stem)}'
        raw_bytes = pdf_path.read_bytes()
        status, error_reason, page_count = inspect_pdf_file(pdf_path)
        source_files.append(
            SourceFileMeta(
                file_id=file_id,
                faculty='Локальный импорт',
                faculty_slug='local',
                education_level='не указано',
                group_code=group_code,
                source_url=f'local://{pdf_path.name}',
                local_filename=pdf_path.name,
                collected_at=timestamp,
                status=status,
                error_reason=error_reason,
                sha256=compute_sha256(raw_bytes),
                file_size_bytes=len(raw_bytes),
                page_count=page_count,
            )
        )
    return source_files


def collect_institute_pdfs(
    raw_dir: Path,
    root_url: str = INSTITUTE_SCHEDULE_ROOT_URL,
    fetcher: BytesFetcher | None = None,
    force_download: bool = False,
    collected_at: datetime | None = None,
) -> tuple[list[SourceFileMeta], list[RejectedFileRecord]]:
    pages_dir = raw_dir / 'pages'
    pdfs_dir = raw_dir / 'pdfs'
    pages_dir.mkdir(parents=True, exist_ok=True)
    pdfs_dir.mkdir(parents=True, exist_ok=True)
    loader = fetcher or default_fetch_bytes
    timestamp = collected_at or datetime.now(timezone.utc)

    root_html_path = pages_dir / 'raspisanie_uchebnyix_zanyatij.html'
    try:
        if root_html_path.exists() and not force_download:
            root_html = root_html_path.read_text(encoding='utf-8')
        else:
            root_html = default_fetch_html(root_url, loader)
            root_html_path.write_text(root_html, encoding='utf-8')

        faculties = discover_faculty_pages(root_html, root_url)
        discovered_links: list[DiscoveredPdfLink] = []
        for faculty in faculties:
            faculty_html_path = pages_dir / f'faculty_{faculty.slug}.html'
            if faculty_html_path.exists() and not force_download:
                faculty_html = faculty_html_path.read_text(encoding='utf-8')
            else:
                faculty_html = default_fetch_html(faculty.url, loader)
                faculty_html_path.write_text(faculty_html, encoding='utf-8')
            discovered_links.extend(
                extract_full_time_pdf_links(
                    html=faculty_html,
                    base_url=faculty.url,
                    faculty=faculty.name,
                    faculty_slug=faculty.slug,
                )
            )
        source_files = download_and_validate_pdfs(
            links=discovered_links,
            pdf_dir=pdfs_dir,
            fetcher=loader,
            force_download=force_download,
            collected_at=timestamp,
        )
    except Exception as exc:
        logger.warning(
            'Не удалось получить расписание с сайта (%s). Проверяются локальные PDF в %s',
            exc,
            pdfs_dir,
        )
        source_files = collect_local_pdfs(pdfs_dir, collected_at=timestamp)
        if not source_files:
            raise RuntimeError(
                'Сайт расписаний недоступен, а локальные PDF не найдены в data/raw/pdfs'
            ) from exc

    rejected_files = build_rejected_files(source_files)
    logger.info(
        'Источники расписания подготовлены: файлов=%d, локально=%d, отклонено=%d',
        len(source_files),
        sum(1 for item in source_files if item.source_url.startswith('local://')),
        len(rejected_files),
    )
    return source_files, rejected_files
