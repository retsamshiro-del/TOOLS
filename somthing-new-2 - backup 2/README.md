Vulnerability Report Splitter — Windows GUI and CLI

This project reads a CSV vulnerability report (must contain `Host` and `Port` columns), then splits and writes one Excel file per host/port under a base output folder.

Files
- `main.py` — core processing logic (`process_file`) and CLI + Tkinter GUI (`--gui`).
- `gui_app.py` — PyQt5-based Windows-style GUI (recommended for a nicer UI).
- `requirements.txt` — Python dependencies.

Quick start (Python required)
1. Create and activate a Python environment (recommended).
2. Install dependencies:

```powershell
pip install -r requirements.txt
```

Run PyQt GUI (recommended):

```powershell
& C:\Path\To\python.exe gui_app.py
```

Or run CLI:

```powershell
& C:\Path\To\python.exe main.py <input.csv> sorted_report.xlsx
```

rebuilder: 
python -m PyInstaller --onefile --windowed --name="VulnSplit" gui_app.py

Notes about output
- The CLI `sorted_report.xlsx` name is used to create an output folder named `sorted_report` (strip extension). Inside that folder there will be one folder per `Host`, and inside each host folder one Excel file per `Port` (named using the original port text).

Build a Windows executable (optional)
- Install PyInstaller (already in `requirements.txt`).
- From the project folder run:

```powershell
pyinstaller --onefile --windowed gui_app.py
```

- The produced EXE will be in the `dist` folder.

If you want, I can:
- Create the PyInstaller spec file for a robust build (include `openpyxl` data files if needed).
- Add version pins to `requirements.txt`.
- Add an installer (MSI) using a packaging tool.

Tell me which of these you'd like next, or I can run a verification if you place `sample_data.csv` in the folder.