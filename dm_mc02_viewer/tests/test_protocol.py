import math
import unittest

from protocol import IMUData, VOFAData


class IMUDataFromVOFATest(unittest.TestCase):
    def test_converts_uploaded_euler_angles_from_radians_to_degrees(self):
        vofa = VOFAData(
            channels=[
                math.pi / 2,
                -math.pi / 4,
                math.pi,
                1.0,
                2.0,
                3.0,
                0.1,
                0.2,
                0.3,
                42.0,
            ],
            channel_count=10,
            frame_rate=1000.0,
        )

        imu = IMUData.from_vofa(vofa)

        self.assertAlmostEqual(imu.roll, 90.0)
        self.assertAlmostEqual(imu.pitch, -45.0)
        self.assertAlmostEqual(imu.yaw, 180.0)
        self.assertEqual((imu.gyro_x, imu.gyro_y, imu.gyro_z), (1.0, 2.0, 3.0))
        self.assertEqual((imu.acc_x, imu.acc_y, imu.acc_z), (0.1, 0.2, 0.3))
        self.assertEqual(imu.temperature, 42.0)


if __name__ == "__main__":
    unittest.main()
