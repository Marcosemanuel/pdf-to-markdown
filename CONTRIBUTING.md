# Contribuindo

Obrigado por ajudar a deixar o PDF → Markdown Converter mais forte. Siga estes passos para manter o padrão profissional.

## Ambiente
1. Python 3.10+ (Windows recomendado, mas roda em Linux/macOS com Tesseract instalado).
2. Crie venv: `python -m venv .venv && .venv\Scripts\activate`.
3. Instale deps: `pip install -r requirements.txt`.
4. Para OCR: `pip install ocrmypdf` e instale Tesseract + Ghostscript.

## Fluxo de trabalho
- `git checkout -b feature/nome-claro`
- Rode um lint rápido: `python -m compileall .`
- Teste manual: um PDF texto + um PDF escaneado; verifique `_conversion_report.txt`.
- Commits pequenos e claros (português ou inglês, mas consistentes).

## Estilo
- Python: siga PEP8 quando possível; nomes explícitos.
- Strings e arquivos em UTF-8.
- Comentários só quando agregam contexto, evite redundância.

## Pull Requests
- Descreva objetivo, mudanças principais e como testar.
- Marque breaking changes ou requisitos adicionais (ex.: instalar Tesseract).

## Código de Conduta
Este projeto adota o `CODE_OF_CONDUCT.md`. Ao contribuir, você concorda em segui-lo.
