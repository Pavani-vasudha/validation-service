# AWS credentials for the validation service (PowerShell).
#
# HOW TO USE:
#   1. Copy this file to set_aws_env.ps1   (the copy is git-ignored, so safe for real keys)
#         Copy-Item .\set_aws_env.example.ps1 .\set_aws_env.ps1
#   2. Open set_aws_env.ps1 and replace the placeholder values below.
#   3. In the SAME PowerShell window you'll run the app from, load them:
#         . .\set_aws_env.ps1        # note the leading "dot space" — it dot-sources into your session
#   4. Then start the app:
#         python app.py
#
# These last only for the current PowerShell window. For a permanent setup,
# use `setx` or `aws configure` instead (see AWS_SETUP.md, Step 4).

$env:AWS_ACCESS_KEY_ID     = "REPLACE_WITH_YOUR_ACCESS_KEY_ID"      # e.g. AKIAIOSFODNN7EXAMPLE
$env:AWS_SECRET_ACCESS_KEY = "REPLACE_WITH_YOUR_SECRET_ACCESS_KEY"  # e.g. wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY
$env:AWS_DEFAULT_REGION    = "REPLACE_WITH_YOUR_REGION"             # e.g. ap-south-1

Write-Host "AWS env vars set for this session:"
Write-Host "  AWS_ACCESS_KEY_ID  = $($env:AWS_ACCESS_KEY_ID)"
Write-Host "  AWS_DEFAULT_REGION = $($env:AWS_DEFAULT_REGION)"
Write-Host "  AWS_SECRET_ACCESS_KEY = (hidden)"
