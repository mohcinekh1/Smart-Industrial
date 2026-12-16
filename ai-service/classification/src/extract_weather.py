"""Fetch the published weather byte ranges covering documented shading dates."""

from argparse import ArgumentParser
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from functools import cache
import hashlib
import json
from urllib.parse import quote
from urllib.request import Request, urlopen

from audit_inverter import MANIFEST, RAW, REPORTS

WEATHER = MANIFEST["weather"]
URL = f"{MANIFEST['record']}/files/{quote(WEATHER['name'])}?download=1"
SIZE = WEATHER["bytes"]
CHUNK = 2 * 1024 * 1024
EXTRACT = RAW / "weather_on_shading_dates.csv"
PROVENANCE = REPORTS / "weather_ranges.json"
HEADER = b"time,DTI,GTI,TA,TPV"


def fetch(start, stop):
    headers = {"Range": f"bytes={start}-{stop - 1}", "Accept-Encoding": "identity",
               "User-Agent": "Codex-PV-Reunion-data-audit/1.0"}
    with urlopen(Request(URL, headers=headers), timeout=60) as response:
        expected = f"bytes {start}-{stop - 1}/{SIZE}"
        if response.status != 206 or response.headers.get("Content-Range") != expected:
            raise ValueError(f"Unexpected byte range at {start}, expected {expected}")
        data = response.read(stop - start + 1)
    if len(data) != stop - start:
        raise ValueError(f"Incomplete byte range at {start}: {len(data)} bytes")
    return data


@cache
def first_stamp(block):
    """Skip the header or the partial record at the byte boundary."""
    offset = block * CHUNK
    sample = fetch(offset, min(offset + 4096, SIZE))
    lines = sample.split(b"\n", 2)
    if len(lines) < 3 or lines[1][19:25] != b"+04:00":
        raise ValueError(f"Expected local timestamp at block {block}")
    return lines[1][:19]


def get_ranges(days):
    blocks = range(SIZE // CHUNK)
    ranges = []
    for day in days:
        start = bisect_right(blocks, f"{day} 00:00:00".encode(), key=first_stamp) - 1
        last = bisect_right(blocks, f"{day + timedelta(days=1)} 00:00:00".encode(),
                            key=first_stamp)
        low = max(0, start) * CHUNK
        high = min((last + 1) * CHUNK, SIZE)
        if ranges and low <= ranges[-1][1]:
            ranges[-1] = (ranges[-1][0], max(ranges[-1][1], high))
        else:
            ranges.append((low, high))
    return ranges


def publish_weather(days):
    requested = {str(day).encode() for day in days}
    ranges = get_ranges(days)
    print(f"Located {len(ranges)} ranges for {len(days)} dates", flush=True)
    # Fetch independent ranges in parallel and consume them in timestamp order.
    temporary = EXTRACT.with_suffix(".csv.part")
    found, records = set(), []
    previous = b""
    with ThreadPoolExecutor(max_workers=4) as executor, temporary.open("wb") as output:
        output.write(HEADER + b"\n")
        data_chunks = executor.map(lambda bounds: fetch(*bounds), ranges)
        for (low, high), data in zip(ranges, data_chunks, strict=True):
            lines = data.split(b"\n")
            if not low and lines[0].rstrip(b"\r") != HEADER:
                raise ValueError("Weather header differs from documented fields")
            rows = 0
            for line in lines[1:-1]:
                day = line[:10]
                if day not in requested:
                    continue
                if line[19:25] != b"+04:00" or line[:25] < previous:
                    raise ValueError(f"Unexpected weather time {line[:25]!r}")
                previous = line[:25]
                output.write(line.rstrip(b"\r") + b"\n")
                found.add(day)
                rows += 1
            records.append({"start": low, "end_exclusive": high, "rows_kept": rows,
                            "sha256": hashlib.sha256(data).hexdigest()})
            print(f"Read {high - low:,} bytes and kept {rows:,} weather rows", flush=True)
    if found != requested:
        print(f"No weather rows for {sorted(requested - found)}", flush=True)
    temporary.replace(EXTRACT)
    with EXTRACT.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    PROVENANCE.write_text(json.dumps({
        "url": URL, "bytes_of_published_file": SIZE, "requested_days": sorted(d.decode() for d in requested),
        "days_with_rows": sorted(d.decode() for d in found), "ranges": records,
        "weather_extract_sha256": digest,
    }, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--days", nargs="+", type=date.fromisoformat)
    args = parser.parse_args()
    if args.days:
        days = sorted(set(args.days))
    else:
        report = json.loads((REPORTS / "inverter_audit.json").read_text(encoding="utf-8"))
        days = sorted(map(date.fromisoformat, report["shading_days"]))
    publish_weather(days)
