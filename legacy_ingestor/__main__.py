from .adapters.cli import CommandLine, build_parser
from .adapters.index import SqliteVectorIndex, TermEmbedder
from .application import LegacyIngestor


def main() -> int:
    args = build_parser().parse_args()
    app = LegacyIngestor(SqliteVectorIndex(args.database), TermEmbedder())
    return CommandLine(app).run(args)


if __name__ == "__main__":
    raise SystemExit(main())
