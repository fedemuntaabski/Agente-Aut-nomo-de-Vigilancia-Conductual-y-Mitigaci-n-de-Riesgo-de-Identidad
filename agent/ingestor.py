import ijson
import os
from typing import Generator, Dict, Any

def iter_large_json(file_path: str) -> Generator[Dict[str, Any], None, None]:
    """
    Memory-efficient generator to read large JSON log files.
    Uses ijson to stream the file instead of loading it entirely into RAM.
    Assumes the JSON file contains a top-level array of objects.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    with open(file_path, "rb") as f:
        # ijson.items parses specific items. 
        # 'item' prefix means we are iterating over objects in a top-level JSON array.
        for item in ijson.items(f, 'item'):
            yield item

# Example usage:
# if __name__ == "__main__":
#     log_file = "../data/raw/auth_logs.json"
#     try:
#         for idx, record in enumerate(iter_large_json(log_file)):
#             print(record)
#             if idx > 10:  # Just peek at the first few
#                 break
#     except Exception as e:
#         print(f"Error processing: {e}")
