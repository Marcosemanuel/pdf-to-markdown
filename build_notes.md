# Build Notes - Empacotamento com PyInstaller

## Pré-requisitos

```bash
pip install pyinstaller
```

## Comando Básico

```bash
pyinstaller --onefile --windowed --name "PDF to Markdown" pdf_to_md_gui.py
```

### Opções:
- `--onefile`: Gera um único executável
- `--windowed`: Sem console (GUI only)
- `--name`: Nome do executável

## Comando Completo (com ícone)

```bash
pyinstaller --onefile --windowed --name "PDFtoMD" --icon=icon.ico pdf_to_md_gui.py
```

## Arquivo .spec Customizado

Se precisar de mais controle, crie um arquivo `pdf_to_md.spec`:

```python
# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ['pdf_to_md_gui.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=['fitz', 'fitz.fitz'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PDFtoMarkdown',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
```

Depois execute:
```bash
pyinstaller pdf_to_md.spec
```

## Saída

O executável será criado em `dist/PDFtoMarkdown.exe`

## Notas Importantes

1. **PyMuPDF**: O PyInstaller deve detectar automaticamente, mas se houver problemas, adicione `--hidden-import=fitz`

2. **Tamanho**: O executável pode ser grande (~50-100MB) devido ao PyMuPDF

3. **OCR Externo**: Tesseract, Ghostscript e OCRmyPDF NÃO são incluídos no executável. O usuário precisa instalá-los separadamente.

4. **Antivírus**: Executáveis gerados pelo PyInstaller podem disparar falsos positivos em antivírus. Assine digitalmente se for distribuir.

## Distribuição

Para distribuir, inclua:
- O executável `.exe`
- Um README com instruções de instalação do OCR
- Opcionalmente, um instalador (Inno Setup, NSIS)
