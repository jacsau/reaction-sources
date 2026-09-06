import argparse
from pathlib import Path
import csv
import requests
import datetime
from ord_schema import datasets

parser = argparse.ArgumentParser()

parser.add_argument(
    "--overwrite",
    action="store_true"
)


HF_API = (
    "https://huggingface.co/api/datasets/"
    "open-reaction-database/ord-data/tree/main"
)

METADATA_FILE = "ord_dataset_catalog.csv"
RAW_DATA_DIR = Path("/Volumes/chemdata/raw/raw_data")


def list_remote_files(path="data", recursive=True):
    """List files in the ORD Hugging Face repository."""
    params = {
        "path": path,
        "recursive": str(recursive).lower(),
        "expand": "false",
    }

    r = requests.get(HF_API, params=params)
    r.raise_for_status()

    return r.json()

def list_parquet_files():
    files = list_remote_files()
    return [
        file["path"]
        for file in files
        if file["type"] == "file"
        and file["path"].endswith(".parquet")
    ]

def load_existing_catalog():
    if not Path(METADATA_FILE).exists():
        return {}

    with open(METADATA_FILE, newline="", encoding="utf-8") as f:
        return {
            row["file"]: row
            for row in csv.DictReader(f)
        }


def get_dataset_metadata(local_path, remote_path, previous_metadata, downloaded):
    dataset = datasets.load_dataset(local_path)

    return {
        "dataset_id": dataset.dataset_id,
        "name": dataset.name,
        "description": dataset.description,
        "reaction_count": len(dataset.reactions),
        "file": remote_path,
        "updated_at": (
            datetime.datetime.now().isoformat()
            if downloaded
            else previous_metadata.get("updated_at", "")
        ),
    }

def save_catalog(rows):
    rows.sort(key=lambda row: row["dataset_id"])

    with open(METADATA_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "dataset_id",
                "name",
                "description",
                "reaction_count",
                "file",
                "updated_at",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

def download_file(remote_path, overwrite = False):
    """Download one Parquet file."""
    url = (
        "https://huggingface.co/datasets/"
        "open-reaction-database/ord-data/resolve/main/"
        + remote_path
    )

    local_path = RAW_DATA_DIR / Path(remote_path).name
    
    if not local_path.exists() or overwrite:
        print(f"Downloading {remote_path}")
        r = requests.get(url, stream=True)
        r.raise_for_status()

        with open(local_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)

        return local_path, True

    print(f"Skipping {remote_path} (already exists)")
    return local_path, False


def main():
    args, _ = parser.parse_known_args()

    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)

    parquet_files = list_parquet_files()
    previous_catalog = load_existing_catalog()

    print(f"Found {len(parquet_files)} Parquet datasets")

    rows = []
    downloaded = 0
    skipped = 0

    for index, remote_path in enumerate(parquet_files, 1):
        print(f"[{index}/{len(parquet_files)}] {remote_path}")

        local_path, file_downloaded = download_file(
            remote_path,
            overwrite=args.overwrite,
        )

        if file_downloaded:
            downloaded += 1
        else:
            skipped += 1

        rows.append(
            get_dataset_metadata(
                local_path,
                remote_path,
                previous_catalog.get(remote_path, {}),
                file_downloaded,
            )
        )

    save_catalog(rows)

    print(f"\nWrote {len(rows)} datasets to {METADATA_FILE}")
    print(f"Downloaded: {downloaded}  Skipped: {skipped}")


if __name__ == "__main__":
    main()