
import sys
sys.path.extend([".", ".."])
import csv
from CONSTANTS import *
from process.log_mapping.log_matching import KernelLogMatcher
from itertools import islice


if __name__ == "__main__":

    arg_parser = argparse.ArgumentParser(
        description="Kernel Log Template Matching"
    )

    arg_parser.add_argument(
        "--log_set_file",
        required=True
    )

    arg_parser.add_argument(
        "--log_file",
        default=None
    )

    arg_parser.add_argument(
        "--workers",
        type=int,
        default=min(8, os.cpu_count() or 1)
    )

    arg_parser.add_argument(
        "--chunk_size",
        type=int,
        default=2000
    )

    arg_parser.add_argument(
        "--parallel_threshold",
        type=int,
        default=5000
    )

    arg_parser.add_argument(
        "--output",
        default="matched_kernel_logs.csv"
    )

    args = arg_parser.parse_args()

    if args.log_file is None:
        arg_parser.error("Please specify --log_file")

    if args.chunk_size <= 0:
        arg_parser.error("--chunk_size must be positive")

    # ----------------------------------------
    # Initialize matcher.
    # ----------------------------------------

    with KernelLogMatcher(
        csv_file=args.log_set_file,
        workers=args.workers,
        chunk_size=args.chunk_size,
        parallel_threshold=args.parallel_threshold
    ) as matcher:

        fields = [
            "line_id",
            "timestamp",
            "process",
            "message",
            "template",
            "location",
            "level"
        ]

        output_file = Path(args.output)

        output_file.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        # ----------------------------------------
        # Batch log matching.
        # ----------------------------------------

        with open(
            output_file,
            "w",
            newline="",
            encoding="utf-8-sig"
        ) as csv_file:

            writer = csv.DictWriter(
                csv_file,
                fieldnames=fields
            )

            writer.writeheader()

            with open(
                args.log_file,
                "r",
                encoding="utf-8-sig",
                newline=""
            ) as f:

                reader = csv.DictReader(f)

                total_logs = 0
                matched_logs = 0

                while True:

                    # Read a batch of log records.
                    batch = list(
                        islice(reader, args.chunk_size)
                    )

                    if not batch:
                        break

                    messages = [
                        row.get("message") or ""
                        for row in batch
                    ]

                    # --------------------------------
                    # Parallel matching.
                    # --------------------------------

                    match_results = matcher.iter_match_many(
                        messages,
                        top_k=1,
                        chunksize=4
                    )

                    for row, match_result in zip(
                        batch,
                        match_results
                    ):

                        _, message, _, results = match_result

                        best = (
                            results[0]
                            if results
                            else None
                        )

                        if best is not None:
                            matched_logs += 1

                            location = (
                                f"{best['function']}"
                                f"({best['file']}:"
                                f"{best['source_line']})"
                            )

                            template = best["template"]
                            level = best["severity"]

                        else:

                            # No matching template.
                            location = ""
                            template = ""
                            level = ""

                        writer.writerow({

                            "line_id": row.get(
                                "line_id", ""
                            ),

                            "timestamp": row.get(
                                "timestamp", ""
                            ),

                            "process": row.get(
                                "process", ""
                            ),

                            "message": message,

                            "template": template,

                            "location": location,

                            "level": level,
                        })

                        total_logs += 1

                    print(
                        f"\rProcessed: {total_logs}, "
                        f"Matched: {matched_logs}",
                        end="",
                        flush=True
                    )

        print("\n" + "=" * 65)

        print(f"Total logs    : {total_logs}")

        print(f"Matched logs  : {matched_logs}")

        print(
            f"Match ratio   : "
            f"{matched_logs / max(total_logs, 1):.2%}"
        )

        print(f"Output        : {output_file}")

        print("=" * 65)
