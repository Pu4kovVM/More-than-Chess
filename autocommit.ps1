# Автоматический коммит и пуш от OpenCode
# Этот скрипт добавляет все изменения, коммитит и пушит на GitHub + Gitea

cd C:\Users\user\Desktop\more-than-chess

# Проверить, есть ли изменения
$changes = git status --porcelain
if (-not $changes) {
    Write-Host "⚠️ Нет изменений для коммита"
    exit 0
}

# Добавить все изменения
git add .

# Сделать коммит с автоматическим сообщением
$timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
git commit -m "feat: auto-commit by OpenCode at $timestamp"

# Пуш на GitHub (для статистики коммитов)
git push github main

# Пуш на локальный Gitea (триггерит Woodpecker -> Production)
git push origin main

Write-Host "✅ Коммит создан и отправлен на GitHub и Gitea"
Write-Host "📊 Woodpecker запустит пайплайн автоматически"