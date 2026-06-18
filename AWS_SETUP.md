# AWS Setup Guide — Running `/api/validate` with Remote (S3) Paths

This guide walks you from **no AWS account** to calling the validation API with
`s3://...` paths for the **script**, **source files**, and **output location**.

The `/api/validate` endpoint accepts S3 URIs for all three of these fields:

| Field              | Local value                         | Remote value (S3)                                  |
| ------------------ | ----------------------------------- | -------------------------------------------------- |
| `script_path`      | Script name in `VALIDATION_FOLDER`  | `s3://bucket/scripts/your_script.py` (single file) |
| `source_file_path` | Local file/folder path              | `s3://bucket/source/file.csv` or a folder prefix   |
| `output_path`      | Local dir/filename                  | `s3://bucket/output/` prefix                       |

How it works under the hood (see `app.py` and `s3_utils.py`):
- An `s3://` **script** is downloaded to a temp file, then read and executed.
- An `s3://` **source** is downloaded to a temp dir before the script runs.
- The script writes locally; results are uploaded back to the `s3://` **output** prefix.
- All temp dirs are cleaned up afterward (on both success and error).

> ⚠️ **Security note:** scripts are fetched and run with `exec` on the server.
> Anyone who can call this API and write to the bucket can run arbitrary code on
> the host. Keep the bucket and the API access-controlled.

---

## Step 1 — Create the AWS account

1. Go to **https://aws.amazon.com** → **Create an AWS Account**.
2. Enter your email and an account name.
3. Provide a **credit/debit card** (required even for free tier — small temporary auth charge).
4. Verify your **phone number** (SMS/call code).
5. Choose the **Basic (Free)** support plan.
6. Sign in to the **AWS Management Console** as the **root user**.

> Don't use the root user for daily work — create an IAM user in Step 3.

## Step 2 — Create an S3 bucket

1. Console search bar → **S3** → open it.
2. **Create bucket**.
3. Bucket name must be globally unique, e.g. `apex-validation-data-2026` (lowercase, no spaces).
4. Pick a **Region** close to you, e.g. `ap-south-1` (Mumbai) or `us-east-1`.
   **Remember this region** — you'll need it for credentials.
5. Leave **Block all public access ON** (the app uses credentials, not public access).
6. **Create bucket**.

Suggested folder layout (created automatically when you upload into these prefixes):
- `scripts/` — validation scripts
- `source/`  — input files to validate
- `output/`  — results written back by the API

## Step 3 — Create an IAM user with access keys

boto3 reads credentials from env vars or `~/.aws/credentials`. To get keys:

1. Console → **IAM** → **Users** → **Create user**.
2. Name it e.g. `validation-service`.
3. **Attach policies directly** → attach **`AmazonS3FullAccess`** (simple), or use the
   least-privilege policy in the Appendix (recommended).
4. Create the user → open it → **Security credentials** → **Create access key** →
   **Application running outside AWS** → copy the **Access key ID** and
   **Secret access key**. *Save the secret now — it's shown only once.*

## Step 4 — Configure credentials on the machine running Flask

