# push-github.ps1 - publish this repo's main branch to GitHub.
#
# The ONE step this cannot do for you is authenticate: no credential for GitHub exists on this
# machine (`gh auth status` reports no hosts), and a token pasted into a chat ends up in the
# transcript, so it is never asked for here. Run this first, once:
#
#     gh auth login
#
# That is the device-code flow: it prints a code, you paste it into the browser page it opens, and
# the credential lands in the OS keyring. Nothing is written into the repo.
#
# Then this script does the rest, and is safe to re-run:
#   - confirms there is a GitHub login at all
#   - creates nightcarnage/spider-lab if it does not exist yet (private unless -Public)
#   - adds the `github` remote if it is missing
#   - pushes main -> main
#
#   .\push-github.ps1              # create private if missing, push
#   .\push-github.ps1 -Public      # same, but public
#   .\push-github.ps1 -RepoName x  # a different repo name
#
param(
  [string]$RepoName = 'spider-lab-webgl',
  [string]$Owner = 'nightcarnage',
  [switch]$Public
)
# NOT 'Stop'. Under Stop, a native command that writes anything to stderr becomes a
# NativeCommandError block, and `gh auth status` says "not logged in" on stderr - which buried the
# one message this script exists to print. Every native call below is checked on $LASTEXITCODE
# instead, which is stricter than relying on the preference variable anyway.
$ErrorActionPreference = 'Continue'
$slug = "$Owner/$RepoName"

function Say($m) { Write-Host "  $m" }

Write-Host "publishing $slug" -ForegroundColor Cyan

# 1. is there a GitHub login?
# `gh` writes its "not logged in" line to stderr, and under $ErrorActionPreference='Stop' that
# arrives as a NativeCommandError block that buries the message we actually want to show.
& gh auth status *> $null
if ($LASTEXITCODE -ne 0) {
  Write-Host ""
  Write-Host "No GitHub login on this machine. Run this once, then come back:" -ForegroundColor Yellow
  Say "gh auth login"
  Write-Host ""
  Write-Host "Nothing has been changed." -ForegroundColor Yellow
  exit 1
}

# 2. does the repo exist?
& gh repo view $slug --json nameWithOwner *> $null
$exists = ($LASTEXITCODE -eq 0)
if (-not $exists) {
  $vis = if ($Public) { '--public' } else { '--private' }
  Say "creating $slug ($($vis.TrimStart('-')) )"
  & gh repo create $slug $vis
  if ($LASTEXITCODE -ne 0) { throw "gh repo create failed" }
} else {
  Say "$slug already exists"
}

# 3. remote
$have = (& git remote) -contains 'github'
if (-not $have) {
  Say "adding remote github"
  git remote add github "https://github.com/$slug.git"
} else {
  Say "remote github already present"
}

# 4. push
Say "pushing main -> main"
git push github main:main
if ($LASTEXITCODE -ne 0) {
  Write-Host ""
  Write-Host "Push was refused. The usual cause here is a DIVERGED main - GitHub has commits this branch" -ForegroundColor Yellow
  Write-Host "does not (the 2026-12-07 upload of spider3d.html was one). Preserve it first, then move main:" -ForegroundColor Yellow
  Say "git push github github/main:refs/heads/main-backup-$(Get-Date -Format yyyyMMdd)"
  Say "git push github main:main --force-with-lease"
  exit 1
}

$url = "https://github.com/$slug"
Write-Host ""
Write-Host "done: $url" -ForegroundColor Green
& gh repo view $slug --json url,defaultBranchRef 2>$null
