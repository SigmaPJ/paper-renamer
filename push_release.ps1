$repoUrl = Read-Host "Enter git remote URL (e.g. git@github.com:Jonway/paper-renamer.git)"
if (-not $repoUrl) { Write-Host "Remote URL required. Aborting."; exit 1 }

# Configure remote
$null = git remote add origin $repoUrl 2>$null
$null = git remote set-url origin $repoUrl

Write-Host "Pushing master branch..."
git push -u origin master

Write-Host "Pushing tags..."
git push --tags

Write-Host "Done. Create a GitHub Release for tag v0.1.0 and upload release/paper-renamer-windows-x64.zip."
