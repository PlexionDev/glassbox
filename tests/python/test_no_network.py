"""R17: pytest runs with sockets disabled (pyproject addopts --disable-socket)."""

import socket

import pytest
from pytest_socket import SocketBlockedError


@pytest.mark.filterwarnings("ignore:A test tried to use socket")
def test_sockets_are_blocked():
    with pytest.raises(SocketBlockedError):
        socket.create_connection(("example.org", 443), timeout=1)
