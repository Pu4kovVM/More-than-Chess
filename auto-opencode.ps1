# Safe OpenCode automation script
# File: auto-opencode.ps1

cd C:\Users\user\Desktop\more-than-chess

# List of safe tasks that won't break the app
$tasks = @(
    "Add detailed comments to all functions in app.py. Do not change logic or remove /health endpoint.",
    "Create README.md with project description, run instructions and tech stack.",
    "Update .gitignore with rules for Python, Docker and VS Code.",
    "Create docs/architecture.md with CI/CD pipeline description.",
    "Add request timing logs to app.py console output. Keep all existing endpoints working."
)

Write-Host "Starting OpenCode automation..." -ForegroundColor Cyan
Write-Host "================================"

foreach ($task in $tasks) {
    Write-Host "`nTask: $task" -ForegroundColor Yellow
    
    # Run OpenCode
    opencode run "$task"
    
    # Check for changes
    $changes = git status --porcelain
    if (-not $changes) {
        Write-Host "No changes made, skipping." -ForegroundColor Gray
        continue
    }
    
    # Commit and push
    git add .
    git commit -m "feat: $task"
    git push github main
    git push origin main
    
    Write-Host "Committed. Waiting for Woodpecker (60s)..." -ForegroundColor Green
    Start-Sleep -Seconds 60
    
    # Check pipeline status
    try {
        $builds = Invoke-RestMethod -Uri "http://localhost:8000/api/repos/admin/More-than-Chess/builds?branch=main&limit=1"
        if ($builds[0].status -ne "success") {
            Write-Host "Pipeline FAILED! Reverting..." -ForegroundColor Red
            git revert --no-commit HEAD
            git commit -m "revert: auto-revert after pipeline failure"
            git push github main
            git push origin main
            Write-Host "Reverted successfully." -ForegroundColor Red
        } else {
            Write-Host "Pipeline PASSED!" -ForegroundColor Green
        }
    } catch {
        Write-Host "Could not check pipeline status." -ForegroundColor Yellow
    }
    
    Start-Sleep -Seconds 10
}

Write-Host "`nAutomation complete!" -ForegroundColor Cyan
Write-Host "Check GitHub: https://github.com/Pu4kovVM/More-than-Chess"