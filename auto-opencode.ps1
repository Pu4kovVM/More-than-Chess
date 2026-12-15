# Improved OpenCode automation script with proper pipeline status checking
# File: auto-opencode.ps1

cd C:\Users\user\Desktop\more-than-chess

# List of safe tasks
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
    
    # Run OpenCode with auto-approve
    opencode run --auto "$task"
    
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
    
    Write-Host "Committed. Waiting for Woodpecker pipeline to complete..." -ForegroundColor Green
    
    # Wait for pipeline to finish (check every 10 seconds, max 5 minutes)
    $maxWait = 300  # 5 minutes
    $elapsed = 0
    $pipelineStatus = "unknown"
    
    while ($elapsed -lt $maxWait) {
        Start-Sleep -Seconds 10
        $elapsed += 10
        
        try {
            $builds = Invoke-RestMethod -Uri "http://localhost:8000/api/repos/admin/More-than-Chess/builds?branch=main&limit=1"
            $pipelineStatus = $builds[0].status
            
            Write-Host "  [$elapsed s] Pipeline status: $pipelineStatus" -ForegroundColor Gray
            
            if ($pipelineStatus -eq "success") {
                Write-Host "Pipeline PASSED!" -ForegroundColor Green
                break
            }
            elseif ($pipelineStatus -eq "failure" -or $pipelineStatus -eq "error") {
                Write-Host "Pipeline FAILED!" -ForegroundColor Red
                break
            }
            # else: still running, continue waiting
        } catch {
            Write-Host "  Could not check pipeline status, retrying..." -ForegroundColor Yellow
        }
    }
    
    if ($pipelineStatus -ne "success") {
        Write-Host "Reverting changes..." -ForegroundColor Red
        git revert --no-commit HEAD
        git commit -m "revert: auto-revert after pipeline failure"
        git push github main
        git push origin main
        Write-Host "Reverted successfully." -ForegroundColor Red
    }
    
    Start-Sleep -Seconds 5
}

Write-Host "`nAutomation complete!" -ForegroundColor Cyan
Write-Host "Check GitHub: https://github.com/Pu4kovVM/More-than-Chess"