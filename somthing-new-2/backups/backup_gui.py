import sys
import os
import threading
from PyQt5 import QtWidgets, QtCore
from PyQt5.QtWidgets import QApplication, QWidget, QLabel, QLineEdit, QPushButton, QFileDialog, QMessageBox

# Import the processing function from main.py
try:
    from main import process_file
except Exception as e:
    process_file = None


class MainWindow(QWidget):
    # Signals for thread-safe interaction
    progress_signal = QtCore.pyqtSignal(int, int)
    done_signal = QtCore.pyqtSignal(bool, str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle('Vulnerability Report Splitter')
        self.resize(700, 200)
        self.init_ui()
        # connect signals
        self.progress_signal.connect(self._on_progress)
        self.done_signal.connect(self.on_done)

    def init_ui(self):
        layout = QtWidgets.QGridLayout(self)

        layout.addWidget(QLabel('Input CSV:'), 0, 0)
        self.input_edit = QLineEdit()
        layout.addWidget(self.input_edit, 0, 1)
        btn_in = QPushButton('Browse')
        btn_in.clicked.connect(self.browse_input)
        layout.addWidget(btn_in, 0, 2)

        layout.addWidget(QLabel('Output folder:'), 1, 0)
        self.out_edit = QLineEdit()
        layout.addWidget(self.out_edit, 1, 1)
        btn_out = QPushButton('Browse')
        btn_out.clicked.connect(self.browse_outdir)
        layout.addWidget(btn_out, 1, 2)

        layout.addWidget(QLabel('Output base name:'), 2, 0)
        self.base_edit = QLineEdit('sorted_report')
        layout.addWidget(self.base_edit, 2, 1)

        self.run_btn = QPushButton('Run')
        self.run_btn.clicked.connect(self.run_process)
        layout.addWidget(self.run_btn, 3, 1)

        # Progress bar and status
        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        layout.addWidget(self.progress, 4, 0, 1, 3)

        self.status_label = QLabel('Ready')
        layout.addWidget(self.status_label, 5, 0, 1, 3)

    def browse_input(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Choose CSV', '', 'CSV Files (*.csv);;All Files (*)')
        if path:
            self.input_edit.setText(path)

    def browse_outdir(self):
        d = QFileDialog.getExistingDirectory(self, 'Choose output folder', '')
        if d:
            self.out_edit.setText(d)

    def run_process(self):
        if process_file is None:
            QMessageBox.critical(self, 'Error', 'The processing function could not be imported from main.py.')
            return

        inp = self.input_edit.text().strip()
        outd = self.out_edit.text().strip()
        base = self.base_edit.text().strip() or 'sorted_report'

        if not inp or not os.path.exists(inp):
            QMessageBox.warning(self, 'Input missing', 'Please choose a valid input CSV file.')
            return
        if not outd or not os.path.isdir(outd):
            QMessageBox.warning(self, 'Output folder missing', 'Please choose a valid output folder.')
            return

        output_base_dir = os.path.join(outd, base)

        self.run_btn.setEnabled(False)
        self.status_label.setText('Processing...')
        self.progress.setValue(0)

        def progress_cb(processed, total):
            # Emit a Qt signal; emitting from a Python thread is safe and will be
            # delivered to the GUI thread where the slot runs.
            try:
                self.progress_signal.emit(processed, total)
            except Exception:
                pass

        def worker():
            success, msg = process_file(inp, output_base_dir, progress_callback=progress_cb)
            # Emit done signal so on_done runs in GUI thread
            try:
                self.done_signal.emit(success, msg)
            except Exception:
                # fallback: call on_done via singleShot on main thread
                try:
                    QtCore.QTimer.singleShot(10, lambda: self.on_done(success, msg))
                except Exception:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def _on_progress(self, processed, total):
        try:
            pct = int(processed / total * 100) if total else 100
        except Exception:
            pct = 0
        self.progress.setValue(pct)
        self.status_label.setText(f'Processing ({processed}/{total})')

    def on_done(self, success, msg):
        self.run_btn.setEnabled(True)
        self.status_label.setText(msg)
        if success:
            QMessageBox.information(self, 'Done', msg)
        else:
            QMessageBox.critical(self, 'Error', msg)


def main():
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
