"""Restore an S3 object from a noncurrent version.

Run against a staging bucket with versioning enabled. This is the same
mechanism used to recover from an accidental overwrite or delete.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--key", default="dr/restore-drill.txt")
    parser.add_argument("--endpoint-url", default=None)
    parser.add_argument("--region", default="us-east-1")
    args = parser.parse_args()

    import boto3

    client = boto3.client(
        "s3",
        endpoint_url=args.endpoint_url,
        region_name=args.region,
    )

    try:
        client.head_bucket(Bucket=args.bucket)
    except Exception:
        client.create_bucket(Bucket=args.bucket)
    client.put_bucket_versioning(
        Bucket=args.bucket,
        VersioningConfiguration={"Status": "Enabled"},
    )

    stamp = datetime.now(timezone.utc).isoformat()
    client.put_object(Bucket=args.bucket, Key=args.key, Body=b"version-one")
    first = client.head_object(Bucket=args.bucket, Key=args.key)["VersionId"]
    client.put_object(Bucket=args.bucket, Key=args.key, Body=b"version-two")
    client.delete_object(Bucket=args.bucket, Key=args.key)

    versions = client.list_object_versions(
        Bucket=args.bucket,
        Prefix=args.key,
    ).get("Versions", [])
    matches = [item for item in versions if item["VersionId"] == first]
    if not matches:
        print("Restore drill failed: first version is not listable.", file=sys.stderr)
        return 1

    client.copy_object(
        Bucket=args.bucket,
        Key=args.key,
        CopySource={"Bucket": args.bucket, "Key": args.key, "VersionId": first},
    )
    restored = client.get_object(Bucket=args.bucket, Key=args.key)["Body"].read()
    if restored != b"version-one":
        print("Restore drill failed: restored bytes differ.", file=sys.stderr)
        return 1

    print(
        "Object storage restore drill passed:",
        f"key={args.key}",
        f"version={first}",
        f"at={stamp}",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
