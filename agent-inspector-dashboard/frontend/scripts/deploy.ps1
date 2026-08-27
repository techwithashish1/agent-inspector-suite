param(
    [Parameter(Mandatory = $true)][string]$BucketName,
    [Parameter(Mandatory = $true)][string]$ConfigJsonPath,
    [string]$CloudFrontDistributionId = "",
    [string]$Profile = ""
)

# Builds the React app and syncs the static output (plus the environment's
# config.json) to an S3 bucket that already exists (created outside this
# project, per the dashboard's deploy model). Does not touch DynamoDB, the
# backend stack, or create any AWS resources itself.

$ErrorActionPreference = "Stop"
$frontendDir = Split-Path -Parent $PSScriptRoot
$profileArgs = @()
if ($Profile) { $profileArgs = @("--profile", $Profile) }

Write-Host "Installing dependencies..."
Push-Location $frontendDir
try {
    npm install
    if ($LASTEXITCODE -ne 0) { throw "npm install failed" }

    Write-Host "Building..."
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "npm run build failed" }

    if (-not (Test-Path $ConfigJsonPath)) {
        throw "Config file not found: $ConfigJsonPath (see public/config.sample.json)"
    }
    Copy-Item $ConfigJsonPath -Destination "dist/config.json" -Force

    Write-Host "Syncing dist/ to s3://$BucketName ..."
    aws s3 sync dist "s3://$BucketName" --delete @profileArgs
    if ($LASTEXITCODE -ne 0) { throw "aws s3 sync failed" }

    if ($CloudFrontDistributionId) {
        Write-Host "Invalidating CloudFront distribution $CloudFrontDistributionId ..."
        aws cloudfront create-invalidation --distribution-id $CloudFrontDistributionId --paths "/*" @profileArgs
    }

    Write-Host "Done."
}
finally {
    Pop-Location
}
