from collections.abc import Iterator
from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from ..domain import Document, ExtractionIssue, Location


def run_ocr_tool(*args: str) -> str:
    try:
        return subprocess.run(
            args, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=90,
            env={**os.environ, "LC_ALL": "C"},
        ).stdout.decode("utf-8", errors="replace")
    except subprocess.CalledProcessError as error:
        raise ValueError(f"{args[0]} exited with status {error.returncode}") from error
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"{args[0]} exceeded 90 seconds") from error


@dataclass(frozen=True)
class ScanReader:
    path: Path
    language: str = "eng"

    def read(self) -> Iterator[Document | ExtractionIssue]:
        path = self.path.resolve(strict=True)
        suffix = path.suffix.casefold()
        if suffix not in {".pdf", ".png", ".jpg", ".jpeg"}:
            raise ValueError("expected a .pdf, .png, .jpg, or .jpeg input")
        is_pdf = suffix == ".pdf"
        tools = ("pdfinfo", "pdftoppm", "tesseract") if is_pdf else ("tesseract",)
        missing = [tool for tool in tools if shutil.which(tool) is None]
        if missing:
            raise ValueError(f"missing required executable(s): {', '.join(missing)}")
        languages = set(run_ocr_tool("tesseract", "--list-langs").splitlines())
        if not set(self.language.split("+")) <= languages:
            raise ValueError(f"Tesseract language data unavailable: {self.language}")

        if not is_pdf:
            yield self.read_page(path, 1)
            return

        info = run_ocr_tool("pdfinfo", str(path))
        page_count = re.search(r"^Pages:\s+([1-9][0-9]*)\s*$", info, re.MULTILINE)
        if page_count is None:
            raise ValueError("could not determine the PDF page count")
        with TemporaryDirectory(prefix="legacy-ocr-") as directory:
            output = Path(directory) / "page"
            for page in range(1, int(page_count.group(1)) + 1):
                try:
                    run_ocr_tool(
                        "pdftoppm", "-f", str(page), "-l", str(page), "-r", "200",
                        "-png", "-singlefile", str(path), str(output),
                    )
                except ValueError as error:
                    yield ExtractionIssue(Location("page", page), str(error))
                    continue
                yield self.read_page(output.with_suffix(".png"), page)

    def read_page(self, image: Path, page: int) -> Document | ExtractionIssue:
        location = Location("page", page)
        try:
            return Document(location, run_ocr_tool("tesseract", str(image), "stdout", "-l", self.language))
        except ValueError as error:
            return ExtractionIssue(location, str(error))
