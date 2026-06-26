import unittest

from serial_worker import _read_serial_chunk


class _FakeByteArray:
    def __init__(self, payload: bytes):
        self._payload = payload

    def data(self) -> bytes:
        return self._payload


class _FakeSerial:
    def __init__(self, payload: bytes):
        self.payload = payload
        self.wait_calls = 0
        self.read_sizes = []
        self._available = 0

    def bytesAvailable(self):
        return self._available

    def waitForReadyRead(self, timeout_ms):
        self.wait_calls += 1
        self._available = len(self.payload)
        return True

    def read(self, size):
        self.read_sizes.append(size)
        self._available = 0
        return _FakeByteArray(self.payload[:size])


class ReadSerialChunkTest(unittest.TestCase):
    def test_waits_for_ready_read_when_no_bytes_are_available_yet(self):
        serial = _FakeSerial(b"\x01\x02\x03")

        data = _read_serial_chunk(serial, wait_ms=25)

        self.assertEqual(data, b"\x01\x02\x03")
        self.assertEqual(serial.wait_calls, 1)
        self.assertEqual(serial.read_sizes, [3])


if __name__ == "__main__":
    unittest.main()
