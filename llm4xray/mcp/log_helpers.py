import time
import os
from typing import Generator, Optional

def tail_log(filepath: str, lines: int = 10, follow: bool = False, 
             sleep_interval: float = 0.1) -> Generator[str, None, None]:
    """
    Read the last N lines from a log file, optionally following new entries.
    
    Args:
        filepath: Path to the log file
        lines: Number of lines to read from the end (default: 10)
        follow: If True, continuously monitor for new lines (like tail -f)
        sleep_interval: Time to sleep between checks when following (seconds)
    
    Yields:
        str: Each line from the file
    """
    
    def read_last_lines(file_path: str, n_lines: int) -> list:
        """Read the last n lines from a file efficiently."""
        try:
            with open(file_path, 'rb') as f:
                # Go to end of file
                f.seek(0, 2)
                file_size = f.tell()
                
                if file_size == 0:
                    return []
                
                # Read backwards to find the last n lines
                lines_found = []
                buffer_size = 8192
                position = file_size
                
                while len(lines_found) < n_lines and position > 0:
                    # Calculate how much to read
                    read_size = min(buffer_size, position)
                    position -= read_size
                    
                    # Read chunk
                    f.seek(position)
                    chunk = f.read(read_size).decode('utf-8', errors='replace')
                    
                    # Split into lines and prepend to our list
                    chunk_lines = chunk.split('\n')
                    lines_found = chunk_lines + lines_found
                
                # Remove empty line at the end if it exists
                if lines_found and lines_found[-1] == '':
                    lines_found.pop()
                
                # Return the last n_lines
                return lines_found[-n_lines:] if len(lines_found) > n_lines else lines_found
                
        except (IOError, OSError) as e:
            print(f"Error reading file {file_path}: {e}")
            return []
    
    # Read initial lines
    initial_lines = read_last_lines(filepath, lines)
    for line in initial_lines:
        yield line
    
    if not follow:
        return
    
    # Follow mode - monitor for new lines
    try:
        # Keep track of file position and inode for rotation detection
        last_position = 0
        last_inode = None
        
        with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
            # Move to end of file
            f.seek(0, 2)
            last_position = f.tell()
            
            try:
                last_inode = os.fstat(f.fileno()).st_ino
            except (OSError, AttributeError):
                last_inode = None
            
            while True:
                try:
                    # Check if file was rotated/recreated
                    current_inode = None
                    try:
                        stat_info = os.stat(filepath)
                        current_inode = stat_info.st_ino
                        current_size = stat_info.st_size
                    except OSError:
                        # File might not exist temporarily
                        time.sleep(sleep_interval)
                        continue
                    
                    # File was rotated - reopen
                    if last_inode is not None and current_inode != last_inode:
                        f.close()
                        f = open(filepath, 'r', encoding='utf-8', errors='replace')
                        last_position = 0
                        last_inode = current_inode
                    
                    # Check if file was truncated
                    elif current_size < last_position:
                        f.seek(0)
                        last_position = 0
                    
                    # Read new content
                    f.seek(last_position)
                    new_content = f.read()
                    
                    if new_content:
                        # Yield new lines
                        for line in new_content.rstrip('\n').split('\n'):
                            if line:  # Skip empty lines
                                yield line
                        
                        last_position = f.tell()
                    
                    time.sleep(sleep_interval)
                    
                except KeyboardInterrupt:
                    break
                except (IOError, OSError) as e:
                    print(f"Error while following file: {e}")
                    time.sleep(sleep_interval)
                    continue
                    
    except (IOError, OSError) as e:
        print(f"Error opening file {filepath}: {e}")
        return


def read_log_lines(filepath: str, lines: int = 10) -> list:
    """
    Simple function to read the last N lines from a log file.
    
    Args:
        filepath: Path to the log file
        lines: Number of lines to read from the end
    
    Returns:
        list: List of the last N lines
    """
    return list(tail_log(filepath, lines=lines, follow=False))