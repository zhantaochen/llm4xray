# mcp_helpers.py

import os
import datetime
import re
from pathlib import Path

def list_directory_contents(directory_path, max_depth=2, include_hidden=False, 
                           sort_by='name', show_timestamps=True, file_pattern=None):
    """
    Lists the contents of a directory with file metadata including last modified times.
    
    Args:
        directory_path (str): Path to the directory to list.
        max_depth (int): Maximum directory depth to display.
        include_hidden (bool): Whether to include hidden files (starting with '.').
        sort_by (str): How to sort the files: 'name', 'size', 'time' (last modified), or 'type' (extension).
        show_timestamps (bool): Whether to show last modified timestamps.
        file_pattern (str, optional): If provided, only show files matching this pattern (e.g., '*.raw', '*.log').
        
    Returns:
        dict: Dictionary containing directory structure with file metadata.
    """
    result = {
        "directory": directory_path,
        "scan_time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "contents": []
    }
    
    # Compile file pattern regex if provided
    pattern = None
    if file_pattern:
        if file_pattern.startswith('*'):
            file_pattern = f'.*{re.escape(file_pattern[1:])}'
        pattern = re.compile(file_pattern)
    
    # Walk through directory structure
    for root, dirs, files in os.walk(directory_path):
        # Calculate current depth
        rel_path = os.path.relpath(root, directory_path)
        depth = 0 if rel_path == '.' else rel_path.count(os.sep) + 1
        
        # Skip if we've exceeded max depth
        if depth > max_depth:
            dirs[:] = []  # Don't go deeper
            continue
        
        # Skip hidden directories if not included
        if not include_hidden:
            dirs[:] = [d for d in dirs if not d.startswith('.')]
            
        # Prepare directory entry
        dir_entry = {
            "type": "directory",
            "name": os.path.basename(root),
            "path": root,
            "relative_path": rel_path if rel_path != '.' else '',
            "depth": depth,
            "files": [],
            "subdirs": [d for d in dirs]
        }
        
        # Add file information
        for file in files:
            # Skip hidden files if not included
            if not include_hidden and file.startswith('.'):
                continue
                
            # Skip files not matching pattern
            if pattern and not pattern.match(file):
                continue
                
            file_path = os.path.join(root, file)
            try:
                file_stat = os.stat(file_path)
                file_size = file_stat.st_size
                modified_time = datetime.datetime.fromtimestamp(file_stat.st_mtime)
                
                file_entry = {
                    "name": file,
                    "size": file_size,
                    "size_human": get_human_readable_size(file_size),
                    "extension": os.path.splitext(file)[1].lower(),
                }
                
                if show_timestamps:
                    file_entry["modified"] = modified_time.strftime("%Y-%m-%d %H:%M:%S")
                    file_entry["modified_relative"] = get_relative_time(modified_time)
                
                dir_entry["files"].append(file_entry)
            except Exception as e:
                dir_entry["files"].append({
                    "name": file,
                    "error": str(e)
                })
        
        # Sort files based on specified criteria
        if dir_entry["files"]:
            if sort_by == 'name':
                dir_entry["files"].sort(key=lambda x: x["name"].lower())
            elif sort_by == 'size' and dir_entry["files"] and "size" in dir_entry["files"][0]:
                dir_entry["files"].sort(key=lambda x: x.get("size", 0), reverse=True)
            elif sort_by == 'time' and dir_entry["files"] and "modified" in dir_entry["files"][0]:
                dir_entry["files"].sort(key=lambda x: x.get("modified", ""), reverse=True)
            elif sort_by == 'type' and dir_entry["files"] and "extension" in dir_entry["files"][0]:
                dir_entry["files"].sort(key=lambda x: x.get("extension", "").lower())
        
        # Only add directories that have files or are at the top level
        if depth == 0 or dir_entry["files"] or dir_entry["subdirs"]:
            result["contents"].append(dir_entry)
    
    return result


def get_human_readable_size(size_bytes):
    """Convert bytes to human-readable format"""
    if size_bytes < 1024:
        return f"{size_bytes} bytes"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes/1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes/(1024*1024):.1f} MB"
    else:
        return f"{size_bytes/(1024*1024*1024):.1f} GB"


def get_relative_time(timestamp):
    """Return a human-readable relative time string"""
    now = datetime.datetime.now()
    diff = now - timestamp
    
    if diff.days > 365:
        years = diff.days // 365
        return f"{years} year{'s' if years != 1 else ''} ago"
    elif diff.days > 30:
        months = diff.days // 30
        return f"{months} month{'s' if months != 1 else ''} ago"
    elif diff.days > 0:
        return f"{diff.days} day{'s' if diff.days != 1 else ''} ago"
    elif diff.seconds > 3600:
        hours = diff.seconds // 3600
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    elif diff.seconds > 60:
        minutes = diff.seconds // 60
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    else:
        return f"{diff.seconds} second{'s' if diff.seconds != 1 else ''} ago"


def format_directory_report(dir_info):
    """Format the directory information into a readable text report"""
    if "error" in dir_info:
        return f"ERROR: {dir_info['error']}"
    
    report = []
    report.append(f"Directory scan for: {dir_info['directory']}")
    report.append(f"Scan time: {dir_info['scan_time']}")
    report.append("-" * 80)
    
    for entry in dir_info["contents"]:
        # Skip empty directories unless they're the root
        if entry["depth"] > 0 and not entry["files"] and not entry["subdirs"]:
            continue
        
        indent = "  " * entry["depth"]
        report.append(f"{indent}📁 {entry['name'] or os.path.basename(dir_info['directory'])}")
        
        # Sort subdirectories alphabetically for display
        for subdir in sorted(entry["subdirs"]):
            report.append(f"{indent}  📁 {subdir}/")
        
        # Show files with their metadata
        for file in entry["files"]:
            if "error" in file:
                file_info = f"{file['name']} (ERROR: {file['error']})"
            else:
                file_info = f"{file['name']} ({file['size_human']})"
                if "modified_relative" in file:
                    file_info += f", modified {file['modified_relative']}"
            
            report.append(f"{indent}  📄 {file_info}")
        
        if entry["files"] or entry["subdirs"]:
            report.append("")  # Add empty line for readability
    
    return "\n".join(report)


def find_recent_files(directory, pattern="*", max_files=5):
    """
    Find the most recently modified files matching a pattern
    
    Args:
        directory (str): Directory to search in.
        pattern (str): File pattern to match (e.g., "*.raw", "*.log").
        max_files (int): Maximum number of files to return.
        
    Returns:
        str: Formatted string with recent files information.
    """
    all_files = []
    for root, _, files in os.walk(directory):
        for file in files:
            if Path(file).match(pattern):
                file_path = os.path.join(root, file)
                try:
                    mod_time = os.path.getmtime(file_path)
                    all_files.append((file_path, mod_time))
                except:
                    pass
    
    # Sort by modification time (newest first) and get the top files
    recent_files = sorted(all_files, key=lambda x: x[1], reverse=True)[:max_files]
    
    # Format the results
    results = [f"Most recent {pattern} files:"]
    if not recent_files:
        results.append("  No matching files found")
    else:
        for path, timestamp in recent_files:
            rel_path = os.path.relpath(path, directory)
            time_str = datetime.datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")
            results.append(f"  📄 {rel_path} (modified: {time_str})")
    
    return "\n".join(results)