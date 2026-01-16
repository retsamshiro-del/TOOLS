import sys
import os
import threading
from PyQt5 import QtWidgets, QtCore
from PyQt5.QtWidgets import QApplication, QWidget, QLabel, QLineEdit, QPushButton, QFileDialog, QMessageBox, QListWidget

# Import the processing functions from main.py
try:
    from main import process_file, process_multiple_files, consolidate_csv_files
except Exception as e:
    process_file = None
    process_multiple_files = None
    consolidate_csv_files = None


class MainWindow(QWidget):
    # Signals for thread-safe interaction
    progress_signal = QtCore.pyqtSignal(int, int)
    done_signal = QtCore.pyqtSignal(bool, str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle('Vulnerability Report Splitter')
        self.resize(700, 500)
        self.selected_files = []
        self.consolidate_mode = False
        self.init_ui()
        # connect signals
        self.progress_signal.connect(self._on_progress)
        self.done_signal.connect(self.on_done)

    def init_ui(self):
        layout = QtWidgets.QGridLayout(self)

        # Mode selection
        mode_group = QtWidgets.QGroupBox("Mode")
        mode_layout = QtWidgets.QHBoxLayout()
        self.mode_process = QtWidgets.QRadioButton("Process & Split")
        self.mode_process.setChecked(True)
        self.mode_consolidate = QtWidgets.QRadioButton("Consolidate")
        mode_layout.addWidget(self.mode_process)
        mode_layout.addWidget(self.mode_consolidate)
        mode_group.setLayout(mode_layout)
        layout.addWidget(mode_group, 0, 0, 1, 3)

        # Input files section
        layout.addWidget(QLabel('Input Files (CSV/XLSX):'), 1, 0)
        self.file_list = QListWidget()
        self.file_list.setMaximumHeight(150)
        layout.addWidget(self.file_list, 1, 1, 3, 1)
        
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
        layout.addLayout(btn_layout, 1, 2, 3, 1)

        # Output folder
        layout.addWidget(QLabel('Output folder:'), 4, 0)
        self.out_edit = QLineEdit()
        layout.addWidget(self.out_edit, 4, 1)
        btn_out = QPushButton('Browse')
        btn_out.clicked.connect(self.browse_outdir)
        layout.addWidget(btn_out, 4, 2)

        # Output base name (for Process mode)
        self.base_label = QLabel('Output base name:')
        layout.addWidget(self.base_label, 5, 0)
        self.base_edit = QLineEdit('sorted_report')
        layout.addWidget(self.base_edit, 5, 1)

        # Output file name (for Consolidate mode)
        self.output_file_label = QLabel('Output file name:')
        self.output_file_label.hide()
        layout.addWidget(self.output_file_label, 5, 0)
        self.output_file_edit = QLineEdit('consolidated_report.csv')
        self.output_file_edit.hide()
        layout.addWidget(self.output_file_edit, 5, 1)

        # Location input (for Process mode only)
        self.location_label = QLabel('Location:')
        layout.addWidget(self.location_label, 6, 0)
        self.location_edit = QLineEdit('Davao')
        self.location_edit.setPlaceholderText('Enter location (e.g., Davao, Cebu, Manila)')
        layout.addWidget(self.location_edit, 6, 1)

        # Run button
        self.run_btn = QPushButton('Run')
        self.run_btn.clicked.connect(self.run_process)
        layout.addWidget(self.run_btn, 7, 1)

        # Progress bar and status
        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        layout.addWidget(self.progress, 8, 0, 1, 3)

        self.status_label = QLabel('Ready - Select CSV or XLSX files to process')
        layout.addWidget(self.status_label, 9, 0, 1, 3)
        
        # Connect mode change signal AFTER all UI elements are created
        self.mode_process.toggled.connect(self.on_mode_changed)

    def on_mode_changed(self):
        """Handle mode change between Process and Consolidate"""
        is_process_mode = self.mode_process.isChecked()
        
        # Show/hide fields based on mode
        self.base_label.setVisible(is_process_mode)
        self.base_edit.setVisible(is_process_mode)
        self.location_label.setVisible(is_process_mode)
        self.location_edit.setVisible(is_process_mode)
        
        self.output_file_label.setVisible(not is_process_mode)
        self.output_file_edit.setVisible(not is_process_mode)
        
        # Update status message
        if is_process_mode:
            self.status_label.setText('Ready - Select files to process and split by risk level')
        else:
            self.status_label.setText('Ready - Select CSV files to consolidate into one file')

    def add_single_file(self):
        is_consolidate = self.mode_consolidate.isChecked()
        file_filter = 'CSV Files (*.csv);;All Files (*)' if is_consolidate else 'Supported Files (*.csv *.xlsx *.xls);;CSV Files (*.csv);;Excel Files (*.xlsx *.xls);;All Files (*)'
        
        path, _ = QFileDialog.getOpenFileName(self, 'Choose File', '', file_filter)
        if path and path not in self.selected_files:
            self.selected_files.append(path)
            self.file_list.addItem(os.path.basename(path))
            self.status_label.setText(f'{len(self.selected_files)} file(s) selected')

    def add_multiple_files(self):
        is_consolidate = self.mode_consolidate.isChecked()
        file_filter = 'CSV Files (*.csv);;All Files (*)' if is_consolidate else 'Supported Files (*.csv *.xlsx *.xls);;CSV Files (*.csv);;Excel Files (*.xlsx *.xls);;All Files (*)'
        
        paths, _ = QFileDialog.getOpenFileNames(self, 'Choose Files', '', file_filter)
        for path in paths:
            if path and path not in self.selected_files:
                self.selected_files.append(path)
                self.file_list.addItem(os.path.basename(path))
        self.status_label.setText(f'{len(self.selected_files)} file(s) selected')

    def clear_files(self):
        self.selected_files.clear()
        self.file_list.clear()
        self.status_label.setText('Ready - Select CSV or XLSX files to process')

    def browse_outdir(self):
        d = QFileDialog.getExistingDirectory(self, 'Choose output folder', '')
        if d:
            self.out_edit.setText(d)

    def run_process(self):
        if self.mode_consolidate.isChecked():
            self.run_consolidate()
        else:
            self.run_split_process()
    
    def run_consolidate(self):
        """Run consolidation mode"""
        if consolidate_csv_files is None:
            QMessageBox.critical(self, 'Error', 'The consolidate function could not be imported from main.py.')
            return

        if not self.selected_files:
            QMessageBox.warning(self, 'No files selected', 'Please add at least one CSV file.')
            return

        outd = self.out_edit.text().strip()
        output_filename = self.output_file_edit.text().strip() or 'consolidated_report.csv'

        if not outd or not os.path.isdir(outd):
            QMessageBox.warning(self, 'Output folder missing', 'Please choose a valid output folder.')
            return

        output_file = os.path.join(outd, output_filename)

        self.run_btn.setEnabled(False)
        self.status_label.setText('Consolidating...')
        self.progress.setValue(0)

        def progress_cb(processed, total):
            try:
                self.progress_signal.emit(processed, total)
            except Exception:
                pass

        def worker():
            success, msg = consolidate_csv_files(self.selected_files, output_file, progress_callback=progress_cb)
            try:
                self.done_signal.emit(success, msg)
            except Exception:
                try:
                    QtCore.QTimer.singleShot(10, lambda: self.on_done(success, msg))
                except Exception:
                    pass

        threading.Thread(target=worker, daemon=True).start()
    
    def run_split_process(self):
        """Run process and split mode"""
        if process_file is None or process_multiple_files is None:
            QMessageBox.critical(self, 'Error', 'The processing functions could not be imported from main.py.')
            return

        if not self.selected_files:
            QMessageBox.warning(self, 'No files selected', 'Please add at least one CSV or XLSX file.')
            return

        outd = self.out_edit.text().strip()
        base = self.base_edit.text().strip() or 'sorted_report'
        location = self.location_edit.text().strip() or 'Unknown'

        if not outd or not os.path.isdir(outd):
            QMessageBox.warning(self, 'Output folder missing', 'Please choose a valid output folder.')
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