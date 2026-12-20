import argparse
import json
import logging
from pathlib import Path

from backend.parser.pipeline import run_parser_pipeline

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(name)s: %(message)s',
    )
    parser = argparse.ArgumentParser(
        prog='python -m backend.parser',
        description='Сбор и разбор опубликованного очного расписания института ТГУ',
    )
    parser.add_argument(
        '--data-dir',
        type=Path,
        default=Path('data'),
        help='Каталог хранения raw и processed данных',
    )
    parser.add_argument(
        '--force-download',
        action='store_true',
        help='Перезагрузить HTML и PDF с сайта ТГУ вместо повторного использования кэша',
    )
    args = parser.parse_args()
    try:
        summary = run_parser_pipeline(
            data_dir=args.data_dir,
            force_download=bool(args.force_download),
        )
    except Exception:
        logger.exception('Парсер завершился с ошибкой')
        raise
    print(json.dumps(summary.model_dump(mode='json'), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
