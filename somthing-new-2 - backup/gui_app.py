import sys
import os
import threading
from PyQt5 import QtWidgets, QtCore
from PyQt5.QtWidgets import QApplication, QWidget, QLabel, QLineEdit, QPushButton, QFileDialog, QMessageBox, QListWidget

# Import the processing functions from main.py
try:
    from main import process_file, process_multiple_files
except Exception as e:
    process_file = None
    process_multiple_files = None


class MainWindow(QWidget):
    # Signals for thread-safe interaction
    progress_signal = QtCore.pyqtSignal(int, int)
    done_signal = QtCore.pyqtSignal(bool, str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle('Vulnerability Report Splitter Developer: Regie 🥵')
        self.resize(700, 450)
        self.selected_files = []
        self.init_ui()
        # connect signals
        self.progress_signal.connect(self._on_progress)
        self.done_signal.connect(self.on_done)

    def init_ui(self):
        layout = QtWidgets.QGridLayout(self)

        # Input files section
        layout.addWidget(QLabel('Input CSV Files:'), 0, 0)
        self.file_list = QListWidget()
        self.file_list.setMaximumHeight(150)
        layout.addWidget(self.file_list, 0, 1, 3, 1)
        
        # Buttons for file selection
        btn_layout = QtWidgets.QVBoxLayout()
        btn_add_single = QPushButton('Add Single File')
        btn_add_single.clicked.connect(self.add_single_file)
        btn_layout.addWidget(btn_add_single)
        
        btn_add_multiple = QPushButton('Add Multiple Files')
        btn_add_multiple.clicked.connect(self.add_multiple_files)
        btn_layout.addWidget(btn_add_multiple)
        
        btn_clear = QPushButton('Clear All')
        btn_clear.clicked.connect(self.clear_files)
        btn_layout.addWidget(btn_clear)
        
        btn_layout.addStretch()
        layout.addLayout(btn_layout, 0, 2, 3, 1)

        # Output folder
        layout.addWidget(QLabel('Output folder:'), 3, 0)
        self.out_edit = QLineEdit()
        layout.addWidget(self.out_edit, 3, 1)
        btn_out = QPushButton('Browse')
        btn_out.clicked.connect(self.browse_outdir)
        layout.addWidget(btn_out, 3, 2)

        # Output base name
        layout.addWidget(QLabel('Output base name:'), 4, 0)
        self.base_edit = QLineEdit('sorted_report')
        layout.addWidget(self.base_edit, 4, 1)

        # Location input (now a text field instead of dropdown)
        layout.addWidget(QLabel('Location:'), 5, 0)
        self.location_edit = QLineEdit()
        self.location_edit.setPlaceholderText('Enter location (e.g., Davao, Cebu, Custom Site)')
        layout.addWidget(self.location_edit, 5, 1)

        # Run button
        self.run_btn = QPushButton('Run')
        self.run_btn.clicked.connect(self.run_process)
        layout.addWidget(self.run_btn, 6, 1)

        # Progress bar and status
        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        layout.addWidget(self.progress, 7, 0, 1, 3)

        self.status_label = QLabel('Ready - Select CSV files to process')
        layout.addWidget(self.status_label, 8, 0, 1, 3)

    def add_single_file(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Choose CSV', '', 'CSV Files (*.csv);;All Files (*)')
        if path and path not in self.selected_files:
            self.selected_files.append(path)
            self.file_list.addItem(os.path.basename(path))
            self.status_label.setText(f'{len(self.selected_files)} file(s) selected')

    def add_multiple_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, 'Choose CSV Files', '', 'CSV Files (*.csv);;All Files (*)')
        for path in paths:
            if path and path not in self.selected_files:
                self.selected_files.append(path)
                self.file_list.addItem(os.path.basename(path))
        self.status_label.setText(f'{len(self.selected_files)} file(s) selected')

    def clear_files(self):
        self.selected_files.clear()
        self.file_list.clear()
        self.status_label.setText('Ready - Select CSV files to process')

    def browse_outdir(self):
        d = QFileDialog.getExistingDirectory(self, 'Choose output folder', '')
        if d:
            self.out_edit.setText(d)

    def run_process(self):
        if process_file is None or process_multiple_files is None:
            QMessageBox.critical(self, 'Error', 'The processing functions could not be imported from main.py.')
            return

        if not self.selected_files:
            QMessageBox.warning(self, 'No files selected', 'Please add at least one CSV file.')
            return

        outd = self.out_edit.text().strip()
        base = self.base_edit.text().strip() or 'sorted_report'
        location = self.location_edit.text().strip()

        if not outd or not os.path.isdir(outd):
            QMessageBox.warning(self, 'Output folder missing', 'Please choose a valid output folder.')
            return

        # Location can be empty - it's optional
        if not location:
            reply = QMessageBox.question(
                self, 
                'Location Empty', 
                'Location field is empty. Do you want to continue without specifying a location?',
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if reply == QMessageBox.No:
                return

        output_base_dir = os.path.join(outd, base)

        self.run_btn.setEnabled(False)
        self.status_label.setText('Processing...')
        self.progress.setValue(0)

        def progress_cb(processed, total):
            try:
                self.progress_signal.emit(processed, total)
            except Exception:
                pass

        def worker():
            if len(self.selected_files) == 1:
                # Process single file
                success, msg = process_file(self.selected_files[0], output_base_dir, location, progress_callback=progress_cb)
            else:
                # Process multiple files
                success, msg = process_multiple_files(self.selected_files, output_base_dir, location, progress_callback=progress_cb)
            
            try:
                self.done_signal.emit(success, msg)
            except Exception:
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