**Option A — AWS CLI** (install: https://aws.amazon.com/cli/):

```powershell
aws configure
```

Enter the access key, secret key, and the **region from Step 2**. This writes
`~/.aws/credentials` and `~/.aws/config`, which boto3 reads automatically.

**Option B — Environment variables.** boto3 reads `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY`, and `AWS_DEFAULT_REGION` from the environment. There are
three ways to set them on Windows:

*B1 — Temporary (current PowerShell window only).* These vanish when you close the
window, so set them in the **same** terminal where you run the app:

```powershell
$env:AWS_ACCESS_KEY_ID     = "AKIA...your-key..."
$env:AWS_SECRET_ACCESS_KEY = "...your-secret..."
$env:AWS_DEFAULT_REGION    = "ap-south-1"
python app.py
```

Verify before running: `echo $env:AWS_ACCESS_KEY_ID`

*B2 — Persistent for your Windows user (survives restarts).* `setx` writes them
into your user profile permanently:

```powershell
setx AWS_ACCESS_KEY_ID "AKIA...your-key..."
setx AWS_SECRET_ACCESS_KEY "...your-secret..."
setx AWS_DEFAULT_REGION "ap-south-1"
```

> `setx` only affects **new** terminals. Close the current PowerShell window, open
> a new one, verify with `echo $env:AWS_ACCESS_KEY_ID`, then `python app.py` picks
> them up automatically every time.
> Remove later: `Remove-ItemProperty -Path HKCU:\Environment -Name AWS_ACCESS_KEY_ID` (then restart the terminal).

*B3 — Windows GUI (same effect as B2).*
1. Press **Win**, type **"environment variables"** → **Edit environment variables for your account**.
2. **User variables** → **New…** → Name `AWS_ACCESS_KEY_ID`, Value = your key → **OK**. Repeat for the other two.
3. **OK** to close, then open a **new** terminal.

**Which to use:** `aws configure` (Option A) or `setx` (B2) for daily use — both
persist. Use `$env:` (B1) for a quick one-off test. Pick **one** of A or B, not both.

> 🔒 **Keep keys out of git.** Don't store keys in a file inside the repo. This
> project's `.gitignore` already excludes `aws_keys`, `.env`, `*.pem`, `.aws/`, and
> `credentials`. Once the keys are set via `setx`/`aws configure`, you can delete any
> plaintext key file — the working copy then lives only in your protected user profile.

## Step 5 — Upload your files to S3

Via the **S3 Console**: open the bucket → **Upload** → drag files into the right folder.

Via the **CLI**:

```powershell
# Validation script
aws s3 cp .\geo_validation.py s3://apex-validation-data-2026/scripts/

# Source file
aws s3 cp .\ZH_TW_Part_2_Geo_Cords.csv s3://apex-validation-data-2026/source/
```

## Step 6 — Call `/api/validate` with remote paths

```json
{
  "script_path": "s3://apex-validation-data-2026/scripts/geo_validation.py",
  "source_file_path": "s3://apex-validation-data-2026/source/ZH_TW_Part_2_Geo_Cords.csv",
  "output_path": "s3://apex-validation-data-2026/output/"
}
```

Example with `curl`:

```powershell
curl -X POST http://localhost:5000/api/validate `
  -H "Content-Type: application/json" `
  -d '{\"script_path\":\"s3://apex-validation-data-2026/scripts/geo_validation.py\",\"source_file_path\":\"s3://apex-validation-data-2026/source/ZH_TW_Part_2_Geo_Cords.csv\",\"output_path\":\"s3://apex-validation-data-2026/output/\"}'
```

The response's `output_files` will contain the resulting `s3://...` URIs in the
`output/` prefix.

**Notes**
- You can mix local and remote: e.g. a local `script_path` with an S3 source/output.
- A **folder source** works too — point `source_file_path` at a prefix like
  `s3://apex-validation-data-2026/source/` and everything under it is downloaded.
- An S3 `script_path` must resolve to a **single file**, not a folder.

---

## Appendix — Least-privilege IAM policy (recommended over `AmazonS3FullAccess`)

Replace `apex-validation-data-2026` with your bucket name. Attach this as an inline
or customer-managed policy on the `validation-service` user.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ListBucket",
      "Effect": "Allow",
      "Action": ["s3:ListBucket"],
      "Resource": "arn:aws:s3:::apex-validation-data-2026"
    },
    {
      "Sid": "ReadWriteObjects",
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject"],
      "Resource": "arn:aws:s3:::apex-validation-data-2026/*"
    }
  ]
}
```

## Troubleshooting

| Symptom                                   | Likely cause / fix                                                        |
| ----------------------------------------- | ------------------------------------------------------------------------- |
| `Unable to locate credentials`            | Run `aws configure` or set the `AWS_*` env vars before launching the app. |
| `NoSuchBucket` / `AccessDenied`           | Bucket name/region mismatch, or IAM policy doesn't grant the action.      |
| `Source path not found`                   | The `s3://` key/prefix is wrong or empty. Verify with `aws s3 ls`.        |
| `Failed to read validation script from S3`| Script key wrong, or it points at a folder instead of a single file.      |
| Region errors                             | Set `AWS_DEFAULT_REGION` to the bucket's region (Step 2).                 |
