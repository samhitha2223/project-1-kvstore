#!/usr/bin/env python3
import sys
import os
import json

DB_FILENAME = "data.db"

class KVStore:
    def __init__(self, db_path):
        self.db_path = db_path
        # simple in-memory index as a list of tuples (key, value) - we will scan from the end for GET
        self.index = []
        # ensure db file exists
        open(self.db_path, "a").close()
        self._load_from_disk()

    def _load_from_disk(self):
        # Replay the append-only log to rebuild the in-memory index.
        try:
            with open(self.db_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        # ignore malformed lines
                        continue
                    if obj.get("cmd") == "SET":
                        key = obj.get("key")
                        value = obj.get("value")
                        # append to in-memory index (don't deduplicate here - rely on scanning from end on GET)
                        self.index.append((key, value))
        except FileNotFoundError:
            # file will be created on first write
            pass

    def _append_to_disk(self, record: dict):
        line = json.dumps(record, ensure_ascii=False)
        # open in append binary to ensure fsync works predictably
        with open(self.db_path, "a", encoding='utf-8') as f:
            f.write(line + "\n")
            f.flush()
            try:
                os.fsync(f.fileno())
            except Exception:
                # On some platforms (e.g., some Windows setups) fsync may not be available or necessary.
                pass

    def set(self, key: str, value: str):
        record = {"cmd":"SET", "key": key, "value": value}
        self._append_to_disk(record)
        # update in-memory index
        self.index.append((key, value))
        # No output on SET per spec

    def get(self, key: str):
        # scan from end for last write wins
        for k, v in reversed(self.index):
            if k == key:
                return v
        return None

def repl(db_path):
    store = KVStore(db_path)
    # Read from stdin line-by-line
    # Accept commands:
    #   SET <key> <value...>
    #   GET <key>
    #   EXIT
    #
    # SET accepts a key (one token) and the rest of the line as value (may contain spaces).
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        parts = line.split(None, 2)  # split into at most 3 parts
        cmd = parts[0].upper()
        if cmd == "SET":
            if len(parts) < 3:
                print("ERROR: SET requires a key and a value", flush=True)
                continue
            key = parts[1]
            value = parts[2]
            store.set(key, value)
            # no output required for SET
        elif cmd == "GET":
            if len(parts) < 2:
                print("ERROR: GET requires a key", flush=True)
                continue
            key = parts[1]
            val = store.get(key)
            if val is None:
                print("NULL", flush=True)
            else:
                print(val, flush=True)
        elif cmd == "EXIT":
            # graceful exit
            break
        else:
            print(f"ERROR: Unknown command: {cmd}", flush=True)

if __name__ == "__main__":
    # Use data.db in the current working directory
    cwd = os.getcwd()
    db_path = os.path.join(cwd, DB_FILENAME)
    repl(db_path)
