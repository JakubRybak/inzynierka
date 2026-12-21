"""Disk cache of the query embeddings, so that a rerun of the evaluation makes no embedding calls."""
import hashlib
import sqlite3
import threading

import numpy as np


class CachedEmbedder:
    def __init__(self, embedder, path):
        self.embedder, self.lock, self.calls = embedder, threading.Lock(), 0
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("create table if not exists vectors (key text primary key, text text, vector blob)")

    def __call__(self, text):
        key = hashlib.sha256(f"{self.embedder.model}|{self.embedder.dim}|{text}".encode()).hexdigest()
        with self.lock:
            row = self.db.execute("select vector from vectors where key = ?", (key,)).fetchone()
        if row:
            return np.frombuffer(row[0], np.float32)
        vector = np.asarray(self.embedder(text), np.float32)
        with self.lock, self.db:
            self.db.execute("insert or replace into vectors values (?, ?, ?)", (key, text, vector.tobytes()))
            self.calls += 1
        return vector
