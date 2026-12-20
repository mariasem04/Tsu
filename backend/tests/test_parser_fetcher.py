from datetime import datetime, timezone
from pathlib import Path

from backend.parser.fetcher import (
    DiscoveredPdfLink,
    build_rejected_files,
    discover_faculty_pages,
    download_and_validate_pdfs,
    extract_full_time_pdf_links,
    inspect_pdf_file,
)
from backend.parser.pdf_backend import open_pdf


def _create_pdf_bytes(text: str | None) -> bytes:
    document = open_pdf()
    page = document.new_page()
    if text:
        page.insert_text((72.0, 72.0), text)
    raw = document.tobytes()
    document.close()
    return raw


def test_discover_faculty_pages_filters_subpages() -> None:
    root_url = 'https://tsutmb.ru/institutes/culture/obuchenie/raspisanie/raspisanie-uchebnyix-zanyatij/'
    html = (
        '<html><body>'
        '<a href="/institutes/culture/obuchenie/raspisanie/raspisanie-uchebnyix-zanyatij/fite/">'
        'Факультет информационных технологий и экономики</a>'
        '<a href="/institutes/culture/obuchenie/raspisanie/raspisanie-uchebnyix-zanyatij/fmcci/">'
        'Факультет массовых коммуникаций и креативных индустрий</a>'
        '<a href="/institutes/culture/obuchenie/raspisanie/raspisanie-sessii/">Сессия</a>'
        '<a href="/institutes/culture/obuchenie/raspisanie/raspisanie-uchebnyix-zanyatij/fite/">'
        'Дубль</a>'
        '</body></html>'
    )
    faculties = discover_faculty_pages(html, root_url)
    assert len(faculties) == 2
    assert [f.slug for f in faculties] == ['fite', 'fmcci']


def test_extract_full_time_pdf_links_excludes_part_time_and_deduplicates() -> None:
    base_url = 'https://tsutmb.ru/institutes/culture/obuchenie/raspisanie/raspisanie-uchebnyix-zanyatij/fite/'
    html = (
        '<h1>Факультет информационных технологий и экономики</h1>'
        '<h3><b>Очная форма обучения</b></h3>'
        '<h4><b>БАКАЛАВРИАТ, СПЕЦИАЛИТЕТ</b></h4>'
        '<p><a href="/files/FITE/0401-2004.pdf">'
        '<a href="/files/FITE/0401-2004.pdf">0401/2004</a></a>'
        '<a href="/files/FITE/0401-2004.pdf">, </a>'
        '<a href="/files/FITE/0401-3004.pdf">0401/3004</a></p>'
        '<h3><b>Очно-заочная форма обучения</b></h3>'
        '<h4><b>БАКАЛАВРИАТ</b></h4>'
        '<p><a href="/files/FITE/0401-3160.pdf">0401/3160</a></p>'
        '<h3><b>Заочная форма обучения</b></h3>'
        '<p><a href="/files/FITE/0401-9999.pdf">0401/9999</a></p>'
        '<a href="/files/www/stydenty/korpor_standart_tgu_2025.pdf">Стандарт</a>'
    )
    links = extract_full_time_pdf_links(html, base_url, 'ФИТиЭ', 'fite')
    assert len(links) == 2
    assert [item.group_code for item in links] == ['0401/2004', '0401/3004']
    assert links[0].education_level == 'БАКАЛАВРИАТ, СПЕЦИАЛИТЕТ'
    assert links[0].faculty == 'Факультет информационных технологий и экономики'


def test_download_and_validate_pdfs_builds_rejected_files_list(tmp_path: Path) -> None:
    valid_pdf = _create_pdf_bytes('Schedule 0401/2004 Monday')
    no_text_pdf = _create_pdf_bytes(None)
    corrupted_bytes = b'not-a-pdf-payload'

    payloads: dict[str, bytes] = {
        'https://example.test/0401-2004.pdf': valid_pdf,
        'https://example.test/0401-2005.pdf': no_text_pdf,
        'https://example.test/0401-2006.pdf': corrupted_bytes,
    }

    def fake_fetcher(url: str) -> bytes:
        if url not in payloads:
            raise OSError('404 Not Found')
        return payloads[url]

    links = [
        DiscoveredPdfLink('ФИТиЭ', 'fite', 'БАКАЛАВРИАТ', '0401/2004', 'https://example.test/0401-2004.pdf'),
        DiscoveredPdfLink('ФИТиЭ', 'fite', 'БАКАЛАВРИАТ', '0401/2005', 'https://example.test/0401-2005.pdf'),
        DiscoveredPdfLink('ФИТиЭ', 'fite', 'БАКАЛАВРИАТ', '0401/2006', 'https://example.test/0401-2006.pdf'),
        DiscoveredPdfLink('ФИТиЭ', 'fite', 'БАКАЛАВРИАТ', '0401/2007', 'https://example.test/0401-2007.pdf'),
    ]
    ts = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    metas = download_and_validate_pdfs(
        links,
        tmp_path / 'pdfs',
        fetcher=fake_fetcher,
        collected_at=ts,
    )
    rejected = build_rejected_files(metas)

    assert [m.status for m in metas] == ['ok', 'no_text_layer', 'corrupted', 'download_error']
    assert metas[0].sha256 is not None
    assert metas[0].page_count == 1
    assert len(rejected) == 3
    assert [r.group_code for r in rejected] == ['0401/2005', '0401/2006', '0401/2007']


def test_inspect_pdf_file_detects_empty_file(tmp_path: Path) -> None:
    empty_file = tmp_path / 'empty.pdf'
    empty_file.write_bytes(b'')
    status, reason, pages = inspect_pdf_file(empty_file)
    assert status == 'corrupted'
    assert reason is not None
    assert pages is None
