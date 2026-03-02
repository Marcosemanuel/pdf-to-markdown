# PDF → Markdown Converter

Conversor profissional de PDFs para Markdown com suporte a OCR (Tesseract + OCRmyPDF), interface desktop em Tk/ttkbootstrap e API com dashboard web para monitoramento. Pensado como vitrine para clientes: experiência refinada, documentação clara e pronto para empacotar em um único `.exe` (PyInstaller).

## Visão geral
- **Dois modos de uso**: aplicativo desktop (Tkinter/ttkbootstrap) e serviço HTTP (Flask) com dashboard em `web/dashboard.html`.
- **OCR automático**: detecta PDFs escaneados, roda OCRmyPDF/Tesseract e informa quando o OCR foi usado.
- **Lotes com pausa/retomada**: fila paralela com controle de pausa, retomada e parada segura.
- **Relatórios**: gera `_conversion_report.txt` com estatísticas finais.
- **Config centralizada**: `config.json` define caminhos padrão, limites e porta da API.

## Requisitos
- Python **3.10+** (testado em Windows 11).
- Dependências Python: `pip install -r requirements.txt`.
- Para OCR (opcional, mas recomendado para PDFs escaneados):
  - **Tesseract OCR** (inclua o idioma Português) · adicione ao `PATH`.
  - **Ghostscript** (necessário pelo OCRmyPDF).
  - **OCRmyPDF**: `pip install ocrmypdf` (ou via `pipx`).

## Como usar
### 1) Interface Desktop
```bash
python pdf_to_md_gui.py
```
- Selecione pasta ou arquivo único, escolha a saída, ajuste workers/OCR e clique **Iniciar**.

### 2) API + Dashboard Web
```bash
set FLASK_APP=app.server
python -m app.server
# abra http://127.0.0.1:8787
```
Endpoints principais:
- `POST /api/start` · inicia conversão
- `POST /api/pause` · pausa
- `POST /api/resume` · retoma
- `POST /api/stop` · encerra e gera relatório
- `GET /api/status` · progresso + últimas linhas do log

### 3) Empacotar em .exe (PyInstaller)
```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name "PDFtoMD" --icon=icon.ico pdf_to_md_gui.py
```
O executável ficará em `dist/PDFtoMD.exe`. OCR externo (Tesseract, Ghostscript, OCRmyPDF) não é empacotado; inclua instruções de instalação ao distribuir.

## Estrutura do projeto
```
app/                # Núcleo da API/worker
web/dashboard.html  # Dashboard para status
pdf_to_md_gui.py    # GUI desktop
config.json         # Caminhos padrão e opções
build_notes.md      # Guia PyInstaller detalhado
```

## Desenvolvimento
1. Crie ambiente: `python -m venv .venv && .venv\\Scripts\\activate`
2. Instale deps: `pip install -r requirements.txt`
3. (Opcional) Instale OCR: `pip install ocrmypdf` + Tesseract + Ghostscript
4. Rode lint rápido: `python -m compileall .`

### Teste manual sugerido
- Converter um PDF texto e um PDF escaneado.
- Usar modo pasta e modo arquivo único.
- Pausar/retomar durante um lote.
- Verificar `_conversion_report.txt` e logs em `app_dir`.

## Configuração (config.json)
Campos chave:
- `input_dir` / `output_dir` / `app_dir`
- `conversion.max_workers`, `overwrite`, `min_chars_per_page`, `sample_pages`, `ocr_timeout`
- `server.host`, `server.port`
- `logging.max_log_size_mb`, `logging.tail_lines`

## Roadmap curto
- Exportar relatórios também em CSV/JSON.
- Escolha de tema claro/escuro na GUI.
- Pipeline CI para build automático do .exe e publicação de release.

## Licença
MIT License — veja `LICENSE`.

## Créditos
Criado por Marcos. Ícones e assets incluídos apenas para uso demonstrativo.
