# Paper Renamer

批量扫描当前文件夹的 PDF，自动提取 DOI/题目/作者/年份并重命名为“作者_年份_标题_期刊.pdf”。默认跳过已经符合格式的文件。作者：Jonway。

## 快速使用（Windows 免安装）
- 在 Releases 下载最新的 `rename_pdf.exe`（已打包所需 DLL 和 `pdf2doi` 配置）。
- 把 `rename_pdf.exe` 复制到需要处理的文件夹，双击运行或在该目录执行 `.\rename_pdf.exe`。
- 如需代理或修改分隔符，在同目录创建 `config.ini`（可参考 `config.example.ini`）。关键字段：`separator`（分隔符），`use_proxy` (`yes/no`)，`proxy_url`，`timeout`（秒）。

## 从源码构建
> 需要 Python 3.9+、PowerShell、`pip install -r requirements.txt`。如果使用 conda/Anaconda，PyInstaller 可能漏掉某些 DLL，可用下方“完整打包”命令。

1) 安装依赖
```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -U pip
pip install -r requirements-dev.txt
```

2) 基础打包（大多数非 conda 环境可用）
```powershell
pyinstaller --onefile --noconfirm --hidden-import pyexpat \
  --add-data "$(python - <<'PY'
import pathlib, pdf2doi
print(pathlib.Path(pdf2doi.__file__).resolve().parent / 'settings.ini')
PY);pdf2doi" \
  --name rename_pdf rename_script.py
```

3) 如果遇到缺少 DLL（pyexpat/ssl/lzma/bz2/ffi/tk），可使用“完整打包”示例（适配 conda）：
```powershell
$BIN=(python - <<'PY'
import sys, pathlib
print(pathlib.Path(sys.base_prefix, 'Library', 'bin'))
PY)
$SETTINGS=(python - <<'PY'
import pathlib, pdf2doi
print(pathlib.Path(pdf2doi.__file__).resolve().parent / 'settings.ini')
PY)
pyinstaller --onefile --noconfirm --hidden-import pyexpat \
  --add-data "$SETTINGS;pdf2doi" \
  --add-binary "$BIN\libexpat.dll;." \
  --add-binary "$BIN\libssl-3-x64.dll;." \
  --add-binary "$BIN\libcrypto-3-x64.dll;." \
  --add-binary "$BIN\libmpdec-4.dll;." \
  --add-binary "$BIN\liblzma.dll;." \
  --add-binary "$BIN\libbz2.dll;." \
  --add-binary "$BIN\ffi.dll;." \
  --add-binary "$BIN\tcl86t.dll;." \
  --add-binary "$BIN\tk86t.dll;." \
  --name rename_pdf rename_script.py
```
打包产物位于 `dist/rename_pdf.exe`。分发时请随附根目录的 [许可证文件](LICENSE)，并保留第三方依赖要求的声明。

## 配置
`config.ini`（与 exe 或脚本放同一目录）：
```ini
[Settings]
separator=_
use_proxy=yes
proxy_url=http://127.0.0.1:7890
timeout=20
```
关闭代理：`use_proxy=no`。

## 开发提示
- 源码入口：`rename_script.py`
- 运行调试：`python rename_script.py`（使用当前工作目录扫描 PDF）
- 依赖：`requests`、`pdf2doi`

## 许可证

本项目的原创内容采用 [MITNC-1.0 许可](LICENSE)。该许可不向 Anthropic（智能助手 Claude 的开发商）及第 2 条列出的其他主体授权。第三方依赖仍适用各自的许可证。
