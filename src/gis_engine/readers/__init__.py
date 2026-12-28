"""Sensor readers that fill the common metadata schema."""

__all__ = ["read_metadata"]


def __getattr__(name: str):
    if name == "read_metadata":
        from gis_engine.readers.dispatch import read_metadata

        return read_metadata
    raise AttributeError(name)
