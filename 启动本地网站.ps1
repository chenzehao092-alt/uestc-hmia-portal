$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (!(Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
    uv venv --python 3.12 .venv
    if ($LASTEXITCODE -ne 0) { throw '无法创建 Python 环境' }
}
uv pip install --python .venv/Scripts/python.exe 'Django>=5.2.19,<5.3' 'whitenoise>=6.12,<7' 'waitress>=3,<4' 'Pillow>=12,<14'
if ($LASTEXITCODE -ne 0) { throw '依赖安装失败' }
foreach ($command in @('migrate','load_public_catalog','local_admin')) {
    & .venv/Scripts/python.exe manage.py $command
    if ($LASTEXITCODE -ne 0) { throw "$command 失败" }
}
Write-Host '本机访问 http://127.0.0.1:18765/'
& .venv/Scripts/python.exe -m waitress --listen=127.0.0.1:18765 portal.wsgi:application
