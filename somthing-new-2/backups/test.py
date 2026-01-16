import os
import csv
import re
from collections import defaultdict


def extract_hostname_identifier(plugin_output):
    """
    Extract FULL hostname from plugin output.
    Only extracts when the line contains "= Computer name".
    Format: PRO11-ORIGM = Computer name -> returns PRO11-ORIGM
    Format: LAP11-DESKTOP = Computer name -> returns LAP11-DESKTOP
    """
    if not plugin_output or not isinstance(plugin_output, str):
        return None
    
    # Look for lines that contain "= Computer name"
    for line in plugin_output.split('\n'):
        if '= Computer name' in line or '=Computer name' in line:
            # Extract the full hostname before the "=" sign
            # Pattern: captures everything before "=" (the hostname)
            hostname_pattern = r'^\s*([A-Z0-9\-]+)\s*=\s*Computer name'
            match = re.search(hostname_pattern, line, re.IGNORECASE)
            
            if match:
                # Return the full hostname in uppercase
                return match.group(1).strip().upper()
    
    return None


def build_ip_to_identifier_map(csv_file_path):
    """
    Build a mapping of IP addresses to their hostname identifiers.
    """
    ip_to_identifier = {}
    
    with open(csv_file_path, 'r', encoding='utf-8-sig', errors='replace') as f:
        reader = csv.DictReader(f)
        
        for row in reader:
            ip = row.get('Host', '').strip()
            plugin_output = row.get('Plugin Output', '')
            
            if not ip:
                continue
            
            # Extract identifier from plugin output
            identifier = extract_hostname_identifier(plugin_output)
            
            # Map IP to identifier (first found wins, or you can implement priority logic)
            if identifier and ip not in ip_to_identifier:
                ip_to_identifier[ip] = identifier
    
    return ip_to_identifier


def process_file(csv_file_path, output_base_dir, location='', progress_callback=None):
    """
    Process CSV file with hostname identifier mapping and location.
    """
    try:
        # First pass: build IP to identifier mapping
        ip_to_identifier = build_ip_to_identifier_map(csv_file_path)
        
        # Read the CSV
        with open(csv_file_path, 'r', encoding='utf-8-sig', errors='replace') as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames
            
            if not fieldnames:
                return False, "CSV file has no headers."
            
            # Add new columns for hostname identifier and location
            if 'Hostname Identifier' not in fieldnames:
                fieldnames = list(fieldnames) + ['Hostname Identifier']
            if 'Location' not in fieldnames:
                fieldnames = list(fieldnames) + ['Location']
            
            rows = list(reader)
        
        if not rows:
            return False, "CSV file is empty."
        
        # Add hostname identifier and location to each row
        for row in rows:
            ip = row.get('Host', '').strip()
            identifier = ip_to_identifier.get(ip, '')
            row['Hostname Identifier'] = identifier
            row['Location'] = location
        
        total_before = len(rows)
        
        # Remove duplicates based on Plugin ID, Host, and Hostname Identifier
        seen = set()
        deduplicated_rows = []
        
        for row in rows:
            plugin_id = row.get('Plugin ID', '').strip()
            host = row.get('Host', '').strip()
            hostname_id = row.get('Hostname Identifier', '').strip()
            
            # Create unique key
            key = (plugin_id, host, hostname_id)
            
            if key not in seen:
                seen.add(key)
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


def process_multiple_files(csv_file_paths, output_base_dir, location, progress_callback=None):
    """
    Process multiple CSV files and combine them into grouped reports with location.
    """
    try:
        all_rows = []
        all_fieldnames = None
        combined_ip_to_identifier = {}
        
        total_files = len(csv_file_paths)
        
        # Process each file
        for file_idx, csv_file_path in enumerate(csv_file_paths):
            # Build IP to identifier mapping for this file
            ip_to_identifier = build_ip_to_identifier_map(csv_file_path)
            combined_ip_to_identifier.update(ip_to_identifier)
            
            # Read the CSV
            with open(csv_file_path, 'r', encoding='utf-8-sig', errors='replace') as f:
                reader = csv.DictReader(f)
                fieldnames = reader.fieldnames
                
                if not fieldnames:
                    continue
                
                # Use first file's fieldnames as template
                if all_fieldnames is None:
                    all_fieldnames = list(fieldnames)
                    if 'Hostname Identifier' not in all_fieldnames:
                        all_fieldnames.append('Hostname Identifier')
                    if 'Location' not in all_fieldnames:
                        all_fieldnames.append('Location')
                
                rows = list(reader)
                all_rows.extend(rows)
            
            if progress_callback:
                progress_callback(file_idx + 1, total_files * 2)  # First half of progress
        
        if not all_rows:
            return False, "No data found in any CSV files."
        
        # Add hostname identifier and location to each row
        for row in all_rows:
            ip = row.get('Host', '').strip()
            identifier = combined_ip_to_identifier.get(ip, '')
            row['Hostname Identifier'] = identifier
            row['Location'] = location
        
        total_before = len(all_rows)
        
        # Remove duplicates based on Plugin ID, Host, and Hostname Identifier
        seen = set()
        deduplicated_rows = []
        
        for row in all_rows:
            plugin_id = row.get('Plugin ID', '').strip()
            host = row.get('Host', '').strip()
            hostname_id = row.get('Hostname Identifier', '').strip()
            
            # Create unique key
            key = (plugin_id, host, hostname_id)
            
            if key not in seen:
                seen.add(key)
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
        
        msg = f"Successfully processed {len(csv_file_paths)} files with {len(all_rows)} total rows.\n"
        msg += f"Removed {duplicates_removed} duplicate entries.\n"
        msg += f"Output directory: {output_base_dir}\n"
        msg += f"Mapped {len(combined_ip_to_identifier)} unique IP addresses to hostname identifiers."
        
        return True, msg
    
    except Exception as e:
        return False, f"Error processing files: {str(e)}"


# For testing purposes
if __name__ == '__main__':
    test_csv = 'sample_vulnerabilities.csv'
    test_output = 'output_reports'
    test_location = 'Davao'
    
    if os.path.exists(test_csv):
        success, message = process_file(test_csv, test_output, test_location)
        print(message)
    else:
        print(f"Test file '{test_csv}' not found. Please run via gui.py instead.")