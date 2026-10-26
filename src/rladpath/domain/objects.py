"""Loaded object records and provenance metadata; no IO or graph dependencies."""
class LoadedDataset(dict):
    def __init__(self):
        super().__init__()
        self.sources = {}
        self.validated_counts = {}
