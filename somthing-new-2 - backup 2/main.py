import os
import csv
import re
from collections import defaultdict
import openpyxl
from openpyxl import load_workbook


def extract_hostname_identifier(plugin_output):
    """
    Extract FULL hostname from plugin output.
    Only extracts when the line contains "= Computer name".
    Format: PRO11-ORIGM = Computer name -> returns PRO11-ORIGM
    Format: LAP11-DESKTOP = Computer name -> returns LAP11-DESKTOP
    """
    if not plugin_output or not isinstance(plugin_output, str):
        return None
    
    # Look for lines that contain "Computer name" (case insensitive)
    for line in plugin_output.split('\n'):
        # Check if line contains "Computer name"
        if 'computer name' in line.lower():
            # Extract the full hostname before the "=" sign
            # More flexible pattern to handle various formats
            hostname_pattern = r'^\s*([A-Z0-9\-]+)\s*=\s*Computer\s+name'
            match = re.search(hostname_pattern, line, re.IGNORECASE)
            
            if match:
                # Return the full hostname in uppercase
                return match.group(1).strip().upper()
    
    return None


def read_file_to_rows(file_path):
    """
    Read CSV or XLSX file and return rows as list of dictionaries.
    """
    file_ext = os.path.splitext(file_path)[1].lower()
    
    if file_ext == '.csv':
        # Read CSV
        with open(file_path, 'r', encoding='utf-8-sig', errors='replace') as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames
            rows = list(reader)
        return fieldnames, rows
    
    elif file_ext in ['.xlsx', '.xls']:
        # Read Excel
        wb = load_workbook(file_path, read_only=True, data_only=True)
        ws = wb.active
        
        # Get headers from first row
        headers = []
        for cell in ws[1]:
            headers.append(str(cell.value) if cell.value else '')
        
        # Get data rows
        rows = []
        for row in ws.iter_rows(min_row=2, values_only=True):
            row_dict = {}
            for idx, value in enumerate(row):
                if idx < len(headers):
                    # Keep original value, don't convert everything to string
                    if value is None:
                        row_dict[headers[idx]] = ''
                    else:
                        row_dict[headers[idx]] = str(value)
            rows.append(row_dict)
        
        wb.close()
        return headers, rows
    
    else:
        raise ValueError(f"Unsupported file format: {file_ext}")


def build_ip_to_identifier_map(file_path):
    """
    Build a mapping of IP addresses to their hostname identifiers.
    Supports both CSV and XLSX files.
    """
    ip_to_identifier = {}
    
    try:
        fieldnames, rows = read_file_to_rows(file_path)
    except Exception as e:
        return ip_to_identifier
    
    for row in rows:
        ip = row.get('Host', '').strip()
        plugin_output = row.get('Plugin Output', '')
        
        if not ip:
            continue
        
        # Extract identifier from plugin output
        identifier = extract_hostname_identifier(plugin_output)
        
        # Map IP to identifier (first found wins)
        if identifier and ip not in ip_to_identifier:
            ip_to_identifier[ip] = identifier
    
    return ip_to_identifier


def process_file(file_path, output_base_dir, location='', progress_callback=None):
    """
    Process CSV or XLSX file with hostname identifier mapping and location.
    """
    try:
        # First pass: build IP to identifier mapping
        ip_to_identifier = build_ip_to_identifier_map(file_path)
        
        # Read the file
        fieldnames, rows = read_file_to_rows(file_path)
        
        if not fieldnames:
            return False, "File has no headers."
        
        # Add new columns for hostname identifier and location
        if 'Hostname Identifier' not in fieldnames:
            fieldnames = list(fieldnames) + ['Hostname Identifier']
        if 'Location' not in fieldnames:
            fieldnames = list(fieldnames) + ['Location']
        
        if not rows:
            return False, "File is empty."
        
        # Add hostname identifier and location to each row
        for row in rows:
            ip = row.get('Host', '').strip()
            identifier = ip_to_identifier.get(ip, '')
            
            # If no identifier found, use the IP/Host as identifier
            if not identifier and ip:
                identifier = ip
            
            row['Hostname Identifier'] = identifier
            row['Location'] = location
        
        total_before = len(rows)
        
        # Remove duplicates based on Name ONLY
        seen = set()
        deduplicated_rows = []
        
        for row in rows:
            name = row.get('Name', '').strip()
            
            # Create unique key based on Name only
            if name and name not in seen:
                seen.add(name)
                deduplicated_rows.append(row)
            elif not name:
                # Keep rows with empty names
                deduplicated_rows.append(row)
        
        rows = deduplicated_rows
        duplicates_removed = total_before - len(rows)
        
        # Group by Risk level
        grouped = defaultdict(list)
        for row in rows:
            risk = row.get('Risk', 'Unknown').strip()
            grouped[risk].append(row)
        
        # Create output directory
        os.makedirs(output_base_dir, exist_ok=True)
        
        # Write grouped files
        total_groups = len(grouped)
        for idx, (risk_level, risk_rows) in enumerate(sorted(grouped.items())):
            safe_name = re.sub(r'[^\w\-]', '_', risk_level)
            out_file = os.path.join(output_base_dir, f'{safe_name}.csv')
            
            with open(out_file, 'w', newline='', encoding='utf-8') as out:
                writer = csv.DictWriter(out, fieldnames=fieldnames, extrasaction='ignore')
                writer.writeheader()
                writer.writerows(risk_rows)
            
            if progress_callback:
                progress_callback(idx + 1, total_groups)
        
        msg = f"Successfully processed {len(rows)} rows into {total_groups} files.\n"
        msg += f"Removed {duplicates_removed} duplicate entries.\n"
        msg += f"Output directory: {output_base_dir}\n"
        msg += f"Mapped {len(ip_to_identifier)} unique IP addresses to hostname identifiers."
        
        return True, msg
    
    except Exception as e:
        return False, f"Error processing file: {str(e)}"


