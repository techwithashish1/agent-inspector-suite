param(
    [string]$EnvironmentName = "dev",
    [Parameter(Mandatory = $true)][string]$FrontendBucketName,
    [Parameter(Mandatory = $true)][string]$AllowedOrigin,
    [string]$RawEventBucketName = "",
    [string]$CloudFrontDistributionId = "",
    [string]$SamStackName = "agent-inspector-dashboard-api",
    [string]$Profile = ""
)

# End-to-end deploy: backend SAM stack, then the frontend static site,
# wiring the backend's own outputs into the frontend's runtime config.json
# automatically. Creates no S3 buckets - FrontendBucketName must already
# exist.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$profileArgs = @()
if ($Profile) { $profileArgs = @("--profile", $Profile) }

Write-Host "== Deploying backend ($SamStackName, env=$EnvironmentName) =="
Push-Location "$root/backend"
try {
    sam build
    if ($LASTEXITCODE -ne 0) { throw "sam build failed" }

    $paramOverrides = @(
        "EnvironmentName=$EnvironmentName",
        "AllowedOrigin=$AllowedOrigin"
    )
    if ($RawEventBucketName) { $paramOverrides += "RawEventBucketName=$RawEventBucketName" }

    $samArgs = @(
        "deploy",
        "--stack-name", $SamStackName,
        "--capabilities", "CAPABILITY_IAM",
        "--parameter-overrides", ($paramOverrides -join " "),
        "--no-confirm-changeset",
        "--resolve-s3"
    )
    if ($Profile) { $samArgs += @("--profile", $Profile) }
    sam @samArgs
    if ($LASTEXITCODE -ne 0) { throw "sam deploy failed" }

    $apiEndpoint = aws cloudformation describe-stacks --stack-name $SamStackName --query "Stacks[0].Outputs[?OutputKey=='ApiEndpoint'].OutputValue" --output text @profileArgs
    $apiKeyId = aws cloudformation describe-stacks --stack-name $SamStackName --query "Stacks[0].Outputs[?OutputKey=='ApiKeyResourceId'].OutputValue" --output text @profileArgs
    $apiKeyValue = aws apigateway get-api-key --api-key $apiKeyId --include-value --query value --output text @profileArgs

    Write-Host "Backend deployed: $apiEndpoint"
}
finally {
    Pop-Location
}

Write-Host "== Deploying frontend =="
$configPath = Join-Path $root "frontend/.generated-config.$EnvironmentName.json"
@{
    apiBaseUrl       = $apiEndpoint
    apiKey           = $apiKeyValue
    environmentLabel = $EnvironmentName
} | ConvertTo-Json | Set-Content -Path $configPath -Encoding utf8

& "$root/frontend/scripts/deploy.ps1" -BucketName $FrontendBucketName -ConfigJsonPath $configPath -CloudFrontDistributionId $CloudFrontDistributionId -Profile $Profile

Write-Host "== Done =="
Write-Host "API endpoint: $apiEndpoint"
Write-Host "Frontend bucket: $FrontendBucketName"
