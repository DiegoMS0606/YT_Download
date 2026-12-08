import argparse
import sys
from uuid import uuid4

from core.domain.entities.download_task import DownloadTask
from core.application.use_cases.download_audio import (
    DownloadAudioUseCase,
)
from core.application.use_cases.download_video import (
    DownloadVideoUseCase,
)
from core.infrastructure.youtube.ytdlp_downloader import (
    YtDlMediaDownloader,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Downloader FMS - CLI")

    parser.add_argument(
        "--url",
        required=True,
        help="URL del video",
    )

    parser.add_argument(
        "--type",
        choices=["audio", "video"],
        required=True,
        help="Tipo de medio a descargar",
    )

    parser.add_argument(
        "--output",
        default="./downloads",
        help="Directorio de salida",
    )

    return parser.parse_args()


def print_progress(value: int) -> None:
    bar_length = 30
    filled = bar_length * value // 100

    bar = "|" * filled + "-" * (bar_length - filled)

    print(
        f"\r[{bar}] {value:3d}%",
        end="",
        flush=True,
    )


def main() -> int:
    args = parse_args()

    try:
        task = DownloadTask(
            task_id=str(uuid4()),
            source_url=args.url,
        )

        downloader = YtDlMediaDownloader(args.output)

        if args.type == "audio":
            use_case = DownloadAudioUseCase(downloader)
        else:
            use_case = DownloadVideoUseCase(downloader)

        use_case.execute(
            task,
            on_progress=print_progress,
        )

        print_progress(task.progress)

        print("\nDescarga completada exitosamente.")

        return 0

    except KeyboardInterrupt:
        print(
            "\nDescarga interrumpida por el usuario.",
            file=sys.stderr,
        )
        return 130

    except Exception as error:
        print(
            f"\nError: {error}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