def process_multiple_files(file_paths, output_base_dir, location='', progress_callback=None):
    """
    Process multiple CSV/XLSX files and combine them into grouped reports with location.
    """
    try:
        all_rows = []
        all_fieldnames = None
        combined_ip_to_identifier = {}
        
        total_files = len(file_paths)
        
        # Process each file
        for file_idx, file_path in enumerate(file_paths):
            # Build IP to identifier mapping for this file
            ip_to_identifier = build_ip_to_identifier_map(file_path)
            combined_ip_to_identifier.update(ip_to_identifier)
            
            # Read the file
            fieldnames, rows = read_file_to_rows(file_path)
            
            if not fieldnames:
                continue
            
            # Use first file's fieldnames as template
            if all_fieldnames is None:
                all_fieldnames = list(fieldnames)
                if 'Hostname Identifier' not in all_fieldnames:
                    all_fieldnames.append('Hostname Identifier')
                if 'Location' not in all_fieldnames:
                    all_fieldnames.append('Location')
            
            all_rows.extend(rows)
            
            if progress_callback:
                progress_callback(file_idx + 1, total_files * 2)  # First half of progress
        
        if not all_rows:
            return False, "No data found in any files."
        
        # Add hostname identifier and location to each row
        for row in all_rows:
            ip = row.get('Host', '').strip()
            identifier = combined_ip_to_identifier.get(ip, '')
            
            # If no identifier found, use the IP/Host as identifier
            if not identifier and ip:
                identifier = ip
            
            row['Hostname Identifier'] = identifier
            row['Location'] = location
        
        total_before = len(all_rows)
        
        # Remove duplicates based on Name ONLY
        seen = set()
        deduplicated_rows = []
        
        for row in all_rows:
            name = row.get('Name', '').strip()
            
            # Create unique key based on Name only
            if name and name not in seen:
                seen.add(name)
                deduplicated_rows.append(row)
            elif not name:
                # Keep rows with empty names
                deduplicated_rows.append(row)
        
        all_rows = deduplicated_rows
        duplicates_removed = total_before - len(all_rows)
        
        # Group by Risk level
        grouped = defaultdict(list)
        for row in all_rows:
            risk = row.get('Risk', 'Unknown').strip()
            grouped[risk].append(row)
        
        # Create output directory
        os.makedirs(output_base_dir, exist_ok=True)
        
        # Write grouped files
        total_groups = len(grouped)
        for idx, (risk_level, risk_rows) in enumerate(sorted(grouped.items())):
            safe_name = re.sub(r'[^\w\-]', '_', risk_level)
            out_file = os.path.join(output_base_dir, f'{safe_name}.csv')
            
            with open(out_file, 'w', newline='', encoding='utf-8') as out:
                writer = csv.DictWriter(out, fieldnames=all_fieldnames, extrasaction='ignore')
                writer.writeheader()
                writer.writerows(risk_rows)
            
            if progress_callback:
                progress_callback(total_files + idx + 1, total_files + total_groups)
        
        msg = f"Successfully processed {len(file_paths)} files with {len(all_rows)} total rows.\n"
        msg += f"Removed {duplicates_removed} duplicate entries.\n"
        msg += f"Output directory: {output_base_dir}\n"
        msg += f"Mapped {len(combined_ip_to_identifier)} unique IP addresses to hostname identifiers."
        
        return True, msg
    
    except Exception as e:
        return False, f"Error processing files: {str(e)}"


def consolidate_csv_files(input_files, output_file, progress_callback=None):
    """
    Consolidate multiple CSV files into one single file.
    """
    try:
        all_rows = []
        all_fieldnames = None
        
        total_files = len(input_files)
        
        # Read all CSV files
        for file_idx, csv_file in enumerate(input_files):
            try:
                with open(csv_file, 'r', encoding='utf-8-sig', errors='replace') as f:
                    reader = csv.DictReader(f)
                    fieldnames = reader.fieldnames
                    
                    if not fieldnames:
                        continue
                    
                    # Use first file's fieldnames as template
                    if all_fieldnames is None:
                        all_fieldnames = list(fieldnames)
                    
                    rows = list(reader)
                    all_rows.extend(rows)
                
                if progress_callback:
                    progress_callback(file_idx + 1, total_files)
            except Exception as e:
                # Skip files that can't be read
                continue
        
        if not all_rows:
            return False, "No data found in any CSV files."
        
        # Write consolidated file
        with open(output_file, 'w', newline='', encoding='utf-8') as out:
            writer = csv.DictWriter(out, fieldnames=all_fieldnames, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(all_rows)
        
        msg = f"Successfully consolidated {total_files} files into 1 file.\n"
        msg += f"Total rows: {len(all_rows)}\n"
        msg += f"Output file: {output_file}"
        
        return True, msg
    
    except Exception as e:
        return False, f"Error consolidating files: {str(e)}"


# For testing purposes
if __name__ == '__main__':
    test_csv = 'sample_vulnerabilities.csv'
    test_output = 'output_reports'
    test_location = 'Davao'
    
    if os.path.exists(test_csv):
        success, message = process_file(test_csv, test_output, test_location)
        print(message)
    else:
        print(f"Test file '{test_csv}' not found. Please run via gui_app.py instead.")