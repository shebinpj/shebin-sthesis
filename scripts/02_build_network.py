"""Section 2.4: drivable road network with OSMnx 2.1.1 and NetworkX 3.6.1 (GraphML + GeoPackage)."""
import _path  # noqa: F401
import osmnx as ox, networkx as nx
from kvrp import network

if __name__ == "__main__":
    print("OSMnx", ox.__version__, "NetworkX", nx.__version__)
    network.build()
