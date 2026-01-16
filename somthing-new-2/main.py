import os
import csv
import re
from collections import defaultdict
from openpyxl import load_workbook, Workbook


def extract_hostname_identifier(plugin_output):
    """
    Extract FULL hostname from plugin output.
    Capture the token before the first '=' on lines that mention 'computer name'.
    """
    if not plugin_output or not isinstance(plugin_output, str):
        return None

    for line in plugin_output.splitlines():
        if 'computer name' in line.lower():
            parts = line.split('=', 1)
            if len(parts) < 2:
                continue
            candidate = parts[0].strip()
            if not candidate:
                continue
            candidate = candidate.strip(' "\'')
            return candidate.upper()
    return None


def read_file_to_rows(file_path):
    """
    Read CSV or XLSX file and return (headers_list, rows_list_of_dicts).
    """
    file_ext = os.path.splitext(file_path)[1].lower()

    if file_ext == '.csv':
        with open(file_path, 'r', encoding='utf-8-sig', errors='replace') as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []
            rows = [dict(row) for row in reader]
        return fieldnames, rows

    elif file_ext == '.xlsx':
        wb = load_workbook(file_path, read_only=True, data_only=True)
        ws = wb.active

        header_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None)
        if not header_row:
            wb.close()
            return [], []

        headers = [str(cell).strip() if cell is not None else '' for cell in header_row]

        rows = []
        for row_vals in ws.iter_rows(min_row=2, values_only=True):
            row_dict = {}
            for idx, value in enumerate(row_vals):
                if idx < len(headers):
                    row_dict[headers[idx]] = '' if value is None else str(value)
            rows.append(row_dict)

        wb.close()
        return headers, rows

    else:
        raise ValueError(f"Unsupported file format: {file_ext} (please provide .csv or .xlsx)")


def build_ip_to_identifier_map(file_path):
    """
    Build a mapping of IP addresses to their hostname identifiers.
    Supports both CSV and XLSX files.
    """
    ip_to_identifier = {}

    try:
        fieldnames, rows = read_file_to_rows(file_path)
    except Exception:
        return ip_to_identifier

    for row in rows:
        ip = row.get('Host', '').strip() or row.get('IP', '').strip() or row.get('IP Address', '').strip()
        plugin_output = row.get('Plugin Output', '') or row.get('PluginOutput', '') or row.get('Output', '')

        if not ip:
            continue

        identifier = extract_hostname_identifier(plugin_output)
        if identifier and ip not in ip_to_identifier:
            ip_to_identifier[ip] = identifier

    return ip_to_identifier


def _choose_identifier_for_row(row, ip_to_identifier_map):
    """
    Return the identifier for a row: prefer extracted identifier; if missing use host/IP.
    """
    ip = row.get('Host', '').strip() or row.get('IP', '').strip() or row.get('IP Address', '').strip()
    identifier = ip_to_identifier_map.get(ip) if ip else None
    if identifier:
        return identifier
    # fallback to host/ip as identifier (uppercase for consistency)
    return ip.upper() if ip else 'None'


def _safe_filename_from_risk(risk_level):
    """
    Minimal filename cleaning: replace path separators only.
    """
    s = str(risk_level)
    s = s.replace(os.path.sep, '_')
    s = s.replace('/', '_')
    return s


def _write_rows_to_excel(file_path, fieldnames, rows):
    """
    Write rows (list of dicts) to an .xlsx file using openpyxl.
    """
    wb = Workbook()
    ws = wb.active
    ws.append(fieldnames)
    for row in rows:
        # ensure the order matches fieldnames; write '' if key missing
        ws.append([row.get(fn, '') for fn in fieldnames])
    wb.save(file_path)
    wb.close()


def process_file(file_path, output_base_dir, location='', progress_callback=None):
    """
    Process a single file. All rows where identifier was missing and fallback used IP (or literal 'None')
    are collected into a single Excel file named 'None.xlsx'. Other rows are grouped by Risk into CSVs.
    """
    try:
        ip_to_identifier = build_ip_to_identifier_map(file_path)

        fieldnames, rows = read_file_to_rows(file_path)
        if not fieldnames:
            return False, "File has no headers."

        # Ensure output columns
        if 'Hostname Identifier' not in fieldnames:
            fieldnames = list(fieldnames) + ['Hostname Identifier']
        if 'Location' not in fieldnames:
            fieldnames = list(fieldnames) + ['Location']

        if not rows:
            return False, "File is empty."

        # Prepare containers
        none_identifier_rows = []
        grouped = defaultdict(list)

        for row in rows:
            # choose identifier (extracted or fallback)
            chosen_id = _choose_identifier_for_row(row, ip_to_identifier)
            row['Hostname Identifier'] = chosen_id
            row['Location'] = location

            # Determine if this row had no extracted identifier (i.e., fallback to IP) or literal 'None'
            ip_val = row.get('Host', '').strip() or row.get('IP', '').strip() or row.get('IP Address', '').strip()
            # If ip_val present and ip not in map => no extracted identifier existed for this ip
            no_extracted_for_ip = bool(ip_val) and (ip_val not in ip_to_identifier)
            # Identify none-case:
            is_none_identifier = (str(chosen_id) == 'None') or (no_extracted_for_ip and str(chosen_id).upper() == ip_val.upper())

            if is_none_identifier:
                none_identifier_rows.append(row)
            else:
                risk = row.get('Risk', 'Unknown').strip()
                grouped[risk].append(row)

        # Create output directory
        os.makedirs(output_base_dir, exist_ok=True)

        # Write grouped CSV files (exclude none-identifier rows)
        total_groups = len(grouped)
        for idx, (risk_level, risk_rows) in enumerate(sorted(grouped.items(), key=lambda x: str(x[0]))):
            safe_name = _safe_filename_from_risk(risk_level) or 'unknown'
            out_file = os.path.join(output_base_dir, f'{safe_name}.csv')
            with open(out_file, 'w', newline='', encoding='utf-8') as out:
                writer = csv.DictWriter(out, fieldnames=fieldnames, extrasaction='ignore')
                writer.writeheader()
                writer.writerows(risk_rows)
            if progress_callback:
                progress_callback(idx + 1, total_groups)

        # Write none-identifier rows to single Excel file 'None.xlsx' (if any)
        none_count = len(none_identifier_rows)
        if none_count > 0:
            none_file = os.path.join(output_base_dir, 'None.xlsx')
            _write_rows_to_excel(none_file, fieldnames, none_identifier_rows)

        msg = (
            f"Successfully processed {len(rows)} rows into {total_groups} risk CSV files.\n"
            f"Rows with no extracted identifier/fallback-to-IP written to: {os.path.join(output_base_dir, 'None.xlsx') if none_count>0 else 'None'}\n"
            f"Output directory: {output_base_dir}\n"
            f"Mapped {len(ip_to_identifier)} unique IP addresses to hostname identifiers."
        )

        return True, msg

    except Exception as e:
        return False, f"Error processing file: {str(e)}"


