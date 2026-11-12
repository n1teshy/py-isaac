import os
from datetime import datetime, timezone

import lancedb
import pyarrow as pa
from fastembed import TextEmbedding

import isaac.constants as c


class Memory:
    def __init__(self) -> None:
        os.makedirs(c.MEMORY_DIR, exist_ok=True)
        self.db = lancedb.connect(c.MEMORY_DIR)
        self.embedder = TextEmbedding(model_name=c.MEMORY_MODEL)
        if c.MEMORY_TABLE in self.db.table_names():
            self.table = self.db.open_table(c.MEMORY_TABLE)
        else:
            schema = pa.schema(
                [
                    pa.field(c.MEMORY_FLD_FACT, pa.string()),
                    pa.field(c.MEMORY_FLD_TIMESTAMP, pa.string()),
                    pa.field(c.MEMORY_FLD_VECTOR, pa.list_(pa.float32(), 384)),
                ]
            )
            self.table = self.db.create_table(c.MEMORY_TABLE, schema=schema)

    def embed(self, text: str) -> list[float]:
        return next(self.embedder.embed([text])).tolist()

    def add(self, fact: str) -> None:
        vector = self.embed(fact)
        if len(self.table) > 0:
            existing = (
                self.table.search(vector)
                .distance_type("cosine")
                .limit(1)
                .to_list()
            )
            if existing and existing[0].get("_distance", 1.0) < 0.1:
                return

        self.table.add(
            [
                {
                    c.MEMORY_FLD_FACT: fact,
                    c.MEMORY_FLD_TIMESTAMP: datetime.now(
                        timezone.utc
                    ).isoformat(),
                    c.MEMORY_FLD_VECTOR: vector,
                }
            ]
        )

    def search(self, query: str) -> list[tuple[str, str]]:
        if len(self.table) == 0 or not query.strip():
            return []

        query_vector = self.embed(query)
        results = (
            self.table.search(query_vector)
            .distance_type("cosine")
            .limit(c.MEMORY_LIMIT)
            .to_list()
        )
        memories = []
        for r in results:
            if r.get("_distance", 1.0) > 0.7:
                continue
            fact = r[c.MEMORY_FLD_FACT]
            timestamp = r[c.MEMORY_FLD_TIMESTAMP]
            memories.append((fact, timestamp))
        return memories
