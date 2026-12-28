"""Section 2.2 and 2.3: boundary, wards, water, rail and building layers from the OSM snapshot."""
import _path  # noqa: F401
from kvrp import layers

if __name__ == "__main__":
    layers.build_all()
