"""
S3 helpers for the validation service.

These let /api/validate accept s3:// paths for the source file/folder and the
output folder. The Flask app stays filesystem-based: an s3:// source is
downloaded to a local temp dir before the validation script runs, and the
script's local outputs are uploaded back to the s3:// output prefix afterwards.

Credentials and region are picked up by boto3 from the standard places
(env vars AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY / AWS_SESSION_TOKEN,
AWS_DEFAULT_REGION, or the shared ~/.aws/credentials & config files).
"""
import os
from urllib.parse import urlparse

import boto3
from botocore.exceptions import ClientError


def is_s3_path(path):
    """True for strings like s3://bucket/key."""
    return isinstance(path, str) and path.strip().lower().startswith("s3://")


def parse_s3_path(path):
    """s3://bucket/some/key -> ('bucket', 'some/key'). Key may be ''."""
    parsed = urlparse(path.strip())
    bucket = parsed.netloc
    key = parsed.path.lstrip("/")
    return bucket, key


def _client():
    return boto3.client("s3")


def s3_exists(path):
    """
    Return True if the s3:// path points at an existing object OR at a prefix
    that contains at least one object (i.e. a "folder").
    """
    bucket, key = parse_s3_path(path)
    client = _client()

    if key:
        # Try as an exact object first.
        try:
            client.head_object(Bucket=bucket, Key=key)
            return True
        except ClientError as exc:
            if exc.response["Error"]["Code"] not in ("404", "NoSuchKey", "403"):
                raise

    # Fall back to treating it as a prefix/folder.
    prefix = key if not key or key.endswith("/") else key + "/"
    resp = client.list_objects_v2(Bucket=bucket, Prefix=prefix, MaxKeys=1)
    if resp.get("KeyCount", 0) > 0:
        return True

    # Also allow a non-trailing-slash prefix (objects directly under it).
    if key:
        resp = client.list_objects_v2(Bucket=bucket, Prefix=key, MaxKeys=1)
        return resp.get("KeyCount", 0) > 0
    return False


def download_s3(path, local_dir):
    """
    Download an s3:// source into local_dir.

    - Single object  -> returns the local file path.
    - Prefix/folder  -> downloads every object under it, preserving the
                        sub-structure, and returns the local folder path.
    """
    bucket, key = parse_s3_path(path)
    client = _client()
    os.makedirs(local_dir, exist_ok=True)

    # Single object?
    if key and not key.endswith("/"):
        try:
            client.head_object(Bucket=bucket, Key=key)
            local_file = os.path.join(local_dir, os.path.basename(key))
            client.download_file(bucket, key, local_file)
            return local_file
        except ClientError as exc:
            if exc.response["Error"]["Code"] not in ("404", "NoSuchKey", "403"):
                raise
            # Not an object -> treat as a prefix below.

    prefix = key if (not key or key.endswith("/")) else key + "/"
    paginator = client.get_paginator("list_objects_v2")
    downloaded = 0
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            obj_key = obj["Key"]
            if obj_key.endswith("/"):
                continue  # skip "directory" placeholder keys
            rel = obj_key[len(prefix):] if prefix else obj_key
            dest = os.path.join(local_dir, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            client.download_file(bucket, obj_key, dest)
            downloaded += 1

    if downloaded == 0:
        raise FileNotFoundError(f"No objects found at {path}")
    return local_dir


def upload_dir_to_s3(local_dir, s3_dest):
    """
    Upload every file under local_dir to the s3:// destination prefix.

    Returns a list of dicts: {'filename', 's3_uri', 'key'} for each uploaded
    object. The destination key keeps the relative path under local_dir.
    """
    bucket, key_prefix = parse_s3_path(s3_dest)
    if key_prefix and not key_prefix.endswith("/"):
        key_prefix += "/"
    client = _client()

    uploaded = []
    for root, _, files in os.walk(local_dir):
        for name in files:
            local_path = os.path.join(root, name)
            rel = os.path.relpath(local_path, local_dir).replace(os.sep, "/")
            dest_key = f"{key_prefix}{rel}"
            client.upload_file(local_path, bucket, dest_key)
            uploaded.append({
                "filename": name,
                "key": dest_key,
                "s3_uri": f"s3://{bucket}/{dest_key}",
            })
    return uploaded