def process_multiple_files(file_paths, output_base_dir, location='', progress_callback=None):
    """
    Process multiple files. Behaves like process_file but across all files combined.
    Rows with no extracted identifier / fallback-to-IP are collected into 'None.xlsx'.
    """
    try:
        all_rows = []
        all_fieldnames = None
        combined_ip_to_identifier = {}

        total_files = len(file_paths)

        for file_idx, file_path in enumerate(file_paths):
            ip_to_identifier = build_ip_to_identifier_map(file_path)
            # combine (first-wins)
            for k, v in ip_to_identifier.items():
                if k not in combined_ip_to_identifier:
                    combined_ip_to_identifier[k] = v

            fieldnames, rows = read_file_to_rows(file_path)
            if not fieldnames:
                continue

            if all_fieldnames is None:
                all_fieldnames = list(fieldnames)
                if 'Hostname Identifier' not in all_fieldnames:
                    all_fieldnames.append('Hostname Identifier')
                if 'Location' not in all_fieldnames:
                    all_fieldnames.append('Location')

            all_rows.extend(rows)

            if progress_callback:
                progress_callback(file_idx + 1, total_files)

        if not all_rows:
            return False, "No data found in any files."

        none_identifier_rows = []
        grouped = defaultdict(list)

        for row in all_rows:
            chosen_id = _choose_identifier_for_row(row, combined_ip_to_identifier)
            row['Hostname Identifier'] = chosen_id
            row['Location'] = location

            ip_val = row.get('Host', '').strip() or row.get('IP', '').strip() or row.get('IP Address', '').strip()
            no_extracted_for_ip = bool(ip_val) and (ip_val not in combined_ip_to_identifier)
            is_none_identifier = (str(chosen_id) == 'None') or (no_extracted_for_ip and str(chosen_id).upper() == ip_val.upper())

            if is_none_identifier:
                none_identifier_rows.append(row)
            else:
                risk = row.get('Risk', 'Unknown').strip()
                grouped[risk].append(row)

        os.makedirs(output_base_dir, exist_ok=True)

        total_groups = len(grouped)
        for idx, (risk_level, risk_rows) in enumerate(sorted(grouped.items(), key=lambda x: str(x[0]))):
            safe_name = _safe_filename_from_risk(risk_level) or 'unknown'
            out_file = os.path.join(output_base_dir, f'{safe_name}.csv')
            with open(out_file, 'w', newline='', encoding='utf-8') as out:
                writer = csv.DictWriter(out, fieldnames=all_fieldnames, extrasaction='ignore')
                writer.writeheader()
                writer.writerows(risk_rows)
            if progress_callback:
                progress_callback(idx + 1, total_groups)

        none_count = len(none_identifier_rows)
        if none_count > 0:
            none_file = os.path.join(output_base_dir, 'None.xlsx')
            _write_rows_to_excel(none_file, all_fieldnames, none_identifier_rows)

        msg = (
            f"Successfully processed {len(file_paths)} files with {len(all_rows)} total rows into {total_groups} risk CSV files.\n"
            f"Rows with no extracted identifier/fallback-to-IP written to: {os.path.join(output_base_dir, 'None.xlsx') if none_count>0 else 'None'}\n"
            f"Output directory: {output_base_dir}\n"
            f"Mapped {len(combined_ip_to_identifier)} unique IP addresses to hostname identifiers."
        )

        return True, msg

    except Exception as e:
        return False, f"Error processing files: {str(e)}"


# For quick local test
if __name__ == '__main__':
    test_csv = 'sample_vulnerabilities.csv'
    test_output = 'output_reports'
    test_location = 'Davao'

    if os.path.exists(test_csv):
        success, message = process_file(test_csv, test_output, test_location)
        print(message)
    else:
        print(f"Test file '{test_csv}' not found. Please run via gui_app.py instead.")
